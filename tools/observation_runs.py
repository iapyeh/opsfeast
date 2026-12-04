"""Observation execution runs 0.1.0, durably journaled with consumer events.

A run is anchored in its first target's annual retention archive. The anchor is
storage routing only; membership is the explicit targets list, never a time window.
"""
import copy
from contextlib import contextmanager
import json
import os
import shlex
from uuid import uuid4
from opsfeast import ConfigError
from recipe_contract import validate_activity_summary
from retention_store import archives, archive_path, canonical, database, locked, now, settings

VERSION = '0.1.0'


@contextmanager
def publication_lock(root, *, deleting=False):
    """Prevent deletion between collection completion and final receipt writes."""
    import fcntl
    from retention_store import checked
    path = checked(root, '.observation-publication.lock')
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB if deleting else fcntl.LOCK_SH)
        except BlockingIOError:
            raise ConfigError('activity_execution_in_progress') from None
        yield


def delete_saved(root, run, *, worker_exited=False):
    """Under the archive lock, remove batch metadata and queue its tombstone."""
    from retention_consumers import enqueue
    if run['status'] == 'running' and not worker_exited:
        raise ConfigError('activity_execution_in_progress')
    with database(path_for(root, run), True) as connection:
        if connection.execute("SELECT 1 FROM sqlite_master WHERE name='observation_run_executions'").fetchone():
            connection.execute('DELETE FROM observation_run_executions WHERE run_id=?', (run['run_id'],))
        connection.execute('DELETE FROM observation_runs WHERE run_id=?', (run['run_id'],))
        enqueue(connection, {'kind': 'run', 'record_id': run['run_id'], 'namespace': run['namespace'],
            'host_id': run['anchor_host'], 'recipe_reference': run['recipe_reference'], 'observed_at': run['started_at'],
            'retention_definition': {'contract': 'observation-run', 'version': VERSION}}, 'deleted')


def validate_selection(selection):
    if selection is None:
        return
    if not isinstance(selection,dict) or set(selection) != {'kind','all','selectors','exclude'}:
        raise ConfigError('invalid run target selection')
    if selection['kind'] not in ('cli','scheduled') or type(selection['all']) is not bool:
        raise ConfigError('invalid run selection kind')
    if not isinstance(selection['selectors'],list) or not isinstance(selection['exclude'],list):
        raise ConfigError('invalid run selectors/exclusions')
    for item in selection['selectors']:
        if not isinstance(item,list) or len(item)!=2 or item[0] not in ('host','group') or not isinstance(item[1],str) or not item[1]:
            raise ConfigError('invalid run selector')
    if any(not isinstance(name,str) or not name for name in selection['exclude']):
        raise ConfigError('invalid run exclusion')
    if selection['all'] and selection['selectors'] or selection['exclude'] and not selection['all']:
        raise ConfigError('conflicting run selectors')
    if selection['kind']=='scheduled' and (selection['all'] or selection['exclude'] or any(kind!='host' for kind,_ in selection['selectors'])):
        raise ConfigError('scheduled selection records actual host IDs')
    if selection['kind']=='cli' and not selection['all'] and not selection['selectors']:
        raise ConfigError('run selection must name targets')


def selection_text(selection):
    if selection is None:
        return 'Not recorded'
    validate_selection(selection)
    if selection['kind']=='scheduled':
        return 'Scheduled hosts: ' + ', '.join(name for _,name in selection['selectors'])
    tokens=['--all'] if selection['all'] else []
    previous=None
    for kind,name in selection['selectors']:
        if kind!=previous:
            tokens.append('--'+kind)
        tokens.append(name)
        previous=kind
    if selection['exclude']:
        tokens += ['--exclude',*selection['exclude']]
    return shlex.join(tokens)


def validate_execution(execution, run):
    from observation_store import timestamp
    if not isinstance(execution,dict) or set(execution)!={'status','exit_code','completed_at','content_status'}:
        raise ConfigError('invalid execution receipt')
    if type(execution['exit_code']) is not int or execution['exit_code'] not in (0,1):
        raise ConfigError('invalid execution exit code')
    if execution['status'] != ('success' if execution['exit_code']==0 else 'failure') or execution['content_status'] not in ('success','failed','skipped'):
        raise ConfigError('invalid execution outcome')
    if run['completed_at'] is None or timestamp(execution['completed_at'])!=execution['completed_at'] or execution['completed_at']<run['completed_at']:
        raise ConfigError('invalid execution completion time')


def validate(run):
    from observation_store import uuid_text, timestamp
    try:
        fields = {'contract_version','run_id','namespace','anchor_host','recipe_reference','started_at',
                  'completed_at','status','trigger','targets'}
        if not isinstance(run, dict) or not fields.issubset(run) or set(run)-fields-{
                'selection','execution','web_run_id','worker_pid','interrupted_at'} or run['contract_version'] != VERSION:
            raise ConfigError('invalid observation run contract')
        validate_selection(run.get('selection'))
        if 'execution' in run:
            validate_execution(run['execution'],run)
        uuid_text(run['run_id'])
        if 'web_run_id' in run:
            uuid_text(run['web_run_id'])
        if timestamp(run['started_at']) != run['started_at'] or run['status'] not in ('running','success','partial','failed','interrupted'):
            raise ConfigError('invalid observation run time/status')
        if (run['status'] in ('running','interrupted')) != (run['completed_at'] is None):
            raise ConfigError('observation run completion disagrees with status')
        if (run['status']=='interrupted') != ('interrupted_at' in run):
            raise ConfigError('observation run interruption disagrees with status')
        if 'interrupted_at' in run and (timestamp(run['interrupted_at']) != run['interrupted_at']
                                       or run['interrupted_at'] < run['started_at']):
            raise ConfigError('invalid observation run interruption time')
        if 'worker_pid' in run and (type(run['worker_pid']) is not int or not 0 < run['worker_pid'] < 2**31):
            raise ConfigError('invalid observation run worker PID')
        if run['completed_at'] is not None and (timestamp(run['completed_at']) != run['completed_at'] or run['completed_at'] < run['started_at']):
            raise ConfigError('invalid observation run completion')
        for name in ('namespace','anchor_host','recipe_reference','trigger'):
            if not isinstance(run[name],str) or not run[name] or any(ord(c)<32 for c in run[name]):
                raise ConfigError('invalid observation run identity')
        targets = run['targets']
        if not isinstance(targets,list) or not targets or len({t['host_id'] for t in targets}) != len(targets):
            raise ConfigError('observation run needs distinct targets')
        if run['anchor_host'] != targets[0]['host_id']:
            raise ConfigError('observation run anchor disagrees with targets')
        target_fields = {'host_id','icon','jobs','requested_jobs','status','record_id','retention_status',
                         'reason_code','attention','baseline_record_ids','recipe_reference'}
        for target in targets:
            if not target_fields <= set(target) or set(target) - target_fields - {'assessment', 'execution_identity','children','activity_summary'} or not isinstance(target['host_id'],str) or not target['host_id']:
                raise ConfigError('invalid observation run target')
            if 'activity_summary' in target:
                validate_activity_summary(target['activity_summary'])
            if 'children' in target:
                if not isinstance(target['children'],list) or len(target['children'])>32:raise ConfigError('invalid child recipe receipts')
                for child in target['children']:
                    if not isinstance(child,dict) or set(child)-{'attention','activity_summary'}!={'recipe_reference','record_id','status','retention_status'} or any(not isinstance(child[k],str) or not child[k] for k in ('recipe_reference','status','retention_status')) or child['record_id'] is not None and not isinstance(child['record_id'],str):raise ConfigError('invalid child recipe receipt')
                    if 'activity_summary' in child:
                        validate_activity_summary(child['activity_summary'])
            if 'assessment' in target:
                from opsfeast.recipe_assessment import validate as validate_assessment
                validate_assessment(target['assessment'])
            if 'execution_identity' in target:
                from opsfeast.recipe_execution import validate_evidence
                validate_evidence(target['execution_identity'])
            if target['status'] not in ('pending','success','partial','failed','skipped') or not isinstance(target['jobs'],list) or not isinstance(target['requested_jobs'],list):
                raise ConfigError('invalid run target state')
            if run['status']!='running' and target['status']=='pending':
                raise ConfigError('completed run has a pending target')
            if target['record_id'] is not None:
                if not isinstance(target['record_id'],str) or not target['record_id']:
                    raise ConfigError('invalid retained record reference')
            if not isinstance(target['baseline_record_ids'],list):
                raise ConfigError('invalid baseline records')
            for identity in target['baseline_record_ids']:
                if not isinstance(identity,str) or not identity:
                    raise ConfigError('invalid baseline record reference')
        canonical(run)
        return run
    except (KeyError,TypeError,ValueError,AttributeError,RecursionError) as exc:
        raise ConfigError('invalid observation run contract') from exc


def path_for(root, run):
    return archive_path(root, {'host_id':run['anchor_host'],'observed_at':run['started_at']})


def _save(root, run):
    validate(run)
    run={key:value for key,value in run.items() if key!='execution'}
    with database(path_for(root,run), True) as connection:
        connection.execute('CREATE TABLE IF NOT EXISTS observation_runs (run_id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        existing = connection.execute('SELECT payload FROM observation_runs WHERE run_id=?',(run['run_id'],)).fetchone()
        if existing and json.loads(existing[0])['status'] != 'running':
            if json.loads(existing[0]) == run:
                return
            raise ConfigError('completed observation runs are immutable')
        connection.execute('INSERT OR REPLACE INTO observation_runs VALUES (?,?)',(run['run_id'],canonical(run)))
        from retention_consumers import enqueue
        enqueue(connection, {'kind':'run','record_id':run['run_id'],'namespace':run['namespace'],
            'host_id':run['anchor_host'],'recipe_reference':run['recipe_reference'],'observed_at':run['started_at'],
            'retention_definition':{'contract':'observation-run','version':VERSION}}, 'updated')


def list_runs(root):
    result=[]
    namespace = settings(root)
    if namespace is None:
        return []
    for path in archives(root):
        with database(path) as connection:
            if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='observation_runs'").fetchone():
                continue
            for (payload,) in connection.execute('SELECT payload FROM observation_runs'):
                run=validate(json.loads(payload))
                if run['namespace'] != namespace['namespace'] or path_for(root,run) != path:
                    raise ConfigError('observation run storage disagrees with identity')
                if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='observation_run_executions'").fetchone():
                    execution=connection.execute('SELECT payload FROM observation_run_executions WHERE run_id=? ORDER BY sequence DESC LIMIT 1',(run['run_id'],)).fetchone()
                    if execution:
                        run['execution']=json.loads(execution[0])
                        validate_execution(run['execution'],run)
                result.append(run)
    if len({r['run_id'] for r in result}) != len(result):
        raise ConfigError('duplicate observation run ID')
    return sorted(result,key=lambda r:(r['started_at'],r['run_id']))


def show(root, run_id):
    from observation_store import uuid_text
    uuid_text(run_id)
    run=next((r for r in list_runs(root) if r['run_id']==run_id),None)
    if run is None:
        raise ConfigError('observation run not found')
    return run


def start(root, targets, reference, *, trigger='manual', selection=None, web_run_id=None):
    validate_selection(selection)
    if not isinstance(targets,list) or not targets:
        raise ConfigError('observation run needs targets')
    config=settings(root)
    if config is None:
        raise ConfigError('observation runs require initialized retention')
    run={'contract_version':VERSION,'run_id':str(uuid4()),'namespace':config['namespace'],
         'anchor_host':targets[0]['host_id'],'recipe_reference':reference,'started_at':now(),
         'completed_at':None,'status':'running','trigger':trigger,'targets':[],
         'selection':copy.deepcopy(selection),'worker_pid':os.getpid()}
    if web_run_id is not None:
        run['web_run_id'] = web_run_id
    for target in targets:
        run['targets'].append({'host_id':target['host_id'],'icon':target.get('icon',''),
            'jobs':copy.deepcopy(target.get('jobs',[])), 'requested_jobs':copy.deepcopy(target.get('jobs',[])),
            'recipe_reference':target.get('recipe_reference',reference), 'status':'pending','record_id':None,
            'retention_status':'pending','reason_code':None,'attention':None,'baseline_record_ids':[]})
    with locked(root):
        _save(root,run)
    return run['run_id']


def attention_context(root, record, *, records=None):
    """Read as-of baselines; callers may supply already queried, copied records."""
    from inventory_jobs import latest_groups
    from retention_store import query
    candidates=query(root,hosts=[record['host_id']],kind='observation')['records'] if records is None else records
    scoped=[r for r in candidates if r['kind']=='observation' and r['host_id']==record['host_id']
            and r['observed_at']<=record['observed_at'] and r['origin']['namespace']==record['origin']['namespace']]
    if (record.get('retention_definition') or {}).get('contract')=='inventory-routine-observations':
        scoped=[r for r in scoped if (r.get('retention_definition') or {}).get('contract')=='inventory-routine-observations']
    else:
        scoped=[r for r in scoped if r['recipe_id']==record['recipe_id'] and r['recipe_reference']==record['recipe_reference']]
    context=copy.deepcopy(record)
    if 'groups' in record['data']:
        context['data']['groups']=latest_groups(scoped)
    return context, sorted({g['source_record_id'] for g in context['data'].get('groups',[]) if 'source_record_id' in g})


def record_result(root, run_id, host, result):
    from retention_store import query
    from inventory_attention import evaluate
    with locked(root):
        run=show(root,run_id)
        target=next((t for t in run['targets'] if t['host_id']==host),None)
        if target is None or target['status'] != 'pending':
            raise ConfigError('observation run target is missing or already completed')
        status=result.get('status','failed')
        target['status']=status if status in ('success','partial','failed','skipped') else 'failed'
        target['reason_code']=result.get('reason_code') or result.get('error_type')
        for field in ('assessment','execution_identity','activity_summary'):
            if field in result:
                target[field]=copy.deepcopy(result[field])
        receipt=result.get('retention',{})
        target['retention_status']=receipt.get('status','not_stored')
        target['record_id']=receipt.get('record_id')
        children = result.get('children') or []
        needs_retention = target['record_id'] or any(c.get('retention', {}).get('record_id') for c in children)
        retained_records = query(root, hosts=[host])['records'] if needs_retention else []
        by_id = {}
        for observation in retained_records:
            by_id.setdefault(observation['record_id'], observation)

        def retained(record_id):
            if record_id not in by_id:
                raise ConfigError('retention record not found')
            return by_id[record_id]

        if 'attention_policy' in result:
            target['attention'] = evaluate({'data':{}},result['attention_policy'])
        if children:
            target['children'] = [
                {'recipe_reference': child['recipe']['reference'], 'record_id': child.get('retention', {}).get('record_id'),
                 'status': child['status'], 'retention_status': child.get('retention', {}).get('status', 'not_stored'),
                 **({'activity_summary': child['activity_summary']} if 'activity_summary' in child else {})}
                for child in children
            ]
            target['jobs']=[{'id':g['id'],'title':g['title'],'status':g['status']} for g in result.get('groups',[])]
            observations = []
            for child in target['children']:
                if child['record_id']:
                    observation=retained(child['record_id'])
                    observations.append(observation)
                    policy=observation['data'].get('attention_policy')
                    if policy:
                        context,_=attention_context(root,observation,records=retained_records)
                        child['attention']=evaluate(context,policy)
            if observations:
                observation=max(observations,key=lambda r:r['observed_at']);context,baselines=attention_context(root,observation,records=retained_records)
                target['baseline_record_ids']=baselines
                target['attention']=evaluate(context,result['attention_policy']) if 'attention_policy' in result else None
        if target['record_id']:
            observation=retained(target['record_id'])
            context, baselines=attention_context(root,observation,records=retained_records)
            target['baseline_record_ids']=baselines
            target['recipe_reference']=observation['recipe_reference']
            if (observation.get('retention_definition') or {}).get('contract') in ('inventory-job-observations','inventory-observations','inventory-routine-observations'):
                target['attention']=evaluate(context,result.get('attention_policy',{}))
            target['jobs']=[{'id':g['id'],'title':g['title'],'status':g['status']} for g in observation['data'].get('groups',[])]
        _save(root,run)


def finish(root, run_id):
    with locked(root):
        run=show(root,run_id)
        if run['status'] != 'running':
            return run
        for target in run['targets']:
            if target['status']=='pending':
                target.update(status='failed',reason_code='execution_did_not_complete',retention_status='not_stored')
        states=[t['status'] for t in run['targets']]
        run['status']='success' if all(s in ('success','skipped') for s in states) else 'partial' if any(s in ('success','partial') for s in states) else 'failed'
        run['completed_at']=now()
        _save(root,run)
    return run


def mark_interrupted(root, run):
    """Record a human-confirmed interruption under the caller's archive lock."""
    if run['status'] != 'running':
        raise ConfigError('observation run is already terminal')
    run = copy.deepcopy(run)
    for target in run['targets']:
        if target['status'] == 'pending':
            target.update(status='failed', reason_code='execution_marked_interrupted', retention_status='not_stored')
    run.update(status='interrupted', interrupted_at=now())
    _save(root, run)
    return run


def record_execution(root, run_id, exit_code, content_status):
    """Append command outcome separately from immutable collection/Attention data.

    A failed final publication may append one success-to-failure correction.
    Later consumer retries never change the recorded command outcome.
    """
    with locked(root):
        run=show(root,run_id)
        execution={'status':'success' if exit_code==0 else 'failure','exit_code':exit_code,
                   'completed_at':now(),'content_status':content_status}
        validate_execution(execution,run)
        previous=run.get('execution')
        if previous:
            if previous['exit_code']==exit_code and previous['content_status']==content_status:
                return previous
            if not (previous['exit_code']==0 and exit_code==1 and content_status=='failed'):
                raise ConfigError('recorded execution outcome cannot be rewritten')
        with database(path_for(root,run),True) as connection:
            connection.execute('CREATE TABLE IF NOT EXISTS observation_run_executions (sequence INTEGER PRIMARY KEY, run_id TEXT NOT NULL, payload TEXT NOT NULL)')
            connection.execute('INSERT INTO observation_run_executions (run_id,payload) VALUES (?,?)',(run_id,canonical(execution)))
            from retention_consumers import enqueue
            enqueue(connection,{'kind':'run','record_id':run_id,'namespace':run['namespace'],
                'host_id':run['anchor_host'],'recipe_reference':run['recipe_reference'],'observed_at':run['started_at'],
                'retention_definition':{'contract':'observation-run','version':VERSION}},'updated')
        return execution


def publish_execution(root, run_id, exit_code, content):
    """Record the command result, publish it, and preserve publication failures."""
    from retention_store import refresh_content
    if content['status']=='failed':
        exit_code=1
    record_execution(root,run_id,exit_code,content['status'])
    published=refresh_content(root)
    if published['status']=='failed':
        record_execution(root,run_id,1,'failed')
        return 1,published
    return exit_code, content if content['status']=='failed' else published
