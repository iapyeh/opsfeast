"""Synthetic Package Security projections and offline CLI boundary tests."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from opsfeast import sarif as renderer
from opsfeast.package_security import report, sarif
from test_package_security import snapshot, vendor, AS_OF


def fixture():
    return report.generate([snapshot(), vendor()], {'as_of': AS_OF})


class SarifTests(unittest.TestCase):
    def test_multi_assessment_rules_evidence_and_stable_identity(self):
        data = fixture()
        first = data['reports'][0]
        row = first['findings'][0]
        second = copy.deepcopy(first)
        second['findings'][0]['installed_version'] = '1.0'
        data['reports'].append(second)
        first['findings'].append(dict(row, package='other'))
        first['counts']['affected'] += 1
        first['finding_count'] += 1
        result = sarif.convert(data)
        self.assertEqual(result['version'], '2.1.0')
        a, b = result['runs']
        self.assertEqual(len(a['tool']['driver']['rules']), 1)
        x, y = a['results']
        self.assertEqual(x['ruleId'], row['advisory_id'])
        self.assertEqual(x['level'], 'error')
        self.assertEqual(x['properties']['fixed_versions'], ['1:2.0-2'])
        self.assertEqual(x['properties']['evidence'], row['evidence'])
        self.assertNotIn('physicalLocation', x['locations'][0])
        self.assertEqual(x['partialFingerprints'], b['results'][0]['partialFingerprints'])
        self.assertNotEqual(x['partialFingerprints'], y['partialFingerprints'])

    def test_incomplete_without_active_findings(self):
        data = fixture()
        r = data['reports'][0]
        r['findings'] = [dict(r['findings'][0], status=status)
                         for status in ('fixed', 'unknown', 'not_affected')]
        r.update(assessment_complete=False, finding_count=3, omitted_findings=2,
                 counts=dict(fixed=1, unknown=1, not_affected=1, affected=0))
        run, = sarif.convert(data)['runs']
        self.assertEqual(run['results'], [])
        self.assertEqual(run['properties']['counts'], r['counts'])
        self.assertEqual(run['properties']['omitted_findings'], 2)
        self.assertEqual(run['invocations'][0]['toolExecutionNotifications'][0]['level'], 'warning')

    def test_shared_contract_preserves_final_decisions_and_identity(self):
        import hashlib
        data = fixture()
        r = data['reports'][0]
        affected = r['findings'][0]
        r['findings'] = [dict(affected, status=status)
                         for status in ('affected', 'fixed', 'not_affected', 'unknown')]
        r['findings'][-1].update(advisory_id=None, uncertainty=['missing_feed'])
        r.update(assessment_complete=False, finding_count=4,
                 counts=dict(fixed=1, unknown=1, not_affected=1, affected=1))
        doc = sarif.to_findings(data)
        rows = doc['runs'][0]['evaluations']
        self.assertEqual([e['status'] for e in rows], ['fail', 'pass', 'pass', 'unknown'])
        self.assertEqual(rows[-1]['properties']['uncertainty'], ['missing_feed'])
        self.assertEqual(rows[-1]['properties']['candidate_status'], 'affected')
        self.assertEqual(rows[2]['properties']['status'], 'not_affected')
        self.assertEqual(rows[0]['evidence'][0]['record_id'], 'package-security.json#/reports/0/findings/0')
        result, = renderer.render(doc)['runs'][0]['results']
        keys = ('host_id', 'package_kind', 'package', 'architecture', 'advisory_id')
        original = json.dumps([affected[k] for k in keys], ensure_ascii=False)
        self.assertEqual(result['partialFingerprints'], {'opsfeastPackage/v1': hashlib.sha256(original.encode()).hexdigest()})

    def test_invalid_input(self):
        data = fixture()
        for invalid in ({}, [], dict(data, reports=[]), dict(data, schema_version='9')):
            with self.assertRaises(ValueError):
                sarif.convert(invalid)
        for patch in ({'counts': {}}, {'host_id': 'other'}, {'finding_count': 0},
                      {'omitted_findings': -1}, {'findings': [None]}):
            with self.assertRaises(ValueError):
                sarif.convert(dict(data, reports=[dict(data['reports'][0], **patch)]))
        for content in (b'{"a":1,"a":2}', b'NaN', b'\xff'):
            with self.assertRaises(ValueError):
                sarif.decode(content)

    def test_conversion_identical_to_render_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report.render(fixture(), root)
            common = root / 'package-security.findings.json'
            self.assertEqual(renderer.encode(json.loads(common.read_bytes())),
                             (root / 'package-security.sarif').read_bytes())
            output = root / 'converted.sarif'
            src = root / 'package-security.json'
            def run():
                return subprocess.run([sys.executable, '-B', '-m', 'opsfeast.package_security',
                                       'sarif', '--input', str(src), '--output', str(output)],
                                      capture_output=True, text=True)
            self.assertEqual(json.loads(run().stdout)['data']['affected'], 1)
            self.assertEqual(output.read_bytes(), (root / 'package-security.sarif').read_bytes())
            output.write_text('keep')
            self.assertEqual(run().returncode, 1)
            self.assertEqual(output.read_text(), 'keep')
            src.write_text('private malformed input')
            output = root / 'another.sarif'
            failure = run()
            self.assertEqual(failure.returncode, 1)
            self.assertNotIn('private malformed input', failure.stderr)
            self.assertFalse(output.exists())
