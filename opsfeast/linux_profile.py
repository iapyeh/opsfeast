"""Linux profiling acquisition service 0.1.0, using a supplied Core Recipe scope."""
from base64 import b64decode
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import zlib

from . import ConfigError
from .data_contract import validate
from .linux_profile_probe import MAX_PROCESS_FRAME

VERSION = '0.1.0'


def _command_evidence(result=None, error=None):
    termination = getattr(result, 'termination_status', None)
    exitcode = getattr(result, 'exitcode', None)
    return {'error_type': type(error).__name__ if error is not None else None,
            'exitcode': exitcode if type(exitcode) is int else None,
            'termination_status': termination if termination in ('confirmed', 'unknown') else 'unknown',
            'stdout_truncated': bool(getattr(result, 'stdout_truncated', False)),
            'stderr_truncated': bool(getattr(result, 'stderr_truncated', False))}


def _process_frames(chunks):
    pending = ''
    for chunk in chunks:
        *lines, tail = chunk.split('\n')
        for line in lines:
            pending += line
            if len(pending) > MAX_PROCESS_FRAME * 2 or not pending.isascii():
                raise ValueError('invalid_process_frame')
            yield pending.removesuffix('\r')
            pending = ''
        pending += tail
        if len(pending) > MAX_PROCESS_FRAME * 2:
            raise ValueError('oversized_process_frame')
    if pending:
        raise ValueError('incomplete_process_frame')


def _process_payload(chunks, limit):
    frames = _process_frames(chunks)
    header = next(frames, '')
    if len(header) > MAX_PROCESS_FRAME:
        raise ValueError('oversized_process_manifest')
    manifest = json.loads(header)
    if not isinstance(manifest, dict):
        raise ValueError('missing_process_manifest')
    if set(manifest) == {'platform'} and manifest['platform'] != 'linux':
        sentinel = object()
        if next(frames, sentinel) is not sentinel:
            raise ValueError('unexpected_process_frame')
        return manifest
    if set(manifest) != {'snapshot', 'item_count'}:
        raise ValueError('invalid_process_manifest')
    data, expected = manifest['snapshot'], manifest['item_count']
    if type(expected) is not int or not 0 <= expected <= limit:
        raise ValueError('invalid_process_item_count')
    dataset = data['datasets']['processes']
    if dataset['items'] != []:
        raise ValueError('unexpected_process_manifest_items')
    items = dataset['items']
    for line in frames:
        compressed = b64decode(line, validate=True)
        decoder = zlib.decompressobj()
        raw = decoder.decompress(compressed, MAX_PROCESS_FRAME + 1)
        if len(raw) > MAX_PROCESS_FRAME or not decoder.eof or decoder.unused_data:
            raise ValueError('invalid_compressed_process_batch')
        frame = json.loads(raw)
        if (not isinstance(frame, dict) or set(frame) != {'offset', 'items'}
                or type(frame['offset']) is not int or frame['offset'] != len(items)
                or not isinstance(frame['items'], list) or not frame['items']
                or len(items) + len(frame['items']) > expected):
            raise ValueError('invalid_process_batch')
        items.extend(frame['items'])
    if (len(items) != expected or len({row['pid'] for row in items}) != expected
            or not expected <= dataset['attempted_count'] <= limit
            or expected + dataset['unavailable_count'] != dataset['attempted_count']):
        raise ValueError('incomplete_process_snapshot')
    return data


def collect(recipe, kind):
    """Collect one reviewed Linux inventory/policy kind without implicit elevation.

    Returned data is final portable retention data; raw command streams/errors are
    not stored. Transport/no-valid-payload failures remain raw failures, not empty
    successful observations. The caller owns targets, session and cleanup.
    """
    from .linux_policy_schema import DATASETS
    policy = kind in DATASETS
    if kind not in ('accounts', 'processes') and not policy:
        raise ConfigError('unknown Linux profile kind')
    limit = recipe.vars.get('max_items', 1000)
    timeout = recipe.vars.get('command_timeout_seconds', 20)
    if (type(limit) is not int or not 1 <= limit <= 5000 or type(timeout) not in (int, float)
            or not math.isfinite(timeout) or not 1 <= timeout <= 120):
        raise ConfigError('Linux profile requires max_items 1-5000 and command_timeout_seconds 1-120')
    timeout = min(timeout, recipe.timeout)
    script = Path(__file__).with_name('linux_policy_probe.py' if policy else 'linux_profile_probe.py').read_text()
    options = recipe.vars.get('ssh_context', {}) if kind == 'ssh-policy' else {}
    if kind == 'ssh-policy':
        from .linux_policy_probe import context
        try: context(options)
        except (ValueError, TypeError): raise ConfigError('ssh_context must contain user, host, addr, laddr and integer lport, or be empty') from None
    argv = ['python3', '-B', '-', kind, str(limit), str(timeout * .8)]
    if policy: argv.append(json.dumps(options, separators=(',', ':')))
    started = datetime.now(timezone.utc).isoformat(timespec='microseconds')
    streamed = kind == 'processes'
    invalid_payload = False
    try:
        if streamed:
            with recipe.session.start(argv, input=script, check=False, timeout=timeout) as job:
                try:
                    data = _process_payload(job.iter_stdout(), limit)
                except (ValueError, TypeError, KeyError, RecursionError, zlib.error):
                    invalid_payload = True
                result = job.wait()
        else:
            result = recipe.session.exec_command(argv,
                input=script, check=False, command_timeout=timeout)
    except Exception as error:
        return {'status': 'failed', 'reason_code': 'linux_profile_acquisition_failed',
                'message': 'Profile command failed; command termination and runner cleanup are separate evidence.',
                'data': {'command_evidence': _command_evidence(getattr(error, 'result', None), error)}}
    finished = datetime.now(timezone.utc).isoformat(timespec='microseconds')
    # For a streamed snapshot, stdout_truncated describes the captured tail.
    # The manifest, batch offsets and record count verify the stream separately.
    if result.exitcode != 0 or (result.stdout_truncated and not streamed) or result.stderr_truncated:
        return {'status': 'failed', 'reason_code': 'linux_profile_command_failed_or_truncated',
                'message': 'Profile command did not return a complete payload.',
                'data': {'command_evidence': _command_evidence(result)}}
    try:
        if invalid_payload:
            raise ValueError('invalid_process_payload')
        if not streamed:
            data = json.loads(result.stdout)
        if not isinstance(data, dict): raise ValueError('invalid_payload')
        if data.get('platform') != 'linux':
            if set(data) != {'platform'} or not isinstance(data['platform'], str):
                raise ValueError('invalid_platform_response')
            return {'status': 'unsupported', 'reason_code': 'linux_required',
                    'message': 'This collector requires Linux.', 'data': {}}
        from .linux_profile_schema import schema
        validate(data, schema(kind, acquisition=False))
        if data['kind'] != kind: raise ValueError('wrong_probe_kind')
        method = ('SSHScript managed job argv/stdin; batched Python stdlib probe' if streamed
                  else 'SSHScript exec_command argv/stdin; fixed Python stdlib probe')
        data['acquisition'] = {'started_at': started, 'completed_at': finished, 'method': method}
        validate(data, schema(kind))
    except (ValueError, TypeError, KeyError, RecursionError):
        return {'status': 'failed', 'reason_code': 'linux_profile_invalid_payload',
                'message': 'Profile response failed the declared data contract.',
                'data': {'command_evidence': _command_evidence(result)} if streamed else {}}
    status = 'success' if all(d['complete'] for d in data['datasets'].values()) else 'partial'
    return {'status': status, 'reason_code': 'linux_profile_' + status,
            'message': 'Collected scoped Linux profile evidence; inspect per-dataset gaps.', 'data': data}
