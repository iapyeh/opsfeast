"""Read-only recipe activity labels, shared with Web execution snapshots."""
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from . import ConfigError


# Only these bundle recipes emit the ignored-field reasons supported by the plate.
_PLATE_APPLICABILITY_RECIPES = {
    'system/inventory/hardware', 'system/inventory/resource-metrics',
    'system/inventory/storage-capacity', 'system/inventory/storage-layout',
}


@lru_cache(maxsize=512)
def _saved_ignored_fields(root, identifier, file_version):
    from result_diagnostics import diagnose

    evidence = diagnose(root, identifier, kind='operation')
    return evidence['host_id'], evidence['only_ignored_fields']


def attach_plate_gap_status(root, plate):
    """Project saved applicability into the page response before its first render."""
    from recipe_reports import result_path

    for task in plate['tasks']:
        if task['state'] != 'partial' or task['reference'].removeprefix('bundle:') not in _PLATE_APPLICABILITY_RECIPES:
            continue
        receipt = task.get('result') or {}
        identifier = receipt.get('result_id')
        if not identifier and isinstance(receipt.get('result_path'), str):
            identifier = '/'.join(Path(receipt['result_path']).parts[-2:])
        if not isinstance(identifier, str) or not identifier.startswith('observations/'):
            continue
        try:
            stat = result_path(root, identifier).stat()
            file_version = (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            host, only_ignored = _saved_ignored_fields(root, identifier, file_version)
        except (ConfigError, OSError, ValueError, KeyError, TypeError):
            continue
        task['only_ignored_fields'] = only_ignored and host == task.get('host_id')
    return plate


def meal_labels(profile, selected):
    from .menu_preferences import inspect, meal_catalog
    catalog = meal_catalog(inspect(profile)['sets']) if selected else {}
    labels = {}
    for identifier in selected:
        meal = catalog.get(identifier)
        if meal is None:
            continue
        title = meal['title']
        visited = set()
        def visit(key):
            if key in visited or key not in catalog:
                return
            visited.add(key)
            for ref in catalog[key]['recipes']:
                names = labels.setdefault(ref, [])
                if title not in names:
                    names.append(title)
            for child in catalog[key]['meals']:
                visit(child)
        visit(identifier)
    return labels


def history_labels(profile, service):
    """Read saved plate identity, status and observation labels for this Profile."""
    from recipe_catalog import catalog
    from .recipe_menu import display_title
    titles = {item['reference']: display_title(item['reference'], item.get('title'))
              for item in catalog(profile.root)['recipes']}
    plates, observations = {}, {}
    if service.directory.is_symlink():
        raise ConfigError('recipe_run_directory_must_be_real')
    for path in service.directory.glob('*.json'):
        try:
            record = service.show(path.stem, profile.name)
            current = None
            refs = list(dict.fromkeys(task['reference'] for task in record['tasks']))
            names = list(dict.fromkeys(
                name for task in record['tasks'] for name in (task.get('meal_titles') or [])))
            reference = refs[0] if len(refs) == 1 else None
            title = ' · '.join(names) if names else titles.get(reference, reference or 'Recipe plate')
            plates[record['id']] = {
                'id': record['id'], 'web_run_id': record['id'], 'source': 'recipe', 'activity_kind': 'plate',
                'time': record.get('created_at'), 'status': record['state'], 'title': title,
                'recipe_reference': reference,
                'recipe_references': refs, 'details': {}, 'result_links': [],
                'host_lifecycle': plate_host_lifecycle(record),
                'result_titles': {task['reference']: task['title'] for task in record['tasks'] if task.get('title')},
            }
            for task in record['tasks']:
                identifier = (task.get('result') or {}).get('observation_run_id')
                if not identifier:
                    continue
                reference = task['reference']
                title = task.get('title') or titles.get(reference, reference)
                meals = task.get('meal_titles')
                if meals is None:
                    if current is None:
                        current = meal_labels(profile, record.get('selected_meals', []))
                    meals = current.get(reference, [])
                previous = observations.get(identifier, {'recipe_titles': [], 'meal_titles': []})
                recipe_titles = list(dict.fromkeys([*previous['recipe_titles'], title]))
                meal_titles = list(dict.fromkeys([*previous['meal_titles'], *meals]))
                observations[identifier] = {'title': ' · '.join([*meal_titles, *recipe_titles]),
                                           'recipe_title': ' · '.join(recipe_titles),
                                           'recipe_titles': recipe_titles, 'meal_titles': meal_titles,
                                           'web_run_id': record['id']}
        except (ConfigError, OSError, ValueError, KeyError, TypeError):
            continue
    return titles, observations, plates


def saved_recipe_summaries(run):
    return [
        {'host_id': target['host_id'], 'recipe_reference': result.get('recipe_reference') or run['recipe_reference'],
         'text': result['activity_summary']}
        for target in run.get('targets', ())
        for result in (target, *target.get('children', ()))
        if 'activity_summary' in result
    ]


def group_web_activity(items, plates, requested_id=None):
    """Use the persisted Web invocation ID as the activity row identity."""
    groups, standalone = {}, []
    for item in items:
        parent = item.get('web_run_id')
        if parent in plates and item['id'] != requested_id:
            groups.setdefault(parent, []).append(item)
        else:
            standalone.append(item)
    for parent, members in groups.items():
        entry = members[0].copy()
        titles = list(dict.fromkeys(title for member in members for title in
                                    [*member['meal_titles'], *member['recipe_titles']]))
        targets = {}
        for member in members:
            for target in member['details'].get('targets', []):
                host = target['host_id']
                if host not in targets or not completed_target(target):
                    targets[host] = target
        unique_links = {row['result_id']: row
                        for member in members for row in member['result_links']}
        plate = plates[parent]
        entry.update(id=parent, activity_kind='plate', time=plate['time'] or min(member['time'] for member in members),
                     title=' · '.join(titles), recipe_reference=plate['recipe_reference'],
                     recipe_references=plate['recipe_references'],
                     status=plate['status'],
                     host_lifecycle=plate.get('host_lifecycle', {}),
                     details={**entry['details'], 'targets': list(targets.values())},
                     recipe_summaries=[summary for member in members for summary in member.get('recipe_summaries', ())],
                     result_links=list(unique_links.values()))
        if 'river_url' in plate:
            entry['river_url'] = plate['river_url']
        standalone.append(entry)
    for parent, plate in plates.items():
        if parent not in groups and plate['time'] and (requested_id is None or requested_id == parent):
            standalone.append({**plate, 'results_loaded': requested_id is not None})
    return standalone


def completed_target(row):
    return row.get('status') == 'success' and row.get('retention_status') not in ('failed', 'error')


def plate_host_lifecycle(record):
    """Read the saved task lifecycle independently of its collection outcome."""
    active = record['state'] in ('running', 'stopping')
    hosts = {}
    for task in record['tasks']:
        host = task.get('host_id')
        if not host:
            continue
        if active and task.get('state') == 'running':
            hosts[host] = 'running'
        elif active and task.get('state') == 'queued' and hosts.get(host) != 'running':
            hosts[host] = 'waiting'
        else:
            hosts.setdefault(host, 'ended')
    return hosts


def plate_host_counts(entry, hosts, host_id=None):
    lifecycle = dict(hosts)
    for row in entry['details'].get('targets', ()):
        lifecycle.setdefault(row['host_id'], 'ended')
    states = [state for host, state in lifecycle.items() if host_id is None or host == host_id]
    return {'total_hosts': len(states), 'completed_hosts': states.count('ended'),
            'incomplete_hosts': states.count('running'), 'waiting_hosts': states.count('waiting')}


def interrupted_task_result(profile, plate, index, *, observation_batches=None, result_rows=None):
    """Find one saved routine result without replacing the worker outcome."""
    tasks = plate['tasks']
    if not 0 <= index < len(tasks):
        raise ConfigError('invalid_recipe_task_index')
    task = tasks[index]
    host = task.get('host_id')
    if (not host or not task.get('composition') or task.get('result')
            or task.get('reason_code') not in ('worker_deadline', 'worker_stage_deadline', 'stop_requested')
            or not task.get('started_at') or not task.get('completed_at')):
        return None
    start = datetime.fromisoformat(task['started_at'])
    end = datetime.fromisoformat(task['completed_at'])
    references = {other['reference'] for other in tasks if other.get('composition')
                  and other.get('host_id') == host and other.get('started_at') == task['started_at']}
    if len(references) < 2:
        return None
    observation_batches = profile.retention.runs() if observation_batches is None else observation_batches
    batches = {row['run_id']: row.get('web_run_id') for row in observation_batches
               if row['recipe_reference'] == 'feast/meal'
               and row.get('web_run_id') in (None, plate['id'])
               and [target['host_id'] for target in row['targets']] == [host]
               and start <= datetime.fromisoformat(row['started_at']) <= end}
    if not batches:
        return None

    from recipe_reports import show_result
    result_rows = profile.results(host=host, kind='operation')['results'] if result_rows is None else result_rows
    rows = [row for row in result_rows if row['host_id'] == host and row['observation_run_id'] in batches]
    wrappers = {}
    for row in rows:
        batch_id = row['observation_run_id']
        if batches[batch_id] or row['recipe_id'] != 'recipe-meal':
            continue
        raw = show_result(profile.root, row['result_id'], kind='operation')
        children = raw.get('children')
        if not isinstance(children, list) or not raw.get('meal_run_id'):
            continue
        members = {(recipe.get('reference'), child.get('source_observation_id'))
                   for child in children if isinstance(child, dict)
                   and isinstance(recipe := child.get('recipe'), dict)
                   and recipe.get('reference') and child.get('source_observation_id')}
        if {reference for reference, _ in members} == references:
            key = (batch_id, raw.get('meal_run_id'))
            wrappers[key] = set() if key in wrappers else members

    matches = []
    for row in rows:
        if (row['recipe_id'] == 'recipe-meal' or row['recipe_reference'] != task['reference']
                or not row['completed_at'] or not start <= datetime.fromisoformat(row['completed_at']) <= end):
            continue
        batch_id = row['observation_run_id']
        explicit = batches[batch_id] == plate['id']
        if not explicit:
            raw = show_result(profile.root, row['result_id'], kind='operation')
            members = wrappers.get((batch_id, raw.get('meal_run_id')), ())
            if (task['reference'], raw.get('source_observation_id')) not in members:
                continue
        matches.append({
            'result_id': row['result_id'], 'status': row['status'], 'completed_at': row['completed_at'],
            'retention_status': (row.get('retention') or {}).get('status'),
            'association': 'recorded' if explicit else 'matched',
        })
    exact = [match for match in matches if match['association'] == 'recorded']
    candidates = exact or matches
    return candidates[0] if len(candidates) == 1 else None


def activity_summary(run, results=()):
    """Bounded human-summary projection of saved run/known result evidence."""
    targets = run.get('targets') or []
    good = sum(completed_target(row) for row in targets)
    issues = []
    by_host = {row.get('host_id'): row for row in results}
    for row in targets:
        if completed_target(row):
            continue
        item = {key: row.get(key) for key in ('host_id', 'status', 'reason_code', 'retention_status')}
        saved = by_host.get(row.get('host_id'))
        if saved:
            raw = saved['raw'];data = raw.get('data') or {}
            item['result_id'] = saved['result_id']
            item['stages'] = [{key: stage.get(key) for key in ('stage', 'status', 'reason_code')}
                              for stage in (data.get('stages') or [])[:10] if isinstance(stage, dict)]
            snapshot = data.get('package_snapshot') or (data if data.get('kind') == 'os-package-inventory' else {})
            if snapshot:
                item['packages'] = {key: snapshot.get(key) for key in ('collected_count', 'complete')}
            reasons = [*(data.get('gaps') or []), *(snapshot.get('gaps') or []),
                       *((snapshot.get('platform_details') or {}).get('gaps') or [])]
            item['gaps'] = list(dict.fromkeys(str(reason)[:256] for reason in reasons))[:10]
            item['receipts'] = {key: (raw.get(key) or {}).get('status') for key in ('retention', 'content_update')}
        if len(issues) < 20:
            issues.append(item)
    return {'total_hosts': len(targets), 'completed_hosts': good,
            'incomplete_hosts': len(targets) - good, 'issues': issues,
            'omitted_hosts': max(0, len(targets) - good - len(issues))}
