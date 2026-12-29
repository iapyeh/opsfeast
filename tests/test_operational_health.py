"""Offline health assessments from synthetic data and real retention adapters."""
import copy
import json
import unittest
from uuid import uuid4
from unittest.mock import patch

from opsfeast import ConfigError, findings, sarif
from opsfeast import operational_health as health
from opsfeast.operational_health.rules import RULES
from opsfeast.web.sarif_download import download
from recipe_catalog import choose
from recipe_reports import run_report
import retention_store as store
import test_disks_raid as disks
import test_mysql_replication as mysql
import test_inventory_consumers_split as inventory

TIME = '2026-10-24T00:00:00.000000+00:00'


def record(ref, data, host='example', at=TIME):
    recipe, contract, version = health.CONTRACTS[ref]
    return dict(record_id=str(uuid4()), kind='observation', host_id=host, recipe_reference=ref,
                origin=dict(host_id=host, namespace='synthetic', instance_id='fixture'),
                observed_at=at, retention_definition=dict(contract=contract, version=version),
                recipe_id=recipe, data=data)


def metrics(ref, values, at=TIME):
    samples = [dict(property=k, value=v, observed_at=at, status='success' if v is not None else 'unavailable',
                    keys={'mountpoint':'/srv'}) for k,v in values.items()]
    return record(ref, dict(groups=[dict(samples=samples)], attention_policy={}, status='success'), at=at)


def rows(document):
    return [e for r in document['runs'] for e in r['evaluations']]


class HealthTests(unittest.TestCase):
    def test_synthetic_mysql_all_rules_missing_data_and_errors(self):
        _, raw = mysql.RetentionTests().sample()
        item = raw['data']['instances'][0]
        item.update(reason='expected_channel_missing', health='unhealthy')
        channel = item['channels'][0]
        channel.update(io_running='No', sql_running='Connecting', last_sql_errno=12, delay_seconds=61,
                       expected_source='other', health='unhealthy', reasons=['replication_error'])
        rec = record(health.MYSQL, raw['data'])
        doc = health.generate([rec], recipes=[health.MYSQL])
        self.assertEqual({r['rule_id'] for r in rows(doc) if r['status']=='fail'},
                         {key for key in RULES if 'MYSQL' in key})
        channel.update(delay_seconds=None, source_host=None)
        item.update(cleanup='unknown')
        result = health.generate([rec], recipes=[health.MYSQL])
        self.assertFalse(result['runs'][0]['complete'])
        self.assertEqual(sum(r['status']=='unknown' for r in rows(result)), 2)
        item.update(channels=[], reason='query_failed', health='unknown')
        run = sarif.render(health.generate([rec], recipes=[health.MYSQL]))['runs'][0]
        self.assertFalse(run['results'])
        self.assertFalse(run['invocations'][0]['executionSuccessful'])

    def test_storage_predictions_and_unverified_counts(self):
        data = disks.StorageTests().execute()['data']
        disk = data['physical_drives'][0]
        disk.update(health='UNHEALTHY', health_reason='racadm_failure_predicted')
        disk['details']['FailurePredicted']='Yes'
        data['disk_groups'][0].update(count_status='UNVERIFIED',expected=12)
        data['virtual_drives'][0]['health']='UNHEALTHY'
        data['findings'].append(dict(code='controller_health_requires_attention',severity='critical'))
        doc = health.generate([record(health.STORAGE,data)], recipes=[health.STORAGE])
        self.assertFalse(doc['runs'][0]['complete'])
        self.assertEqual({e['rule_id'] for e in rows(doc) if e['status']=='fail'},
                         {'OPS-DISK-002','OPS-RAID-001','OPS-RAID-005'})
        self.assertNotIn('SYNTHETIC-SERIAL',json.dumps(doc))

    def test_boot_policy_and_count_failures_do_not_mask_drive_health(self):
        self.assertEqual(len(RULES), 18)
        data = disks.StorageTests().execute()['data']
        data['physical_drives'][0].update(health='UNHEALTHY', health_reason='reported_drive_errors')
        data['disk_groups'][0].update(role='boot', count_status='MISMATCH', expected=2)
        data['summary']['raid_volumes'].update(count_status='MISMATCH', expected=3)
        for code, expected in [('boot_mirror_missing','003'), ('boot_mirror_invalid','004')]:
            data['findings'] = [dict(code=code, severity='critical')]
            doc = health.generate([record(health.STORAGE,data)], recipes=[health.STORAGE])
            self.assertEqual({e['rule_id'] for e in rows(doc) if e['status']=='fail'},
                             {'OPS-DISK-001','OPS-DISK-003','OPS-RAID-001','OPS-RAID-002','OPS-RAID-'+expected})

    def test_multi_host_filter_and_incomplete_coverage(self):
        fixture = metrics(health.FS, {'storage.filesystems.used_percent':90})
        other = dict(fixture, host_id='another', record_id='other')
        doc = health.generate([fixture,other],hosts=['another','absent'], recipes=[health.FS])
        self.assertEqual([e['target']['host_id'] for e in rows(doc)],['another'])
        self.assertIn('absent',doc['runs'][-1]['gaps'][0])

    def test_thresholds_and_baseline_scope(self):
        primary = metrics(health.METRICS,{'metrics.cpu_utilization_percent':90,
            'metrics.load_5m':4,'metrics.memory_available_bytes':5})
        base = metrics(health.HARDWARE,{'hardware.logical_cpus':2,'hardware.memory_total_bytes':100})
        def check(baseline):
            return health.generate([primary,baseline],recipes=[health.METRICS])
        valid = check(base)
        self.assertEqual([r['finding']['severity'] for r in rows(valid)],['medium','critical','critical'])
        self.assertEqual([len(r['evidence']) for r in rows(valid)],[1,2,2])
        for bad in (dict(base,observed_at='2026-12-01T00:00:00Z'),dict(base,host_id='other'),
                    dict(base,origin=dict(base['origin'],namespace='external'))):
            self.assertEqual(sum(r['status']=='unknown' for r in rows(check(bad))),2)
        primary['data']['attention_policy']={'enabled':False}
        self.assertFalse(rows(check(base)))

    def test_latest_historical_explicit_records_and_override(self):
        old = metrics(health.FS,{'storage.filesystems.used_percent':91})
        new = metrics(health.FS,{'storage.filesystems.used_percent':95},'2026-11-01T00:00:00Z')
        def check(**args):
            return rows(health.generate([old,new], recipes=[health.FS], **args))[0]
        prior = check(as_of=TIME)
        self.assertEqual(prior,check(record_ids=[old['record_id']]))
        self.assertEqual(prior['finding']['fingerprint'],check()['finding']['fingerprint'])
        self.assertEqual(check()['finding']['severity'],'critical')
        self.assertEqual(check(attention={'thresholds':{'filesystem_used_percent':{'warning':96,'critical':98}}})['status'],'pass')
        for args in [dict(record_ids=['missing']),dict(attention={'thresholds':{'not_real':12}}),dict(as_of='2026')]:
            with self.assertRaises(ConfigError):check(**args)
        new['data']['groups'][0]['samples'][0]['status']='failed'
        self.assertEqual(check()['status'],'unknown')
        self.assertFalse(health.generate([])['runs'][0]['complete'])
        self.assertFalse(rows(health.generate([dict(new,recipe_reference='outside:'+health.FS)])))

    def test_html_escape_and_unconfirmed_cleanup(self):
        import tempfile
        from pathlib import Path
        from opsfeast.operational_health.report import render
        fixture = metrics(health.FS, {'storage.filesystems.used_percent':80})
        fixture['data']['groups'][0]['samples'][0]['keys']['mountpoint']='<script>private</script>'
        fixture['data']['connection_evidence'] = dict(cleanup_verified=False, restoration_verified=True)
        doc = health.generate([fixture], recipes=[health.FS])
        with tempfile.TemporaryDirectory() as temp:
            summary,_ = render(doc,Path(temp))
            self.assertEqual(summary['incomplete'],1)
            html = (Path(temp)/'operational-health.html').read_text()
            self.assertIn('&lt;script&gt;',html)
            self.assertNotIn('<script>',html)
            self.assertIn('cleanup',html)

    def test_shared_web_converter(self):
        doc = health.generate([metrics(health.FS,{'storage.filesystems.used_percent':98})])
        content,headers=download(json.dumps(doc).encode())
        self.assertEqual(content,sarif.encode(doc))
        self.assertEqual(headers['X-Sarif-Affected'],'1')
        self.assertEqual(headers['X-Sarif-Incomplete'],'1')
        rows(doc)[0]['finding']['fingerprint']='a'*64
        with self.assertRaises(ConfigError):download(json.dumps(doc).encode())


class DeliveryTests(unittest.TestCase):
    setUp = inventory.SplitConsumerTests.setUp
    choice = inventory.SplitConsumerTests.choice
    collect = inventory.SplitConsumerTests.collect

    def test_real_contracts_and_offline_artifacts(self):
        self.collect(['storage.filesystems.used_percent','metrics.cpu_utilization_percent','metrics.load_5m'])
        metadata,raw=mysql.RetentionTests().sample()
        store.retain_general(self.root,raw,metadata,mysql.DIRECTORY)
        result=disks.StorageTests().execute()
        storage=dict(result,host_id='node',completed_at=result['data']['observed_at'],evidence_kind='local',
                     source_observation_id=str(uuid4()),execution_access_mode='read',
                     recipe=dict(id='disks-raid',version=disks.META['version'],reference=health.STORAGE))
        store.retain_general(self.root,storage,disks.META,disks.DIRECTORY)
        before=copy.deepcopy(store.query(self.root)['records'])
        (self.root/'hosts.yaml').write_text('hosts: {node: {group: db, connection: {local: true}}}\n')
        with patch('opsfeast.load_session_class',side_effect=AssertionError('offline only')):
            report,path=run_report(self.root,choose(self.root,health.REFERENCE),[],values={'groups':['db']})
        self.assertEqual(report['status'],'success',report)
        self.assertEqual({v['recipe'] for v in report['data']['sources']},set(health.SOURCES))
        self.assertEqual(len(report['artifacts']),5)
        folder=path.parent/'artifacts'
        doc=json.loads((folder/'operational-health.findings.json').read_bytes())
        findings.validate(doc)
        self.assertEqual((folder/'operational-health.sarif').read_bytes(),sarif.encode(doc))
        for artifact in folder.iterdir():
            self.assertNotIn('SYNTHETIC-SERIAL',artifact.read_text())
            self.assertNotIn('SHOW REPLICA STATUS',artifact.read_text())
        self.assertEqual(before,store.query(self.root)['records'])
