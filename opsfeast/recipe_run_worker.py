"""One confirmed invocation in an owned process; uses the shared CLI executor."""
import json
import os
from pathlib import Path
import sys
from contextlib import ExitStack

from . import ConfigError
from .recipe_runs import prepare_pair


def main():
    from retention_store import defer_web_publication
    spec = json.loads(sys.stdin.buffer.read(131073))
    root = Path(spec['root']).resolve(strict=True)
    with ExitStack() as scopes:
        if spec.get('defer_publication'):
            scopes.enter_context(defer_web_publication(root, spec['web_run_id']))
        if spec.get('host') and (trace := spec.get('command_trace')):
            from .recipe_command_trace import plate_commands
            scopes.enter_context(plate_commands(trace['root'], spec['web_run_id'], trace['profile'],
                                                spec['host'], spec.get('reference'), trace.get('origin','')))
        return execute_worker(root, spec)


def execute_worker(root, spec):
    from recipe_cli import execute
    web_run_id = spec.get('web_run_id')
    if 'batch' in spec:
        from .recipe_worker_progress import stages
        from recipe_runner import progress,progress_line,reporting,save_receipt

        progress_fd = spec.get('progress_fd')
        if progress_fd is not None:
            os.set_inheritable(progress_fd, False)
        stage_labels = {item.key: item.label for item in stages(())}

        def stage(name):
            if progress_fd is not None:
                os.write(progress_fd, name.encode('ascii') + b'\n')
            label = f'Saving result {name[5:]}' if name.startswith('save:') else stage_labels[name]
            progress(label, record=False, announce=False)

        choices=[]
        for member in spec['batch']:
            pair,_=prepare_pair(root,member['reference'],spec['host'],member['vars'],member['inputs'],member.get('inventory_selection'))
            if pair['fingerprint']!=member['fingerprint']:raise ConfigError('recipe_preview_changed_review_again')
            choices.append({k:member[k] for k in ('reference','vars','inventory_selection') if k in member})
        from .routine_execution import run_host,update_children_content
        from observation_runs import start,record_result,finish,publish_execution,record_execution
        from retention_store import deferred_web_publication, refresh_content
        run_id=start(root,[{'host_id':spec['host']}],'feast/meal',
                     selection={'kind':'cli','all':False,'selectors':[['host',spec['host']]],'exclude':[]},
                     web_run_id=web_run_id)
        result=None
        try:
            with reporting(True,'routine meal',host=spec['host']):
                result=run_host(root,spec['host'],choices,timeout=spec['timeout'],observation_run_id=run_id,stage=stage)
            stage('close')
            record_result(root,run_id,spec['host'],result)
        finally:finish(root,run_id)
        stage('receipt' if spec.get('defer_publication') else 'publish')
        if result['content_update']['status'] == 'failed':
            content = result['content_update']
            code = 1
            progress_line('Publication skipped because Retention projections could not be rebuilt')
            record_execution(root, run_id, code, content['status'])
        elif (content := deferred_web_publication(root)) is not None:
            code = 0 if result['status'] == 'success' else 1
            record_execution(root, run_id, code, content['status'])
        else:
            content = refresh_content(root)
            code = 0 if result['status']=='success' and content['status']!='failed' else 1
            code, content = publish_execution(root,run_id,code,content)
        result['content_update']=content
        update_children_content(root,result,content);save_receipt(Path(result['result_path']),result)
        print(json.dumps({k:result[k] for k in ('status','reason_code','result_path','children','meal_run_id','retention','content_update','observation_run_id')}))
        return code
    pair, inputs = prepare_pair(root, spec['reference'], spec['host'], spec['vars'], spec['inputs'], spec.get('inventory_selection'))
    if pair['fingerprint'] != spec['fingerprint']:
        raise ConfigError('recipe_preview_changed_review_again')
    invocation = {'targets': [('host', spec['host'])] if spec['host'] is not None else [],
                  'all': False, 'exclude': [], 'threads': None, 'timeout': spec['timeout'],
                  'assignments': [], 'vars_file': None, 'inputs': inputs, 'verbose': True, 'quiet': False}
    return execute(root, {'recipe': spec['reference'], 'invocation': invocation},
                   json_output=True, variables=spec['vars'], inventory_selection=spec.get('inventory_selection'),
                   web_run_id=web_run_id)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({'status': 'failed', 'reason_code': 'recipe_worker_failure', 'error_type': type(exc).__name__}))
        raise SystemExit(1)
