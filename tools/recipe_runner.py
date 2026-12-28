"""Internal host recipe execution, target selection and result persistence. No CLI."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import threading
import tempfile
import time
from uuid import uuid4
from terminal_events import emit
from console_output import print_report

from host_runtime import connected, now
from opsfeast.inspection_snapshot import cached as _inspection_cached
from recipe_dispatch import validate, bundle_digest
from recipe_inputs import RecipeContext, prepare_vars, cli_variables
import recipe_contract

from opsfeast import ConfigError, Validator, REPOSITORY_ROOT, positive_timeout, read_yaml, mapping

_progress = ContextVar('recipe_progress', default=None)
_progress_output_lock = threading.Lock()
_implementation_lock = threading.Lock()


def progress_line(message):
    with _progress_output_lock:
        print(message, file=sys.stderr, flush=True)


def default_threads():
    return min(8, os.cpu_count() or 1)


def positive_threads(value):
    try:
        count = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError('--threads must be a positive integer') from None
    if count < 1:
        raise argparse.ArgumentTypeError('--threads must be a positive integer')
    return count


def progress(message, *, record=True, announce=True):
    reporter = _progress.get()
    if reporter is not None:
        reporter.update(message, record=record, announce=announce)


class RunProgress:
    """Stage messages and a waiting heartbeat without probing the target."""
    def __init__(self, label, interval=5, host=None, *, enabled=True, sink=None):
        self.label, self.interval = label, interval
        self.host = host
        self.enabled, self.sink = enabled, sink
        self.stage = 'starting'
        self.changed = time.monotonic()
        self.stop = threading.Event()
        self.lock = threading.Lock()

    def update(self, message, *, record=True, announce=True):
        with self.lock:
            self.stage, self.changed = message, time.monotonic()
        if record and self.sink is not None:
            self.sink(self.host, message)
        if self.enabled and announce:
            emit('stage', host=self.host, stage=message)
            progress_line(f'{self.label} {message}')

    def heartbeat(self):
        while not self.stop.wait(self.interval):
            with self.lock:
                elapsed = time.monotonic() - self.changed
                if elapsed >= self.interval:
                    progress_line(f'{self.label} still {self.stage} ({elapsed:.0f}s in this stage)')


@contextmanager
def reporting(enabled, label, host=None, *, sink=None):
    reporter = RunProgress(label, host=host, enabled=enabled, sink=sink) if enabled or sink is not None else None
    token = _progress.set(reporter)
    worker = None
    try:
        if reporter is not None:
            reporter.update('starting')
            if enabled:
                worker = threading.Thread(target=reporter.heartbeat, daemon=True)
                worker.start()
        yield
    finally:
        if reporter is not None:
            reporter.stop.set()
            if worker is not None:
                worker.join()
        _progress.reset(token)


def load_runtime():
    from sshscript_runtime import require_runtime
    sshscript, environment = require_runtime()
    installed = environment['distribution_version']
    source = environment['source']
    return sshscript.Session, {'python': sys.version.split()[0], 'interpreter': sys.executable,
                               'sshscript_import': sshscript.__version__, 'sshscript_distribution': installed,
                               'sshscript_source': source}


def inventory_result_filename(started_at):
    """Internal storage name: UTC start second plus an independent run UUID."""
    started = datetime.fromisoformat(started_at.replace('Z', '+00:00'))
    if started.tzinfo is None:
        raise ValueError('inventory start time requires a timezone')
    prefix = started.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    return f'{prefix}-inventory-system-{uuid4()}.json'


def save_report(path, report):
    """Readers see complete JSON; a failed replacement preserves the old report."""
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.inventory-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def save_receipt(path, report):
    """Preserve the durable original raw if the final receipt cannot be replaced."""
    try:
        save_report(path, report)
    except OSError as exc:
        report['retention'] = {'status':'failed','reason_code':'receipt_save_failed',
                               'error_type':type(exc).__name__}




@_inspection_cached()
def preflight(root, host, recipe, cli_vars=None, assignments=(), *, explicit_host=True):
    from recipe_catalog import configuration
    config = configuration(root)
    config.check_connections()
    if host not in config.hosts:
        raise ConfigError(f'unknown host ID: {host}')
    def check_jumps(target):
        for jump in config.edges[target]:
            if not config.hosts[jump].get('enabled',True):
                raise ConfigError('disabled jump host cannot participate in a connection')
            check_jumps(jump)
    check_jumps(host)
    info = config.recipe_location(str(recipe), config.root / 'hosts.yaml', cli=True,
                                  check_exists=config.hosts[host].get('enabled', True) or explicit_host)
    reason = ('host_disabled' if not config.hosts[host].get('enabled', True) else
              'source_disabled' if not info['enabled'] else
              'recipe_disabled' if not config.recipe_options(host, info['reference']).get('enabled', False) else None)
    if reason and not explicit_host:
        config.execution_recipe = dict(info, reason_code=reason)
        return config, None, None, None
    if explicit_host:
        config.hosts[host]['enabled'] = True
    info['scope'] = info['scope'] or Validator(info['root'])
    directory = info['scope'].path(info['pattern'], info['origin'])
    metadata = mapping(read_yaml(info['scope'].inside(directory / 'recipe.yaml')), 'recipe.yaml')
    from opsfeast.recipe_targets import check_hosts
    check_hosts(metadata, [host])
    if metadata.get('id') == 'inventory-system':
        from inventory_jobs import inspect_collection
        validate(directory, metadata)
        inspect_collection(directory, metadata)
        if metadata.get('access_mode') != 'read':
            raise ConfigError('inventory job collection requires access_mode read')
    else:
        recipe_contract.validate(directory, metadata)
        if metadata['runner']['contract'] == recipe_contract.REPORT_CONTRACT:
            raise ConfigError('offline report recipes use opsfeast.py recipes run without host selectors')
    variables = prepare_vars(metadata, info['vars'], config.matching_recipe_vars(host, directory, info),
                             cli_variables(metadata, cli_vars, assignments))
    from opsfeast.recipe_execution import normalize as execution_policy
    configured = config.recipe_options(host, info['reference']).get('execution')
    policy = execution_policy(configured)
    # A copied descriptor in a Profile or registered source cannot opt itself in.
    from opsfeast import REPOSITORY_RECIPES
    permissions = metadata.get('permissions')
    info['login_pinned'] = bool(configured) and policy['via'] == 'login'
    info['prefer_root'] = (
        not configured and info['name'] == 'repository' and info['root'] == REPOSITORY_RECIPES.resolve()
        and isinstance(permissions, dict) and permissions.get('collection') == 'prefer-root'
    )
    if (policy['via'] != 'login' or policy['user'] is not None) and (metadata.get('collection') or metadata.get('runner', {}).get('contract') != recipe_contract.CORE_CONTRACT):
        raise ConfigError('configured su/sudo execution requires a python-recipe entrypoint using Recipe')
    config.execution_recipe = dict(info, effective_vars=variables, metadata=metadata, execution=policy)
    digest = bundle_digest(directory)
    output_dir = config.root / 'observations'
    if output_dir.is_symlink() or (output_dir.exists() and not output_dir.is_dir()):
        raise ConfigError('observations must be a real directory within management root')
    return config, directory, digest, output_dir

def run_general(config, host, directory, digest, output_dir, timeout, session_class, runtime, *, code_directory=None, stage_run=None, observation_run_id=None):
    info = config.execution_recipe
    metadata = info['metadata']
    code_directory = code_directory or directory
    entry = code_directory / metadata['runner']['entrypoint']
    source_root = REPOSITORY_ROOT.resolve() if info['name'] == 'repository' else info['root']
    report = {
        'run_contract': recipe_contract.VERSION, 'schema_version': metadata['output']['schema_version'],
        'host_id': host, 'started_at': now(), 'completed_at': None,
        'status': 'failed', 'reason_code': 'execution_failed', 'message': 'Recipe execution failed.', 'data': {},
        'detected_kernel': None, 'supported_platforms': metadata.get('platforms', {}).get('implemented', []),
        'evidence_kind': 'mock' if runtime is None else ('local' if config.hosts[host]['connection'].get('local') else 'ssh'),
        'runtime': runtime or {'verification': 'mock'}, 'hops': [], 'execution_errors': [],
        'host_metadata': {key: config.hosts[host][key] for key in ('label', 'description') if key in config.hosts[host]},
        'recipe': {'id': metadata['id'], 'version': metadata['version'], 'recipe_version': metadata['version'],
                   'runner_contract': metadata['runner']['contract'], 'runner_version': metadata['runner']['version'],
                   'entrypoint': metadata['runner']['entrypoint'],
                   'implementation_sha256': hashlib.sha256(entry.read_bytes()).hexdigest(),
                   'descriptor_sha256': hashlib.sha256((code_directory / 'recipe.yaml').read_bytes()).hexdigest(),
                   'bundle_sha256': digest, 'content_sha256': __import__('opsfeast.recipe_install',fromlist=['fingerprint']).fingerprint(code_directory), 'installed_path': directory.relative_to(source_root).as_posix(),
                   'source_name': info['name'], 'source_root': str(info['root']),
                   'reference': info['reference'], 'resolved_path': str(directory),
                   'variable_names': sorted(info['effective_vars']), 'selection_source': 'cli'},
        'retention': {'status': 'skipped', 'reason_code': 'no_retention_adapter'},
    }
    from retention_replay import snapshot
    report['source_observation_id'] = str(uuid4())
    from opsfeast.identity import read_identity
    report['producer_instance_id'] = read_identity(REPOSITORY_ROOT)['id']
    report['execution_access_mode'] = metadata.get('access_mode', 'unknown')
    if observation_run_id:
        report['observation_run_id'] = observation_run_id
    if stage_run:
        report['execution_id'] = stage_run.id
    report['retention_snapshot'] = snapshot(metadata, code_directory)
    if metadata.get('execution'):
        if stage_run is None:
            raise ConfigError('Staged workflow requires a claimed Recipe execution')
        if report['recipe']['content_sha256'] != stage_run.state['fingerprint']:
            raise ConfigError('Pinned Recipe differs from the claimed execution')
    from retention_store import operation_intent, operation_result
    intent = operation_intent(config.root, host, metadata, report['recipe']['descriptor_sha256'], info['effective_vars'],
                              reference=info['reference'], implementation_digest=report['recipe']['implementation_sha256'],
                              source_observation_id=report['source_observation_id'],
                              observation_run_id=observation_run_id, execution_id=report.get('execution_id'))
    if intent is not None:
        report['operation_intent_id'] = intent['record_id']
    stage = 'connection'
    river = None
    try:
        if metadata['runner']['contract'] == recipe_contract.WORKFLOW_CONTRACT:
            report['evidence_kind'] = 'not-executed'
            from opsfeast.recipe_command_trace import current_plate
            plate = current_plate()
            if plate and (metadata.get('launch') or {}).get('river', False):
                from opsfeast.workflow_river import WorkflowRiver
                river = WorkflowRiver(plate.records, profile=plate.profile, host_id=host,
                    title=metadata.get('title') or metadata['id'], reference=info['reference'],
                    run_id=report['source_observation_id'], origin=plate.origin, session_id=plate.id, plate_trace=True)
                report['river'] = {'session_id': river.session_id, 'reader_url': river.reader_url,
                                   'history_url': river.history_url}
                if stage_run is not None:
                    report['execution_id'] = stage_run.id
                progress('river ' + river.reader_url)
            elif stage_run is not None:
                from opsfeast.workflow_river import WorkflowRiver, require_web
                store = stage_run.store
                if (metadata.get('launch') or {}).get('river', False):
                    stage = 'river_creation'
                    if not store.profile.name:
                        raise ConfigError('Workflow requires a registered Profile')
                    require_web(store.profile.instance.root, store.data_root)
                links = store.river_links(stage_run.id)
                origin = links['reader_url'].rsplit('/console/', 1)[0]
                river = WorkflowRiver(store.records, profile=store.profile_name, host_id=host,
                    title=stage_run.state['title'], reference=info['reference'],
                    run_id=report['source_observation_id'], origin=origin, session_id=stage_run.id)
                report.update(river=links, execution_id=stage_run.id)
                progress('river ' + links['reader_url'])
            elif (metadata.get('launch') or {}).get('river', False):
                stage = 'river_creation'
                from opsfeast.workflow_river import create as create_river
                river = create_river(REPOSITORY_ROOT, config, host_id=host,
                    title=metadata.get('title') or metadata['id'], reference=info['reference'],
                    run_id=report['source_observation_id'])
                report['river'] = {'session_id': river.session_id, 'reader_url': river.reader_url,
                                   'history_url': river.history_url}
                progress('river ' + river.reader_url)
            stage = 'implementation_loading'
            report['evidence_kind'] = 'not-executed'
            with _implementation_lock:
                selected = runpy.run_path(str(entry))
            if selected.get('VERSION') != metadata['version'] or not callable(selected.get('execute')):
                raise ConfigError('recipe runtime VERSION or execute does not match contract')
            from opsfeast.workflow import WorkflowContext
            context = WorkflowContext(root=config.root, host_id=host, reference=info['reference'],
                variables=info['effective_vars'], run_id=report['source_observation_id'],
                code_directory=code_directory,
                connector=lambda: connected(config, host, session_class, timeout, report),
                progress=lambda message: progress(message, record=river is None), river=river,
                identity=lambda: report.get('login_identity', {'source': 'local_session'}),
                execution=stage_run.state if stage_run is not None else None)
            stage = 'workflow_execution'
            try:
                result = selected['execute'](context=context, timeout=timeout)
            finally:
                context.close_scope()
            if report.get('connected'):
                report['evidence_kind'] = 'mock' if runtime is None else ('local' if config.hosts[host]['connection'].get('local') else 'ssh')
        else:
            progress('preparing recipe connection')
            with connected(config, host, session_class, timeout, report) as session:
                stage = 'implementation_loading'
                with _implementation_lock:
                    selected = runpy.run_path(str(entry))
                if selected.get('VERSION') != metadata['version'] or not callable(selected.get('execute')):
                    raise ConfigError('recipe runtime VERSION or execute does not match contract')
                stage = 'execution'
                progress('executing recipe ' + json.dumps(metadata['id'], ensure_ascii=True))
                context = RecipeContext(host, info['effective_vars'])
                if metadata['runner']['contract'] == recipe_contract.CORE_CONTRACT:
                    from opsfeast import Instance, Profile, Recipe
                    instance = Instance.open(REPOSITORY_ROOT)
                    profile = Profile._from_config(instance, config)
                    execution = Recipe._create(profile, config, host, session, timeout, report,
                                               vars=info['effective_vars'], owner='runner')
                    report['instance'] = dict(execution._state.identity)
                    report['profile'] = profile.name
                    report['run_id'] = execution.run_id
                    try:
                        stage = 'execution_identity'
                        with execution.execution(info['execution'], prefer_root=info['prefer_root']) as actor_recipe:
                            stage = 'execution'
                            result = selected['execute'](actor_recipe)
                    finally:
                        execution._state.active = False
                        execution._active = False
                else:
                    result = selected['execute'](session, context=context, timeout=timeout)
        stage = 'result_validation'
        validated=recipe_contract.validate_result(result)
        if validated.get('reports'):
            from recipe_reports import show_result
            for linked in validated['reports']:
                saved=show_result(config.root,linked['result_id'],kind='report')
                if saved['status']!=linked['status']:raise ConfigError('linked report status mismatch')
        report.update(validated)
    except (Exception, SystemExit) as exc:
        report.update(status='failed', reason_code='invalid_result' if stage == 'result_validation' else 'execution_failed',
                      message='Recipe result is invalid.' if stage == 'result_validation' else 'Recipe execution failed.')
        # Custom exception text may contain input values; preserve type/stage only.
        report['execution_errors'].append({'stage': stage, 'type': type(exc).__name__})
    if metadata['runner']['contract'] == recipe_contract.WORKFLOW_CONTRACT and report.get('connected'):
        report['evidence_kind'] = 'mock' if runtime is None else ('local' if config.hosts[host]['connection'].get('local') else 'ssh')
    if report.get('execution_identity_error'):
        report.update(status='failed', reason_code=report['execution_identity_error'], message='Requested execution identity could not be verified.')
    if report.get('scope_error'):
        report.update(status='failed', reason_code=report['scope_error'], message='Session identity verification failed.')
    if 'cleanup_error' in report:
        report.update(status='failed', reason_code='cleanup_failed', message='Session cleanup failed.')
        report['execution_errors'].append({'stage': 'cleanup', 'type': report['cleanup_error']})
    report['completed_at'] = now()
    output_dir.mkdir(exist_ok=True)
    path = output_dir / f'recipe-run-{uuid4()}.json'
    progress('saving recipe result')
    save_report(path, report)
    try:
        operation_result(config.root, intent, report)
    except Exception as exc:
        report['operation_recording'] = {'status': 'failed', 'error_type': type(exc).__name__}
        report['execution_status'] = report['status']
        report.update(status='failed', reason_code='operation_recording_failed',
                      message='Operation outcome could not be recorded; saved intent remains unresolved.')
    from retention_store import retain_general
    from retention_consumers import live_collection
    live_token = live_collection.set(report.get('evidence_kind') in ('local', 'ssh'))
    try:
        report['retention'] = retain_general(config.root, report, metadata, directory, saved_snapshot=report['retention_snapshot'])
    except Exception as exc:
        report['retention'] = {'status': 'failed', 'reason_code': 'retention_failed', 'error_type': type(exc).__name__}
    finally:
        live_collection.reset(live_token)
    finalize_content(config.root, report)
    if river is not None:
        try:
            river.complete(report, path)
        except Exception as error:
            report['river_recording'] = {'status': 'failed', 'error_type': type(error).__name__}
            report['execution_status'] = report['status']
            report.update(status='failed', reason_code='river_recording_failed',
                          message='Execution ended but river recording failed; do not automatically repeat.')
    save_receipt(path, report)
    if river is not None:
        river.release_worker()
    return report, path

def run(root, host, timeout=30, session_class=None, runtime=None, *, recipe, cli_vars=None, assignments=(), explicit_host=True, observation_run_id=None, inventory_selection=None, stage_run=None):
    """Execute a reviewed explicit recipe; inventory always uses the job collector."""
    timeout = positive_timeout(timeout)
    progress('validating configuration and recipe')
    config, directory, digest, output_dir = preflight(root, host, recipe, cli_vars, assignments, explicit_host=explicit_host)
    if directory is not None and inventory_selection is not None:
        from opsfeast.recipe_runs import inventory_selection as resolve_inventory_selection
        resolve_inventory_selection(config.execution_recipe['metadata'], directory, inventory_selection)
    if directory is None:
        info = config.execution_recipe
        return {'host_id': host, 'status': 'skipped', 'reason_code': info['reason_code'],
                'message': 'Host or recipe source is disabled.', 'evidence_kind': 'not-executed',
                'recipe': {'id': None, 'reference': info.get('reference')}}, None
    if config.execution_recipe['metadata'].get('runner',{}).get('contract') in ('python-routines','recipe-meal'):
        if config.execution_recipe['metadata'].get('inventory') or config.execution_recipe['metadata']['runner']['contract']=='recipe-meal':
            from inventory_jobs import collect_host
            report=collect_host(root,host,save=True,reference=config.execution_recipe['reference'],timeout=timeout,session_class=session_class,cli_values=cli_vars,assignments=assignments,explicit_host=explicit_host,observation_run_id=observation_run_id,**(inventory_selection or {}))
            return report,Path(report['result_path']) if report.get('result_path') else None
        from opsfeast.routine_execution import run_host
        from recipe_inputs import cli_variables
        values=cli_variables(config.execution_recipe['metadata'],cli_vars,assignments)
        result=run_host(root,host,[{'reference':config.execution_recipe['reference'],'vars':values,'inventory_selection':inventory_selection}],timeout=timeout,session_class=session_class,runtime=runtime,observation_run_id=observation_run_id,explicit_host=explicit_host)
        return result,Path(result['result_path']) if result.get('result_path') else None
    if config.execution_recipe['metadata'].get('collection'):
        from inventory_jobs import collect_host
        report = collect_host(root, host, save=True, reference=recipe, timeout=timeout,
                              session_class=session_class, cli_values=cli_vars, assignments=assignments,
                              explicit_host=explicit_host, observation_run_id=observation_run_id, **(inventory_selection or {}))
        return report, Path(report['result_path']) if report.get('result_path') else None
    if session_class is None:
        progress('checking execution runtime')
        session_class, runtime = load_runtime()
    from opsfeast.recipe_install import execution_snapshot
    with execution_snapshot(config.root, directory) as pinned:
        if read_yaml(pinned / 'recipe.yaml') != config.execution_recipe['metadata'] or bundle_digest(pinned) != digest:
            raise ConfigError('recipe changed after preflight; select and execute again')
        from opsfeast.staged_execution import PythonStage, stages
        metadata = config.execution_recipe['metadata']
        if stage_run is None and stages(metadata):
            item = {'reference': config.execution_recipe['reference'], 'descriptor': metadata,
                    'directory': str(directory), 'title': metadata.get('title')}
            with PythonStage.start(root, item, [host], trigger='api') as owned_stage:
                with reporting(False, 'recipe', host, sink=owned_stage.progress):
                    report, path = run_general(config, host, directory, digest, output_dir, timeout,
                        session_class, runtime, code_directory=pinned, stage_run=owned_stage, observation_run_id=observation_run_id)
                owned_stage.link_observation(observation_run_id)
                from observation_runs import publication_lock
                with publication_lock(root):
                    owned_stage.result(host, report, path)
                    state = owned_stage.finish([report], execution_exit_code([report]))
                    receipt = {'execution_id': owned_stage.id, 'execution_status': state['status'], 'river': state['river']}
                    report['execution_receipt'] = {'schema_version': '0.1.0', **receipt}
                    if path:
                        save_receipt(path, report)
                    return {**report, **receipt}, path
        return run_general(config, host, directory, digest, output_dir, timeout, session_class, runtime,
                           code_directory=pinned, stage_run=stage_run, observation_run_id=observation_run_id)


def finalize_content(root, report):
    """Dispatch retention consumers after data/audit writes; preserve execution status."""
    receipt = report.get('retention', {})
    content = receipt.pop('content_update', None)
    if content is None:
        from retention_store import settings, refresh_content
        content = refresh_content(root) if settings(root) is not None else {'status': 'skipped', 'reason_code': 'retention_not_initialized'}
    report['content_update'] = content


def select_hosts(root, selectors, all_hosts=False, exclude=None, excluded=None):
    """Resolve target union and exclusions before any host is executed."""
    config = Validator(root)
    config.load(config.root / 'hosts.yaml')
    config.check_connections()
    excluded = [] if excluded is None else excluded
    exclude = set(exclude or [])
    for host in exclude:
        if host not in config.hosts:
            raise ConfigError(f'unknown excluded host ID: {host}')
    groups = {group: definition['hosts'] for group, definition in config.groups.items()}
    selected, omitted = [], {}
    for kind, name in selectors:
        if kind == 'host':
            if name not in config.hosts:
                raise ConfigError(f'unknown host ID: {name}')
            matches = [name]  # Explicit targets override enabled flags, including disabled hosts.
        elif kind == 'group':
            if name not in groups:
                raise ConfigError(f'unknown group: {name}')
            matches = []
            for host in groups[name]:
                if config.hosts[host].get('enabled', True):
                    matches.append(host)
                else:
                    omitted[host] = 'host_disabled'
        else:
            raise ConfigError(f'unknown target kind: {kind}')
        selected.extend(matches)
    if all_hosts:
        for host, settings in config.hosts.items():
            if not settings.get('enabled', True):
                omitted[host] = 'host_disabled'
            elif host in exclude:
                omitted[host] = 'cli_excluded'
            else:
                selected.append(host)
    selected = list(dict.fromkeys(selected))
    excluded.extend({'host': host, 'reason_code': reason} for host, reason in omitted.items() if host not in selected)
    if not selected:
        raise ConfigError('no hosts selected after filtering')
    return selected


class TargetAction(argparse.Action):
    """Preserve the argument order across repeated host and group options."""
    def __call__(self, parser, namespace, values, option_string=None):
        targets = getattr(namespace, self.dest, None) or []
        targets.extend((option_string[2:], value) for value in values)
        setattr(namespace, self.dest, targets)



def execute_hosts(root, recipe, inv, *, json_output=False, cli_vars=None, inventory_selection=None, item=None, execution_id=None, web_run_id=None):
    """Shared operation batch for recipes run and saved jobs; no command parsing."""
    from recipe_inputs import json_object
    excluded = []
    try:
        hosts = select_hosts(root, inv['targets'], inv['all'], inv['exclude'], excluded)
    except ConfigError:
        if excluded and all(item['reason_code']=='host_disabled' for item in excluded):
            hosts = []
        else:
            if excluded:
                print(json.dumps({'hosts':[], 'excluded_hosts':excluded}))
            raise
    if item is not None:
        from opsfeast.recipe_targets import check_hosts
        check_hosts(item['descriptor'], hosts)
    values = json_object(Path(inv['vars_file'])) if inv['vars_file'] else cli_vars
    from opsfeast.staged_execution import PythonStage, stages
    plan = stages(item['descriptor']) if item is not None else []
    if execution_id and not plan:
        raise ConfigError('Recipe does not declare staged execution')
    if execution_id and not hosts:
        raise ConfigError('Claimed Recipe execution requires its original targets')
    if plan and plan[0]['executor'] == 'agent' and not execution_id:
        raise ConfigError('Begin and complete the first Agent stage before running this Recipe')
    stage_run = PythonStage.start(root, item, hosts, trigger='cli', execution_id=execution_id,
                                  web_run_id=web_run_id) if plan and hosts else None
    from contextlib import nullcontext
    with stage_run if stage_run is not None else nullcontext():
        return _execute_hosts(root, recipe, inv, hosts, excluded, values, json_output,
                              inventory_selection, stage_run, web_run_id=web_run_id)


def _execute_hosts(root, recipe, inv, hosts, excluded, values, json_output, inventory_selection, stage_run, *, web_run_id=None):
    workers = max(1, min(inv['threads'] or default_threads(), len(hosts)))
    show_progress = not inv['quiet'] and (inv['verbose'] or sys.stdout.isatty())
    icons = {}
    if sys.stdout.isatty() and not json_output:
        from access_check import host_icons
        icons = host_icons(root, hosts + [item['host'] for item in excluded])
    from observation_runs import start, record_result, finish, record_execution, publish_execution
    from retention_store import settings as retention_settings, refresh_content, deferred_web_publication
    config = Validator(root)
    config.load(config.root / 'hosts.yaml')
    omitted = [e for e in excluded if e['reason_code']=='host_disabled' and e['host'] not in hosts]
    planned = hosts + [e['host'] for e in omitted]
    selection={'kind':'cli','all':inv['all'],'selectors':[list(item) for item in inv['targets']], 'exclude':list(inv['exclude'])}
    run_id = start(root, [{'host_id':h, 'icon':config.hosts[h].get('icon', '')} for h in planned],
                   recipe, selection=selection, web_run_id=web_run_id) if retention_settings(root) else None
    if stage_run:
        stage_run.link_observation(run_id)
    if run_id:
        for entry in omitted:
            record_result(root,run_id,entry['host'],{'status':'skipped','reason_code':'host_disabled'})
    explicit = {name for kind, name in inv['targets'] if kind == 'host'}
    emit('selected', hosts=hosts)
    def execute(target):
        index, host = target
        label = f'[{index}/{len(hosts)}] {json.dumps(host, ensure_ascii=True)}:'
        with reporting(show_progress, label, host=host, sink=stage_run.progress if stage_run else None):
            try:
                report, path = run(root, host, inv['timeout'], recipe=recipe,
                                   cli_vars=values, assignments=inv['assignments'],
                                   explicit_host=host in explicit, observation_run_id=run_id,
                                   **({'inventory_selection': inventory_selection} if inventory_selection is not None else {}),
                                   **({'stage_run': stage_run} if stage_run is not None else {}))
                if run_id:
                    report['observation_run_id']=run_id
                progress(f"completed: {report['status']} ({report.get('reason_code', 'unknown')})")
                emit('result', host=host, status=report['status'], reason_code=report.get('reason_code'),
                     result_path=str(path) if path else None, retention=report.get('retention'),
                     content_update=report.get('content_update'))
                return report, path
            except Exception as exc:
                from opsfeast import RuntimeEnvironmentError
                if isinstance(exc, RuntimeEnvironmentError):
                    from host_runtime import diagnostic_error
                    error = diagnostic_error(exc)
                    emit('result', host=host, status='failed', reason_code=error['reason'])
                    return {'host_id': host, 'status': 'failed', 'reason_code': error['reason'],
                            'error': error}, None
                progress(f'failed before completion: {type(exc).__name__}')
                emit('result', host=host, status='failed', reason_code=type(exc).__name__)
                return {'host_id': host, 'status': 'failed', 'reason_code': type(exc).__name__,
                        'error': type(exc).__name__}, None
    targets = enumerate(hosts, 1)
    if workers == 1:
        results = [execute(item) for item in targets]
    else:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix='recipe-host') as pool:
            results = list(pool.map(execute, targets))
    def tail_progress(message):
        if show_progress:
            progress_line('[finalizing] ' + message)
    if run_id:
        tail_started = time.monotonic()
        tail_progress(f'recording {len(results)} host results')
        for host, (report, _) in zip(hosts, results):
            record_result(root, run_id, host, report)
        from observation_runs import publication_lock
        with publication_lock(root):
            finish(root, run_id)
            content = deferred_web_publication(root)
            if content is not None:
                tail_progress('recording execution outcome for background publication')
                record_execution(root, run_id, execution_exit_code([r for r, _ in results]), content['status'])
            else:
                tail_progress('publishing retained content')
                content = refresh_content(root)
                tail_progress('recording and publishing command outcome')
                _,content = publish_execution(root,run_id,execution_exit_code([r for r,_ in results],content),content)
            for report, path in results:
                # A later batch refresh must not erase an earlier per-host failure.
                if report.get('content_update',{}).get('status') != 'failed':
                    report['content_update'] = content
                if path:
                    if report.get('children'):
                        from opsfeast.routine_execution import update_children_content
                        update_children_content(root,report,content)
                    save_receipt(path,report)
            tail_progress(f'finished in {time.monotonic() - tail_started:.2f}s')
    summaries = []
    from console_output import execution_identities, replication_health
    for host, (report, path) in zip(hosts, results):
        summary = {key: report[key] for key in ('status', 'reason_code', 'message', 'activity_summary', 'data', 'retention', 'content_update', 'reference_ips_update', 'access', 'actor', 'assessment', 'execution_identity','children','meal_run_id','connection_evidence','reports','river','river_recording') if key in report}
        if 'summary' in report:
            summary['data']=report['summary'];summary['data_is_summary']=True
        if isinstance(report.get('error'), dict) and 'environment' in report['error']:
            summary['error'] = report['error']
        # The compact summary omits recipe/connection metadata used by the role
        # extractor. Project evidence before discarding those fields, for both
        # live rendering and machine output, just as saved observation views do.
        summary['identity_evidence'] = execution_identities(report)
        from result_diagnostics import coverage_gaps
        summary['collection_gaps'] = coverage_gaps(report)
        health = replication_health(report)
        if health is not None:
            summary['replication_health'] = health
        summary.update(host=host, result_path=str(path) if path else None)
        summaries.append(summary)
    result = {'hosts': summaries} if inv['all'] or len(hosts)!=1 else dict(summaries[0])
    if run_id:
        result['observation_run_id'] = run_id
        if not summaries:
            result['content_update'] = content
    if excluded:
        result['excluded_hosts'] = excluded
    exit_code = execution_exit_code(summaries, content if run_id else None)
    if stage_run:
        for host, (report, path) in zip(hosts, results):
            stage_run.result(host, report, path)
        state = stage_run.finish(summaries, exit_code)
        result.update(execution_id=stage_run.id, execution_status=state['status'], river=state['river'])
        if not json_output and show_progress:
            progress_line('river ' + state['river']['history_url'])
    print_report(result, json_output=json_output, kind='execution', icons=icons,
                 recipe=recipe, host=hosts[0] if len(hosts)==1 else None, ensure_ascii=True, result_root=root)
    return exit_code



def execution_exit_code(reports, content=None):
    """Recipe CLI outcome; threshold findings do not change successful collection."""
    return 0 if (content or {}).get('status')!='failed' and all(
        r['status']=='success' and not (r.get('access') or {}).get('degraded') and
        (r.get('retention') or {}).get('status')!='failed' and
        (r.get('reference_ips_update') or {}).get('status')!='failed' and
        (r.get('content_update') or {}).get('status')!='failed' for r in reports) else 1
