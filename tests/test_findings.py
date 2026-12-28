"""Data-only, independent producer and renderer tests."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from opsfeast import findings, sarif


def sample():
    time = '2026-12-28T01:00:00Z'
    rule = dict(id='example.storage.limit', version='1.0.0', category='capacity',
                severity='high', title='Capacity limit', remediation='Review storage usage.')
    target = dict(host_id='node', resource_type='filesystem', resource_id='/srv', scope='local')
    evidence = dict(contract='example-usage', contract_version='1.0.0', record_id='sample-1',
                    observed_at=time, basis='runtime', actual=96, expected=90)
    evaluation = dict(rule_id=rule['id'], target=target, evidence=[evidence, dict(evidence, record_id='sample-2')],
                      status='fail', reason='above_limit', finding=findings.finding(rule, target, 'Usage {96%}'))
    run = dict(producer='Example', assessed_at=time, rules=[rule], complete=True,
               gaps=[], omitted=0, evaluations=[evaluation])
    return dict(kind='opsfeast-findings', schema_version='0.1.0', runs=[run])


class FindingsTests(unittest.TestCase):
    def test_reusable_renderer_without_package_fields(self):
        data = sample()
        original = deepcopy(data)
        run, = sarif.render(data)['runs']
        self.assertEqual(data, original)
        self.assertEqual(run['tool']['driver']['rules'][0]['help']['text'], 'Review storage usage.')
        result, = run['results']
        self.assertEqual(result['message']['text'], 'Usage {{96%}}')
        self.assertEqual(result['level'], 'error')
        self.assertEqual(len(result['properties']['opsfeast']['evidence']), 2)
        self.assertNotIn('physicalLocation', result['locations'][0])
        for severity, level in zip(('critical', 'high', 'medium', 'low', 'info'),
                                   ('error', 'error', 'warning', 'note', 'note')):
            ev = data['runs'][0]['evaluations'][0]
            ev['finding'].update(severity=severity, message='Changed')
            ev['evidence'][0]['actual'] = 99
            updated = sarif.render(data)['runs'][0]['results'][0]
            self.assertEqual(updated['level'], level)
            self.assertEqual(updated['partialFingerprints'], result['partialFingerprints'])

    def test_coverage_and_all_decisions(self):
        data = sample()
        run = data['runs'][0]
        run['complete'] = False
        for status in ('pass', 'not_applicable', 'unknown', 'error'):
            row = deepcopy(run['evaluations'][0])
            del row['finding']
            row.update(status=status, reason=status)
            row['target']['resource_id'] = status
            run['evaluations'].append(row)
        output = sarif.render(data)['runs'][0]
        self.assertEqual(output['properties']['opsfeast']['counts'], dict.fromkeys(findings.STATES, 1))
        self.assertEqual(len(output['results']), 1)
        self.assertFalse(output['invocations'][0]['executionSuccessful'])
        run['complete'] = True
        with self.assertRaises(ValueError):
            findings.validate(data)

    def test_reject_inconsistent_documents(self):
        for change in (
            lambda d, r, e: d.update(schema_version='1.2.3'),
            lambda d, r, e: r['rules'].append(r['rules'][0]),
            lambda d, r, e: r.update(omitted=1),
            lambda d, r, e: r.update(gaps=['missing']),
            lambda d, r, e: e.update(rule_id='undeclared'),
            lambda d, r, e: e.update(status='pass'),
            lambda d, r, e: e.update(status='invalid'),
            lambda d, r, e: e.update(evidence=[]),
            lambda d, r, e: e.pop('finding'),
            lambda d, r, e: e['target'].update(scope='other'),
            lambda d, r, e: e['finding'].update(severity='urgent'),
            lambda d, r, e: e['evidence'][0].update(observed_at='2026-01-01'),
            lambda d, r, e: e.update(properties={'opsfeast': {}}),
            lambda d, r, e: e.update(execute='unexpected'),
        ):
            data = sample()
            run = data['runs'][0]
            change(data, run, run['evaluations'][0])
            with self.subTest(change=change), self.assertRaises(ValueError):
                sarif.render(data)

    def test_standalone_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'findings.json'
            output = source.with_suffix('.sarif')
            def invoke():
                return subprocess.run([sys.executable, '-B', '-m', 'opsfeast.sarif', '--input',
                                       str(source), '--output', str(output)], capture_output=True)
            source.write_text('{"runs":[],"runs":[]}')
            self.assertEqual(invoke().returncode, 1)
            self.assertFalse(output.exists())
            source.write_text(json.dumps(sample()))
            self.assertEqual(json.loads(invoke().stdout)['findings'], 1)
            self.assertEqual(output.read_bytes(), sarif.encode(sample()))
            self.assertEqual(invoke().returncode, 1)
