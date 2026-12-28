"""Reviewable recipe execution service 0.1.0 over the existing CLI runner.

Private variables stay in memory/stdin, never in argv or execution records.
Owned local worker termination is distinct from remote command cleanup.
"""
import copy
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import selectors
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from uuid import UUID, uuid4

from . import ConfigError
from .core import Instance
from .inspection_snapshot import InspectionSnapshot, cached
from .recipe_worker_progress import WorkerProgress

VERSION = '0.1.0'
MAX_STDOUT = 4 * 1024 * 1024
MAX_PROGRESS = 65536
MAX_RIVER_PROGRESS = 131072
MAX_RIVER_EVENTS = 2048
WORKER_DEADLINE = 600
WORKER_STAGE_DEADLINE = 300
MAX_RECIPES = 32


class RecipeRunError(ConfigError):
    """Public fixed reason code; never carries configuration/credential text."""


def now():
    return datetime.now(timezone.utc).isoformat()


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str, allow_nan=False).encode()).hexdigest()


@cached()
def _saved_host_platform(root, host):
    """Use local evidence only, with one lookup per host in each inspection."""
    from host_runtime import cached_facts
    from recipe_catalog import configuration
    from retention_store import component, database, retention_checked, validate_record

    facts = cached_facts(configuration(root), host)
    if facts:
        return facts['facts']['os_name']
    # Host-local inventory projections avoid scanning the full Retention archive.
    try:
        path = retention_checked(root, 'hosts', component(host), 'records', 'observations.sqlite3')
        if not path.exists():
            return None
        latest = None
        with database(path) as db:
            rows = db.execute(
                "SELECT payload FROM records WHERE host_id=? AND kind='observation' "
                "AND recipe_id IN ('inventory-platform-system', 'inventory-overview')", (host,))
            for (payload,) in rows:
                record = validate_record(json.loads(payload))
                if (record['recipe_reference'] not in ('system/inventory/system', 'system/inventory/overview')
                        or (record.get('retention_definition') or {}).get('contract') not in
                        ('inventory-job-observations', 'inventory-routine-observations')):
                    continue
                for group in record['data'].get('groups', []):
                    for sample in group['samples']:
                        if sample['property'] == 'system.platform' and sample['status'] == 'success':
                            candidate = (sample['observed_at'], record['record_id'], sample['value'])
                            if latest is None or candidate[:2] > latest[:2]:
                                latest = candidate
        return latest[2] if latest else None
    except (ConfigError, OSError, ValueError, sqlite3.Error):
        return None


@cached()
def inventory_selection(metadata, directory, selection=None):
    """Resolve explicit job/property scope without importing the collector."""
    if metadata.get('runner',{}).get('contract') in ('python-routines','recipe-meal'):
        from .routine_execution import collection
        data=collection(metadata)
    else:data=None
    if not metadata.get('collection') and data is None:
        if selection is not None:
            raise RecipeRunError('inventory_selection_requires_inventory_recipe')
        return None
    from inventory_jobs import inspect_collection, select
    data = data or inspect_collection(directory, metadata)
    if selection is not None:
        if (not isinstance(selection, dict) or len(selection) != 1
                or set(selection) - {'jobs', 'properties'}):
            raise RecipeRunError('select_inventory_jobs_or_properties')
        names = next(iter(selection.values()))
        allowed = data[next(iter(selection))]
        if (not isinstance(names, list) or not names or len(names) > len(allowed)
                or any(not isinstance(n, str) or n not in allowed for n in names)
                or len(set(names)) != len(names)):
            raise RecipeRunError('invalid_inventory_selection')
    jobs, properties = select(data, **(selection or {}))
    return {'mode': next(iter(selection)) if selection else 'default', 'jobs': jobs,
            'properties': properties or [name for name, spec in data['properties'].items() if spec['job'] in jobs],
            'catalog_sha256': _digest(data)}




@cached(watch=lambda root, *args, **kwargs: [Path(root)/'feast.yaml', Path(root)/'inventory.yaml'])
def prepare_pair(root, reference, host, variables, inputs, selection=None):
    """Static validation shared by preview and the worker immediately before run."""
    from recipe_catalog import choose, configuration
    from recipe_dispatch import bundle_digest
    from recipe_inputs import prepare_vars
    item = choose(root, reference)
    if item['reference'] != reference or not item['runnable']:
        raise RecipeRunError('exact_runnable_reference_required')
    from .recipe_launch import describe as launch
    if launch(item.get('descriptor') or {})['mode'] == 'agent':
        raise RecipeRunError('agent_launch_required_open_recipe_prompt')
    if item['kind'] == 'operation':
        if inputs or host is None:
            raise RecipeRunError('operation_requires_host_without_report_inputs')
        from .recipe_targets import check_hosts
        try:
            check_hosts(item['descriptor'], [host])
        except ConfigError as exc:
            raise RecipeRunError(str(exc)) from exc
        from recipe_runner import preflight
        config, directory, digest, _ = preflight(root, host, reference, cli_vars=variables)
        policy = config.execution_recipe['execution']
        values = config.execution_recipe['effective_vars']
        connection = config.hosts[host]['connection']
        from management_view import user_accounts
        login, _ = user_accounts(config.hosts[host])
        identity = {'login_user': login, 'requested': policy,
                    'inventory_root_selection': config.execution_recipe['prefer_root'] or (
                        item['id'] == 'disks-raid' and values.get('require_root', True)),
                    'verified': False, 'local': connection.get('local', False)}
    else:
        if host is not None:
            raise RecipeRunError('report_has_no_host')
        config = configuration(root)
        info = config.recipe_location(reference, root / 'hosts.yaml', cli=True)
        values = prepare_vars(item['descriptor'], info['vars'], {}, variables)
        directory = Path(item['directory'])
        digest = bundle_digest(directory)
        identity = {'login_user': None, 'requested': None, 'inventory_root_selection': False,
                    'verified': False, 'local': True}
    selected_inventory = inventory_selection(item['descriptor'], directory, selection)
    files = {str(p): _file_digest(p) for p in config.documents}
    for name in ('feast.yaml', 'inventory.yaml'):
        path = root / name
        if path.exists(): files[str(path)] = _file_digest(path)
    # Reports accept only exact saved result IDs, not arbitrary server paths.
    safe_inputs = []
    from recipe_reports import result_path
    for value in inputs:
        if not isinstance(value, str) or Path(value).is_absolute():
            raise RecipeRunError('saved_report_result_id_required')
        path = result_path(root, value)
        safe_inputs.append(str(path))
        files[str(path)] = _file_digest(path)
    composition=None
    if item['descriptor'].get('runner',{}).get('contract') in ('python-routines','recipe-meal'):
        from .routine_execution import describe
        composition=describe(root,host,[{'reference':reference,'vars':variables,'inventory_selection':selection}])
        identity['inventory_root_selection'] = any(
            member['prefer_root'] or any(r['required_permission'] == 'root' for r in member['routines'])
            for member in composition['members'])
    skip_reason = None
    platform = None
    if host is not None and item['descriptor'].get('platforms', {}).get('implemented') == ['linux']:
        platform = _saved_host_platform(root, host)
        if platform in ('esxi', 'freebsd'):
            skip_reason = 'linux_required'
    fingerprint = _digest({'composition':composition,'root': str(root), 'files': files, 'recipe': digest, 'descriptor': item['descriptor'],
                           'vars': values, 'identity': identity, 'inventory_selection': selected_inventory,
                           'skip_reason': skip_reason})
    from .recipe_menu import display_title
    public = {'reference': reference, 'title': display_title(reference, item.get('title')), 'version': item['version'], 'host_id': host,
              'kind': item['kind'], 'identity': identity,
              'access_mode': item['descriptor'].get('access_mode', 'not_declared'),
              'side_effects': item['descriptor'].get('side_effects', []),
              'permissions': item['descriptor'].get('permissions', {}),
              'variable_names': sorted(values), 'input_ids': inputs, 'inventory_selection': selected_inventory,
              'fingerprint': fingerprint,'composition':composition,
              'invocation': ['opsfeast.py', 'recipes', 'run', reference,
                             *(['--host', host] if host is not None else []), '--json', '--verbose']}
    if selection is not None:
        public['invocation'] = ['opsfeast.py', 'inventory', 'run', '--recipe', reference, '--host', host]
        for key, names in selection.items():
            for name in names:
                public['invocation'].extend(['--job' if key == 'jobs' else '--property', name])
        public['invocation'].append('--json')
    if skip_reason:
        public.update(skip_reason=skip_reason, host_platform=platform, invocation=[])
    return public, safe_inputs


@cached(watch=lambda path: [path])
def _disabled_pair(pair, disabled):
    members = (pair.get('composition') or {}).get('members', ())
    return pair['reference'] in disabled or any(member['reference'] in disabled for member in members)


def _file_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RecipeRuns:
    """One confirmed selection at a time, with throttled host lanes per Web process; previews expire in 10 min.

    Records survive process restarts. Recovery never signals a saved PID or retries
    an interrupted recipe. There is no scheduler or remote termination guarantee.
    """
    def __init__(self, product, data_root):
        self.product = Path(product).resolve()
        self.data_root = Path(data_root)
        self.directory = Path(data_root) / 'recipe-runs'
        self.lock = threading.RLock()
        self.plans = {}
        self.active = None
        self.processes = {}
        self.execution = None
        self.execution_log = None
        self.execution_log_offset = 0
        self.stopping = threading.Event()
        self.thread = None
        self.publication_queue = deque()
        self.publisher = None
        self.closing = False

    def _profile_binding(self, name):
        profile = Instance.open(self.product).profile(name)
        from retention_store import settings
        data = settings(profile.root)
        return _digest({'root': str(profile.root), 'namespace': data['namespace'] if data else None})

    def preview(self, body):
        result = None
        try:
            with InspectionSnapshot(error_type=RecipeRunError):
                result = self._preview(body)
            return result
        except RecipeRunError:
            if result is not None:
                with self.lock:
                    self.plans.pop(result['preview_id'], None)
            raise

    def _preview(self, body):
        if not isinstance(body, dict) or set(body)-{'meals','host_recipe'} != {'profile', 'hosts', 'recipes', 'timeout'}:
            raise RecipeRunError('invalid_recipe_selection')
        if not isinstance(body['profile'], str) or not body['profile']:
            raise RecipeRunError('explicit_profile_required')
        hosts, recipes, timeout = body['hosts'], body['recipes'], body['timeout']
        if (not isinstance(hosts, list) or any(not isinstance(h, str) or not h for h in hosts)
                or len(set(hosts)) != len(hosts) or not isinstance(recipes, list) or not (0 if body.get('meals') else 1) <= len(recipes) <= MAX_RECIPES
                or type(timeout) not in (int, float) or not 1 <= timeout <= 120):
            raise RecipeRunError('invalid_recipe_selection')
        host_recipe = body.get('host_recipe', False)
        if type(host_recipe) is not bool or (host_recipe and (
                len(hosts) != 1 or len(recipes) != 1 or 'meals' in body)):
            raise RecipeRunError('invalid_host_recipe_selection')
        profile = Instance.open(self.product).profile(body['profile'])
        known = profile.hosts.list()
        if set(hosts) - set(known):
            raise RecipeRunError('unknown_host_id')
        if host_recipe and not known[hosts[0]].get('enabled', True):
            raise RecipeRunError('host_disabled')
        pairs, private, seen = [], [], set()
        for choice in recipes:
            if (not isinstance(choice, dict) or not {'reference', 'vars', 'inputs'} <= set(choice)
                    or set(choice) - {'reference', 'vars', 'inputs', 'inventory_selection'}
                    or not isinstance(choice['reference'], str) or not isinstance(choice['vars'], dict)
                    or not isinstance(choice['inputs'], list) or len(choice['inputs']) > 20
                    or choice['reference'] in seen):
                raise RecipeRunError('invalid_recipe_choice')
            seen.add(choice['reference'])
        meal_binding=None
        original_recipes=copy.deepcopy(recipes)
        from .menu_preferences import expand, inspect as menu_preferences, is_overview
        if 'meals' in body or any(is_overview(choice['reference']) for choice in recipes):
            recipes,meal_binding=expand(profile,recipes,body.get('meals',[]))
        disabled = set(menu_preferences(profile)['disabled']['recipe'])
        for choice in recipes:
            from recipe_catalog import choose
            item = choose(profile.root, choice['reference'])
            restricted = 'targets' in item['descriptor']
            if restricted != host_recipe:
                raise RecipeRunError('host_recipe_requires_host_page' if restricted else 'invalid_host_recipe_selection')
            if disabled and item['reference'] in disabled:
                raise RecipeRunError('recipe_disabled_on_plate')
            targets = [None] if item['kind'] == 'report' else hosts
            if not targets:
                raise RecipeRunError('select_hosts_for_operations')
            for host in targets:
                pair, _ = prepare_pair(profile.root, choice['reference'], host, choice['vars'], choice['inputs'], choice.get('inventory_selection'))
                if disabled and _disabled_pair(pair, disabled):
                    raise RecipeRunError('recipe_disabled_on_plate')
                if not pair.get('skip_reason'):
                    pair['invocation'].extend(['--profile', profile.name, '--timeout', str(timeout)])
                pairs.append(pair)
                private.append(copy.deepcopy(choice))
        connection_groups=[]
        for host in hosts:
            group=[choice for pair,choice in zip(pairs,private) if pair['host_id']==host and pair.get('composition')
                   and not pair.get('skip_reason')]
            if group:
                from .routine_execution import describe
                composition=describe(profile.root,host,group)
                connection_groups.append({'host_id':host,'references':[c['reference'] for c in group],'composition':composition})
        public = {'schema_version': VERSION, 'profile': profile.name, 'pairs': pairs,
                  'profile_binding': self._profile_binding(profile.name),
                  'overrides': [{'reference': c['reference'], 'vars': c['vars']} for c in recipes],
                  'timeout': timeout, 'worker_deadline_seconds': WORKER_DEADLINE,
                  'worker_stage_deadline_seconds': WORKER_STAGE_DEADLINE, 'connection_groups':connection_groups,
                  'explicit_host_override': True, 'expires_in': 600,
                  'stop_scope': 'withhold_remaining_and_terminate_owned_local_worker; remote_cleanup_unknown',
                  'visibility': 'runner progress; final structured receipts; not a per-command terminal transcript'}
        from .recipe_activity import meal_labels
        activity_meals = meal_labels(profile, body.get('meals', []))
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.plans = {k: v for k, v in self.plans.items() if v['expires'] > time.monotonic()}
            if len(self.plans) >= 32:
                raise RecipeRunError('too_many_recipe_previews')
            self.plans[token] = {'expires': time.monotonic() + 600, 'public': public,
                                 'root': profile.root, 'private': private, 'started': None,
                                 'activity_meals':activity_meals,'meal_binding':meal_binding,'meal_choices':original_recipes,'meals':body.get('meals',[])}
        return {**copy.deepcopy(public), 'preview_id': token}

    def _path(self, identifier):
        try:
            if str(UUID(identifier)) != identifier:
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise RecipeRunError('invalid_recipe_run_id') from None
        if self.directory.is_symlink():
            raise RecipeRunError('recipe_run_directory_must_be_real')
        path = self.directory / (identifier + '.json')
        if path.is_symlink():
            raise RecipeRunError('recipe_run_record_must_be_real')
        return path

    def _save(self, record):
        if self.stopping.is_set() and record['state'] == 'running':
            record['state'] = 'stopping'
        path = self._path(record['id'])
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = self.directory / ('.' + str(uuid4()) + '.tmp')
        try:
            with temporary.open('x', encoding='utf-8') as stream:
                os.chmod(temporary, 0o600)
                json.dump(record, stream, ensure_ascii=True, allow_nan=False)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    def show(self, identifier, profile):
        with self.lock:
            path = self._path(identifier)
            if not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
                raise RecipeRunError('recipe_run_not_found')
            record = json.loads(path.read_text())
            if record['profile'] != profile or record['profile_binding'] != self._profile_binding(profile):
                raise RecipeRunError('recipe_run_not_found')
            if record['state'] in ('running', 'stopping') and self.active != identifier:
                record.update(state='interrupted', remote_cleanup='unknown', recovery='not_retried')
                if record.get('publication', {}).get('status') == 'queued':
                    record['publication'] = {'status': 'unknown', 'reason_code': 'execution_interrupted'}
            return record

    def list(self, profile):
        if self.directory.is_symlink():
            raise RecipeRunError('recipe_run_directory_must_be_real')
        records = []
        # Bounded listing; records are not automatically deleted or rerun.
        paths = sorted(self.directory.glob('*.json'), key=lambda p: p.name)
        for path in paths:
            try:
                row = self.show(path.stem, profile)
                records.append({key: row.get(key) for key in ('id', 'profile', 'created_at', 'completed_at', 'state')})
            except (ConfigError, ValueError, OSError):
                continue
        records.sort(key=lambda r: r['created_at'], reverse=True)
        return {'items': records[:100], 'total': len(records)}

    def start(self, preview_id, confirmed, threads=None):
        if os.name != 'posix':
            raise RecipeRunError('recipe_workers_require_posix_controller')
        if confirmed is not True:
            raise RecipeRunError('explicit_recipe_confirmation_required')
        with self.lock:
            plan = self.plans.get(preview_id) if isinstance(preview_id, str) else None
            if not plan or plan['expires'] <= time.monotonic():
                raise RecipeRunError('recipe_preview_expired')
            if plan['started']:
                return self.show(plan['started'], plan['public']['profile'])
            if self.active:
                raise RecipeRunError('recipe_selection_already_running')
            if self._profile_binding(plan['public']['profile']) != plan['public']['profile_binding']:
                raise RecipeRunError('recipe_preview_changed_review_again')
            from .menu_preferences import MenuError, expand, inspect as menu_preferences
            profile = Instance.open(self.product).profile(plan['public']['profile'])
            if plan.get('meal_binding'):
                try:
                    _,binding=expand(profile,plan['meal_choices'],plan['meals'])
                except MenuError as exc:
                    if str(exc) not in ('recipe_disabled_on_plate', 'meal_disabled_on_plate', 'unknown_meal_reference'):
                        raise
                    raise RecipeRunError('recipe_preview_changed_review_again') from exc
                if binding!=plan['meal_binding']:raise RecipeRunError('recipe_preview_changed_review_again')
            disabled = set(menu_preferences(profile)['disabled']['recipe'])
            if disabled and any(_disabled_pair(pair, disabled) for pair in plan['public']['pairs']):
                raise RecipeRunError('recipe_preview_changed_review_again')
            from .execution_settings import inspect as execution_defaults, validate_threads
            if threads is None:threads=execution_defaults(self.data_root)['threads']
            try:validate_threads(threads)
            except ConfigError:raise RecipeRunError('invalid_recipe_threads') from None
            # Check every pair again before creating any worker.
            with InspectionSnapshot(error_type=RecipeRunError):
                for pair, choice in zip(plan['public']['pairs'], plan['private']):
                    current, _ = prepare_pair(plan['root'], pair['reference'], pair['host_id'], choice['vars'], choice['inputs'], choice.get('inventory_selection'))
                    if current['fingerprint'] != pair['fingerprint']:
                        raise RecipeRunError('recipe_preview_changed_review_again')
            stamp = now()
            record = {'schema_version': VERSION, 'id': str(uuid4()), 'profile': plan['public']['profile'],
                      'profile_binding': plan['public']['profile_binding'],
                      'created_at': stamp, 'completed_at': None, 'state': 'running', 'remote_cleanup': 'not_applicable',
                      'confirmation': 'explicit_selection_confirmed',
                      'selected_meals':plan.get('meals',[]),
                      'timeout': plan['public']['timeout'], 'threads':threads,
                      'progress_events': [], 'progress_truncated': False, 'progress_sequence': 0,
                      'tasks': [{**p, 'meal_titles':plan['activity_meals'].get(p['reference'], []), 'state': 'queued', 'progress': '', 'progress_truncated': False,
                                 'result': None, 'local_termination': None} for p in plan['public']['pairs']]}
            for task in record['tasks']:
                if task.get('skip_reason'):
                    task.update(state='skipped', reason_code=task['skip_reason'], completed_at=stamp)
            from .staged_execution import Executions, PythonStage, binding
            store = Executions(plan['root'], installation=self.product)
            hosts = list(dict.fromkeys(task['host_id'] for task in record['tasks'] if task['host_id'] is not None))
            record['publication'] = ({'status': 'queued'} if hosts else
                                     {'status': 'skipped', 'reason_code': 'controller_only_plate'})
            identity = binding('feast/plate', {'version': '0.1.0'}, _digest(plan['public']), hosts)
            state = store.begin(**identity, title='Recipe plate', trigger='web',
                stages=[{'id': 'execute', 'executor': 'python'}],
                scope='hosts' if hosts else 'controller', execution_id=record['id'],
                members=[{'reference': task['reference'], 'host_id': task['host_id'],
                          'fingerprint': task['fingerprint']} for task in record['tasks']])
            self.execution = PythonStage(store, state['id'], identity)
            self.execution_log = str(uuid4())
            self.execution_log_offset = 0
            store.records.add_block(state['id'], {'event_id': str(uuid4()),
                'block_id': self.execution_log, 'kind': 'stdout', 'title': 'Execution log',
                'text': '', 'form': None})
            record.update(execution_id=state['id'], river=state['river'])
            self._save(record)
            self.active = record['id']
            self.stopping.clear()
            plan['started'] = record['id']
            self.thread = threading.Thread(target=self._work, args=(record, plan), daemon=True)
            self.thread.start()
            return copy.deepcopy(record)

    def stop(self, identifier, profile):
        with self.lock:
            record = self.show(identifier, profile)
            if self.active == identifier:
                self.stopping.set()
                record['state'] = 'stopping'
                self._save(record)
            return record

    def close(self):
        """Shutdown only our workers; never signal recovered PIDs or replay work."""
        with self.lock:
            self.closing = True
            self.stopping.set()
            publisher = self.publisher
        if self.thread:
            self.thread.join(timeout=5)
        if publisher:
            publisher.join(timeout=2)

    def _publication_river(self, record, status, message):
        from .console_records import Records
        try:
            river = Records(self.data_root / 'console-records')
            block = str(uuid4())
            river.add_block(record['execution_id'], {'event_id': str(uuid4()), 'block_id': block,
                'kind': 'status', 'title': 'Background publication', 'text': message, 'form': None})
            river.finish(record['execution_id'], block, {'event_id': str(uuid4()), 'status': status})
        except (OSError, ValueError, sqlite3.Error):
            # The saved publication receipt is independent of the Console mirror.
            pass

    def resume_publication(self):
        """Resume undispatched terminal plates; preserve uncertainty after a crash."""
        with self.lock:
            if self.directory.is_symlink():
                return
            queued = []
            for path in self.directory.glob('*.json'):
                try:
                    path = self._path(path.stem)
                    if path.stat().st_size > 8 * 1024 * 1024:
                        continue
                    record = json.loads(path.read_text())
                    publication = record.get('publication', {})
                    if publication.get('status') == 'publishing':
                        publication.update(status='unknown', reason_code='publication_interrupted', completed_at=now())
                        self._save(record)
                        self._publication_river(record, 'interrupted', 'Publication interrupted. Delivery outcome is unknown.')
                    elif publication.get('status') == 'queued' and record.get('completed_at'):
                        queued.append((record['created_at'], record['id'], record['profile']))
                except (OSError, ValueError, KeyError, TypeError):
                    continue
            for _, identifier, profile in sorted(queued):
                self._queue_publication(identifier, profile)

    def _queue_publication(self, identifier, profile):
        """Called under the execution lock after saving a terminal plate."""
        if self.closing:
            return
        self.publication_queue.append((identifier, profile))
        if self.publisher is None:
            self.publisher = threading.Thread(target=self._publish_queued, daemon=True)
            self.publisher.start()

    def _publish_queued(self):
        from observation_runs import list_runs
        from retention_store import refresh_content, settings
        while True:
            with self.lock:
                if self.closing or not self.publication_queue:
                    self.publisher = None
                    return
                identifier, profile = self.publication_queue.popleft()
                try:
                    record = self.show(identifier, profile)
                    if record['publication']['status'] != 'queued':
                        continue
                    root = Instance.open(self.product).profile(profile).root
                    record['publication'].update(status='publishing', started_at=now())
                    self._save(record)
                except (OSError, ValueError, KeyError):
                    continue
            self._publication_river(record, 'completed', 'Background publication started for this Profile.')
            try:
                if settings(root) is None:
                    receipt = {'status': 'skipped', 'reason_code': 'retention_not_initialized'}
                elif not any(run.get('web_run_id') == identifier for run in list_runs(root)):
                    receipt = {'status': 'skipped', 'reason_code': 'no_saved_observation_batch'}
                else:
                    receipt = refresh_content(root)
            except (Exception, SystemExit):
                receipt = {'status': 'failed', 'reason_code': 'consumer_dispatch_failed'}
            status = receipt['status']
            message = {'success': 'Background publication completed.', 'failed': 'Background publication failed.',
                       'skipped': 'Background publication skipped.'}
            with self.lock:
                record['publication'].update(status=status, completed_at=now())
                if receipt.get('reason_code'):
                    record['publication']['reason_code'] = receipt['reason_code']
                try:
                    self._save(record)
                except (OSError, ValueError):
                    continue
                self._publication_river(record, 'failed' if status == 'failed' else 'completed', message[status])

    def _work(self, record, plan):
        lanes={}
        for index,task in enumerate(record['tasks']):
            if task['state'] == 'queued':
                lanes.setdefault(task['host_id'],[]).append(index)
        try:
            remaining=iter(lanes.values())
            with ThreadPoolExecutor(max_workers=max(1,min(record['threads'],len(lanes)))) as pool:
                pending=set()
                def fill():
                    while not self.stopping.is_set() and len(pending)<record['threads']:
                        indices=next(remaining,None)
                        if indices is None:break
                        pending.add(pool.submit(self._run_lane,record,plan,indices))
                fill()
                while pending:
                    done,pending=wait(pending,return_when=FIRST_COMPLETED)
                    for future in done:
                        try:future.result()
                        except Exception:
                            self.stopping.set()
                            raise
                    fill()
            record['state']='stopped' if self.stopping.is_set() else ('completed' if all(
                t['state']=='success' or (t['state']=='skipped' and t.get('skip_reason'))
                for t in record['tasks']) else 'completed_with_gaps')
        except Exception as exc:
            record.update(state='failed',error_type=type(exc).__name__)
        finally:
            with self.lock:
                for task in record['tasks']:
                    if task['state']=='queued':task['state']='skipped'
                    elif task['state']=='running':task.update(state='failed',local_termination='unknown')
                record['completed_at']=now()
                if any(((t.get('result') or {}).get('content_update') or {}).get('reason_code') ==
                       'retention_projection_failed' for t in record['tasks']):
                    record['publication'] = {'status': 'failed', 'completed_at': now(),
                                             'reason_code': 'retention_projection_failed'}
                elif record['publication']['status'] == 'queued' and not any(
                        t['host_id'] is not None and t.get('started_at') for t in record['tasks']):
                    record['publication'] = {'status': 'skipped', 'reason_code': 'no_host_worker_started'}
                if any(t['local_termination'] for t in record['tasks']):record['remote_cleanup']='unknown'
                with self.lock:
                    try:
                        if self.execution is not None:
                            try:
                                self.execution.store.records.interrupt_recipe_trace(self.execution.id)
                            except (OSError, ValueError, sqlite3.Error):
                                record['command_trace_incomplete'] = True
                            reports = [{'status': t['state'],
                                        'reason_code': 'outcome_unknown' if t['local_termination'] else t.get('reason_code')}
                                       for t in record['tasks']]
                            self.execution.store.records.finish(self.execution.id, self.execution_log,
                                {'event_id': str(uuid4()), 'status': 'completed' if record['state'] == 'completed' else 'interrupted'})
                            state = self.execution.finish(reports, 0 if record['state'] == 'completed' else 1)
                            record['execution_status'] = state['status']
                        self._save(record)
                        if record['publication']['status'] == 'failed':
                            self._publication_river(record, 'failed', 'Publication skipped because Retention projections could not be rebuilt.')
                    except Exception as exc:
                        record.update(state='failed', execution_status='unknown',
                                      execution_recording_error=type(exc).__name__)
                        self._save(record)
                    finally:
                        self.active=None
                        if record['publication']['status'] == 'queued':
                            self._queue_publication(record['id'], record['profile'])
                        self.execution=None
                        self.execution_log=None
                        self.processes.clear()
                        plan['private']=[]

    def _run_lane(self, record, plan, indices):
        consumed=set()
        for index in indices:
            task,choice=record['tasks'][index],plan['private'][index]
            if index in consumed:continue
            if self.stopping.is_set():
                task['state'] = 'skipped'; continue
            if self._profile_binding(record['profile']) != record['profile_binding']:
                raise RecipeRunError('recipe_profile_binding_changed')
            with self.lock:
                task['state'] = 'running'; task['started_at'] = now()
                self._save(record)
            spec = {'root': str(plan['root']), 'reference': task['reference'], 'host': task['host_id'],
                    'web_run_id': record['id'],
                    'defer_publication': True,
                    'command_trace': {'root': str(self.data_root / 'console-records'), 'profile': record['profile'],
                                      'origin': record['river']['reader_url'].rsplit('/console/', 1)[0]},
                    'vars': choice['vars'], 'inputs': choice['inputs'], 'fingerprint': task['fingerprint'],
                    'timeout': record['timeout'], 'inventory_selection': choice.get('inventory_selection')}
            group=[i for i in indices if i not in consumed and record['tasks'][i].get('composition')] if task.get('composition') else []
            if len(group)>1:
                spec['batch']=[{'reference':record['tasks'][i]['reference'],'vars':plan['private'][i]['vars'],'inputs':plan['private'][i]['inputs'],'inventory_selection':plan['private'][i].get('inventory_selection'),'fingerprint':record['tasks'][i]['fingerprint']} for i in group]
                spec['progress_references'] = [member['reference'] for i in group
                                               for member in record['tasks'][i]['composition']['members']]
                with self.lock:
                    for i in group:record['tasks'][i].update(state='running',started_at=task['started_at'])
            self._invoke(task, spec, record)
            with self.lock:
                if len(group)>1:
                    children=(task.get('result') or {}).get('children',[])
                    for i in group:
                        consumed.add(i)
                        other=record['tasks'][i]
                        other['progress']=task['progress'];other['progress_truncated']=task['progress_truncated']
                        child=next((c for c in children if c.get('recipe',{}).get('reference')==other['reference']),None)
                        if child:
                            other['result']={**child,'content_update':task['result'].get('content_update'),'meal_run_id':task['result'].get('meal_run_id')}
                            other['state']='success' if child['status']=='success' and task['result'].get('content_update',{}).get('status')!='failed' and child.get('retention',{}).get('status') in ('stored','already_stored') else child['status'] if child['status'] in ('partial','unsupported','skipped') else 'failed'
                        else:
                            other.update(state=task['state'],local_termination=task.get('local_termination','unknown'),
                                         reason_code=task.get('reason_code','shared_worker_did_not_complete'))
                            if 'worker_stage' in task:
                                other.update(worker_stage=task['worker_stage'],
                                             worker_stage_label=task['worker_stage_label'])
                        other['completed_at']=now()
                task['completed_at'] = now()
                with self.lock:
                    self._save(record)

    def _append_progress(self, record, task, spec, text, *, stage=None):
        """Append once per worker read, under the shared receive-order lock."""
        events = record['progress_events']
        record['progress_sequence'] += 1
        events.append({'sequence': record['progress_sequence'], 'received_at': now(),
                       'host_id': task['host_id'],
                       'references': [p['reference'] for p in spec.get('batch', [spec])],
                       'text': text})
        if stage is not None:
            events[-1]['stage'] = stage
        if self.execution is not None and self.execution.id == record.get('id') and not record.get('river_progress_truncated'):
            entry = events[-1]
            prefix = f"[{entry['received_at']}] {entry['host_id'] or '[controller]'} · {'、'.join(entry['references'])} · "
            message = '\n'.join(prefix + line for line in text.rstrip('\n').split('\n')) + '\n'
            for offset in range(0, len(message), 2048):
                part = message[offset:offset + 2048]
                if self.execution_log_offset + len(part.encode('utf-8')) > MAX_RIVER_PROGRESS:
                    part = '\n[Progress truncated; task receipts remain in the saved plate.]\n'
                    record['river_progress_truncated'] = True
                self.execution.store.records.append(self.execution.id, self.execution_log,
                    {'event_id': str(uuid4()), 'offset': self.execution_log_offset, 'text': part})
                self.execution_log_offset += len(part.encode('utf-8'))
                if record.get('river_progress_truncated'):
                    break
        size = sum(len(event['text']) for event in events)
        while len(events) > MAX_RIVER_EVENTS or size > MAX_RIVER_PROGRESS:
            excess = size - MAX_RIVER_PROGRESS
            if len(events) == 1:
                events[0]['text'] = events[0]['text'][excess:]
                record['progress_truncated'] = True
                break
            size -= len(events.pop(0)['text'])
            record['progress_truncated'] = True

    def _invoke(self, task, spec, record):
        if self.stopping.is_set():
            task['state']='skipped'
            return
        argv = [sys.executable, '-B', '-u', '-m', 'opsfeast.recipe_run_worker']
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONUNBUFFERED='1')
        env.pop('OPSFEAST_TUI_EVENTS', None)
        references = spec.get('progress_references')
        control_fd = None
        with self.lock:
            if self.stopping.is_set():
                task['state']='skipped'
                return
            options = {}
            if references:
                control_fd, writer = os.pipe()
                options['pass_fds'] = (writer,)
                spec = {key: value for key, value in spec.items() if key != 'progress_references'}
                spec['progress_fd'] = writer
            try:
                process = subprocess.Popen(argv, cwd=Path(__file__).resolve().parents[1], env=env, stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, **options)
            except BaseException:
                if control_fd is not None:
                    os.close(control_fd)
                raise
            finally:
                if references:
                    os.close(writer)
            self.processes[process.pid] = process
        started = time.monotonic()
        deadline = started + WORKER_DEADLINE
        progress = WorkerProgress(references, started, WORKER_STAGE_DEADLINE) if references else None
        output = bytearray()
        overflow = False
        forced = None

        def timeout_reason():
            if self.stopping.is_set():
                return 'stop_requested'
            current = time.monotonic()
            if current >= deadline:
                return 'worker_deadline'
            if progress and current >= progress.deadline:
                return 'worker_stage_deadline'
            return None

        def append(text):
            combined = task['progress'] + text
            task['progress_truncated'] |= len(combined) > MAX_PROGRESS
            task['progress'] = combined[-MAX_PROGRESS:]
            self._append_progress(record, task, spec, text,
                                  stage=progress.stage.key if progress else None)

        try:
            with selectors.DefaultSelector() as poll:
                if progress:
                    poll.register(control_fd, selectors.EVENT_READ, 'control')
                    with self.lock:
                        append(progress.stage.label + '\n')
                        self._save(record)
                process.stdin.write(json.dumps(spec).encode()); process.stdin.close()
                poll.register(process.stdout, selectors.EVENT_READ, 'out')
                poll.register(process.stderr, selectors.EVENT_READ, 'err')
                while poll.get_map():
                    if (forced := timeout_reason()) is not None:
                        break
                    changed = False
                    for key, _ in poll.select(.15):
                        block = os.read(key.fd, 8192)
                        if not block:
                            poll.unregister(key.fileobj); continue
                        if key.data == 'out':
                            space = MAX_STDOUT - len(output)
                            output.extend(block[:space]); overflow |= len(block) > space
                        elif key.data == 'control':
                            with self.lock:
                                for stage in progress.receive(block, time.monotonic()):
                                    append(stage.label + '\n')
                                    changed = True
                        else:
                            text = block.decode('utf-8', errors='replace')
                            with self.lock:
                                append(text)
                                changed = True
                    if changed:
                        with self.lock:
                            if self.stopping.is_set(): record['state'] = 'stopping'
                            self._save(record)
                if not forced:
                    while process.poll() is None:
                        if (forced := timeout_reason()) is not None:
                            break
                        self.stopping.wait(.1)
        finally:
            if control_fd is not None:
                os.close(control_fd)
            if process.poll() is None or forced:
                try: os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError: pass
                try: process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    try: os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError: pass
                    process.wait(timeout=2)
            for stream in (process.stdout, process.stderr): stream.close()
            with self.lock:self.processes.pop(process.pid,None)
        with self.lock:
            task['exitcode'] = process.returncode
            if forced:
                task.update(state='stopped' if forced=='stop_requested' else 'failed',
                            local_termination='confirmed', reason_code=forced)
                if progress:
                    task.update(worker_stage=progress.stage.key, worker_stage_label=progress.stage.label)
                return
            task['state'] = 'success' if process.returncode == 0 else 'failed'
            try:
                if overflow: raise ValueError()
                result = json.loads(output)
                # Results already live in raw/retention. Keep receipts and identity here,
                # not a second copy of potentially large recipe-owned data.
                keys = ('status', 'reason_code', 'result_path', 'result_id', 'observation_run_id', 'retention',
                        'content_update', 'execution_identity', 'identity_evidence', 'collection_gaps', 'artifacts', 'children', 'meal_run_id', 'connection_evidence', 'reports')
                task['result'] = {key: result[key] for key in keys if key in result}
                if len(json.dumps(task['result'])) > 65536:
                    task['result'] = {key: result[key] for key in ('status', 'reason_code', 'result_path', 'result_id', 'observation_run_id') if key in result}
                    task['result']['receipt_preview_truncated'] = True
                if result.get('status') in ('partial', 'unsupported', 'skipped'):
                    task['state'] = result['status']
            except (ValueError, TypeError):
                task.update(state='failed', reason_code='worker_output_limit' if overflow else 'invalid_worker_output')
