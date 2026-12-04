"""Focused saved-result diagnosis without connections, mutation or AI inference."""
from contextlib import redirect_stdout,redirect_stderr
import copy
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import observation_results
import recipe_reports
import result_diagnostics as diagnostics
import test_inventory_jobs as fixtures
from inventory_output_fixture import framed


class DiagnosisTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name)
        (self.root/'hosts.yaml').write_text('hosts: {node: {connection: {local: true}}}\n')
        (self.root/'observations').mkdir()
        self.path=self.root/'observations/result.json'

    def save(self,**values):
        raw={'host_id':'node','status':'failed','reason_code':'collection_failed',
             'recipe':{'id':'inventory-system'},'probes':[],'execution_errors':[],'groups':[]}
        raw.update(values);self.path.write_text(json.dumps(raw))
        return recipe_reports.results(self.root)['results'][0]['short_id']

    def test_storage_partial_device_coverage_stays_separate_per_property(self):
        prefix = 'storage.block_devices.'
        groups = [{'id': 'storage-layout', 'samples': [
            {'property': prefix + field, 'keys': {'name': device}, 'source_id': 'list',
             'status': 'success' if device not in missing else 'unavailable',
             'reason_code': 'value_not_reported' if device in missing else None}
            for field, missing in [('fstype', {'disk0'}), ('mountpoint', {'disk0', 'disk1'})]
            for device in ['disk0', 'disk1', 'disk2']
        ]}]
        identifier = self.save(status='partial', platform='macos', groups=groups, probes=[
            {'id': 'other', 'command': 'df -Pk', 'status': 'success', 'stdout': 'unrelated'},
            {'id': 'list', 'command': 'diskutil list -plist', 'status': 'success', 'exitcode': 0,
             'stdout': 'disk fixture\n' * 120, 'stderr': ''},
        ])
        result = diagnostics.diagnose(self.root, identifier)
        rows = {row['properties'][0]: row for row in result['coverage_gaps']}
        self.assertEqual(rows[prefix + 'fstype']['device_coverage'], {'collected': 2, 'missing': 1})
        mount = rows[prefix + 'mountpoint']
        self.assertEqual(mount['device_coverage'], {'collected': 1, 'missing': 2})
        self.assertEqual(mount['devices'], ['disk0', 'disk1'])
        self.assertTrue(mount['has_source_command'])
        issue, = result['issues']
        self.assertEqual((issue['stage'], issue['probe_id'], issue['command'], issue['exitcode']),
                         ('samples', 'list', 'diskutil list -plist', 0))
        self.assertEqual(issue['stdout'], {'text': 'disk fixture\n' * 120, 'clipped': False})
        self.assertNotIn('stderr', issue)
        self.assertIn('1 collected, 2 missing', diagnostics.format_diagnosis(result))

    def invoke(self,*arguments):
        out=io.StringIO();err=io.StringIO()
        with redirect_stdout(out),redirect_stderr(err):
            code=observation_results.main([*arguments,'--root',str(self.root)])
        return code,out.getvalue(),err.getvalue()

    def test_esxi_virtualization_saved_bare_metal_requires_corroborating_evidence(self):
        name = 'system.virtualization'
        platform = ('Platform Information\nVendor Name: Dell Inc.\nProduct Name: PowerEdge R440\n'
                    'Serial Number: EXMPL01\nEnclosure Serial Number: EXMPL01\nIPMI Supported: true\n')
        for stdout, truncated, cause, count in (
                (platform, False, 'esxi_virtualization_bare_metal', 0),
                (platform.split('Serial Number:')[0], False, 'esxi_virtualization_unconfirmed', 1),
                (platform, True, 'esxi_virtualization_unconfirmed', 1)):
            with self.subTest(cause=cause, truncated=truncated):
                identifier = self.save(platform='esxi', status='partial',
                    probes=[{'id': 'hw', 'command': 'esxcli hardware platform get', 'status': 'success',
                             'stdout': stdout, 'stdout_truncated': truncated}],
                    groups=[{'id': 'hardware-baseline', 'coverage': [
                        {'property': name, 'complete': False, 'source_id': 'hw'},
                    ], 'samples': [{'property': name, 'status': 'unavailable',
                                    'reason_code': 'value_not_reported', 'source_id': 'hw'}]}])
                diagnosis = diagnostics.diagnose(self.root, identifier)
                self.assertEqual(diagnosis['coverage_gap_count'], count)
                self.assertEqual(diagnosis['issue_count'], 0)
                self.assertEqual(diagnosis['coverage_gaps'][0]['reason_code'], cause)

    def test_old_esxi_storage_gaps_do_not_link_platform_detection(self):
        properties = ('storage.inodes.used', 'storage.swap.total_bytes')
        identifier = self.save(
            platform='esxi', status='partial',
            probes=[{'id': 'platform', 'command': 'uname -s', 'status': 'success', 'stdout': 'VMkernel'}],
            groups=[{'id': 'storage-capacity', 'coverage': [
                {'property': name, 'source_id': 'platform', 'complete': False} for name in properties
            ], 'samples': [
                {'property': name, 'source_id': 'platform', 'status': 'unavailable',
                 'reason_code': 'unsupported_platform_or_probe'} for name in properties
            ]}],
        )
        rows = diagnostics.diagnose(self.root, identifier)['coverage_gaps']
        self.assertEqual([row['reason_code'] for row in rows],
                         ['esxi_inodes_not_collected', 'esxi_swap_pool_not_collected'])
        self.assertTrue(all(not row.get('has_source_command') for row in rows))

    def test_collected_samples_page_lists_only_saved_successful_values(self):
        samples=[{'property':'system.hostname','status':'success','value':str(i),'keys':{'index':i}}
                 for i in range(51)]
        samples.append({'property':'system.timezone','status':'failed','value':None})
        identifier=self.save(status='partial',groups=[{'id':'system','samples':samples}])
        data=diagnostics.diagnose(self.root,identifier,sample_offset=0)['collected_samples']
        self.assertEqual((data['total'],len(data['items']),data['next_offset']),(51,50,50))
        second=diagnostics.diagnose(self.root,identifier,sample_offset=50)['collected_samples']
        self.assertEqual(second['items'][0]['value_text'],'50')
        self.assertEqual(second['items'][0]['keys'],{'index':50})
        self.assertIsNone(second['next_offset'])

    def test_outer_error_is_prioritized_and_acquisition_duplicates_and_payload_are_omitted(self):
        identifier=self.save(execution_errors=[{'stage':'collection','error_type':'KeyError','reason_code':'collection_failed'}],
            probes=[{'id':'acquisition','command':None,'status':'failed','reason_code':'collection_failed'}],
            data={'large_irrelevant_payload':'not-for-diagnosis'*10000})
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        code,out,_=self.invoke(identifier)
        self.assertEqual(code,0)
        self.assertIn('Problems: 1;',out)
        self.assertIn('collection / KeyError / collection_failed',out)
        self.assertIn('cannot be recovered',out)
        self.assertNotIn('not-for-diagnosis',out)
        self.assertLess(len(out),1000)
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_failed_probes_show_relevant_bounded_streams_and_skip_successful_output(self):
        identifier=self.save(status='partial',probes=[
            {'id':'ok','command':'successful','status':'success','stdout':'DO-NOT-DISPLAY'},
            {'id':'bad','command':'df -Pk','status':'failed','reason_code':'command_failed','exitcode':1,
             'stdout':'\n'.join('output '+str(i) for i in range(1000)),
             'stderr':'permission denied\n\x1b[31mtext\n','stdout_truncated':True},
            {'id':'unsupported','status':'not_supported'},
            {'id':'budget','command':'not started','status':'not_attempted','reason_code':'total_budget_exhausted'}])
        code,out,_=self.invoke(identifier)
        self.assertEqual(code,0)
        for expected in ('df -Pk','exitcode: 1','permission denied','output 0','unsupported/not attempted probes: 1','truncated'):
            self.assertIn(expected,out)
        self.assertIn('total_budget_exhausted',out)
        self.assertNotIn('DO-NOT-DISPLAY',out)
        self.assertNotIn('output 4',out)
        self.assertNotIn('\x1b',out)

    def test_successful_inventory_fallback_excludes_resolved_attempts(self):
        prefix = 'PATH="$PATH:/usr/sbin:/sbin" '
        probes = [
            {'id':'0-probe-1','command':'ip -j address show','status':'unavailable',
             'reason_code':'command_not_found','exitcode':127},
            {'id':'0-probe-2','command':prefix+'ip -j address show','status':'unavailable',
             'reason_code':'command_failed','exitcode':255,'stderr':'Option "-j" is unknown'},
            {'id':'0-probe-3','command':prefix+'LC_ALL=C ip address show','status':'success'},
            {'id':'0-probe-4','command':'LC_ALL=C ss -H -lntu','status':'unavailable',
             'reason_code':'command_not_found','exitcode':127},
        ]
        identifier = self.save(status='partial',probes=probes,groups=[{'samples':[
            {'property':'network.interfaces.kind','source_id':'0-probe-3','status':'unavailable',
             'reason_code':'value_not_reported'}]}])
        data = diagnostics.diagnose(self.root,identifier)
        self.assertEqual([issue['probe_id'] for issue in data['issues']],['0-probe-4','0-probe-3'])
        self.assertEqual(data['coverage_gaps'][0]['properties'],['network.interfaces.kind'])
        probes[2].update(status='failed',reason_code='parse_failed')
        identifier = self.save(probes=probes)
        self.assertEqual(diagnostics.diagnose(self.root,identifier)['issue_count'],4)

    def test_inventory_diagnosis_uses_final_field_sources_across_fallbacks(self):
        probes = [
            {'id':'first', 'command':'original command', 'status':'failed'},
            {'id':'dependency', 'command':'required input', 'status':'failed'},
            {'id':'replacement', 'command':'alternate command', 'status':'success'},
            {'id':'result', 'status':'success', 'input_source_ids':['dependency']},
        ]
        identifier = self.save(status='partial', probes=probes, groups=[{
            'id':'inventory',
            'coverage':[
                {'property':'obtained', 'source_id':'replacement', 'complete':True},
                {'property':'missing', 'source_id':'result', 'complete':False},
            ],
            'samples':[
                {'property':'obtained', 'source_id':'replacement', 'status':'success', 'value':0},
                {'property':'missing', 'source_id':'result', 'status':'unavailable',
                 'reason_code':'value_not_reported'},
            ],
        }])
        before = self.path.read_bytes()
        data = diagnostics.diagnose(self.root, identifier, sample_offset=0)
        self.assertEqual([i['probe_id'] for i in data['issues'] if i['stage']=='probe'], ['dependency'])
        self.assertEqual(data['coverage_gaps'][0]['properties'], ['missing'])
        self.assertEqual(data['collected_samples']['items'][0]['value_text'], '0')
        self.assertEqual(self.path.read_bytes(), before)

    def test_limit_and_json_report_omissions_and_keep_stored_status(self):
        identifier=self.save(probes=[{'id':str(i),'command':'probe '+str(i),'status':'failed'} for i in range(8)])
        code,out,_=self.invoke(identifier,'--limit','2','--json')
        self.assertEqual(code,0)
        data=json.loads(out)
        self.assertEqual((data['issue_count'],data['shown_count'],data['omitted_count']),(8,2,6))
        self.assertEqual(data['status'],'failed')
        self.assertEqual(data['diagnosis_version'],'0.1.0')
        self.assertEqual(data['result_id'],'observations/result.json')

    def test_receipts_and_fallback_remain_separate_from_collection(self):
        identifier=self.save(status='success',retention={'status':'failed','error_type':'OSError'},
            content_update={'status':'failed','consumers':[{'consumer':'vault','status':'failed','error_type':'RuntimeError'}]},
            access={'degraded':True})
        data=diagnostics.diagnose(self.root,identifier)
        self.assertEqual(data['status'],'success')
        self.assertEqual([i['stage'] for i in data['issues']],['retention','content_update','content_update','access'])
        self.assertEqual(data['issues'][2]['consumer'],'vault')

    def test_sample_gaps_are_grouped_and_failed_probe_gaps_are_not_duplicated(self):
        identifier=self.save(status='partial',probes=[{'id':'failed','status':'failed','command':'bad'}],groups=[{'samples':[
            {'property':'a','source_id':'failed','status':'unavailable'},
            {'property':'b','source_id':'ok','status':'unavailable','reason_code':'invalid_property_value'},
            {'property':'b','source_id':'ok','status':'unavailable','reason_code':'invalid_property_value'},
            {'property':'c','source_id':'unsupported','status':'unavailable','reason_code':'unsupported_platform_or_probe'}]}])
        data=diagnostics.diagnose(self.root,identifier)
        self.assertEqual(data['issue_count'],2)
        self.assertEqual(data['issues'][1]['properties'],['b'])

    def test_unsupported_coverage_and_ipv4_only_saved_sources_are_explained(self):
        identifier=self.save(status='partial',platform='esxi',probes=[{'id':'v4','command':'esxcli network ip interface ipv4 get','status':'success'}],groups=[{'id':'network','coverage':[
            {'property':'network.ipv6.address','source_id':'v4','complete':True}], 'samples':[
            {'property':'network.dns_servers','source_id':'other','status':'unavailable','reason_code':'unsupported_platform_or_probe'}]}])
        data=diagnostics.diagnose(self.root,identifier)
        self.assertEqual(data['coverage_gap_count'],2)
        self.assertEqual({gap['reason_code'] for gap in data['coverage_gaps']},{'ipv6_not_collected','unsupported_platform_or_probe'})
        self.assertFalse(any(gap.get('has_source_command') for gap in data['coverage_gaps']))
        text=diagnostics.format_diagnosis(data)
        self.assertIn('network.ipv6.address',text)
        self.assertIn('network.dns_servers',text)
        self.assertNotIn('No specific failure evidence',text)

    def test_empty_ipv6_is_visible_without_becoming_a_failure(self):
        command = 'esxcli network ip interface ipv6 address list'
        identifier = self.save(status='success', platform='esxi', probes=[
            {'id':'ipv6', 'command':command, 'status':'success', 'reason_code':'ipv6_no_addresses'}])
        data = diagnostics.diagnose(self.root, identifier)
        self.assertEqual(data['ipv6_empty'], {'source_id':'ipv6', 'command':command})
        self.assertEqual((data['coverage_gap_count'], data['issue_count']), (0, 0))

    def test_success_and_missing_evidence_are_distinct(self):
        identifier=self.save(status='success')
        self.assertIn('No unresolved failures.',diagnostics.format_diagnosis(diagnostics.diagnose(self.root,identifier)))
        identifier=self.save()
        data=diagnostics.diagnose(self.root,identifier)
        self.assertEqual(data['issue_count'],0)
        self.assertIn('No specific failure evidence',diagnostics.format_diagnosis(data))
        self.assertNotIn('No recorded failures.',diagnostics.format_diagnosis(data))

    def test_old_source_exit_codes_do_not_turn_success_into_failure(self):
        identifier=self.save(probes=None,sources=[{'id':'ok','command':['uname','-s'],'exitcode':0,'stdout':'Linux'},
            {'id':'bad','command':['df'],'exitcode':1,'stderr':'error'}])
        data=diagnostics.diagnose(self.root,identifier)
        self.assertEqual(data['issue_count'],1)
        self.assertEqual(data['issues'][0]['probe_id'],'bad')

    def test_invalid_flags_ids_and_limits_are_read_errors(self):
        identifier=self.save()
        for args in [('--raw',),(identifier,'--limit','0'),(identifier,'--limit','51'),
                     (identifier,'--host','node'),(identifier,'--html','new.html'),
                     ('deadbeef',),(identifier,'--detail','--limit','3')]:
            with self.subTest(args=args):self.assertEqual(self.invoke(*args)[0],1)
        self.assertFalse((self.root/'new.html').exists())


class UnsupportedProbeRegressionTests(unittest.TestCase):
    setUp=fixtures.InventoryJobTests.setUp
    enable=fixtures.InventoryJobTests.enable
    acquire=fixtures.InventoryJobTests.acquire

    def test_non_linux_full_inventory_keeps_unsupported_gaps_instead_of_keyerror(self):
        code=runpy.run_path(str(ROOT/'recipes/system/inventory/overview/jobs.py'))
        class DarwinActor(fixtures.Actor):
            def exec_command(self,argv,**options):
                if 'uname -s' in argv[-1]:
                    return SimpleNamespace(stdout=framed(argv[-1],'Darwin\n\n__OPSFEAST_EXIT_0\n'),exitcode=0)
                return super().exec_command(argv,**options)
        raw=code['collect'](DarwinActor(),'synthetic',list(code['CATALOG']['JOBS']))
        unsupported=[p for p in raw['probes'] if p['status']=='not_supported']
        self.assertTrue(unsupported)
        self.assertEqual(len(raw['groups']),11)
        for probe in unsupported:
            self.assertIn('observed_at',probe)
            self.assertEqual(probe['reason_code'],'unsupported_platform_or_probe')
        self.assertIn(raw['status'],('success','partial'))
        self.enable()
        saved=self.acquire(DarwinActor(),save=True,jobs=list(code['CATALOG']['JOBS']))
        self.assertEqual(saved['retention']['status'],'stored')
        self.assertEqual(len(saved['groups']),11)
