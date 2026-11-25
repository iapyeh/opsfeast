"""Bounded read-only command projection for a saved Web plate."""
import json
import shlex
import sqlite3
from uuid import UUID

from .console_records import RecordError
from .recipe_command_trace import MAX_STREAM_BYTES, bounded, output_state

PREVIEW_BYTES = 2048


def _output(block, state=None, history=False):
    if block is None:
        return {'text': None, 'state': state or 'missing'}
    if state is None:
        state = {'completed': 'captured', 'streaming': 'streaming'}.get(
            block['status'], 'truncated' if block['size'] else 'missing')
    head, tail = block['head'], block.get('tail', '')
    shortened = block['size'] > len((head + tail).encode())
    text = head + ('\n[…]\n' if shortened and tail else '') + tail
    return {'text': text, 'state': state, 'preview_truncated': shortened,
            'block_id': block['id'], 'history': history}


def _result(block):
    if block:
        try:
            result = json.loads(block['head'])
            return result if isinstance(result, dict) else {}
        except ValueError:
            pass
    return {}


def _console_row(blocks, host, reference, session, history=False, terminal=False):
    command = blocks['command']
    outcome = _result(blocks.get('status'))
    status = outcome.get('state') or command['status']
    if status == 'streaming' and terminal:
        status = 'interrupted'
    if outcome.get('stop_reason') == 'timeout':
        status = 'timeout'
    row = {'id': command['id'], 'host': host, 'reference': reference, 'session_id': session,
           'started_at': command['created_at'], 'status': status, 'exitcode': outcome.get('exitcode'),
           'stop_reason': outcome.get('stop_reason'), 'termination_status': outcome.get('termination_status'),
           'command': _output(command, 'captured', history), 'source': 'saved_console' if history else 'console'}
    for name in ('stdout', 'stderr'):
        view = _output(blocks.get(name), outcome.get(name), history)
        if terminal and view['state'] == 'streaming':
            view['state'] = 'truncated' if view['text'] else 'missing'
        row[name] = view
    return row


def saved_probe_command(probe):
    command = probe.get('command')
    if isinstance(command, list) and all(isinstance(word, str) for word in command):
        command = shlex.join(command)
    if (not isinstance(command, str) or not command or probe.get('status') == 'not_attempted'
            or probe.get('reason_code') in ('budget_exhausted', 'total_budget_exhausted',
                                           'not_attempted', 'prerequisite_failed')):
        return None
    return command


def _saved_probe(probe, host, reference, result_id, index, *, byte_limit=PREVIEW_BYTES):
    command = saved_probe_command(probe)
    if command is None:
        return None
    error = probe.get('error')
    state = probe.get('reason_code') or (error.get('code') if isinstance(error, dict) else None)
    row = {'id': f'{result_id}:{index}', 'host': host, 'reference': reference, 'source': 'saved_result',
           'result_id': result_id, 'started_at': probe.get('started_at') or probe.get('observed_at'),
           'status': 'timeout' if state == 'timeout' else probe.get('status') or 'unknown',
           'exitcode': probe.get('exitcode')}
    for name, value in [('command', command), ('stdout', probe.get('stdout')), ('stderr', probe.get('stderr'))]:
        text, shortened = bounded(value, byte_limit) if isinstance(value, str) else (None, False)
        row[name] = {'text': text, 'state': output_state(value, probe.get(name + '_truncated')),
                     'preview_truncated': shortened}
    return row


def _legacy_workflow(records, raw, host, reference, profile):
    identifier = (raw.get('river') or {}).get('session_id')
    try:
        if str(UUID(identifier)) != identifier:
            return []
        river = records.snapshot(identifier)
    except (ValueError, TypeError, AttributeError, OSError, sqlite3.Error):
        return []
    target = profile + ' / ' + host
    if not any(item['id'] == target for item in river['session'].get('targets', [])):
        return []
    if not any(meta.get('reference') == reference and
               meta.get('source_observation_id') == raw.get('source_observation_id')
               for block in river['blocks'] if block['title'] == 'Recipe execution' and block.get('target_id') == target
               for meta in [_result(block)]):
        return []
    rows, group = [], {}
    for block in river['blocks']:
        if block.get('target_id') != target:
            continue
        kind = block['kind']
        if kind == 'command':
            if group:
                rows.append(_console_row(group, host, reference, identifier, history=True, terminal=True))
            group = {'command': block}
        elif group and (kind in ('stdout', 'stderr') or (kind == 'status' and block['title'] == 'Command result')):
            group[kind] = block
    if group:
        rows.append(_console_row(group, host, reference, identifier, history=True, terminal=True))
    return rows


def _receipt_ids(task):
    result = task.get('result') or {}
    for receipt in [result, *(result.get('children') or [])]:
        identifier = receipt.get('result_id') or receipt.get('result_path')
        if isinstance(identifier, str):
            yield '/'.join(identifier.split('/')[-2:])


def source_command(profile, run, host, result_id, source_id):
    """Resolve an exact saved probe from a result belonging to this plate and host."""
    from recipe_reports import show_result
    associated = [task for task in run['tasks'] if task.get('host_id') == host and
                  result_id in _receipt_ids(task)]
    if not associated:
        return None
    raw = show_result(profile.root, result_id, kind='operation')
    if raw.get('host_id') != host:
        return None
    reference = raw.get('recipe', {}).get('reference')
    matches = [(index, probe) for index, probe in enumerate(raw.get('probes') or [])
               if isinstance(probe, dict) and probe.get('id') == source_id]
    if len(matches) != 1 or not reference:
        return None
    index, probe = matches[0]
    return _saved_probe(probe, host, reference, result_id, index, byte_limit=MAX_STREAM_BYTES)


def command_view(profile, run, records, *, host=None, reference=None, offset=0, limit=60):
    terminal = run['state'] not in ('running', 'stopping')
    hosts = sorted({t['host_id'] for t in run['tasks'] if t.get('host_id')})
    references = sorted({ref for task in run['tasks'] for ref in [
        task['reference'], *((member['reference'] for member in
                             (task.get('composition') or {}).get('members', [])))]})
    rows = []
    groups = {}
    try:
        snapshot = records.recipe_trace_snapshot(
            run['id'], target_id=profile.name + ' / ' + host if host else None, reference=reference)
        status = 'success'
    except (RecordError, OSError, sqlite3.Error):
        snapshot = {'blocks': []}
        status = 'partial'
    target_hosts = {profile.name + ' / ' + name: name for name in hosts}
    for block in snapshot['blocks']:
        trace = block.get('recipe_trace')
        name = target_hosts.get(block.get('target_id'))
        if trace and name and (not host or host == name) and (not reference or trace['reference'] == reference):
            group = groups.setdefault((name, trace['reference'], trace['id']), {})
            group[block['kind']] = block
    for (name, ref, _), blocks in groups.items():
        if 'command' in blocks:
            rows.append(_console_row(blocks, name, ref, run['id'], terminal=terminal))
    live_pairs = {(row['host'], row['reference']) for row in rows}
    if terminal:
        from recipe_reports import show_result
        from . import ConfigError
        from .recipe_activity import interrupted_task_result
        seen = set()
        recovery = None
        for index, task in enumerate(run['tasks']):
            name = task.get('host_id')
            if not name or (host and host != name):
                continue
            result_ids = list(_receipt_ids(task))
            ref = task['reference']
            if (not result_ids and ref.startswith('system/inventory/') and (name, ref) not in live_pairs
                    and (not reference or reference == ref)
                    and task.get('reason_code') in ('worker_deadline', 'worker_stage_deadline', 'stop_requested')):
                try:
                    if recovery is None:
                        recovery = {'observation_batches': profile.retention.runs(),
                                    'result_rows': profile.results(host=host, kind='operation')['results']}
                    saved = interrupted_task_result(profile, run, index, **recovery)
                    if saved:
                        result_ids.append(saved['result_id'])
                except (ConfigError, OSError, sqlite3.Error):
                    status = 'partial'
            for result_id in result_ids:
                if (name, result_id) in seen:
                    continue
                seen.add((name, result_id))
                try:
                    raw = show_result(profile.root, result_id, kind='operation')
                except (ConfigError, OSError):
                    status = 'partial'
                    continue
                ref = raw['recipe'].get('reference') or task['reference']
                if raw.get('host_id') != name or (reference and reference != ref) or (name, ref) in live_pairs:
                    continue
                if raw['recipe'].get('id') == 'recipe-meal':
                    continue
                probes = (raw.get('probes') or (raw.get('data') or {}).get('probes')
                          or (raw.get('collection_process') or {}).get('probes') or raw.get('sources') or []
                          if ref.startswith('system/inventory/') else [])
                for index, probe in enumerate(probes):
                    if isinstance(probe, dict) and (row := _saved_probe(probe, name, ref, result_id, index)):
                        rows.append(row)
                if (raw.get('river') or {}).get('session_id') != run['id']:
                    rows.extend(_legacy_workflow(records, raw, name, ref, profile.name))
    rows.sort(key=lambda row: (row.get('started_at') or '', row['id']))
    end = max(0, len(rows) - offset)
    return {'status': status, 'seq': snapshot.get('seq'), 'hosts': hosts, 'references': references, 'items': rows[max(0,end - limit):end],
            'total': len(rows), 'next_offset': offset + limit if len(rows) > offset + limit else None,
            'recording_incomplete': bool(run.get('command_trace_incomplete')) or any(
                'Command evidence incomplete:' in event.get('text', '') for event in run.get('progress_events', []))}
