"""Delete a Profile's completed activity by persisted execution membership."""
from collections import defaultdict
from contextlib import ExitStack
from datetime import date, datetime
import hashlib
from pathlib import Path
import json
import os
import re
import shutil
import sqlite3
import subprocess
from zoneinfo import ZoneInfo

from . import ConfigError
from .console_records import ConsoleDeleteBusy, RecordError, profile_sessions
from .identity import _locked
from .recipe_runs import RecipeRunError
from .staged_execution import Executions


KINDS = frozenset(('plate', 'observation', 'staged', 'console'))
DATE_KINDS = ('plate', 'recipe', 'console')


class ActivityConflict(ConfigError):
    def __init__(self, detail, blockers=()):
        super().__init__(detail)
        self.blocker_count = len(blockers)
        self.blockers = list(blockers[:12])


def _receipt_paths(root, receipt):
    if not receipt:
        return set()
    paths = set()
    for key in ('result_id', 'result_path'):
        value = receipt.get(key)
        if value:
            path = Path(value)
            if path.is_absolute():
                if not path.is_relative_to(root):
                    raise ActivityConflict('activity_outside_profile')
                path = path.relative_to(root)
            if '..' in path.parts or not (
                    len(path.parts) == 2 and path.parts[0] == 'observations' and path.suffix == '.json'
                    or len(path.parts) == 3 and path.parts[0] == 'reports' and path.name == 'result.json'):
                raise ActivityConflict('activity_evidence_invalid')
            paths.add(path.as_posix())
    for child in receipt.get('children') or ():
        paths.update(_receipt_paths(root, child))
    return paths


def _receipt_ids(receipt):
    if not receipt:
        return set()
    if isinstance(receipt, list):
        return {record_id for child in receipt for record_id in _receipt_ids(child)}
    ids = {receipt['record_id']} if receipt.get('record_id') else set()
    for key in ('retention', 'children'):
        ids.update(_receipt_ids(receipt.get(key)))
    return ids


def _plates(service, profile):
    if service.directory.is_symlink():
        raise ActivityConflict('activity_evidence_invalid')
    for path in service.directory.glob('*.json'):
        try:
            record = service.show(path.stem, profile)
        except RecipeRunError as exc:
            if str(exc) == 'recipe_run_not_found':
                continue
            raise
        if record['id'] != path.stem:
            raise ActivityConflict('activity_evidence_invalid')
        yield record


def _plate_busy(service, record):
    return (service.active == record['id'] or record['state'] in ('running', 'stopping', 'interrupted')
            or not record.get('completed_at')
            or record.get('publication', {}).get('status') in ('queued', 'publishing'))


def _closed_worker_owners(service, plates):
    """A terminal Web receipt follows the worker joins, even if child recording failed."""
    return {record['id']: record for record in plates
            if not _plate_busy(service, record)
            and record['state'] in ('completed', 'completed_with_gaps', 'stopped', 'failed')
            and all(task.get('state') in ('success', 'partial', 'failed', 'skipped', 'unsupported', 'stopped')
                    and task.get('local_termination') in (None, 'confirmed') for task in record['tasks'])}


def _execution_blockers(service, runs, stages, plates, closed, interrupted_runs):
    owned_executions = {record['execution_id'] for record in closed.values() if record.get('execution_id')}
    blockers = []
    for run in runs:
        if run['status'] == 'running' and run['run_id'] not in interrupted_runs:
            blockers.append({'reason': 'observation_completion_missing', 'kind': 'observation',
                             'id': run['run_id'], 'time': run['started_at'],
                             'label': run['recipe_reference'], 'plate_id': run.get('web_run_id')})
    for stage in stages:
        if stage['completed_at'] is None:
            current = stage['stages'][stage['cursor']]
            if (current['executor'] == 'python' and not current.get('awaiting_human')
                    and (stage['id'] in owned_executions or stage.get('web_run_id') in closed)):
                continue
            blockers.append({'reason': 'stage_waiting_for_human' if current.get('awaiting_human')
                             else 'stage_completion_missing', 'kind': 'staged', 'id': stage['id'],
                             'time': stage['started_at'], 'label': stage['reference'], 'stage': current['id']})
    for plate in plates:
        if not _plate_busy(service, plate):
            continue
        publication = plate.get('publication', {}).get('status')
        if service.active == plate['id']:
            reason = 'plate_active'
        elif publication in ('queued', 'publishing'):
            reason = 'plate_publication_queued' if publication == 'queued' else 'plate_publishing'
        else:
            reason = 'plate_completion_missing'
        blockers.append({'reason': reason, 'kind': 'plate', 'id': plate['id'], 'time': plate.get('created_at')})
    return blockers


def cutoff_date(value):
    try:
        day = date.fromisoformat(value)
        if day.isoformat() == value:
            return day
    except (ValueError, TypeError):
        pass
    raise ValueError('activity_delete_invalid_date')


def _date_stamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ActivityConflict('activity_evidence_invalid')
    return stamp.astimezone(ZoneInfo('Asia/Taipei'))


def _date_selection(profile, service, console, secret_broker, hosts, plates, index, cutoff, kind,
                    include_interrupted=False):
    from retention_store import records

    graph, files, batches, executions, _ = index
    retained = records(profile.root)
    recipes = batches | executions
    sessions = ({('console', sid): row for sid, row in profile_sessions(console, profile.name, hosts).items()}
                if kind in ('all', 'console') else {})
    pending = set(plates) | set(recipes) | set(sessions)
    selection = set()
    membership = []
    counts = dict.fromkeys(DATE_KINDS, 0)
    skipped = {'in_progress': 0, 'shared': 0, 'outside_scope': 0, 'interrupted': 0}
    legacy = []
    with console.db() as db:
        db.execute('BEGIN')
        while pending:
            component = _component(graph, [pending.pop()])
            pending.difference_update(component)
            plate_keys = plates.keys() & component
            recipe_keys = recipes.keys() & component
            if plate_keys:
                category = 'plate'
                anchors = plate_keys
                starts = [_date_stamp(plates[key]['created_at']) for key in anchors]
            elif recipe_keys:
                category = 'recipe'
                first = min(recipe_keys, key=lambda key: (_date_stamp(recipes[key]['started_at']), key))
                anchors = {first}
                starts = [_date_stamp(recipes[first]['started_at'])]
            else:
                category = 'console'
                anchors = sessions.keys() & component
                starts = [_date_stamp(sessions[key]['created_at']) for key in anchors]
            if kind not in ('all', category) or min(starts).date() > cutoff:
                continue
            if not include_interrupted and any(batches[key]['status'] == 'interrupted'
                                               for key in batches.keys() & component):
                skipped['interrupted'] += 1
                continue
            if max(starts).date() > cutoff:
                skipped['outside_scope'] += 1
                continue

            group_plates = [plates[key] for key in sorted(plate_keys)]
            group_runs = [batches[key] for key in sorted(batches.keys() & component)]
            group_stages = [executions[key] for key in sorted(executions.keys() & component)]
            closed = _closed_worker_owners(service, group_plates)
            interrupted = {run['run_id'] for run in group_runs if run.get('web_run_id') in closed}
            if _execution_blockers(service, group_runs, group_stages, group_plates, closed, interrupted):
                skipped['in_progress'] += 1
                continue
            if any(not files[key][3] for key in files.keys() & component):
                skipped['outside_scope'] += 1
                continue
            recipe_rivers = {row['id'] for row in group_stages + group_plates}
            recipe_rivers.update(row.get('execution_id') for row in group_plates)
            try:
                for _, sid in sorted(key for key in component if key[0] == 'console'):
                    valid = console.validate_activity_deletion(db, sid, profile.name, hosts,
                                                               execution=sid in recipe_rivers)
                    if valid and secret_broker.pending(sid):
                        raise ConsoleDeleteBusy('console_private_input_pending', None)
            except ConsoleDeleteBusy:
                skipped['in_progress'] += 1
                continue
            except RecordError as exc:
                if str(exc) != 'activity_outside_profile':
                    raise
                skipped['outside_scope'] += 1
                continue

            try:
                targets = _archive_targets(retained, component, index, _workflow_sources(db, profile.name, group_stages))
            except ActivityConflict as exc:
                if str(exc) != 'activity_evidence_shared':
                    raise
                skipped['shared'] += 1
                continue
            selection.update(anchors)
            membership.append([sorted(component), sorted(row['record_id'] for row in targets)])
            counts[category] += 1
        if kind in ('all', 'recipe'):
            legacy = _legacy_collections(retained, index, hosts, cutoff,
                                         _workflow_sources(db, profile.name, executions.values()))
            if legacy:
                counts['legacy'] = len(legacy)

    scope = [profile.name, str(profile.root), cutoff.isoformat(), kind, include_interrupted,
             sorted(selection), sorted(membership), legacy, skipped]
    digest = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
    return selection, legacy, {'profile': profile.name, 'through_date': cutoff.isoformat(), 'kind': kind,
                       'count': sum(counts.values()), 'counts': counts, 'skipped': skipped,
                       'selection_digest': digest}


def preview_date(profile, service, console, secret_broker, cutoff, kind, include_interrupted=False):
    with service.lock:
        plates = {('plate', row['id']): row for row in _plates(service, profile.name)}
        store = Executions(profile.root, installation=profile.instance.root)
        index = _index(profile, plates, store)
        return _date_selection(profile, service, console, secret_broker, set(profile.hosts.list()),
                               plates, index, cutoff, kind, include_interrupted)[2]


def _legacy_collectors_present():
    """Detect standard launchers for historical batches that predate worker receipts."""
    pattern = re.compile(r'(?:^|[ /])(?:opsfeast\.py|recipe_runner\.py|inventory_jobs\.py)(?:\s|$)'
                         r'|\s-m\s+(?:opsfeast\.recipe_run_worker|tools\.(?:opsfeast|recipe_runner|inventory_jobs))(?:\s|$)')
    try:
        result = subprocess.run(('/bin/ps', '-axo', 'pid=,command='), capture_output=True, text=True,
                                check=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        raise ActivityConflict('activity_worker_inspection_unavailable') from None
    for line in result.stdout.splitlines():
        pid, _, command = line.strip().partition(' ')
        if pid.isdecimal() and int(pid) != os.getpid() and pattern.search(command):
            return True
    return False


def _worker_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _interruption_selection(profile, service, cutoff):
    plates = {('plate', row['id']): row for row in _plates(service, profile.name)}
    graph, _, batches, _, _ = _index(profile, plates, Executions(profile.root, installation=profile.instance.root))
    candidates = []
    for key, run in batches.items():
        if (run['status'] != 'running' or run['trigger'] == 'scheduled'
                or run.get('web_run_id') or _date_stamp(run['started_at']).date() > cutoff):
            continue
        if any(node != key and node[0] in KINDS for node in _component(graph, [key])):
            continue
        candidates.append(run)
    if candidates and (service.active or any(
            run.get('worker_pid') is None for run in candidates) and _legacy_collectors_present()):
        raise ActivityConflict('activity_interruption_workers_present')
    selected = [run for run in candidates if not run.get('worker_pid') or not _worker_alive(run['worker_pid'])]
    selected.sort(key=lambda row: (row['started_at'], row['run_id']))
    scope = [profile.name, str(profile.root), cutoff.isoformat(), selected]
    digest = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
    return selected, {'profile': profile.name, 'through_date': cutoff.isoformat(),
                      'count': len(selected), 'skipped_active': len(candidates)-len(selected),
                      'first_started_at': selected[0]['started_at'] if selected else None,
                      'last_started_at': selected[-1]['started_at'] if selected else None,
                      'selection_digest': digest}


def interrupt_observations(profile, service, cutoff, digest=None):
    """Preview or mark standalone batches, preserving their saved evidence."""
    from observation_runs import mark_interrupted, publication_lock
    from retention_store import locked, refresh_content

    root = profile.root
    with service.lock:
        if digest is None:
            return _interruption_selection(profile, service, cutoff)[1]
        registry_lock = profile.instance.root / '.opsfeast-profiles.json'
        with _locked(registry_lock), publication_lock(root, deleting=True), locked(root):
            if profile.instance.profile(profile.name).root != root:
                raise ActivityConflict('activity_outside_profile')
            selected, preview = _interruption_selection(profile, service, cutoff)
            if not selected or preview['selection_digest'] != digest:
                raise ActivityConflict('activity_interruption_selection_changed')
            marked = []
            for run in selected:
                try:
                    mark_interrupted(root, run)
                except (ConfigError, OSError, sqlite3.Error):
                    break
                marked.append(run['run_id'])
    content = refresh_content(root) if marked else None
    return {'status': 'interrupted' if len(marked)==len(selected) else 'partial' if marked else 'failed',
            'runs': marked, 'content_update_failed': bool(content and content['status'] not in ('success', 'skipped', 'complete'))}


def _component(graph, selection):
    pending = list(selection)
    seen = set(pending)
    while pending:
        node = pending.pop()
        peers = graph[node] - seen
        seen.update(peers)
        pending.extend(peers)
    return seen


def _index(profile, plates, store):
    from observation_runs import list_runs
    from recipe_reports import _result_files, result_path

    root = profile.root
    graph, files, batches, executions, receipts = defaultdict(set), {}, {}, {}, {}

    def link(node, *peers):
        for peer in peers:
            if peer[1]:
                graph[node].add(peer)
                graph[peer].add(node)

    for run in list_runs(root):
        key = ('observation', run['run_id'])
        batches[key] = run
        link(key, ('plate', run.get('web_run_id')))
    for state in store.list():
        if state['profile'] != profile.name:
            raise ActivityConflict('activity_outside_profile')
        key = ('staged', state['id'])
        executions[key] = state
        link(key, ('plate', state.get('web_run_id')), ('observation', state.get('observation_run_id')),
             ('console', state['id']))
        for stage in state['stages']:
            link(key, ('observation', stage.get('observation_run_id')),
                 *(('raw', value) for value in stage.get('result_ids', ())))
    for key, plate in plates.items():
        link(key, ('staged', plate.get('execution_id')), ('console', plate.get('execution_id')))
        for task in plate['tasks']:
            receipt = task.get('result') or {}
            link(key, ('observation', receipt.get('observation_run_id')),
                 *(('raw', path) for path in _receipt_paths(root, receipt)))
            receipts.setdefault(key, set()).update(_receipt_ids(receipt))

    for result_id, _ in _result_files(root):
        path = result_path(root, result_id)
        payload = path.read_bytes()
        raw = json.loads(payload)
        if not isinstance(raw, dict):
            raise ActivityConflict('activity_evidence_invalid')
        key = ('raw', result_id)
        files[key] = (path, {field: raw.get(field) for field in (
            'observation_run_id', 'source_observation_id', 'host_id', 'meal_run_id', 'operation_intent_id', 'recipe',
            'execution_access_mode', 'observed_at', 'completed_at', 'started_at', 'status', 'report_contract', 'web_run_id')}
            | {'sha256': hashlib.sha256(payload).hexdigest()},
            _receipt_ids(raw), _valid_raw(path, raw))
        execution = raw.get('execution_receipt') or {}
        if raw.get('execution_id') and execution.get('execution_id') not in (None, raw['execution_id']):
            raise ActivityConflict('activity_evidence_invalid')
        link(key, ('observation', raw.get('observation_run_id')),
             ('staged', raw.get('execution_id') or execution.get('execution_id')),
             ('console', (raw.get('river') or execution.get('river') or {}).get('session_id')))
        if raw.get('meal_run_id') and raw.get('host_id'):
            link(key, ('meal', (raw['host_id'], raw['meal_run_id'])))
    return graph, files, batches, executions, receipts


def _remove_raw(path):
    if path.parent.name == 'observations':
        path.unlink()
        return
    shutil.rmtree(path.parent)


def _valid_raw(path, raw):
    if path.parent.name == 'observations':
        return True
    from recipe_reports import VERSION
    return raw.get('report_contract') == VERSION and raw.get('run_id') == path.parent.name


def _scheduled_errors(root, runs):
    from recipe_reports import safe_directory
    scheduled = {run['run_id']: {target['host_id'] for target in run['targets']}
                 for run in runs if run['trigger'] == 'scheduled'}
    if not scheduled:
        return []
    matches = []
    for path in safe_directory(root, 'inventory-errors').glob('*.json'):
        if path.is_symlink():
            raise ActivityConflict('activity_evidence_invalid')
        error = json.loads(path.read_text(encoding='utf-8'))
        if error.get('observation_run_id') in scheduled:
            if error.get('host_id') not in scheduled[error['observation_run_id']]:
                raise ActivityConflict('activity_evidence_invalid')
            matches.append(path)
    return matches


def _workflow_sources(db, profile, stages):
    """Read the WorkflowRiver execution identity recorded before Recipe commands."""
    sources = set()
    for stage in stages:
        for content, target in db.execute(
                "SELECT block.content, target.target_id FROM block "
                "JOIN block_target AS target ON target.session=block.session AND target.block=block.id "
                "WHERE block.session=? AND block.kind='status' AND block.title='Recipe execution' "
                "AND block.status='completed' AND length(block.content)<=8192", (stage['id'],)):
            try:
                identity = json.loads(content)
            except (TypeError, ValueError):
                continue
            if (isinstance(identity, dict)
                    and identity.keys() == {'profile', 'host', 'reference', 'source_observation_id'}
                    and identity['profile'] == profile and identity['host'] in stage['hosts']
                    and target == f"{profile} / {identity['host']}"
                    and identity['reference'] == stage['reference']
                    and isinstance(identity['source_observation_id'], str)
                    and re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',
                                     identity['source_observation_id'])):
                sources.add((identity['source_observation_id'], identity['host'], identity['reference']))
    return sources


def _archive_targets(records, selected, index, workflow_sources):
    from retention_store import observation_source

    _, files, batches, executions, receipts = index
    raw_keys = files.keys() & selected
    run_ids = {key[1] for key in batches.keys() & selected}
    stage_ids = {key[1] for key in executions.keys() & selected}
    ids = {record_id for key in selected for record_id in receipts.get(key, ())}
    ids.update(record_id for key in batches.keys() & selected for record_id in _receipt_ids(batches[key]['targets']))
    ids.update(record_id for key in raw_keys for record_id in files[key][2])
    sources = {files[key][1]['source_observation_id'] for key in raw_keys if files[key][1]['source_observation_id']}
    intents = {row['record_id']: row for row in records if row['kind'] == 'operation' and row['data']['phase'] == 'intent'}
    for key in raw_keys:
        raw = files[key][1]
        if intent := intents.get(raw['operation_intent_id']):
            if (intent['host_id'] != raw['host_id']
                    or intent['recipe_reference'] != (raw['recipe'] or {}).get('reference')
                    or intent['data'].get('source_observation_id') not in (None, raw['source_observation_id'])):
                raise ActivityConflict('activity_evidence_shared')
            ids.add(intent['record_id'])
    for row in records:
        if (row['kind'] == 'operation'
                and (observation_source(row), row['host_id'], row['recipe_reference']) in workflow_sources):
            sources.add(observation_source(row))

    other_receipts = {record_id for key in receipts.keys() - selected for record_id in receipts[key]}
    other_receipts.update(record_id for key in batches.keys() - selected
                          for record_id in _receipt_ids(batches[key]['targets']))
    for key in files.keys() - selected:
        _, raw, retained, _ = files[key]
        if raw['source_observation_id'] in sources:
            raise ActivityConflict('activity_evidence_shared')
        other_receipts.update(retained)
        if raw['operation_intent_id']:
            other_receipts.add(raw['operation_intent_id'])

    def belongs(row):
        return row['record_id'] in ids or observation_source(row) in sources or (
            row['kind'] == 'operation' and (row['data'].get('observation_run_id') in run_ids
                                            or row['data'].get('execution_id') in stage_ids))

    targets = [row for row in records if belongs(row)]
    intent_ids = {row['data'].get('intent_id') or row['record_id'] for row in targets if row['kind'] == 'operation'}
    target_ids = {row['record_id'] for row in targets}
    targets.extend(row for row in records if row['kind'] == 'operation' and row['record_id'] not in target_ids
                   and (row['data'].get('intent_id') or row['record_id']) in intent_ids)
    target_ids = {row['record_id'] for row in targets}
    evidence_ids = target_ids | ids | sources | {key[1] for key in raw_keys}
    evidence_ids.update(observation_source(row) for row in targets)
    if (target_ids & other_receipts or any(
            (row['data'].get('observation_run_id') not in run_ids | {None}
             or row['data'].get('execution_id') not in stage_ids | {None})
            for row in targets if row['kind'] == 'operation') or any(
            row['kind'] == 'operation' and row['record_id'] not in target_ids
            and evidence_ids.intersection(row['data'].get('verification_observation_ids', ())) for row in records)):
        raise ActivityConflict('activity_evidence_shared')
    return targets


def _legacy_collections(records, index, hosts, cutoff, workflow_sources):
    """Find unlinked read observations by persistent source and Retention IDs."""
    from retention_store import observation_mode, observation_source

    graph, files, batches, _, receipts = index
    claimed = {identity for ids in receipts.values() for identity in ids}
    claimed.update(source for source, _, _ in workflow_sources)
    for run in batches.values():
        claimed.update(_receipt_ids(run['targets']))
        for row in run['targets']:
            claimed.update(row['baseline_record_ids'])

    retained_by_source, raw_by_source = defaultdict(list), defaultdict(list)
    retained_sources = {row['record_id']: observation_source(row) for row in records}
    for row in records:
        source = retained_sources[row['record_id']]
        if row['kind'] == 'observation':
            retained_by_source[source].append(row)
        else:
            claimed.update((row['record_id'], source))
            claimed.update(row['data'].get('verification_observation_ids', ()))
    for key, (path, raw, ids, valid) in files.items():
        source = raw['source_observation_id']
        if (not isinstance(source, str) or not source or graph.get(key) or raw['web_run_id']
                or raw['operation_intent_id'] or not valid or path.parent.name != 'observations'
                or raw['report_contract'] is not None or not isinstance(raw['recipe'], dict)
                or not isinstance(raw['host_id'], str) or not isinstance(raw['recipe'].get('reference'), str)
                or raw['execution_access_mode'] != 'read'
                or raw['status'] not in ('success', 'partial', 'failed', 'skipped', 'unsupported')):
            claimed.update(ids | {key[1]})
            if isinstance(source, str):
                claimed.add(source)
            continue
        if any(identity in retained_sources and retained_sources[identity] != source for identity in ids):
            claimed.update(ids | {source, key[1]})
            continue
        raw_by_source[source].append((key[1], raw, ids))

    collections = []
    for source in sorted(retained_by_source.keys() | raw_by_source.keys()):
        rows = retained_by_source.get(source, ())
        raws = raw_by_source.get(source, ())
        ids = {source} | {row['record_id'] for row in rows}
        for key, _, receipt in raws:
            ids.update(receipt | {key})
        if ids & claimed or any(observation_mode(row) != 'read' or not row.get('retention_provenance')
                                or row['mappings']
                                or any(row['data'].get(field) for field in (
                                    'meal_run_id', 'observation_run_id', 'execution_id', 'web_run_id'))
                                for row in rows):
            continue
        owners = {(row['host_id'], row['recipe_reference']) for row in rows}
        owners.update((raw['host_id'], (raw['recipe'] or {}).get('reference')) for _, raw, _ in raws)
        if len(owners) != 1 or any(host not in hosts or not recipe for host, recipe in owners):
            continue
        stamps = [row['observed_at'] for row in rows]
        stamps.extend(raw['observed_at'] or raw['completed_at'] or raw['started_at'] for _, raw, _ in raws)
        try:
            eligible = all(stamp and _date_stamp(stamp).date() <= cutoff for stamp in stamps)
        except (TypeError, ValueError, ActivityConflict):
            eligible = False
        if eligible:
            collections.append([sorted((key, raw['sha256']) for key, raw, _ in raws),
                                sorted(row['record_id'] for row in rows)])
    return collections


def delete(profile, service, console, secret_broker, selection, *, date_review=None):
    """Validate the complete selection before removing any saved execution evidence."""
    from inventory_schedule import lock as schedule_lock
    from observation_runs import publication_lock
    from retention_store import _validate_observation_deletion, delete_observation_batch, refresh_content

    root = profile.root
    store = Executions(root, installation=profile.instance.root)
    deleted = {'raw_results': [], 'console_sessions': [], 'staged_executions': [], 'plates': [], 'scheduler_errors': []}
    registry_lock = profile.instance.root / '.opsfeast-profiles.json'
    with service.lock, _locked(registry_lock), publication_lock(root, deleting=True), ExitStack() as locks:
        if profile.instance.profile(profile.name).root != root:
            raise ActivityConflict('activity_outside_profile')
        plates = {('plate', row['id']): row for row in _plates(service, profile.name)}
        index = _index(profile, plates, store)
        graph, files, batches, executions, receipts = index
        all_hosts = set(profile.hosts.list())
        legacy = []
        if date_review is not None:
            cutoff, kind, include_interrupted, digest = date_review
            selection, legacy, preview = _date_selection(profile, service, console, secret_broker, all_hosts,
                                                         plates, index, cutoff, kind, include_interrupted)
            if not (selection or legacy) or preview['selection_digest'] != digest:
                raise ActivityConflict('activity_date_selection_changed')
        selected = _component(graph, selection)
        for key in selection:
            if key[0] != 'console' and key not in (plates | executions | batches):
                raise ActivityConflict('activity_selection_changed')
        selected_runs = [batches[key] for key in sorted(batches.keys() & selected)]
        selected_stages = executions.keys() & selected
        selected_plates = plates.keys() & selected
        if date_review is not None and selected_plates != {key for key in selection if key[0] == 'plate'}:
            raise ActivityConflict('activity_evidence_shared')
        selected_plate_records = [plates[key] for key in sorted(selected_plates)]
        closed = _closed_worker_owners(service, selected_plate_records)
        interrupted_runs = {run['run_id'] for run in selected_runs
                            if run['status'] == 'running' and run.get('web_run_id') in closed}
        blockers = _execution_blockers(service, selected_runs, (executions[key] for key in sorted(selected_stages)),
                                       selected_plate_records, closed, interrupted_runs)
        if blockers:
            raise ActivityConflict('activity_execution_in_progress', blockers)
        if any(run['trigger'] == 'scheduled' for run in selected_runs) and not locks.enter_context(schedule_lock(root)):
            raise ActivityConflict('activity_execution_in_progress', [{'reason': 'inventory_dispatch_active'}])
        scheduler_errors = _scheduled_errors(root, selected_runs)

        raw_paths = [(key[1], *files[key]) for key in sorted(files.keys() & selected)]
        raw_paths.extend((key, *files['raw', key]) for raw, _ in legacy for key, _ in raw)
        meal_batches = defaultdict(set)
        for _, _, raw, _, valid in raw_paths:
            if not valid:
                raise ActivityConflict('activity_evidence_invalid')
            run_id, host = raw['observation_run_id'], raw['host_id']
            if run_id and raw['meal_run_id']:
                meal_batches[host, raw['meal_run_id']].add(run_id)
            if (batch := batches.get(('observation', run_id))) and not any(
                    target['host_id'] == host for target in batch['targets']):
                raise ActivityConflict('activity_outside_profile')
        if any(len(run_ids) > 1 for run_ids in meal_batches.values()):
            raise ActivityConflict('activity_evidence_shared')
        # A river may have a controller target, or a host removed from the current
        # inventory. Only an exact persisted Recipe association permits that scope.
        recipe_rivers = {key[1] for key in selected_stages | selected_plates}
        recipe_rivers.update(plates[key].get('execution_id') for key in selected_plates)
        session_ids = {sid for kind, sid in selected if kind == 'console'}
        valid_sessions = []
        db = None

        def select_retained(records):
            nonlocal db
            legacy_ids = set()
            if legacy:
                with console.db() as evidence:
                    workflow = _workflow_sources(evidence, profile.name, executions.values())
                current = _legacy_collections(records, _index(profile, plates, store), all_hosts, cutoff, workflow)
                if current != legacy:
                    raise ActivityConflict('activity_date_selection_changed')
                legacy_ids.update(identity for _, ids in legacy for identity in ids)
            if session_ids:
                # Match the writer order: acquisition can log to Console while it
                # holds the archive lock. Hold both only after reading the archive.
                db = locks.enter_context(console.db())
                db.execute('BEGIN IMMEDIATE')
                for sid in sorted(session_ids):
                    try:
                        valid = console.validate_activity_deletion(db, sid, profile.name, all_hosts,
                                                                   execution=sid in recipe_rivers)
                    except ConsoleDeleteBusy as exc:
                        raise ActivityConflict('activity_execution_in_progress', [
                            {'reason': exc.reason, 'kind': 'console', 'id': sid, 'time': exc.created_at}]) from None
                    if not valid and ('console', sid) in selection:
                        raise ActivityConflict('activity_selection_changed')
                    if valid and secret_broker.pending(sid):
                        raise ActivityConflict('activity_execution_in_progress', [
                            {'reason': 'console_private_input_pending', 'kind': 'console', 'id': sid}])
                    if valid:
                        valid_sessions.append(sid)
            workflow_sources = _workflow_sources(db, profile.name, [executions[key] for key in selected_stages]) if db else ()
            targets = _archive_targets(records, selected, index, workflow_sources)
            target_ids = {row['record_id'] for row in targets}
            if target_ids & legacy_ids:
                raise ActivityConflict('activity_evidence_shared')
            legacy_targets = [row for row in records if row['record_id'] in legacy_ids]
            if legacy_targets:
                _validate_observation_deletion(records, legacy_targets)
            return targets + legacy_targets

        def remove_files():
            for result_id, path, *_ in raw_paths:
                _remove_raw(path)
                deleted['raw_results'].append(result_id)
            for path in scheduler_errors:
                path.unlink()
                deleted['scheduler_errors'].append(path.name)
            if db is not None:
                try:
                    console.delete_activity_sessions(db, valid_sessions)
                    db.commit()
                except sqlite3.Error:
                    db.rollback()
                    raise
                deleted['console_sessions'] = valid_sessions

        result = delete_observation_batch(root, select_retained, runs=selected_runs,
                                          interrupted_runs=interrupted_runs, after_records=remove_files, refresh=False, include_operations=True)
        if result['status'] == 'deleted':
            try:
                for key in sorted(selected_stages):
                    store.path(key[1]).unlink()
                    deleted['staged_executions'].append(key[1])
                for key in sorted(selected_plates):
                    service._path(key[1]).unlink()
                    deleted['plates'].append(key[1])
            except (OSError, ConfigError):
                result['status'] = 'partial'
    if result['records'] or result['runs']:
        content = refresh_content(root)
        result['content_update_failed'] = content['status'] not in ('success', 'skipped', 'complete')
    return {**result, **deleted}
