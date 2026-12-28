"""Public routine/meal regressions: synthetic transports, no managed hosts."""
from contextlib import contextmanager,redirect_stdout
import io,json,os,tempfile,unittest,copy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch
from opsfeast import Instance,ConfigError,RootUnavailableError
from opsfeast.routine_execution import plan,describe,run_host
from opsfeast.routine_contract import RoutineSpec,order,validate
from test_inventory_jobs import Actor

class Transport(Actor):
    opened=0;closed=0;actors=[]
    def __init__(self):
        super().__init__();type(self).opened+=1;self.uid=1000;self.user='synthetic';type(self).actors.append(self)
    def exec_command(self,argv,**kwargs):
        if argv==['id','-un']:return SimpleNamespace(stdout=self.user+'\n',stderr='',exitcode=0)
        if argv[:2]==['id','-u']:return SimpleNamespace(stdout=str(self.uid)+'\n',stderr='',exitcode=0)
        if argv==['uname','-s']:return SimpleNamespace(stdout='Linux\n',stderr='',exitcode=0)
        return super().exec_command(argv,**kwargs)
    def close(self,**kwargs):type(self).closed+=1

class RoutineMealTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.product=Path(self.temp.name)
        with redirect_stdout(io.StringIO()):self.profile=Instance.open(self.product).init_profile()
        self.root=self.profile.root;(self.root/'hosts.yaml').write_text('hosts: {node: {connection: {local: true}, users: {synthetic: {sudo: false}}}}\n')
        Transport.opened=Transport.closed=0;Transport.actors=[]
    def choice(self,reference='system/inventory/overview',properties=None):
        return [{'reference':reference,'vars':{},'inventory_selection':{'properties':properties} if properties else None}]

    def test_esxi_bare_metal_virtualization_is_retained_as_not_applicable(self):
        from inventory_output_fixture import framed
        from result_diagnostics import diagnose
        from retention_contracts import validate_payload

        class Esxi(Transport):
            def exec_command(self, argv, **kwargs):
                if argv == ['uname', '-s']:
                    return SimpleNamespace(stdout='VMkernel\n', stderr='', exitcode=0)
                script = argv[-1]
                if 'esxcli hardware platform get' in script:
                    stdout = ('Platform Information\nVendor Name: Dell Inc.\nProduct Name: PowerEdge R440\n'
                              'Serial Number: EXMPL01\nEnclosure Serial Number: EXMPL01\nIPMI Supported: true\n')
                    return SimpleNamespace(stdout=framed(script, stdout + '\n__OPSFEAST_EXIT_0\n'),
                                           stderr='', exitcode=0)
                return super().exec_command(argv, **kwargs)

        recipe = 'system/inventory/hardware'
        properties = ['system.virtualization', 'hardware.model']
        child = run_host(self.root, 'node', self.choice(recipe, properties), session_class=Esxi)
        self.assertEqual(child['status'], 'success')
        self.assertEqual(child['retention']['status'], 'stored', child['retention'])
        raw_path = Path(child['result_path']).relative_to(self.root).as_posix()
        detail = diagnose(self.root, raw_path)
        self.assertEqual(detail['coverage_gap_count'], 0)
        data = self.profile.retention.show(child['retention']['record_id'])['data']
        group, = data['groups']
        coverage = next(c for c in group['coverage'] if c['property'] == 'system.virtualization')
        sample = next(s for s in group['samples'] if s['property'] == 'system.virtualization')
        self.assertTrue(coverage['complete'])
        self.assertIsNone(sample['value'])
        self.assertEqual(sample['reason_code'], 'esxi_virtualization_bare_metal')
        self.assertEqual(group['status'], 'success')

        uncorroborated = copy.deepcopy(data)
        probe = next(p for p in uncorroborated['probes'] if p['id'] == sample['source_id'])
        probe['stdout'] = probe['stdout'].replace('IPMI Supported: true', 'IPMI Supported: false')
        with self.assertRaisesRegex(ConfigError, 'invalid ESXi bare-metal N/A evidence'):
            validate_payload(('inventory-routine-observations', '0.1.0'), uncorroborated)

    def test_esxi_processor_capacity_is_ignored_but_missing_disk_is_counted(self):
        from inventory_output_fixture import framed
        from result_diagnostics import diagnose
        from opsfeast.inventory.esxi_storage import CAPACITIES, DEVICES, SIZE_PROPERTY, PROCESSOR_CAPACITY_NA

        class Esxi(Transport):
            missing_disk = False

            def exec_command(self, argv, **kwargs):
                if argv == ['uname', '-s']:
                    return SimpleNamespace(stdout='VMkernel\n', stderr='', exitcode=0)
                script = argv[-1]
                if DEVICES in script:
                    stdout = ('naa.disk\n   Device Type: Direct-Access\n'
                              'mpx.cd\n   Device Type: CD-ROM\n'
                              'eui.processor\n   Device Type: Processor\n')
                elif CAPACITIES in script:
                    disk_blocks = '0  0' if self.missing_disk else '512  2048'
                    stdout = ('Device  Physical Blocksize  Logical Blocksize  Logical Block Count  Size  Format Type\n'
                              '------  ------------------  -----------------  -------------------  ----  -----------\n'
                              f'naa.disk  512  {disk_blocks}  0 MiB  512n\n'
                              'mpx.cd  512  512  0  0 MiB  512n\n'
                              'eui.processor  0  0  0  0 MiB  Unknown\n')
                else:
                    return super().exec_command(argv, **kwargs)
                return SimpleNamespace(stdout=framed(script, stdout+'\n__OPSFEAST_EXIT_0\n'),
                                       stderr='', exitcode=0)

        choices = self.choice('system/inventory/storage-layout', [SIZE_PROPERTY])
        for missing in (False, True):
            with self.subTest(missing_disk=missing):
                Esxi.missing_disk = missing
                report = run_host(self.root, 'node', choices, session_class=Esxi)
                self.assertEqual(report['status'], 'partial' if missing else 'success')
                self.assertEqual(report['retention']['status'], 'stored')
                saved = self.profile.retention.show(report['retention']['record_id'])['data']
                group, = saved['groups']
                samples = {s['keys']['name']:s for s in group['samples']}
                self.assertEqual(samples['mpx.cd']['value'], 0)
                self.assertEqual(samples['eui.processor']['reason_code'], PROCESSOR_CAPACITY_NA)
                self.assertEqual(samples['naa.disk']['value'], None if missing else 1048576)
                raw_path = Path(report['result_path']).relative_to(self.root).as_posix()
                detail = diagnose(self.root, raw_path)
                self.assertEqual(detail['coverage_gap_count'], int(missing))
                groups = {row['reason_code']:row['devices'] for row in detail['coverage_gaps']}
                self.assertEqual(groups[PROCESSOR_CAPACITY_NA], ['eui.processor'])
                self.assertEqual(groups.get('value_not_reported'), ['naa.disk'] if missing else None)

    def test_esxi_network_scopes_keep_successful_and_empty_results_with_failed_source(self):
        from inventory_output_fixture import framed
        from result_diagnostics import diagnose

        class Esxi(Transport):
            def exec_command(self, argv, **kwargs):
                if argv == ['uname', '-s']:
                    return SimpleNamespace(stdout='VMkernel\n', stderr='', exitcode=0)
                script = argv[-1]
                code = 0
                if 'network nic list' in script:
                    text = ('Name  PCI Device  Driver  Admin Status  Link Status  Speed\n'
                            '----  ----------  ------  ------------  -----------  -----\n'
                            'vmnic0  0000:01:00.0  ixgben  Up  Down  0\n')
                elif 'network ip interface list' in script:
                    text = 'vmk0\n   Name: vmk0\n   MAC Address: 02:00:00:00:00:01\n   Enabled: true\n   MTU: 1500\n'
                elif 'network ip netstack list' in script:
                    text = 'defaultTcpipStack\n   Key: defaultTcpipStack\ncustom\n   Key: custom\n'
                elif 'dns server list' in script:
                    text = 'DNSServers: 192.0.2.53, 2001:db8::53\n' if 'defaultTcpipStack' in script else 'DNSServers:\n'
                elif 'route ipv4 list' in script:
                    text = ('Network  Netmask  Gateway  Interface  Source\n'
                            '-------  -------  -------  ---------  ------\n'
                            'default  0.0.0.0  192.0.2.1  vmk0  MANUAL\n')
                elif 'route ipv6 list' in script:
                    text = 'Network  Netmask  Gateway  Interface\n-------  -------  -------  ---------\n'
                    code = 0 if 'defaultTcpipStack' in script else 1
                elif 'network ip connection list' in script:
                    text = ('Proto  Recv Q  Send Q  Local Address  Foreign Address  State  World ID  CC Algo  World Name\n'
                            '-----  ------  ------  -------------  ---------------  -----  --------  -------  ----------\n')
                    if 'defaultTcpipStack' in script:
                        text += ('tcp  0  0  [::]:22  [::]:0  LISTEN  101  newreno  fixture\n'
                                 'tcp  0  0  192.0.2.2:443  192.0.2.3:1234  ESTABLISHED  102  newreno  fixture\n'
                                 'udp  0  0  [::1]:6831  [::]:0          103           fixture\n'
                                 'udp  0  0  0.0.0.0:0  0.0.0.0:0        104           fixture\n')
                else:
                    return super().exec_command(argv, **kwargs)
                return SimpleNamespace(stdout=framed(script, text + f'\n__OPSFEAST_EXIT_{code}\n'),
                                       stderr='', exitcode=0)

        choices = (self.choice('system/inventory/network-state', ['network.interfaces.state', 'network.routes'])
                   + self.choice('system/inventory/network-configuration', ['network.interfaces.mac',
                                  'network.interfaces.mtu', 'network.dns_servers'])
                   + self.choice('system/inventory/services', ['network.listening_endpoints']))
        result = run_host(self.root, 'node', choices, session_class=Esxi)
        state, config, services = result['children']
        self.assertEqual([child['status'] for child in result['children']], ['partial', 'success', 'success'])
        for child in result['children']:
            self.assertEqual(child['retention']['status'], 'stored', child)
        records = {row['recipe_reference']: row['data'] for row in self.profile.retention.query()['records']}
        state_data = records[state['recipe']['reference']]
        samples = {s['property']: s for s in state_data['groups'][0]['samples']}
        self.assertEqual(samples['network.interfaces.state']['keys'], {'name': 'vmnic0'})
        self.assertEqual(samples['network.interfaces.state']['value'], 'down')
        routes = samples['network.routes']['value']
        self.assertEqual([(s['stack'], s['family'], len(s['entries'])) for s in routes],
                         [('defaultTcpipStack', 'ipv4', 1), ('defaultTcpipStack', 'ipv6', 0), ('custom', 'ipv4', 1)])
        self.assertTrue(routes[1]['command'].endswith('--netstack=defaultTcpipStack'))
        config_data = records[config['recipe']['reference']]
        config_samples = {s['property']: s['value'] for s in config_data['groups'][0]['samples']}
        self.assertEqual(config_samples['network.interfaces.mtu'], 1500)
        self.assertEqual(config_samples['network.dns_servers'][0]['entries'], ['192.0.2.53', '2001:db8::53'])
        self.assertEqual(config_samples['network.dns_servers'][1]['entries'], [])
        state_diag = diagnose(self.root, 'observations/' + Path(state['result_path']).name)
        gap, = state_diag['coverage_gaps']
        self.assertEqual((gap['properties'], gap['reason_code'], gap['has_source_command']),
                         (['network.routes'], 'command_failed', True))
        self.assertTrue(state_diag['issues'][0]['command'].endswith('ipv6 list --netstack=custom'))
        self.assertEqual([(s['stack'], s['family']) for s in state_diag['network_empty']], [('defaultTcpipStack', 'ipv6')])
        dns_diag = diagnose(self.root, 'observations/' + Path(config['result_path']).name)
        self.assertEqual(dns_diag['coverage_gaps'], [])
        self.assertEqual([s['stack'] for s in dns_diag['network_empty']], ['custom'])
        service_data = records[services['recipe']['reference']]
        sample, = service_data['groups'][0]['samples']
        populated, empty = sample['value']
        self.assertEqual(populated['stack'], 'defaultTcpipStack')
        self.assertEqual(populated['command'], 'esxcli network ip connection list --netstack=defaultTcpipStack')
        self.assertEqual([(row['protocol'], row['state'], row['local']) for row in populated['entries']],
                         [('tcp', 'LISTEN', '[::]:22'), ('udp', 'BOUND', '[::1]:6831')])
        self.assertEqual((empty['stack'], empty['entries']), ('custom', []))
        service_diag = diagnose(self.root, 'observations/' + Path(services['result_path']).name)
        self.assertEqual(service_diag['coverage_gaps'], [])
        empty_scope, = service_diag['network_empty']
        self.assertEqual((empty_scope['property'], empty_scope['stack']), ('network.listening_endpoints', 'custom'))
        source = next(probe for probe in service_data['probes'] if probe['id'] == empty_scope['source_id'])
        self.assertEqual(source['command'], empty['command'])
    def test_catalog_and_static_plan_never_connect_or_import_candidates(self):
        with patch('subprocess.Popen',side_effect=AssertionError('not during inspection')):
            description=describe(self.root,'node',self.choice())
        self.assertEqual(len(description['members']),10)
        self.assertEqual(sum(len(m['properties']) for m in description['members']),73)
        metrics = next(m for m in description['members'] if m['reference'].endswith('/resource-metrics'))
        self.assertTrue(all(f'metrics.esxi.cpu_load_ratio_{window}m' in metrics['properties'] for window in (1, 5, 15)))
        self.assertEqual(Transport.opened,0)
    def test_one_connection_per_host_with_independent_retained_children(self):
        selected=['system.hostname','storage.filesystems.used_percent']
        result=run_host(self.root,'node',self.choice(properties=selected),session_class=Transport,runtime={'verification':'synthetic'},save=True)
        self.assertEqual(Transport.opened,1);self.assertEqual(Transport.closed,1)
        self.assertEqual(len(result['children']),2,result)
        for child in result['children']:self.assertEqual(child['retention']['status'],'stored',child)
        records=self.profile.retention.query()['records']
        self.assertEqual(len(records),2)
        capacity=next(r for r in records if r['recipe_reference'].endswith('/storage-capacity'))
        self.assertEqual(capacity['data']['groups'][0]['samples'][0]['value'],82)
        self.assertEqual({r['recipe_reference'] for r in records},{'system/inventory/system','system/inventory/storage-capacity'})
        self.assertTrue(all(r['data']['routine_evidence'][0]['actor']['effective_uid']==1000 for r in records))
        self.assertTrue(result['restoration_verified']);self.assertTrue(result['cleanup_verified'])
    def test_baseline_and_protected_share_one_root_phase_and_no_cross_scope_leak(self):
        @contextmanager
        def root(session,config,host,timeout,evidence,**kwargs):
            evidence['calls']=1;session.uid=0;session.user='root'
            try:yield session
            finally:session.uid=1000;session.user='synthetic';evidence['restoration_verified']=True
        with patch('root_access.root_actor',root):
            result=run_host(self.root,'node',self.choice(properties=['system.hostname','hardware.vendor','hardware.serial']),session_class=Transport,save=True)
        self.assertEqual(result['root_access']['calls'],1,result)
        self.assertEqual(result['execution_order'][-1],['system/inventory/hardware','identity-linux'])
        self.assertEqual(result['execution_order'][0][1],'baseline')
        records=self.profile.retention.query()['records']
        hardware=next(r for r in records if r['recipe_reference'].endswith('/hardware'))
        self.assertEqual([r['actor']['effective_uid'] for r in hardware['data']['routine_evidence']],[0,0])
    def test_login_override_applies_to_selected_baseline_in_meal_or_child(self):
        for ref in ('system/inventory/overview', 'system/inventory/system'):
            with self.subTest(ref=ref):
                (self.root/'hosts.yaml').write_text(json.dumps({'hosts': {'node': {
                    'connection': {'local': True}, 'recipes': {ref: {'execution': {'via': 'login'}}}}}}))
                choices = self.choice(properties=['system.hostname'])
                self.assertFalse(describe(self.root, 'node', choices)['members'][0]['prefer_root'])
                with patch('root_access.root_actor', side_effect=AssertionError('unexpected root')):
                    result = run_host(self.root, 'node', choices, session_class=Transport, save=False)
                self.assertEqual(result['children'][0]['routine_evidence'][0]['actor']['effective_uid'], 1000)

    def test_root_unavailable_preserves_login_observations(self):
        @contextmanager
        def root(*args,**kwargs):
            raise RootUnavailableError({'reason_code':'sudo_disabled'})
            yield
        with patch('root_access.root_actor',root):result=run_host(self.root,'node',self.choice(properties=['system.architecture','hardware.serial']),session_class=Transport,save=True)
        record=self.profile.retention.query()['records'][0]
        states={s['property']:s['status'] for g in record['data']['groups'] for s in g['samples']}
        self.assertEqual(states['hardware.serial'],'unavailable')
        self.assertEqual(record['data']['routine_evidence'][-1]['reason_code'],'root_unavailable')
        self.assertTrue(result['restoration_verified'])
    def test_dependency_cycles_and_login_after_root_rejected(self):
        a=RoutineSpec('a','a','login',('b',),(),());b=RoutineSpec('b','b','root',(),(),())
        with self.assertRaises(ConfigError):order([a,b])
        b=RoutineSpec('b','b','login',('a',),(),())
        with self.assertRaises(ConfigError):order([a,b])

    def test_unsaved_query_has_no_profile_writes_and_shared_capture_keeps_time(self):
        before={str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        result=run_host(self.root,'node',self.choice(properties=['metrics.memory_available_bytes','storage.swap.used_bytes']),session_class=Transport,save=False)
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertEqual(Transport.opened,1)
        self.assertEqual(sum('/proc/meminfo' in c for c in Transport.actors[0].commands),1)
        values={s['property']:s['value'] for g in result['groups'] for s in g['samples']}
        self.assertEqual(values['metrics.memory_available_bytes'],500*1024)
        self.assertEqual(values['storage.swap.used_bytes'],75*1024)

    def test_checkpoint_survives_abort_and_cannot_be_ingested_as_complete(self):
        from opsfeast.inventory import service
        from routine_transport_fixture import root
        original = service.collect
        def abort(recipe, fields):
            if recipe.routine.required_permission == 'root':
                raise SystemExit(7)
            return original(recipe, fields)
        with patch('root_access.root_actor',root), patch.object(service,'collect',abort), self.assertRaises(SystemExit):
            run_host(self.root,'node',self.choice(properties=['hardware.vendor','hardware.serial']),session_class=Transport,save=True)
        paths=list((self.root/'observations').glob('recipe-run-*.json'))
        self.assertEqual(len(paths),1)
        raw=json.loads(paths[0].read_text())
        self.assertEqual(raw['routine_execution_state'],'incomplete')
        self.assertTrue(raw['routine_checkpoints'][0]['result']['data']['groups'])
        from retention_replay import ingest
        self.assertEqual(ingest(self.root,paths)['files'][0]['reason_code'],'routine_execution_incomplete')
        self.assertEqual(self.profile.retention.query()['records'],[])

    def test_stop_after_baseline_withholds_protected_probe_and_preserves_retention(self):
        import threading
        from opsfeast.inventory import service
        stop=threading.Event();original=service.collect
        def collect(*args):
            value=original(*args);stop.set();return value
        from routine_transport_fixture import root
        with patch.object(service,'collect',collect),patch('root_access.root_actor',root):
            result=run_host(self.root,'node',self.choice(properties=['hardware.vendor','hardware.serial']),session_class=Transport,save=True,stop=stop)
        rows=self.profile.retention.query()['records'][0]['data']['routine_evidence']
        self.assertEqual(rows[-1]['reason_code'],'stop_requested')
        self.assertEqual(result['execution_order'],[['system/inventory/hardware','baseline']])

    def test_wrong_root_identity_prevents_both_phases(self):
        @contextmanager
        def wrong(session,*args,**kwargs):yield session
        with patch('root_access.root_actor',wrong):
            result=run_host(self.root,'node',self.choice(properties=['system.hostname','hardware.serial']),session_class=Transport,save=True)
        self.assertFalse(result['restoration_verified'])
        self.assertFalse(any(name=='identity-linux' for _,name in result['execution_order']))
        records=self.profile.retention.query()['records']
        platform=next(r for r in records if r['recipe_reference'].endswith('/system'))
        self.assertIsNone(platform['data']['groups'][0]['samples'][0]['value'])
        self.assertEqual(result['execution_order'], [])
        self.assertFalse(platform['data']['connection_evidence']['restoration_verified'])

    def test_all_inputs_validated_before_opening_any_connection(self):
        choices=self.choice('system/inventory/system')+self.choice('system/inventory/storage-capacity')
        choices[-1]['vars']={'command_timeout_seconds':'wrong'}
        with self.assertRaises(ConfigError):run_host(self.root,'node',choices,session_class=Transport)
        self.assertEqual(Transport.opened,0)
        self.assertFalse(list((self.root/'observations').glob('*.json')))

    def test_child_scope_copies_vars_expires_and_cannot_acquire_privilege(self):
        from opsfeast import Recipe,CoreError
        parent=Recipe._create(self.profile,SimpleNamespace(),'node',Transport(),30,{'parent':True},vars={'list':[1]})
        child_report={};options={'list':[2]}
        with parent.child(vars=options,report=child_report) as child:
            child.vars['list'].append(3)
            self.assertEqual(options,{'list':[2]})
            with self.assertRaises(CoreError):parent.session.exec_command(['hostname'])
            for method in (child.root,child.sudo,lambda:child.su('root')):
                with self.assertRaises(CoreError):
                    with method():pass
            view=child.session
        self.assertEqual(parent.vars,{'list':[1]})
        with self.assertRaises(CoreError):view.exec_command(['hostname'])
        with parent.child(vars={'list':[4]}) as next_child:self.assertEqual(next_child.vars,{'list':[4]})
        parent._active=False;parent._state.active=False

    def test_worker_batch_revalidates_and_retains_each_member_on_one_transport(self):
        from opsfeast.recipe_runs import prepare_pair
        from opsfeast.recipe_run_worker import main
        import opsfeast.routine_execution as engine
        import retention_store
        import observation_runs
        from opsfeast.console_records import Records
        from opsfeast.recipe_command_view import command_view
        from uuid import uuid4
        choices=self.choice('system/inventory/system',['system.hostname'])+self.choice('system/inventory/storage-capacity',['storage.filesystems.used_percent'])
        batch=[]
        for choice in choices:
            pair,_=prepare_pair(self.root,choice['reference'],'node',{},[],choice['inventory_selection'])
            batch.append({**choice,'inputs':[],'fingerprint':pair['fingerprint']})
        spec={'root':str(self.root),'host':'node','batch':batch,'timeout':30,
              'defer_publication': True, 'web_run_id': str(uuid4())}
        console_root = self.root / 'fixture-console'
        records = Records(console_root)
        records.create({'session_id': spec['web_run_id'], 'title': 'Fixture', 'host_id': 'main / node',
                        'work_id': None, 'targets': [{'profile': 'main', 'host_id': 'node', 'icon': '🖥'}]})
        spec['command_trace'] = {'root': str(console_root), 'profile': 'main'}
        output=io.StringIO();calls=[]
        def factory():calls.append(True);return Transport
        record_result = observation_runs.record_result
        def checked_record(*args):
            with patch.object(retention_store, 'query', wraps=retention_store.query) as read:
                record_result(*args)
                read.assert_called_once_with(self.root, hosts=['node'])

        reader, writer = os.pipe()
        with os.fdopen(reader, 'rb') as transitions, os.fdopen(writer, 'wb'):
            stdin = io.BytesIO(json.dumps({**spec, 'progress_fd': writer}).encode())
            with patch('sys.stdin', SimpleNamespace(buffer=stdin)), patch.object(engine,'runtime_class',factory), \
                 redirect_stdout(output), patch.object(retention_store,'rebuild_unlocked',wraps=retention_store.rebuild_unlocked) as rebuild, \
                 patch.object(retention_store,'records',wraps=retention_store.records) as archive_scan, \
                 patch.object(observation_runs, 'record_result', side_effect=checked_record), patch('retention_consumers.dispatch') as dispatch:
                self.assertEqual(main(),0)
                dispatch.assert_not_called()
                self.assertEqual(archive_scan.call_args_list, [
                    call(self.root), call(self.root, hosts=('node',))])
            self.assertEqual(os.read(transitions.fileno(), 4096).splitlines(),
                             [b'collect', b'save:1', b'save:2', b'rebuild', b'close', b'receipt'])
        self.assertEqual(rebuild.call_count, 1)
        self.assertEqual(len(rebuild.call_args.kwargs['items']), 2)
        result=json.loads(output.getvalue())
        self.assertEqual(len(calls),1)
        self.assertEqual(len(result['children']),2)
        self.assertTrue(result['observation_run_id'])
        self.assertTrue(all(c['retention']['status']=='stored' for c in result['children']))
        self.assertEqual(result['retention']['projection'], {'status':'success'})
        self.assertEqual(result['content_update']['reason_code'], 'publication_deferred_to_web_plate')
        plate = {'id': spec['web_run_id'], 'state': 'running',
                 'tasks': [{'host_id': 'node', 'reference': choice['reference']} for choice in choices]}
        self.assertEqual({row['reference'] for row in command_view(self.profile, plate, records)['items']},
                         {choice['reference'] for choice in choices})
        self.assertEqual(len(self.profile.retention.query()['records']),2)
        # A changed member is rejected before any transport is created.
        spec['batch'][1]['fingerprint']='0'*64
        with patch('sys.stdin',SimpleNamespace(buffer=io.BytesIO(json.dumps(spec).encode()))),patch.object(engine,'runtime_class',side_effect=AssertionError('no connection')):
            with self.assertRaises(ConfigError):main()

    def test_projection_failure_preserves_each_archived_result_and_reports_publish_failure(self):
        choices = (self.choice('system/inventory/system',['system.hostname'])
                   + self.choice('system/inventory/storage-capacity',['storage.filesystems.used_percent']))
        stages = []
        with patch('retention_store.rebuild_unlocked', side_effect=OSError('synthetic')) as rebuild, \
             patch('retention_store.refresh_content') as publish:
            result = run_host(self.root, 'node', choices, session_class=Transport, stage=stages.append)
        self.assertEqual(rebuild.call_count, 1)
        self.assertEqual(len(rebuild.call_args.kwargs['items']), 2)
        publish.assert_not_called()
        self.assertEqual(stages, ['collect', 'save:1', 'save:2', 'rebuild'])
        self.assertEqual(result['content_update']['reason_code'], 'retention_projection_failed')
        self.assertEqual([child['retention']['status'] for child in result['children']], ['stored','stored'])
        self.assertEqual(len(self.profile.retention.query()['records']), 2)
