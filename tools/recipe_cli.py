"""Shared recipe discovery, execution and reusable report/job command surfaces."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
import re
import sys
from display_time import format_time, human_times

from opsfeast import ConfigError, resolve_root, positive_timeout
from recipe_catalog import catalog, choose, configuration
from recipe_inputs import json_object, cli_variables, prepare_vars
from recipe_reports import run_report, results, result_path, show_result, show_artifact, page, export_html
from recipe_packages import pack, unpack
import recipe_jobs
from console_output import human_output, table, vertical, prepare as prepare_console, print_report, host_label, display_icons, ConsoleDependencyError


def output(value):
    print(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False))


def environment(parser, checkout=False):
    choices = parser.add_mutually_exclusive_group()
    choices.add_argument('--root', type=Path)
    choices.add_argument('--profile')
    if checkout:
        choices.add_argument('--checkout-only', action='store_true', help='inspect bundled recipes without a Feast')


def invocation(parser):
    parser.allow_abbrev = False
    from recipe_runner import TargetAction, positive_threads
    parser.add_argument('recipe')
    parser.add_argument('--host', nargs='+', dest='targets', action=TargetAction)
    parser.add_argument('--group', nargs='+', dest='targets', action=TargetAction)
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--exclude', nargs='+')
    parser.add_argument('--threads', type=positive_threads, help='concurrent hosts; default min(8, logical CPU count), fallback 1')
    parser.add_argument('--timeout', type=positive_timeout, default=30)
    parser.add_argument('--var', action='append', default=[], dest='assignments')
    parser.add_argument('--vars-file', type=Path)
    parser.add_argument('--input', type=Path, action='append', default=[], help='explicit JSON report input; repeatable')
    progress = parser.add_mutually_exclusive_group()
    progress.add_argument('--verbose', action='store_true')
    progress.add_argument('--quiet', action='store_true')
    parser.add_argument('--json', action='store_true')


def validate_invocation(root, item, inv, *, variables=None):
    expected = {'targets', 'all', 'exclude', 'threads', 'timeout', 'assignments', 'vars_file', 'inputs', 'verbose', 'quiet'}
    if not isinstance(inv, dict) or set(inv) != expected:
        raise ConfigError('invocation fields do not match job contract')
    if any(type(inv[key]) is not bool for key in ('all', 'verbose', 'quiet')):
        raise ConfigError('invocation flags must be booleans')
    if type(inv['timeout']) not in (int, float) or not math.isfinite(inv['timeout']) or inv['timeout'] <= 0:
        raise ConfigError('invocation timeout must be positive and finite')
    if inv['threads'] is not None and (type(inv['threads']) is not int or inv['threads'] <= 0):
        raise ConfigError('invocation threads must be a positive integer')
    if not isinstance(inv['targets'], list) or any(not isinstance(t, (list, tuple)) or len(t) != 2 or t[0] not in ('host', 'group') or not isinstance(t[1], str) or not t[1] for t in inv['targets']):
        raise ConfigError('invocation targets must be host/group name pairs')
    if any(not isinstance(inv[key], list) or any(not isinstance(value, str) for value in inv[key]) for key in ('exclude', 'assignments', 'inputs')):
        raise ConfigError('invocation exclusion/input/assignment values must be string lists')
    if inv['vars_file'] is not None and not isinstance(inv['vars_file'], str):
        raise ConfigError('invocation vars_file must be a path string or null')
    if inv['verbose'] and inv['quiet']:
        raise ConfigError('--verbose and --quiet cannot be combined')
    if item['kind'] == 'report':
        if inv['targets'] or inv['all'] or inv['exclude'] or inv['threads']:
            raise ConfigError('offline report recipes do not accept host/group/all/exclude/threads')
        config = configuration(root)
        info = config.recipe_location(item['reference'], config.root / 'hosts.yaml', cli=True)
        values = json_object(Path(inv['vars_file'])) if inv['vars_file'] else variables
        prepare_vars(item['descriptor'], info['vars'], {}, cli_variables(item['descriptor'], values, inv['assignments']))
    else:
        if inv['inputs']:
            raise ConfigError('--input is for offline report recipes only')
        if not inv['targets'] and not inv['all']:
            raise ConfigError('operational recipes require --host, --group or --all')
        if inv['all'] and inv['targets'] or inv['exclude'] and not inv['all']:
            raise ConfigError('invalid all/target/exclusion combination')


def selected_meal(root, reference):
    from opsfeast.menu_preferences import OVERVIEW_MEAL, execution_preferences, is_overview, meal_catalog
    if is_overview(reference):
        reference=OVERVIEW_MEAL
    elif not (reference.startswith('bundle:') and '/' not in reference
              or re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',reference)):
        return None
    settings=execution_preferences(root)
    saved,_=settings
    catalog=meal_catalog(saved['sets'],saved['removed_bundle_meals'])
    if reference in saved['removed_bundle_meals']:
        raise ConfigError('unknown_meal_reference')
    meal=catalog.get(reference)
    return (meal,settings) if meal else None


def execute_meal(root, meal, settings, inv, *, json_output, variables, inventory_selection):
    from opsfeast.menu_preferences import OVERVIEW_MEAL, OVERVIEW_RECIPE, expand_at_root
    from opsfeast.staged_execution import stages
    from recipe_runner import preflight, select_hosts

    if inv['inputs']:
        raise ConfigError('Meal members use their configured inputs; --input selects a standalone report')
    values=json_object(Path(inv['vars_file'])) if inv['vars_file'] else variables
    if meal['id']==OVERVIEW_MEAL:
        parent=choose(root,OVERVIEW_RECIPE)
        parent_vars=cli_variables(parent['descriptor'],values,inv['assignments'])
        choices,_=expand_at_root(root,[{'reference':OVERVIEW_RECIPE,'vars':parent_vars,'inputs':[],
                                       'inventory_selection':inventory_selection}],[],settings=settings)
    else:
        if values or inv['assignments'] or inventory_selection is not None:
            raise ConfigError('Configure inputs and field scopes on individual meal members')
        choices,_=expand_at_root(root,[],[meal['id']],settings=settings)
    plan=[]
    for choice in choices:
        item=choose(root,choice['reference'])
        member_inv={**inv,'inputs':[],'vars_file':None,'assignments':[]}
        if item['kind']=='report':
            member_inv.update(targets=[],all=False,exclude=[],threads=None)
        validate_invocation(root,item,member_inv,variables=choice['vars'])
        if item['kind']!='report':
            declared=stages(item['descriptor'])
            if declared and declared[0]['executor']=='agent':
                raise ConfigError('Meal contains a Recipe that requires a separate Agent stage')
            explicit={name for kind,name in inv['targets'] if kind=='host'}
            excluded=[]
            try:
                hosts=select_hosts(root,inv['targets'],inv['all'],inv['exclude'],excluded)
            except ConfigError:
                if not excluded or any(entry['reason_code']!='host_disabled' for entry in excluded):
                    raise
                hosts=[]
            from opsfeast.recipe_targets import check_hosts
            check_hosts(item['descriptor'], hosts)
            for host in hosts:
                preflight(root,host,choice['reference'],choice['vars'],explicit_host=host in explicit)
        plan.append((choice,member_inv,item['kind']))
    if (inv['targets'] or inv['all']) and all(kind=='report' for _,_,kind in plan):
        raise ConfigError('A report-only meal does not accept host selectors')
    results=[]
    for choice,member_inv,_ in plan:
        reference=choice['reference']
        spec={'recipe':reference,'invocation':member_inv}
        if json_output:
            with redirect_stdout(StringIO()) as stream:
                code=execute(root,spec,json_output=True,variables=choice['vars'],
                             inventory_selection=choice.get('inventory_selection'),resolve_meals=False)
            report=json.loads(stream.getvalue())
        else:
            print(f"Recipe: {reference}",flush=True)
            code=execute(root,spec,json_output=False,variables=choice['vars'],
                         inventory_selection=choice.get('inventory_selection'),resolve_meals=False)
            report=None
        results.append({'reference':reference,'exit_code':code,'result':report})
    if json_output:
        output({'meal':meal['id'],'results':results})
    return int(any(result['exit_code'] for result in results))


def execute(root, spec, *, json_output=False, variables=None, inventory_selection=None, execution_id=None, web_run_id=None,
            resolve_meals=True):
    prepare_console(json_output)
    inv = spec['invocation']
    if variables is not None and inv['vars_file'] is not None:
        raise ConfigError('select input variables or vars_file, not both')
    reference=spec['recipe']
    selected=selected_meal(root,reference) if resolve_meals else None
    if selected:
        from opsfeast.menu_preferences import OVERVIEW_MEAL, OVERVIEW_RECIPE, expand_at_root, meal_catalog
        meal,settings=selected
        default=meal_catalog([])[OVERVIEW_MEAL]
        stock=meal['id']==OVERVIEW_MEAL and all(meal[key]==default[key] for key in ('recipes','meals','selections'))
        if stock:
            # Check Profile eligibility even when using the native grouped runner.
            expand_at_root(root,[{'reference':OVERVIEW_RECIPE,'vars':{},'inputs':[],
                                  'inventory_selection':inventory_selection}],[],settings=settings)
            reference=OVERVIEW_RECIPE
        else:
            if execution_id or web_run_id:
                raise ConfigError('A composed meal cannot attach to a single Recipe execution stage')
            return execute_meal(root,meal,settings,inv,json_output=json_output,variables=variables,
                                inventory_selection=inventory_selection)
    item = choose(root, reference)
    if not item['runnable']:
        raise ConfigError('selected recipe has invalid or unsupported execution contract')
    if inventory_selection is not None:
        from opsfeast.recipe_runs import inventory_selection as resolve_inventory_selection
        resolve_inventory_selection(item['descriptor'], Path(item['directory']), inventory_selection)
    validate_invocation(root, item, inv, variables=variables)
    if item['kind'] == 'report':
        if execution_id:
            raise ConfigError('Offline reports do not accept an execution ID')
        values = json_object(Path(inv['vars_file'])) if inv['vars_file'] else variables
        report, path = run_report(root, item, [Path(p) for p in inv['inputs']], values,
                                  inv['assignments'], inv['timeout'],
                                  **({'web_run_id': web_run_id} if web_run_id else {}))
        print_report({'status': report['status'], 'reason_code': report['reason_code'], 'message': report['message'],
                'result_id': path.relative_to(root).as_posix(), 'result_path': str(path),
                'data': report['data'], 'artifacts': report['artifacts'],
                **{key: report[key] for key in ('execution_id', 'execution_status', 'river') if key in report}}, json_output=json_output, kind='execution', recipe=item['reference'], allow_nan=False)
        return 0 if report['status'] == 'success' else 1
    if inv['inputs']:
        raise ConfigError('--input is for offline report recipes only')
    from recipe_runner import execute_hosts
    return execute_hosts(root, item['reference'], inv, json_output=json_output, cli_vars=variables, item=item, execution_id=execution_id,
                         **({'web_run_id': web_run_id} if web_run_id else {}),
                         **({'inventory_selection': inventory_selection} if inventory_selection is not None else {}))


def specification(args):
    return {'recipe': args.recipe, 'invocation': {
        'targets': args.targets or [], 'all': args.all, 'exclude': args.exclude or [], 'threads': args.threads,
        'timeout': args.timeout, 'assignments': args.assignments,
        'vars_file': str(args.vars_file.expanduser().resolve()) if args.vars_file else None,
        'inputs': [str(path.expanduser().resolve()) for path in args.input],
        'verbose': args.verbose, 'quiet': args.quiet}}


def execution_commands(commands):
    from recipe_runner import TargetAction

    execution = commands.add_parser('execution', help='start, record and inspect staged Recipe runs')
    actions = execution.add_subparsers(dest='action', required=True)
    begin = actions.add_parser('begin', help='create a river before the first Agent step')
    begin.add_argument('recipe')
    begin.add_argument('--host', nargs='+', dest='targets', action=TargetAction, metavar='HOST', required=True)
    environment(begin)
    for name in ('show', 'claim', 'progress', 'finish'):
        action = actions.add_parser(name)
        environment(action)
        action.add_argument('execution_id')
        if name != 'show':
            action.add_argument('stage_id')
        if name == 'progress':
            action.add_argument('--text', required=True)
            action.add_argument('--awaiting-human', action='store_true')
        if name == 'finish':
            action.add_argument('--status', required=True, choices=['success','partial','failed','cancelled','unknown'])
            action.add_argument('--output', type=Path)


def execution_action(root, args):
    from opsfeast.staged_execution import Executions, binding, stages
    store = Executions(root)
    if args.action == 'begin':
        from opsfeast.recipe_install import fingerprint
        from recipe_runner import select_hosts
        item = choose(root, args.recipe)
        plan = stages(item['descriptor'])
        if not item['runnable'] or not plan or plan[0]['executor'] != 'agent':
            raise ConfigError('Recipe does not begin with a supported Agent stage')
        hosts = select_hosts(root, args.targets)
        identity = binding(item['reference'], item['descriptor'], fingerprint(Path(item['directory'])), hosts)
        return store.begin(**identity, title=item['title'], stages=plan, trigger='agent')
    if args.action == 'claim':
        return store.claim(args.execution_id, args.stage_id, 'agent')
    if args.action == 'progress':
        store.progress(args.execution_id, args.stage_id, 'agent', args.text,
                       awaiting_human=args.awaiting_human)
    if args.action == 'finish':
        return store.finish(args.execution_id, args.stage_id, 'agent', args.status,
                            json_object(args.output) if args.output else {})
    return store.read(args.execution_id)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog='opsfeast.py recipes',
        description=('Discover reviewed recipes, run host operations or offline reports, and inspect saved results. '
                     'You can also package recipe files and save recipe invocations as reusable jobs with content fingerprints.'),
        epilog='Run a subcommand with --help to read its purpose, effects and examples.',
        allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    listing = commands.add_parser('list', help='discover available recipes and their declared capabilities',
        description=('List recipes from the bundle, selected profile and enabled registered sources. '
                     'Read metadata to discover purpose, inputs and declared compatibility; no recipe is executed '
                     'and no host is contacted. --html writes a catalog page.'),
        epilog='Example: opsfeast.py recipes list --checkout-only --json')
    environment(listing, checkout=True)
    listing.add_argument('--query')
    listing.add_argument('--kind', choices=('operation', 'report'))
    listing.add_argument('--json', action='store_true')
    listing.add_argument('--html', type=Path, help='save a basic escaped catalog page to a new file')
    show = commands.add_parser('show', help='inspect one recipe before deciding whether to run it',
        description=('Show the purpose, inputs, dependencies, verification evidence and retention consumers for one recipe. '
                     'This is static inspection: it does not run the recipe or verify host applicability.'),
        epilog='Example: opsfeast.py recipes show system/network/check/port --profile main --json')
    environment(show, checkout=True)
    show.add_argument('recipe')
    show.add_argument('--json', action='store_true')
    run = commands.add_parser('run', help='execute one host-operation recipe or offline report',
        description=('Run one selected recipe in a Feast and save its execution results.\n\n'
                     'Operational recipes execute on selected hosts through configured sessions.\n'
                     'They may change targets according to their reviewed implementation. Raw\n'
                     'results are saved; eligible declared data is retained and enabled consumers\n'
                     'are notified.\n\n'
                     'Offline report recipes read explicit JSON inputs or retained data on the\n'
                     'controller and save report results/artifacts without host collection.'),
        epilog=('Examples:\n'
                '  opsfeast.py recipes run system/network/check/port --host node --var port=443\n'
                '  opsfeast.py recipes run feast/report/retention-summary --profile main\n\n'
                'Review the recipe with recipes show first. Use check-access for connection and privilege diagnostics.\n'
                'See docs/cli.md for result and exit-code details.'),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    environment(run)
    invocation(run)
    run.add_argument('--execution-id', help='attach to the next Python stage of a saved execution')
    execution_commands(commands)
    result = commands.add_parser('results', help='browse offline report results without running recipes',
        description=('Read previously saved offline report results. list shows a filtered index, show emits the '
                     'original saved JSON, detail includes full metadata, and diagnose shows bounded failure evidence. '
                     'No recipe is rerun; --html writes a local HTML page for list/show.'),
        epilog='Example: opsfeast.py recipes results list --profile main --json. Host results: opsfeast.py observation result [RESULT_ID].')
    environment(result)
    result.add_argument('action', choices=('list', 'show', 'detail', 'diagnose'))
    result.add_argument('result_id', nargs='?')
    result.add_argument('--recipe-id')
    result.add_argument('--status', choices=('success', 'partial', 'failed', 'skipped', 'unsupported'))
    result.add_argument('--json', action='store_true')
    result.add_argument('--html', type=Path)
    result.add_argument('--limit',type=int,help='diagnose only: maximum problems shown, 1–50 (default 5)')
    artifact = commands.add_parser('artifact', help='retrieve a verified saved report artifact',
        description=('Read one declared artifact from a saved report result after checking its recorded integrity '
                     'and safe path. Print JSON metadata including the verified absolute file path; this does not regenerate or stream the artifact.'),
        epilog='Example: opsfeast.py recipes artifact RESULT_ID retention.html --profile main')
    environment(artifact)
    artifact.add_argument('result_id')
    artifact.add_argument('name')
    packaging = commands.add_parser('pack', help='package explicitly selected recipe files for review or sharing',
        description=('Create a recipe bundle archive with metadata and file digests from an explicit file allowlist. '
                     'This packages portable code/documentation; it does not execute, publish or transmit the recipe.'),
        epilog=('Example: opsfeast.py recipes pack :database/mysql/check/replication --profile main '
                '--file recipe.yaml --file main.py --file README.md --file LICENSE --output candidate.zip'))
    environment(packaging, checkout=True)
    packaging.add_argument('recipe')
    packaging.add_argument('--file', action='append', required=True)
    packaging.add_argument('--output', type=Path, required=True)
    candidate = commands.add_parser('unpack', help='validate and extract a recipe bundle into a review directory',
        description=('Validate a bundle manifest, file digests, paths and attribution, then extract it into a new '
                     'candidate directory for review. This does not register, install or execute the recipe.'),
        epilog='Example: opsfeast.py recipes unpack candidate.zip --destination reviewed-candidate')
    candidate.add_argument('archive', type=Path)
    candidate.add_argument('--destination', type=Path, required=True)
    jobs = commands.add_parser('jobs', help='save and reuse verified recipe invocations',
        description=('Manage named recipe invocations and their recorded recipe fingerprints in the selected Feast. '
                     'Saving a job does not execute it or create a schedule; jobs run explicitly executes it.'),
        epilog='Use jobs save, list, show or run with --help for that operation.')
    jobs_commands = jobs.add_subparsers(dest='action', required=True)
    saved = jobs_commands.add_parser('save', help='save a reviewed invocation without executing it',
        description=('Save a new named invocation with its recipe reference, input/target selections and recipe '
                     'fingerprint for later verification. This writes a job definition only; it does not connect, '
                     'run the recipe, replace an existing job or schedule work.'),
        epilog=('Example: opsfeast.py recipes jobs save nightly-summary feast/report/retention-summary '
                '--profile main --json'))
    environment(saved)
    saved.add_argument('name')
    invocation(saved)
    for action in ('list', 'show', 'run'):
        summary, description = {
            'list': ('list saved invocation names',
                     'List named jobs saved in the selected Feast without running their recipes or changing their definitions.'),
            'show': ('inspect a saved invocation before execution',
                     'Read a saved job definition, including its recipe, selections and recorded fingerprint. '
                     'This does not run the recipe or establish that its current content still matches the saved fingerprint.'),
            'run': ('verify and execute a saved invocation',
                    'Verify the saved recipe fingerprint, then execute the recorded operation or offline report with '
                    'its saved targets and inputs. Changed recipe content is refused; execution writes normal '
                    'results and may connect to or change targets according to the reviewed recipe.'),
        }[action]
        job = jobs_commands.add_parser(action, help=summary, description=description,
            epilog='Example: opsfeast.py recipes jobs ' + action + ('' if action == 'list' else ' nightly-summary') + ' --profile main --json')
        environment(job)
        if action != 'list': job.add_argument('name')
        job.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.command == 'run':
        if args.all and args.targets:
            parser.error('--all cannot be combined with --host or --group')
        if args.exclude and not args.all:
            parser.error('--exclude requires --all')

    try:
        raw = args.command in ('artifact', 'pack', 'unpack', 'execution') or args.command == 'results' and args.action in ('show', 'detail') or bool(getattr(args, 'html', None))
        if not raw:
            prepare_console(getattr(args, 'json', False))
        if args.command == 'unpack':
            output(unpack(args.archive, args.destination))
            return 0
        root = None if getattr(args, 'checkout_only', False) else resolve_root(args.root, args.profile).resolve(strict=True)
        if args.command == 'execution':
            output(execution_action(root, args))
            return 0
        if args.command == 'list':
            data = catalog(root, args.query, args.kind)
            rows = [[item['reference'], item['version'], item['kind'], item['title'], 'compatible' if item['runnable'] else 'unavailable', '; '.join(item['errors'])] for item in data['recipes']]
            if args.html:
                output({'html_path': export_html(args.html, page('OpsFeast recipes', ['Recipe', 'Version', 'Kind', 'Purpose', 'Static status', 'Errors'], rows,
                                                               'Static inspection only; dependencies and target/data applicability require review.')),
                        'status': data['status']})
            elif args.json: output(data)
            else:
                if human_output():
                    print(table(['source', 'status'], [[source['name'], source['status']] for source in data['sources']]))
                    print(table(['recipe', 'version', 'kind', 'purpose', 'static status', 'errors'], rows))
                else:
                    for source in data['sources']:
                        print(f"Source {source['name']}: {source['status']}")
                    for row in rows: print(' | '.join(str(value) for value in row))
                print('Static compatibility only; inspect inputs/dependencies with recipes show before execution.')
            return 1 if data['status'] == 'failed' else 0
        if args.command == 'show':
            meal=selected_meal(root,args.recipe) if root is not None else None
            if meal:
                definition,settings=meal
                disabled=definition['id'] in settings[0]['disabled']['meal']
                print_report({'reference':definition['id'],**definition,'enabled':not disabled},
                             json_output=args.json)
                return 0
            item = choose(root, args.recipe)
            if args.json: output(item)
            elif human_output():
                print_report({key: item[key] for key in ('reference', 'title', 'version', 'description', 'kind',
                              'contract', 'runnable', 'inputs', 'dependencies', 'verification', 'errors', 'availability_evidence', 'consumers')})
            else:
                print(f"{item['reference']} — {item['title']} ({item['version']})")
                print(item['description'])
                print(f"Kind: {item['kind']}; contract: {item['contract']}; runnable compatibility: {item['runnable']}")
                print('Inputs: ' + json.dumps(item['inputs'], ensure_ascii=False, indent=2))
                print('Consumers: ' + json.dumps(item['consumers'], ensure_ascii=False, indent=2))
                print('Dependencies: ' + json.dumps(item['dependencies'], ensure_ascii=False, indent=2))
                print('Verification: ' + json.dumps(item['verification'], ensure_ascii=False, indent=2))
                if item['errors']: print('Errors: ' + '; '.join(item['errors']))
                print(item['availability_evidence'])
            return 0 if item['runnable'] else 1
        if args.command == 'run':
            return execute(root, specification(args), json_output=args.json, execution_id=args.execution_id)
        if args.command == 'pack':
            item = choose(root, args.recipe)
            if not item['runnable']: raise ConfigError('only compatible reviewed recipes can be packed')
            output(pack(item, args.file, args.output))
            return 0
        if args.command == 'results':
            if args.action == 'diagnose':
                if not args.result_id or args.html or args.recipe_id or args.status:
                    raise ConfigError('results diagnose requires RESULT_ID and accepts only --limit, --json and profile/root')
                from result_diagnostics import diagnose, format_diagnosis
                data=diagnose(root,args.result_id,limit=args.limit if args.limit is not None else 5,kind='report')
                output(data) if args.json else print(format_diagnosis(data))
                return 0
            if args.limit is not None:
                raise ConfigError('--limit is only supported by results diagnose')
            if args.action == 'detail':
                if args.html:
                    raise ConfigError('results detail does not support --html; use results list/show --html')
                if args.result_id:
                    if args.recipe_id or args.status:
                        raise ConfigError('results detail RESULT_ID cannot be combined with index filters')
                    data = show_result(root, args.result_id,kind='report')
                    if args.json:
                        output(data)
                    else:
                        identifier = result_path(root, args.result_id).relative_to(root).as_posix()
                        print(vertical({'result_id': identifier, **data}))
                    return 0
                data = results(root, args.recipe_id, status=args.status,kind='report')
                if args.json:
                    output(data)
                else:
                    for index, item in enumerate(data['results'], 1):
                        print(f'******** Result {index} ********')
                        print(vertical(item))
                        print()
                    if not data['results']:
                        print('No saved results.')
                    for error in data['errors']:
                        print('******** Invalid result ********')
                        print(vertical(error))
                return 0 if data['status'] == 'success' else 1
            if args.action == 'show':
                if not args.result_id: raise ConfigError('results show requires RESULT_ID')
                data = show_result(root, args.result_id,kind='report')
                if args.html:
                    output({'html_path': export_html(args.html, page('OpsFeast result', ['Field', 'Value'], [[key, json.dumps(human_times(value), ensure_ascii=False)] for key,value in data.items()], 'Raw evidence; timestamps displayed in local time to seconds; check status, data and quality warnings.'))})
                else: output(data)
                return 0
            if args.result_id: raise ConfigError('results list does not accept RESULT_ID')
            data = results(root, args.recipe_id, status=args.status,kind='report')
            rows = [[r.get('short_id', r['result_id']), r['recipe_id'], r['host_id'], r['status'], format_time(r['completed_at']), r.get('collection_user') or 'unknown', json.dumps(r['identity_warnings'], ensure_ascii=False)] for r in data['results']]
            if args.html:
                output({'html_path': export_html(args.html, page('OpsFeast results', ['Result ID', 'Recipe', 'Host', 'Status', 'Completed', 'User', 'Identity warnings'], rows,
                                                               json.dumps(data['errors'], ensure_ascii=False))), 'status': data['status']})
            elif args.json: output(data)
            else:
                if human_output():
                    icons = display_icons(root)
                    for row in rows:
                        row[2] = host_label(row[2], icons) if row[2] else '-'
                    print(table(['result ID', 'recipe', 'host', 'status', 'completed', 'user'],
                                [row[:-1] for row in rows]))
                else:
                    for row in rows: print(' | '.join(str(value) for value in row))
                for error in data['errors']: print('ERROR: ' + error.get('short_id', error['result_id']) + ' invalid result')
            return 0 if data['status'] == 'success' else 1
        if args.command == 'artifact':
            output(show_artifact(root, args.result_id, args.name))
            return 0
        if args.command == 'jobs':
            if args.action == 'list':
                names = recipe_jobs.listing(root)
                if human_output(args.json): print(table(['job'], [[name] for name in names]))
                else: output({'jobs': names})
            elif args.action == 'save': print_report(recipe_jobs.save(root, args.name, specification(args)), json_output=args.json, allow_nan=False)
            elif args.action == 'show': print_report(recipe_jobs.load(root, args.name, verify=False), json_output=args.json, allow_nan=False)
            else:
                document = recipe_jobs.load(root, args.name)
                # Saved jobs pin a Recipe definition, independently of editable meals.
                return execute(root, {'recipe': document['recipe'], 'invocation': document['invocation']},
                               json_output=args.json, resolve_meals=False)
            return 0
    except (ConfigError, OSError, ValueError, TypeError, KeyError, RuntimeError, ImportError) as exc:
        print('ERROR: ' + (str(exc) if isinstance(exc, (ConfigError, ConsoleDependencyError)) else type(exc).__name__), file=sys.stderr)
        return 1
