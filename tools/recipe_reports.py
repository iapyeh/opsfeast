"""Offline report execution, raw-run lookup and escaped basic HTML views."""
from dataclasses import dataclass
import hashlib
import html
import json
from pathlib import Path
import re
import runpy
import sys
from uuid import uuid4

from opsfeast import ConfigError
from recipe_catalog import configuration
from recipe_contract import validate, validate_result
from recipe_dispatch import bundle_digest
from recipe_inputs import cli_variables, json_object, prepare_vars, parse_json_object
from host_runtime import now
from display_time import format_time

VERSION = '0.1.0'


def safe_directory(root, relative, create=False):
    path = root / relative
    for component in [path, *path.parents]:
        if component == root.parent:
            break
        if component.is_symlink():
            raise ConfigError('managed storage cannot contain symlinks')
    if not path.resolve().is_relative_to(root.resolve()):
        raise ConfigError('storage escapes management root')
    if path.exists() and not path.is_dir():
        raise ConfigError('managed storage must be a directory')
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path, value):
    from recipe_runner import save_report
    save_report(path, value)


def page(title, headers, rows, note=''):
    escape = lambda value: html.escape(str(format_time(value)), quote=True)
    cells = ''.join('<tr>' + ''.join('<td>' + escape(value) + '</td>' for value in row) + '</tr>' for row in rows)
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>' + escape(title) + '</title><style>body{font:16px system-ui;margin:2em;line-height:1.5}table{border-collapse:collapse;width:100%}th,td{border:1px solid #bbb;padding:.5em;text-align:left;vertical-align:top}td{overflow-wrap:anywhere}th{background:#eee}</style>'
            '<h1>' + escape(title) + '</h1><p>' + escape(note) + '</p><table><thead><tr>' + ''.join('<th>' + escape(h) + '</th>' for h in headers) + '</tr></thead><tbody>' + cells + '</tbody></table></html>')


def export_html(path, content):
    path = path.expanduser()
    if path.is_symlink():
        raise ConfigError('HTML destination cannot be a symlink')
    with path.open('x', encoding='utf-8') as output:
        output.write(content)
    return str(path.resolve())


@dataclass
class ReportContext:
    vars: dict
    inputs: list
    artifact_dir: Path
    retention: object = None
    groups: dict | None = None


def validate_artifacts(directory, declarations, *, max_bytes=None):
    if not isinstance(declarations, list):
        raise ConfigError('report artifacts must be a list')
    output, names = [], set()
    for item in declarations:
        if not isinstance(item, dict) or set(item) != {'path', 'title', 'media_type'}:
            raise ConfigError('artifact requires path, title and media_type')
        if any(not isinstance(item[key], str) or not item[key] for key in item):
            raise ConfigError('artifact metadata must contain nonempty strings')
        name = Path(item['path'])
        if name.is_absolute() or '..' in name.parts or name.as_posix() in names:
            raise ConfigError('artifact paths must be unique relative paths')
        path = directory / name
        if not path.resolve().is_relative_to(directory.resolve()) or not path.is_file():
            raise ConfigError('artifact is missing or escapes output directory')
        if any(part.is_symlink() for part in [path, *path.parents] if part.is_relative_to(directory)):
            raise ConfigError('artifact symlinks are not supported')
        if max_bytes is not None and path.stat().st_size > max_bytes:
            raise ConfigError('artifact exceeds requested byte limit')
        names.add(name.as_posix())
        with path.open('rb') as stream:
            content = stream.read() if max_bytes is None else stream.read(max_bytes+1)
        if max_bytes is not None and len(content) > max_bytes:
            raise ConfigError('artifact exceeds requested byte limit')
        output.append(dict(item, size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest()))
    return output


def run_report(root, item, inputs, values=None, assignments=(), timeout=30, *, web_run_id=None):
    from opsfeast.recipe_install import execution_snapshot, fingerprint
    from opsfeast.staged_execution import PythonStage, stages
    from opsfeast import read_yaml
    from contextlib import nullcontext
    with execution_snapshot(root, Path(item['directory'])) as directory:
        if read_yaml(directory/'recipe.yaml')!=item['descriptor']:
            raise ConfigError('report recipe changed after selection')
        stage = PythonStage.start(root, item, [], trigger='report', web_run_id=web_run_id) if stages(item['descriptor']) else None
        with stage if stage else nullcontext():
            if stage:
                if fingerprint(directory) != stage.state['fingerprint']:
                    raise ConfigError('Pinned report differs from the claimed execution')
                stage.progress(None, 'Generating offline report')
            report, path = _run_report(root,item,inputs,values,assignments,timeout,code_directory=directory)
            if stage:
                from observation_runs import publication_lock
                with publication_lock(root):
                    stage.result(None, report, path)
                    state = stage.finish([report], 0 if report['status'] == 'success' else 1)
                    report.update(execution_id=stage.id, execution_status=state['status'], river=state['river'])
                    write_json(path, report)
            return report, path


def _run_report(root, item, inputs, values=None, assignments=(), timeout=30, *, code_directory=None):
    directory = code_directory or Path(item['directory'])
    config = configuration(root)
    info = config.recipe_location(item['reference'], config.root / 'hosts.yaml', cli=True)
    if not info['enabled']:
        raise ConfigError('report source is disabled')
    metadata = item['descriptor']
    from opsfeast.recipe_execution import normalize as execution_policy
    policy = execution_policy(config.default_recipes.get(item['reference'], {}).get('execution'))
    if policy['via'] != 'login' or policy['user'] is not None:
        raise ConfigError('offline reports do not support target-account execution')
    validate(directory, metadata, identity_directory=Path(item['directory']))
    effective = prepare_vars(metadata, info['vars'], {}, cli_variables(metadata, values, assignments))
    documents, sources = [], []
    for path in inputs:
        path = path.expanduser().resolve(strict=True)
        content = path.read_bytes()
        document = parse_json_object(content)
        documents.append(document)
        sources.append({'name': path.name, 'sha256': hashlib.sha256(content).hexdigest()})
    from retention_store import Reader
    reader = Reader(config.root)
    run_id = uuid4().hex
    destination = safe_directory(config.root, 'reports/' + run_id, create=True)
    artifacts = safe_directory(config.root, 'reports/' + run_id + '/artifacts', create=True)
    report = {'report_contract': VERSION, 'run_id': run_id, 'host_id': None,
              'started_at': now(), 'completed_at': None, 'status': 'failed', 'reason_code': 'execution_failed',
              'message': 'Report execution failed.', 'data': {}, 'artifacts': [], 'sources': sources,
              'schema_version': metadata['output']['schema_version'], 'evidence_kind': 'local-report',
              'recipe': {'id': metadata['id'], 'version': metadata['version'], 'reference': item['reference'],
                         'source_name': item['source'], 'variable_names': sorted(effective),
                         'descriptor_sha256': hashlib.sha256((directory / 'recipe.yaml').read_bytes()).hexdigest(),
                         'bundle_sha256': bundle_digest(directory)},
              'runtime': {'python': sys.version.split()[0], 'interpreter': sys.executable},
              'execution_errors': [], 'retention': {'status': 'skipped', 'reason_code': 'report-not-inventory'}}
    stage = 'implementation_loading'
    try:
        # Same lock as host recipe loading: runpy alters process import state.
        from recipe_runner import _implementation_lock
        with _implementation_lock:
            selected = runpy.run_path(str(directory / metadata['runner']['entrypoint']))
        if selected.get('VERSION') != metadata['version'] or not callable(selected.get('execute')):
            raise ConfigError('report runtime VERSION or execute differs from contract')
        stage = 'execution'
        groups = {key: tuple(group['hosts']) for key, group in config.groups.items()}
        result = selected['execute'](context=ReportContext(effective, documents, artifacts, reader, groups), timeout=timeout)
        stage = 'result_validation'
        if not isinstance(result, dict) or not {'status', 'reason_code', 'message', 'data', 'artifacts'} <= set(result) or set(result) - {'status', 'reason_code', 'message', 'data', 'artifacts', 'assessment'}:
            raise ConfigError('report result requires common result fields plus artifacts')
        declared = validate_artifacts(artifacts, result['artifacts'])
        validated = validate_result({key: value for key, value in result.items() if key != 'artifacts'})
        report.update(validated, artifacts=declared)
    except (Exception, SystemExit) as exc:
        report['reason_code'] = 'invalid_result' if stage == 'result_validation' else 'execution_failed'
        report['execution_errors'].append({'stage': stage, 'type': type(exc).__name__})
    report['retention_sources'] = reader.sources
    report['completed_at'] = now()
    safe_directory(config.root, destination.relative_to(config.root))
    safe_directory(config.root, artifacts.relative_to(config.root))
    path = destination / 'result.json'
    write_json(path, report)
    return report, path


def _result_files(root):
    for relative, pattern in (('observations', '*.json'), ('reports', '*/result.json')):
        base = safe_directory(root, relative)
        if not base.exists():
            continue
        for path in sorted(base.glob(pattern)):
            yield path.relative_to(root).as_posix(), path


def _result_key(identifier):
    return hashlib.sha256(identifier.encode('utf-8')).hexdigest()


def _short_result_ids(identifiers):
    ordered = sorted((_result_key(identifier), identifier) for identifier in identifiers)
    short = {}
    for index, (key, identifier) in enumerate(ordered):
        neighbors = [ordered[i][0] for i in (index - 1, index + 1) if 0 <= i < len(ordered)]
        length = 8
        while any(other.startswith(key[:length]) for other in neighbors):
            length += 1
            if length > len(key):
                raise ConfigError('result ID digest collision; use full storage-relative IDs')
        short[identifier] = key[:length]
    return short


def result_short_ids(root):
    """Map saved paths to the same collision-aware IDs used by results list."""
    files=list(_result_files(root))
    identifiers=_short_result_ids(identifier for identifier,_ in files)
    return {str(path.resolve()):identifiers[identifier] for identifier,path in files if not path.is_symlink()}


def routine_collection_user(raw):
    """Summarize only one verified routine actor; mixed/unknown scopes stay unknown."""
    rows=raw.get('routine_evidence')
    if rows is None:
        children=raw.get('children',[])
        if not isinstance(children,list) or any(not isinstance(c,dict) or not isinstance(c.get('routine_evidence'),list) for c in children):return None
        rows=[row for child in children for row in child['routine_evidence']]
    if not isinstance(rows,list):return None
    actors=set()
    for row in rows:
        if not isinstance(row,dict):return None
        if row.get('status') in ('skipped','unsupported'):continue
        if row.get('status') not in ('success','partial'):return None
        actor=row.get('actor')
        if not isinstance(actor,dict):return None
        name,uid,mode=actor.get('username'),actor.get('effective_uid'),actor.get('mode')
        if (not isinstance(name,str) or not name.strip() or any(ord(c)<32 or ord(c)==127 for c in name)
                or type(uid) is not int or uid<0 or mode not in ('root','user') or (mode=='root')!=(uid==0)
                or row.get('required_permission') not in ('login','root') or row['required_permission']=='root' and uid!=0):return None
        actors.add((name,uid))
    return next(iter(actors))[0] if len(actors)==1 else None


def collection_user(raw):
    """Return only a supported, observed collection actor; never guess from login."""
    if isinstance(raw,dict) and isinstance(raw.get('recipe'),dict) and (raw['recipe'].get('runner_contract')=='python-routines' or raw['recipe'].get('id')=='recipe-meal'):
        return routine_collection_user(raw)
    if isinstance(raw, dict) and raw.get('execution_identity'):
        from opsfeast.recipe_execution import validate_evidence
        try:
            evidence = validate_evidence(raw['execution_identity'])
            if evidence['verified']:
                return evidence['actual']['username']
        except ConfigError:
            return None
    if not isinstance(raw, dict) or not isinstance(raw.get('recipe'), dict) or raw['recipe'].get('id') != 'inventory-system':
        return None
    access = raw.get('access')
    observations = raw.get('observations')
    if not isinstance(access, dict) or not isinstance(observations, dict):
        return None
    attempted = {'success', 'unavailable', 'unsupported', 'permission_denied',
                 'timeout', 'command_failed', 'parsing_failed'}
    if not any(isinstance(item, dict) and isinstance(item.get('status'), str)
               and item['status'] in attempted for item in observations.values()):
        return None
    actor = access.get('actual_identity')
    mode = access.get('mode')
    if not isinstance(actor, dict) or mode not in ('root', 'user', 'fallback_user'):
        return None
    name, uid = actor.get('username'), actor.get('effective_uid')
    if (not isinstance(name, str) or not name.strip() or any(ord(c) < 32 or ord(c) == 127 for c in name)
            or type(uid) is not int or uid < 0 or (mode == 'root') != (uid == 0)):
        return None
    return name


def _plate_wrapper_members(raw, scope):
    children = raw.get('children')
    if (not children or not isinstance(children, list) or raw.get('execution_errors')
            or raw.get('cleanup_error') or raw.get('operation_intent_id')
            or raw.get('cleanup_verified') is False or raw.get('restoration_verified') is False):
        return set()
    for role in ('retention', 'content_update', 'reference_ips_update'):
        receipt = raw.get(role) or {}
        if not isinstance(receipt, dict) or receipt.get('status') in ('failed', 'partial'):
            return set()
    members = set()
    for child in children:
        if not isinstance(child, dict) or not isinstance(child.get('recipe'), dict):
            return set()
        identity = (child.get('recipe', {}).get('reference'), child.get('source_observation_id'), child.get('status'))
        if any(not isinstance(value, str) or not value for value in identity):
            return set()
        members.add((*scope, *identity))
    states = {member[-1] for member in members}
    expected = ('success' if states == {'success'} else
                'partial' if states.intersection(('success', 'partial')) else 'failed')
    return members if len(members) == len(children) and raw['status'] == expected else set()


def results(root, recipe=None, host=None, status=None, *, kind=None, collapse_successful_wrappers=False,
            plate_batch_ids=()):
    if kind not in (None,'operation','report'):
        raise ConfigError('result kind must be operation or report')
    records, errors = [], []
    wrappers, member_keys = {}, set()
    plate_wrappers, plate_members = {}, set()
    files = list(_result_files(root))
    short_ids = _short_result_ids(identifier for identifier, path in files)
    for identifier, path in files:
        stored_kind='operation' if identifier.startswith('observations/') else 'report'
        if kind is not None and stored_kind!=kind:
            continue
        try:
            safe_directory(root, path.parent.relative_to(root))
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise ConfigError('result escapes storage root')
            raw = json_object(path)
            if kind is not None:
                check_result_kind(path,raw,kind)
            validate_saved_metadata(raw)
            meta = raw.get('recipe', {})
            if not isinstance(meta, dict) or raw.get('status') not in ('success', 'partial', 'failed', 'skipped', 'unsupported'):
                raise ConfigError('unrecognized result envelope')
            row = {'result_id': identifier, 'short_id': short_ids[identifier],
                   'observation_run_id': raw.get('observation_run_id'),
                   'recipe_id': meta.get('id'), 'recipe_version': meta.get('version'),
                   'recipe_reference': meta.get('reference'), 'recipe_source': meta.get('source_name'),
                   'host_id': raw.get('host_id'), 'status': raw['status'],
                   **({'assessment':raw['assessment']} if 'assessment' in raw else {}),
                   **({'execution_identity':raw['execution_identity']} if 'execution_identity' in raw else {}), 'reason_code': raw.get('reason_code'),
                   'started_at': raw.get('started_at'), 'completed_at': raw.get('completed_at', raw.get('finished_at')),
                   'identity_quality': raw.get('identity', {}).get('quality') if isinstance(raw.get('identity'), dict) else None,
                   'collection_user': collection_user(raw),
                   'identity_warnings': raw.get('identity', {}).get('warnings', []) if isinstance(raw.get('identity'), dict) else [],
                   'content_update': raw.get('content_update'), 'retention': raw.get('retention'), 'kind': 'report' if 'report_contract' in raw else 'operation'}
            if recipe and row['recipe_id'] != recipe or host and row['host_id'] != host or status and row['status'] != status:
                continue
            if stored_kind == 'operation' and row['observation_run_id'] in plate_batch_ids:
                scope = (row['observation_run_id'], raw.get('meal_run_id'), row['host_id'])
                if all(isinstance(value, str) and value for value in scope):
                    if row['recipe_id'] == 'recipe-meal':
                        members = _plate_wrapper_members(raw, scope)
                        if members:
                            plate_wrappers[identifier] = members
                    elif isinstance(raw.get('source_observation_id'), str):
                        plate_members.add((*scope, row['recipe_reference'], raw['source_observation_id'], row['status']))
            if collapse_successful_wrappers and stored_kind == 'operation' and raw['status'] == 'success':
                run_id, meal_id = raw.get('observation_run_id'), raw.get('meal_run_id')
                scope = (run_id, meal_id, row['host_id'], row['recipe_reference'])
                if all(isinstance(value, str) and value for value in scope):
                    children = raw.get('children')
                    if meta.get('id') != 'recipe-meal':
                        source_id = raw.get('source_observation_id')
                        if isinstance(source_id, str) and source_id:
                            member_keys.add((*scope, source_id))
                    elif isinstance(children, list) and len(children) == 1 and isinstance(children[0], dict):
                        child = children[0]
                        child_recipe = child.get('recipe') or {}
                        source_id = child.get('source_observation_id')
                        receipts = [raw.get(key) or {} for key in
                                    ('retention', 'content_update', 'reference_ips_update')]
                        if (isinstance(source_id, str) and source_id and child.get('status') == 'success'
                                and isinstance(child_recipe, dict)
                                and child_recipe.get('reference') == row['recipe_reference']
                                and not raw.get('execution_errors') and not raw.get('cleanup_error')
                                and all(isinstance(receipt, dict) and receipt.get('status') not in ('failed', 'partial')
                                        for receipt in receipts)):
                            wrappers[identifier] = (*scope, source_id)
            records.append(row)
        except (ConfigError, OSError, ValueError, TypeError):
            errors.append({'result_id': identifier, 'short_id': short_ids[identifier],
                           'reason_code': 'invalid-result-file'})
    if wrappers:
        records = [row for row in records if wrappers.get(row['result_id']) not in member_keys]
    if plate_wrappers:
        redundant = {identifier for identifier, members in plate_wrappers.items() if members <= plate_members}
        records = [row for row in records if row['result_id'] not in redundant]
    records.sort(key=lambda row: (str(row['started_at'] or ''), row['result_id']), reverse=True)
    return {'results_version': VERSION, 'status': 'partial' if errors else 'success', 'results': records, 'errors': errors}


def result_path(root, identifier):
    if re.fullmatch(r'[0-9a-f]{8,64}', identifier):
        matches = [name for name, path in _result_files(root) if _result_key(name).startswith(identifier)]
        if not matches:
            raise ConfigError('unknown short result ID')
        if len(matches) != 1:
            raise ConfigError('ambiguous short result ID; use a longer prefix or full result ID')
        identifier = matches[0]
    relative = Path(identifier)
    if relative.is_absolute() or '..' in relative.parts or not relative.parts or relative.parts[0] not in ('observations', 'reports'):
        raise ConfigError('result ID must be relative to observations/ or reports/')
    path = root / relative
    if not ((len(relative.parts) == 2 and relative.parts[0] == 'observations' and path.suffix == '.json') or
            (len(relative.parts) == 3 and relative.parts[0] == 'reports' and relative.parts[-1] == 'result.json')):
        raise ConfigError('result ID must identify a raw observation or report result.json')
    safe_directory(root, relative.parent)
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
        raise ConfigError('result file is missing or escapes management root')
    return path


def check_result_kind(path, document, kind):
    if kind not in ('operation','report'):
        raise ConfigError('result kind must be operation or report')
    is_report=path.name=='result.json' and path.parent.parent.name=='reports' and document.get('report_contract')==VERSION
    is_host=path.parent.name=='observations' and 'report_contract' not in document
    if kind=='operation' and not is_host:
        raise ConfigError('Offline report results use recipes results; host results use observation result RESULT_ID')
    if kind=='report' and not is_report:
        raise ConfigError('Host results use observation result RESULT_ID; recipes results accepts offline reports only')


def show_result(root, identifier, *, kind=None):
    path = result_path(root, identifier)
    document = json_object(path)
    if kind is not None:
        check_result_kind(path,document,kind)
    if not isinstance(document.get('recipe'), dict) or document.get('status') not in ('success', 'partial', 'failed', 'skipped', 'unsupported'):
        raise ConfigError('unrecognized result envelope')
    validate_saved_metadata(document)
    return document


def show_artifact(root, identifier, name, *, max_bytes=None):
    path = result_path(root, identifier)
    report = json_object(path)
    if report.get('report_contract') != VERSION or path.parent.parent != root / 'reports':
        raise ConfigError('artifact selection requires a report result ID')
    declared = [item for item in report.get('artifacts', []) if isinstance(item, dict) and item.get('path') == name]
    if len(declared) != 1:
        raise ConfigError('artifact not declared by report')
    info = declared[0]
    checked = validate_artifacts(path.parent / 'artifacts', [{key: info[key] for key in ('path', 'title', 'media_type')}], max_bytes=max_bytes)[0]
    if checked['sha256'] != info.get('sha256') or checked['size_bytes'] != info.get('size_bytes'):
        raise ConfigError('artifact content changed after generation')
    return {**checked, 'relative_path': checked['path'], 'path': str((path.parent / 'artifacts' / name).resolve())}


def validate_saved_metadata(document):
    if 'assessment' in document:
        from opsfeast.recipe_assessment import validate
        validate(document['assessment'])
    if 'execution_identity' in document:
        from opsfeast.recipe_execution import validate_evidence
        validate_evidence(document['execution_identity'])
