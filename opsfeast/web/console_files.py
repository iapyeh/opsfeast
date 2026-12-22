"""One reviewed login-account file per external grant. No shell transcript of bytes."""
import base64
import hashlib
import json
import re

from fastapi import HTTPException

LIMIT = 4 * 1024 * 1024
BODY_LIMIT = 4 * ((LIMIT + 2) // 3) + 128


def validate(spec):
    if not isinstance(spec, dict):
        return False
    direction, path = spec.get('direction'), spec.get('path')
    if (not isinstance(path, str) or not path.isprintable() or len(path.encode()) > 1024
            or not path.startswith('/') or any(p in ('', '.', '..') for p in path.split('/')[1:])):
        return False
    if direction == 'download':
        return (set(spec) == {'direction', 'path', 'max_bytes'}
                and type(spec['max_bytes']) is int and 0 <= spec['max_bytes'] <= LIMIT)
    return (direction == 'upload' and set(spec) == {'direction', 'path', 'size', 'sha256'}
            and type(spec['size']) is int and 0 <= spec['size'] <= LIMIT
            and isinstance(spec['sha256'], str) and re.fullmatch('[0-9a-f]{64}', spec['sha256']))


def decode(spec, body):
    if spec['direction'] == 'download':
        if body:
            raise HTTPException(422, 'expected_empty_object')
        return b''
    if set(body) != {'data'} or not isinstance(body['data'], str):
        raise HTTPException(422, 'expected_base64_data')
    try:
        data = base64.b64decode(body['data'], validate=True)
    except ValueError:
        raise HTTPException(422, 'invalid_base64') from None
    if len(data) != spec['size'] or hashlib.sha256(data).hexdigest() != spec['sha256']:
        raise HTTPException(422, 'upload_mismatch')
    return data


# Fixed isolated Python program. Read all bytes before opening a destination.
# Walk directory descriptors so a renamed ancestor cannot redirect later opens.
REMOTE = r"""
import base64, hashlib, json, os, secrets, stat, sys
spec = json.loads(sys.argv[1])
parts = spec['path'].split('/')[1:]
flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
parent = os.open('/', flags)
for part in parts[:-1]:
    child = os.open(part, flags, dir_fd=parent)
    os.close(parent)
    parent = child
name = parts[-1]
if spec['direction'] == 'upload':
    data = sys.stdin.buffer.read(spec['size'] + 1)
    if len(data) != spec['size'] or hashlib.sha256(data).hexdigest() != spec['sha256']:
        sys.exit(2)
    temp = '.opsfeast-' + secrets.token_hex(16)
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=parent)
    try:
        with os.fdopen(fd, 'wb') as tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.link(temp, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
    finally:
        os.unlink(temp, dir_fd=parent)
else:
    limit = spec['max_bytes']
    if not stat.S_ISREG(os.stat(name, dir_fd=parent, follow_symlinks=False).st_mode):
        sys.exit(3)
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            sys.exit(4)
        data = source.read(limit + 1)
        if len(data) > limit or len(data) != info.st_size or info.st_mtime_ns != os.fstat(fd).st_mtime_ns:
            sys.exit(5)
print(json.dumps([len(data), hashlib.sha256(data).hexdigest(),
                  base64.b64encode(data).decode() if spec['direction'] == 'download' else '']))
"""


def execute(session, spec, payload):
    argv = ['python3', '-I', '-c', REMOTE, json.dumps(spec)]
    if spec['direction'] == 'download':
        # A retained one-shot result truncates large output. Consume the stream.
        chunks, total = [], 0
        with session.start(argv, input=b'', timeout=60) as job:
            try:
                for chunk in job.iter_stdout():
                    total += len(chunk)
                    if total > BODY_LIMIT:
                        raise ValueError('download_too_large')
                    chunks.append(chunk)
            finally:
                result = job.stop()
        if result.exitcode != 0 or result.stop_reason != 'completed':
            raise RuntimeError('download_failed')
        output = ''.join(chunks)
    else:
        output = session.exec_command(argv, input=payload, command_timeout=60, check=True).stdout
    size, digest, encoded = json.loads(output)
    data = base64.b64decode(encoded, validate=True) if spec['direction'] == 'download' else payload
    if (type(size) is not int or size != len(data) or size > spec.get('max_bytes', LIMIT)
            or hashlib.sha256(data).hexdigest() != digest):
        raise ValueError('transfer_verification_failed')
    receipt = dict(direction=spec['direction'], size=size, sha256=digest, state='completed',
                   stdout_block=None, stderr_block=None)
    return receipt, encoded if spec['direction'] == 'download' else None
