"""Local host secrets 0.1.0. Immutable batches, one independent key per conversion."""
import ctypes
import json
import os
from pathlib import Path
import re
import stat
import sys

from . import ConfigError

REFERENCE = re.compile(r'([0-9a-f]{32})/([0-9]+)')
PROVIDER = 'keychain' if sys.platform == 'darwin' else 'private-file'


def is_reference(value):
    return (isinstance(value, dict) and set(value) == {'secret'}
            and isinstance(value['secret'], str) and bool(REFERENCE.fullmatch(value['secret'])))


def _keychain(batch, new):
    # Native API keeps the key out of process arguments, environment and stdout.
    lib = ctypes.CDLL('/System/Library/Frameworks/Security.framework/Security')
    service = b'org.opsfeast.host-secrets.v1'
    account = batch.encode('ascii')
    ptr, size = ctypes.c_void_p, ctypes.c_uint32
    args = [None, len(service), service, len(account), account]
    signature = [ptr, size, ctypes.c_char_p, size, ctypes.c_char_p]
    if new is not None:
        add = lib.SecKeychainAddGenericPassword
        add.argtypes = signature + [size, ptr, ptr]
        encoded = new.hex().encode('ascii')
        if add(*args, len(encoded), encoded, None):
            raise ConfigError('secret_key_unavailable')
        return new
    find = lib.SecKeychainFindGenericPassword
    find.argtypes = signature + [ctypes.POINTER(size), ctypes.POINTER(ptr), ptr]
    length, data = size(), ptr()
    if find(*args, ctypes.byref(length), ctypes.byref(data), None):
        raise ConfigError('secret_key_unavailable')
    try:
        if length.value != 64:
            raise ConfigError('secret_key_unavailable')
        return bytes.fromhex(ctypes.string_at(data, length.value).decode('ascii'))
    finally:
        lib.SecKeychainItemFreeContent.argtypes = [ptr, ptr]
        lib.SecKeychainItemFreeContent(None, data)


def _private_dir(path, create=False):
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ConfigError('unsafe_secret_directory')
    return path


def _key(root, batch, new=None):
    if PROVIDER == 'keychain':
        return _keychain(batch, new)
    if os.name != 'posix':
        raise ConfigError('unsupported_secret_provider')
    directory = Path.home() / '.opsfeast-host-keys'
    if directory.resolve().is_relative_to(root.resolve()):
        raise ConfigError('unsafe_secret_directory')
    path = _private_dir(directory, new is not None) / batch
    if new is not None:
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
            stream.write(new)
            stream.flush()
            os.fsync(stream.fileno())
        return new
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ConfigError('unsafe_secret_key')
        return stream.read(33)


def _context(batch, index, binding):
    return json.dumps(['opsfeast.host-secrets.v1', batch, index, binding]).encode()


def _read(root, batch, index, binding, cipher):
    directory = _private_dir(_private_dir(root / '.opsfeast-secrets') / batch)
    path = directory / index
    if path.is_symlink() or not path.is_file():
        raise ConfigError('secret_unavailable')
    data = path.read_bytes()
    return cipher.decrypt(data[:12], data[12:], _context(batch, index, binding))


def resolve(config, host, user, field, value):
    if not is_reference(value):
        return value
    batch, index = value['secret'].split('/')
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        cipher = AESGCM(_key(config.root, batch))
        return _read(config.root, batch, index, (host, user, field), cipher).decode()
    except Exception:
        raise ConfigError('host_secret_unavailable') from None


def save(root, batch, source, raw, records):
    """Verify every encrypted record and original before allowing YAML replacement."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from .site import _atomic
    directory = _private_dir(root / '.opsfeast-secrets', True) / batch
    directory.mkdir(mode=0o700)
    key = AESGCM.generate_key(bit_length=256)
    _key(root, batch, key)
    if _key(root, batch) != key:
        raise ConfigError('secret_key_unavailable')
    cipher = AESGCM(key)
    entries = [('original', source, raw)]
    entries.extend((str(i), binding, password.encode()) for i, (binding, password) in enumerate(records))
    for index, binding, value in entries:
        nonce = os.urandom(12)
        encrypted = cipher.encrypt(nonce, value, _context(batch, index, binding))
        _atomic(directory / index, nonce + encrypted)
        if _read(root, batch, index, binding, cipher) != value:
            raise ConfigError('secret_verification_failed')
    return batch


def _live_references(documents):
    """Keep references even in custom fields and shared YAML nodes."""
    pending = list(documents.values())
    seen = set()
    while pending:
        node = pending.pop()
        if not isinstance(node, (dict, list)) or id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, dict):
            if is_reference(node):
                yield node['secret']
            pending.extend(node.values())
        else:
            pending.extend(node)


def _credential_references(config):
    for host in config.hosts.values():
        for owner in [host, *host.get('users', {}).values()]:
            values = [] if owner is host else [owner.get('password'), owner.get('sudo-password')]
            for mode in ('su', 'sudo'):
                section = owner.get('vars', {}).get(mode)
                if isinstance(section, dict):
                    values.append(section.get('password'))
            for value in values:
                if is_reference(value):
                    yield value['secret']


def cleanup_after_write(before, committed):
    """Called after atomic replacement under both writer locks. Never sweep the store."""
    from . import Validator
    try:
        candidates = set(_credential_references(before))
        candidates.difference_update(_live_references(committed.documents))
        if not candidates:
            return 'not_needed'
        current = Validator(before.root).check()
        if current.documents != committed.documents:
            return 'unconfirmed'
    except Exception:
        # The configuration was committed. Fail closed if a fresh read is impossible.
        return 'unconfirmed'
    if not candidates:
        return 'not_needed'
    result = 'removed'
    for reference in candidates:
        batch, index = reference.split('/')
        try:
            store = _private_dir(before.root / '.opsfeast-secrets')
            record = _private_dir(store / batch) / index
            if record.is_symlink() or not record.is_file():
                raise ConfigError('unsafe_record')
            record.unlink()
        except (ConfigError, OSError):
            result = 'unconfirmed'
    # Each batch key also protects its encrypted original. Keep both for recovery.
    return result
