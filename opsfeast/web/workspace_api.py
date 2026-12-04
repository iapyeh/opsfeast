"""Web views of catalogs, services and saved evidence."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from threading import Lock

from fastapi import HTTPException, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from opsfeast import ConfigError
from opsfeast.core import Instance


def document_files(product):
    """Only bundled Markdown guides; never mount the repository or profile root."""
    paths = [product / 'README.md']
    for directory in ('docs', 'skills', 'recipes'):
        paths.extend((product / directory).rglob('*.md'))
    return {path.relative_to(product).as_posix(): path for path in paths
            if path.is_file() and not any(part.is_symlink() for part in (path, *path.parents))
            and path.resolve().is_relative_to(product.resolve())}


def page(items, offset, limit):
    return {'items': items[offset:offset + limit], 'total': len(items),
            'next_offset': offset + limit if len(items) > offset + limit else None}


def install(app, *, product, require_admin, json_body):
    activity_delete_lock = Lock()
    activity_operation = None

    @app.get('/api/v1/profiling/catalog')
    def profiling_catalog(request: Request, domain: str | None = None):
        require_admin(request)
        from opsfeast.profiling import catalog
        try:
            return catalog(domain=domain)
        except OSError:
            raise HTTPException(503, 'profiling_storage_unavailable') from None

    @app.get('/api/v1/profiling/host')
    def profiling_host(request: Request, host_id: str, profile: str | None = None,
                       domain: str | None = None, offset: int = Query(0, ge=0),
                       limit: int = Query(100, ge=1, le=250), all_samples: bool = False,
                       collection_id: str | None = None):
        require_admin(request)
        from opsfeast.profiling import inspect_host
        selected = Instance.open(product).profile(profile)
        try:
            result = inspect_host(selected, host_id, domain=domain, offset=offset, limit=limit,
                                  all_samples=all_samples, collection_id=collection_id)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, 'profiling_storage_unavailable') from None
        if result is None:
            raise HTTPException(404, 'profiling_observation_not_found')
        return result

    @app.get('/api/v1/profiling/collections')
    def profiling_collections(request: Request, host_id: str, profile: str | None = None):
        require_admin(request)
        from opsfeast.profiling import collection_history
        selected = Instance.open(product).profile(profile)
        try:
            return collection_history(selected, host_id)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, 'profiling_storage_unavailable') from None

    @app.post('/api/v1/profiling/collections/delete')
    async def delete_profiling_collections(request: Request, host_id: str, profile: str):
        require_admin(request)
        body = await json_body(request, limit=1024 * 1024)
        if set(body) != {'confirmed', 'collections'} or body['confirmed'] is not True:
            raise HTTPException(422, 'profiling_delete_confirmation_required')
        selection = body['collections']
        if not isinstance(selection, dict) or not selection or any(
                not identifier or not isinstance(ids, list) or not ids
                or any(not isinstance(record_id, str) or not record_id for record_id in ids)
                or len(set(ids)) != len(ids)
                for identifier, ids in selection.items()):
            raise HTTPException(422, 'profiling_delete_invalid_selection')
        from opsfeast.profiling import CollectionChanged, delete_collections
        selected = Instance.open(product).profile(profile)
        try:
            return await run_in_threadpool(delete_collections, selected, host_id, selection)
        except CollectionChanged:
            raise HTTPException(409, 'profiling_collection_changed') from None
        except ConfigError:
            raise HTTPException(409, 'profiling_collection_protected') from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, 'profiling_storage_unavailable') from None

    @app.get('/api/v1/hosts/retained-observations')
    def host_retained_observations(request: Request, host_id: str, profile: str | None = None,
                                   offset: int = Query(0, ge=0), limit: int = Query(8, ge=1, le=20),
                                   collection_id: str | None = None):
        require_admin(request)
        from opsfeast.profiling import collection_records
        selected = Instance.open(product).profile(profile)
        try:
            records = collection_records(selected, host_id, collection_id)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, 'profiling_storage_unavailable') from None
        if records is None:
            raise HTTPException(404, 'profiling_observation_not_found')

        # Keep each observation intact, including absences in its own schema.
        newest = {}
        for record in sorted(records, key=lambda row: (row['observed_at'], row['record_id']), reverse=True):
            newest.setdefault(record['recipe_reference'], record)

        from recipe_catalog import catalog
        try:
            titles = {item['reference']: item['title'] for item in catalog(selected.root)['recipes']}
        except (ConfigError, OSError):
            titles = {}
        response = page(sorted(newest), offset, limit)
        response['items'] = [
            {'title': titles.get(reference) or reference,
             **{key: newest[reference][key] for key in ('recipe_reference', 'observed_at', 'record_id', 'data')}}
            for reference in response['items']
        ]
        return response

    @app.get('/api/v1/results/latest')
    def latest_result(request: Request, host_id: str, profile: str | None = None):
        require_admin(request)
        selected = Instance.open(product).profile(profile)
        selected.hosts.get(host_id)
        from recipe_reports import results
        listing = results(selected.root, host=host_id, kind='operation')
        rows = [row for row in listing['results'] if row['recipe_reference'] == 'system/inventory/overview']
        rows.sort(key=lambda row: row.get('started_at') or '', reverse=True)
        return {'profile': selected.name, 'host_id': host_id,
                'result': {key: rows[0].get(key) for key in ('result_id','short_id','status','started_at')} if rows else None,
                'invalid_result_count': len(listing['errors'])}

    @app.get('/api/v1/results/diagnosis')
    def diagnosis(request: Request, result_id: str, profile: str | None = None,
                  limit: int = Query(5, ge=1, le=50), sample_offset: int = Query(0, ge=0)):
        require_admin(request)
        selected = Instance.open(product).profile(profile)
        from result_diagnostics import diagnose
        try: return {'profile': selected.name, **diagnose(selected.root, result_id, limit=limit, kind='operation', sample_offset=sample_offset)}
        except (OSError, sqlite3.Error): raise HTTPException(503, 'result_diagnosis_unavailable') from None

    @app.get('/api/v1/library')
    def library(kind: str = 'docs'):
        if kind not in ('docs', 'learn', 'skills'):
            raise HTTPException(422, 'invalid_library_kind')
        def selected(name):
            if kind == 'learn': return name.startswith('docs/textbook/')
            if kind == 'skills': return name.startswith('skills/')
            return name == 'README.md' or name.startswith('recipes/') or (name.startswith('docs/') and not name.startswith('docs/textbook/'))
        return {'items': [{'path': name, 'title': path.stem} for name, path in sorted(document_files(product).items()) if selected(name)]}

    @app.get('/api/v1/library/content')
    def document(path: str):
        target = document_files(product).get(path)
        if target is None:
            raise HTTPException(404, 'document_not_found')
        if target.stat().st_size > 2 * 1024 * 1024:
            raise HTTPException(413, 'document_too_large')
        return {'path': path, 'content': target.read_text(encoding='utf-8')}

    def activity_cutoff(value):
        from opsfeast.activity_deletion import cutoff_date
        try:
            return cutoff_date(value)
        except ValueError:
            raise HTTPException(422, 'activity_delete_invalid_date') from None

    def activity_date_kind(value):
        from opsfeast.activity_deletion import DATE_KINDS
        if value not in (*DATE_KINDS, 'all'):
            raise HTTPException(422, 'activity_delete_invalid_kind')
        return value

    def activity_digest(value):
        if (not isinstance(value, str) or len(value) != 64
                or any(char not in '0123456789abcdef' for char in value)):
            raise HTTPException(422, 'activity_delete_invalid_selection')
        return value

    async def activity_request(operation, *args, **kwargs):
        from opsfeast.activity_deletion import ActivityConflict
        from opsfeast.console_records import RecordError
        try:
            return await run_in_threadpool(operation, *args, **kwargs)
        except ActivityConflict as exc:
            if exc.blockers:
                return JSONResponse(status_code=409, content={
                    'detail': str(exc), 'blockers': exc.blockers, 'blocker_count': exc.blocker_count})
            raise HTTPException(409, str(exc)) from None
        except RecordError as exc:
            raise HTTPException(409, str(exc)) from None
        except ConfigError as exc:
            if str(exc) == 'activity_execution_in_progress':
                return JSONResponse(status_code=409, content={'detail': str(exc), 'blocker_count': 1,
                    'blockers': [{'reason': 'observation_publication_active'}]})
            raise HTTPException(409, 'activity_evidence_invalid') from None
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            raise HTTPException(503, 'activity_storage_unavailable') from None

    def change_activity(kind, operation, *args, **kwargs):
        from opsfeast.activity_deletion import ActivityConflict
        nonlocal activity_operation
        if not activity_delete_lock.acquire(blocking=False):
            raise ActivityConflict('activity_delete_busy')
        activity_operation = kind
        try:
            return operation(*args, **kwargs)
        finally:
            activity_operation = None
            activity_delete_lock.release()

    @app.get('/api/v1/workspace/logs/delete/status')
    def activity_delete_status(request: Request):
        require_admin(request)
        return {'busy': activity_delete_lock.locked(),
                **({'operation': 'interrupt'} if activity_operation == 'interrupt' else {})}

    @app.get('/api/v1/workspace/logs/interrupt/preview')
    async def preview_activity_interruption(request: Request, profile: str, through_date: str):
        require_admin(request)
        if activity_delete_lock.locked():
            raise HTTPException(409, 'activity_delete_busy')
        from opsfeast.activity_deletion import interrupt_observations
        cutoff = activity_cutoff(through_date)
        selected = Instance.open(product).profile(profile)
        return await activity_request(interrupt_observations, selected, app.state.recipe_runs, cutoff)

    @app.post('/api/v1/workspace/logs/interrupt')
    async def mark_activity_interruption(request: Request, profile: str):
        require_admin(request)
        from opsfeast.activity_deletion import interrupt_observations
        body = await json_body(request)
        if set(body) != {'confirmed', 'through_date', 'selection_digest'} or body['confirmed'] is not True:
            raise HTTPException(422, 'activity_interruption_confirmation_required')
        cutoff = activity_cutoff(body['through_date'])
        digest = activity_digest(body['selection_digest'])
        selected = Instance.open(product).profile(profile)
        return await activity_request(change_activity, 'interrupt', interrupt_observations,
                                      selected, app.state.recipe_runs, cutoff, digest)

    @app.get('/api/v1/workspace/logs/delete/preview')
    async def preview_activity_date(request: Request, profile: str, through_date: str, kind: str = 'all',
                                    include_interrupted: bool = False):
        require_admin(request)
        if activity_delete_lock.locked():
            raise HTTPException(409, 'activity_delete_busy')
        from opsfeast.activity_deletion import preview_date
        cutoff = activity_cutoff(through_date)
        kind = activity_date_kind(kind)
        selected = Instance.open(product).profile(profile)
        return await activity_request(preview_date, selected, app.state.recipe_runs, app.state.console_records,
                                      app.state.console_secrets, cutoff, kind, include_interrupted)

    @app.post('/api/v1/workspace/logs/delete')
    async def delete_activity(request: Request, profile: str):
        require_admin(request)
        from opsfeast.activity_deletion import KINDS, delete
        from opsfeast.console_records import RecordError, identifier
        body = await json_body(request, limit=65536)
        if body.get('confirmed') is not True:
            raise HTTPException(422, 'activity_delete_confirmation_required')
        if set(body) - {'include_interrupted'} == {'confirmed', 'through_date', 'kind', 'selection_digest'}:
            cutoff = activity_cutoff(body['through_date'])
            kind = activity_date_kind(body['kind'])
            digest = activity_digest(body['selection_digest'])
            include_interrupted = body.get('include_interrupted', False)
            if type(include_interrupted) is not bool:
                raise HTTPException(422, 'activity_delete_invalid_selection')
            selected = Instance.open(product).profile(profile)
            return await activity_request(change_activity, 'delete', delete, selected, app.state.recipe_runs,
                                          app.state.console_records, app.state.console_secrets, None,
                                          date_review=(cutoff, kind, include_interrupted, digest))
        if set(body) != {'confirmed', 'items'}:
            raise HTTPException(422, 'activity_delete_invalid_selection')
        items = body['items']
        if not isinstance(items, list) or not 1 <= len(items) <= 250:
            raise HTTPException(422, 'activity_delete_invalid_selection')
        selection = set()
        for item in items:
            if (not isinstance(item, dict) or set(item) != {'kind', 'id'} or
                    not isinstance(item['kind'], str) or item['kind'] not in KINDS):
                raise HTTPException(422, 'activity_delete_invalid_selection')
            try:
                key = (item['kind'], identifier(item['id']))
            except RecordError:
                raise HTTPException(422, 'activity_delete_invalid_selection') from None
            if key in selection:
                raise HTTPException(422, 'activity_delete_invalid_selection')
            selection.add(key)
        selected = Instance.open(product).profile(profile)
        return await activity_request(change_activity, 'delete', delete, selected, app.state.recipe_runs, app.state.console_records,
                                      app.state.console_secrets, selection)

    @app.get('/api/v1/workspace/{section}')
    def read_section(section: str, request: Request, profile: str | None = None,
                     item_id: str | None = None, host_id: str | None = None,
                     q: str = Query('', max_length=1000), kind: str | None = None,
                     scope: str = 'all',
                     offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=250)):
        require_admin(request)
        if section not in ('summary', 'recipes', 'work', 'retention', 'logs'):
            raise HTTPException(404, 'workspace_section_not_found')
        if scope not in ('all', 'bundle', 'user'):
            raise HTTPException(422, 'invalid_recipe_scope')
        if host_id is not None and (section != 'logs' or item_id is None):
            raise HTTPException(422, 'host_filter_requires_activity_entry')
        instance = Instance.open(product)
        selected = None if section == 'recipes' and scope == 'bundle' else instance.profile(profile)
        if kind not in (None, 'notification', 'todo'):
            raise HTTPException(422, 'invalid_workspace_kind')
        def selected_page(items):
            needle = q.strip().casefold()
            if needle:
                fields = ('reference', 'title', 'description', 'host_id', 'recipe_reference', 'recipe_references', 'kind', 'status', 'source', 'body', 'time', 'observed_at')
                items = [item for item in items if any(needle in str(item.get(key, '')).casefold() for key in fields)]
            return page(items, offset, limit)
        result = {'schema_version': '0.1.0', 'profile': selected.name if selected else None,
                  'read_at': datetime.now(timezone.utc).isoformat(), 'status': 'success'}
        try:
            if section == 'recipes':
                from recipe_catalog import catalog
                data = catalog(selected.root if selected else None)
                fields = ('reference', 'source', 'id', 'version', 'title', 'description', 'kind', 'contract',
                          'status', 'errors', 'runnable', 'inputs', 'dependencies', 'verification',
                          'availability_evidence', 'author', 'license')
                items = [{key: item.get(key) for key in fields} for item in data['recipes']]
                sources = data['sources']
                status = data['status']
                if scope == 'user':
                    items = [item for item in items if item['source'] != 'repository']
                    sources = [item for item in sources if item['name'] != 'repository']
                    status = 'failed' if any(item['status'] == 'failed' for item in items) or any(item['status'] == 'unavailable' for item in sources) else 'success'
                items.sort(key=lambda item: (item['source'] == 'repository', item['reference']))
                if item_id is not None: items = [item for item in items if item['reference'] == item_id]
                result.update(selected_page(items), status=status,
                              sources=[{key: source[key] for key in ('name', 'enabled', 'status', 'errors')} for source in sources])
            elif section == 'work':
                items = [*selected.services.notifications.list(), *selected.services.todos.list()]
                if kind is not None: items = [item for item in items if item['kind'] == kind]
                items.sort(key=lambda item: (item.get('updated_at', ''), item['id']), reverse=True)
                result.update(selected_page(items))
            elif section == 'summary':
                result['host_count'] = len(selected.hosts.list())
                result['components'] = {}
                for name, read in (
                    ('notifications', lambda: selected.services.notifications.list(status='active')),
                    ('todos', lambda: [item for item in selected.services.todos.list() if item['status'] in ('open', 'in_progress', 'blocked')]),
                ):
                    try:
                        items = read()
                        items.sort(key=lambda item: item.get('updated_at', ''), reverse=True)
                        result['components'][name] = {'status': 'success', **page(items, 0, 5)}
                    except (ConfigError, OSError, sqlite3.Error):
                        result['status'] = 'partial'
                        result['components'][name] = {'status': 'unavailable'}
            elif section == 'retention':
                records = selected.retention.query()['records']
                items = [{'record_id': item['record_id'], 'host_id': item['host_id'],
                          'recipe_reference': item['recipe_reference'], 'observed_at': item['observed_at'],
                          'kind': item['kind'], 'status': item['data'].get('status', 'unknown'),
                          'retention_definition': item.get('retention_definition')} for item in records]
                items.sort(key=lambda item: (item['observed_at'], item['record_id']), reverse=True)
                result.update(selected_page(items))
            elif section == 'logs':
                result['activity_date_delete'] = True
                result['activity_interrupt'] = True
                items, errors, saved = [], [], {'results': [], 'errors': []}
                labels, plates = {}, {}
                try:
                    from recipe_reports import results
                    from opsfeast.recipe_activity import history_labels, saved_recipe_summaries
                    titles, labels, plates = history_labels(selected, app.state.recipe_runs)
                    runs = list(selected.retention.runs())
                    if item_id is not None:
                        plate_batch_ids = set()
                        if item_id in plates:
                            plate_batch_ids = {run['run_id'] for run in runs
                                               if run.get('web_run_id') == item_id
                                               or labels.get(run['run_id'], {}).get('web_run_id') == item_id}
                        saved = results(selected.root, kind='operation', collapse_successful_wrappers=True,
                                        plate_batch_ids=plate_batch_ids)
                    if saved['errors']: errors.append('some_saved_results_invalid')
                    for run in runs:
                        reference = run['recipe_reference']
                        title = titles.get(reference, reference)
                        if reference == 'feast/meal' and (plate := plates.get(run.get('web_run_id'))) is not None:
                            title = plate['title']
                        naming = labels.get(run['run_id'], {'title': title, 'recipe_title': title,
                                                            'recipe_titles': [title], 'meal_titles': []})
                        if run.get('web_run_id') in plates:
                            naming = {**naming, 'web_run_id': run['web_run_id']}
                        plate = plates.get(naming.get('web_run_id'))
                        result_links = []
                        for row in saved['results']:
                            if row.get('observation_run_id') != run['run_id']:
                                continue
                            result_link = {key: row[key] for key in ('host_id', 'status', 'result_id', 'short_id')}
                            if plate is not None:
                                ref = row.get('recipe_reference')
                                result_link.update(recipe_reference=ref, recipe_id=row.get('recipe_id'),
                                                   recipe_title=plate['result_titles'].get(ref) or titles.get(ref))
                            result_links.append(result_link)
                        items.append({'id': run['run_id'], 'source': 'recipe', 'activity_kind': 'observation', 'time': run['started_at'],
                                      **naming, 'recipe_reference': reference, 'status': run['status'], 'details': run,
                                      'recipe_summaries': saved_recipe_summaries(run),
                                      'results_loaded': item_id is not None, 'result_links': result_links})
                except (ConfigError, OSError, sqlite3.Error):
                    errors.append('recipe_history_unavailable')
                observations = {item['id']: item for item in items}
                staged_ids, covered_observations, rivers_by_observation = set(), set(), {}
                try:
                    from opsfeast.staged_execution import Executions
                    store = Executions(selected.root, installation=product)
                    executions = store.list()
                    staged_ids = {entry['id'] for entry in executions}
                    for entry in executions:
                        active = entry['completed_at'] is None
                        river = '/console/' + entry['id'] + ('' if active else '/history')
                        stage = entry['stages'][entry['cursor']] if active else None
                        observation_ids = {s['observation_run_id'] for s in entry['stages'] if s.get('observation_run_id')}
                        for observation_id in observation_ids:
                            for host in entry['hosts']:
                                rivers_by_observation[(observation_id, entry['reference'], host)] = river
                        if (plate := plates.get(entry['id'])) is not None:
                            active_plate = plate['status'] in ('running', 'stopping')
                            plate['river_url'] = '/console/' + entry['id'] + ('' if active_plate else '/history')
                            continue
                        belongs_to_web = entry.get('web_run_id') in plates or any(
                            (observations.get(observation_id) or labels.get(observation_id, {})).get('web_run_id') in plates
                            for observation_id in observation_ids)
                        if (belongs_to_web and entry['id'] != item_id) or (host_id is not None and host_id not in entry['hosts']):
                            continue
                        for observation_id in observation_ids:
                            observation = observations.get(observation_id)
                            if (observation and observation_id != item_id
                                    and observation['recipe_reference'] == entry['reference']
                                    and {target['host_id'] for target in observation['details'].get('targets', [])}
                                    == set(entry['hosts'])):
                                covered_observations.add(observation_id)
                        result_links = [{key: row[key] for key in ('host_id','status','result_id','short_id')}
                                        for row in saved.get('results', [])
                                        if row.get('observation_run_id') in observation_ids
                                        and row.get('recipe_reference') == entry['reference']
                                        and row['host_id'] in entry['hosts']
                                        and (host_id is None or row['host_id'] == host_id)]
                        items.append({'id': entry['id'], 'source': 'recipe', 'activity_kind': 'staged',
                                      'time': entry['started_at'], 'title': entry['title'],
                                      'recipe_reference': entry['reference'], 'status': entry['status'],
                                      'stage': {k: stage.get(k) for k in ('id', 'executor', 'awaiting_human')} if stage else None,
                                      'river_url': river, 'result_links': result_links,
                                      'recipe_summaries': [summary for run_id in sorted(observation_ids)
                                                           for summary in observations.get(run_id, {}).get('recipe_summaries', ())
                                                           if summary['recipe_reference'] == entry['reference']
                                                           and summary['host_id'] in entry['hosts']],
                                      'raw_results_cleared': entry.get('raw_results_cleanup') == 'cleared',
                                      'results_loaded': item_id is not None})
                except (ConfigError, OSError, ValueError):
                    errors.append('staged_recipe_history_unavailable')
                items = [item for item in items if item['id'] not in covered_observations]
                for item in items:
                    if not item.get('web_run_id'):
                        continue
                    for row in item['result_links']:
                        river = rivers_by_observation.get((item['id'], item['recipe_reference'], row['host_id']))
                        if river:
                            row['river_url'] = river
                from opsfeast.recipe_activity import group_web_activity
                items = group_web_activity(items, plates, item_id)
                from opsfeast.console_records import profile_sessions
                hosts = [] if item_id is not None and any(item['id'] == item_id for item in items) else selected.hosts.list()
                sessions = profile_sessions(app.state.console_records, selected.name, hosts)
                for item in sessions.values():
                    if item['session_id'] in staged_ids:
                        continue
                    items.append({'id': item['session_id'], 'source': 'console', 'activity_kind': 'console', 'time': item['created_at'],
                                  'title': item['title'], 'status': item.get('block_states', {}),
                                  'url': '/console/' + item['session_id'] + '/history', 'details': item})
                items.sort(key=lambda item: (item['time'], item['id']), reverse=True)
                if item_id is not None: items = [item for item in items if item['id'] == item_id]
                selected_items = selected_page(items)
                from opsfeast.recipe_activity import activity_summary, plate_host_counts
                from recipe_reports import show_result
                for entry in selected_items['items']:
                    entry.pop('result_titles', None)
                    if host_id is not None and 'recipe_summaries' in entry:
                        entry['recipe_summaries'] = [summary for summary in entry['recipe_summaries']
                                                     if summary['host_id'] == host_id]
                    if entry['source'] != 'recipe' or (entry.get('river_url') and not entry.get('web_run_id')):
                        continue
                    raw_results = []
                    if host_id is not None:
                        entry['details'] = {**entry['details'], 'targets': [row for row in entry['details'].get('targets', []) if row.get('host_id') == host_id]}
                        entry['result_links'] = [row for row in entry['result_links'] if row['host_id'] == host_id]
                    bad_hosts = {row.get('host_id') for row in entry['details'].get('targets', []) if row.get('status') != 'success' or row.get('retention_status') in ('failed', 'error')}
                    detail_candidates = [link for link in entry['result_links'] if link['host_id'] in bad_hosts or link['status'] != 'success']
                    if item_id is not None:
                        for link in detail_candidates[:6]:
                            try:
                                raw_results.append({'result_id': link['result_id'], 'host_id': link['host_id'],
                                                    'raw': show_result(selected.root, link['result_id'], kind='operation')})
                            except (ConfigError, OSError, ValueError):
                                errors.append('some_result_details_unavailable')
                    entry['summary'] = activity_summary(entry['details'], raw_results)
                    if entry['activity_kind'] == 'plate':
                        entry['summary'].update(plate_host_counts(entry, entry.pop('host_lifecycle', {}), host_id))
                    entry['summary']['omitted_result_details'] = max(0, len(detail_candidates) - 6) if item_id is not None else 0
                    entry['expanded'] = item_id is not None
                result.update(selected_items, errors=sorted(set(errors)), status='partial' if errors else 'success')
        except (OSError, sqlite3.Error):
            raise HTTPException(503, 'workspace_storage_unavailable') from None
        return result
