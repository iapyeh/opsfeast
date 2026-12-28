"""Offline SARIF 2.1.0 rendering of validated OpsFeast Findings documents."""
from collections import Counter
import json

from . import findings

SCHEMA = 'https://json.schemastore.org/sarif-2.1.0.json'
MEDIA_TYPE = 'application/sarif+json'
LEVELS = {'critical': 'error', 'high': 'error', 'medium': 'warning', 'low': 'note', 'info': 'note'}


def _message(text):
    return {'text': text.replace('{', '{{').replace('}', '}}')}


def _rule(rule):
    descriptor = {'id': rule['id'], 'shortDescription': {'text': rule['title']},
                  'defaultConfiguration': {'level': LEVELS[rule['severity']]},
                  'properties': {'opsfeast': {k: rule[k] for k in ('version', 'category', 'severity', 'references')
                                              if k in rule}}}
    if 'description' in rule:
        descriptor['fullDescription'] = {'text': rule['description']}
    if 'remediation' in rule:
        descriptor['help'] = {'text': rule['remediation']}
    return descriptor


def _result(evaluation, key):
    issue = evaluation['finding']
    target = evaluation['target']
    path = '/'.join(target[k] for k in ('host_id', 'resource_type', 'resource_id', 'scope'))
    location = {'name': target['resource_id'], 'fullyQualifiedName': path, 'kind': target['resource_type']}
    metadata = {'target': target, 'severity': issue['severity'], 'reason': evaluation['reason'],
                'evidence': evaluation['evidence']}
    return {'ruleId': evaluation['rule_id'], 'level': LEVELS[issue['severity']],
            'message': _message(issue['message']), 'locations': [{'logicalLocations': [location]}],
            'partialFingerprints': {key: issue['fingerprint']},
            'properties': {**evaluation.get('properties', {}), 'opsfeast': metadata,
                           'tags': issue.get('tags', [])}}


def _run(run):
    counts = Counter(e['status'] for e in run['evaluations'])
    metadata = {k: run[k] for k in ('assessed_at', 'complete', 'omitted', 'gaps')}
    metadata['counts'] = {state: counts[state] for state in findings.STATES}
    key = run.get('fingerprint_key', 'opsfeastFinding/v1')
    result = {
        'tool': {'driver': {'name': run['producer'], 'rules': [_rule(r) for r in run['rules']]}},
        'properties': {**run.get('properties', {}), 'opsfeast': metadata},
        'results': [_result(e, key) for e in run['evaluations'] if e['status'] == 'fail'],
    }
    if not run['complete']:
        warning = (f"Incomplete assessment. Unknown: {counts['unknown']}. Errors: {counts['error']}. "
                   f"Omitted: {run['omitted']}.")
        result['invocations'] = [{'executionSuccessful': not counts['error'], 'toolExecutionNotifications': [
            {'level': 'error' if counts['error'] else 'warning', 'message': _message(warning)}]}]
    return result


def render(document):
    """Return one SARIF run per assessment. Never execute rules or retrieve evidence."""
    findings.validate(document)
    return {'$schema': SCHEMA, 'version': '2.1.0', 'runs': [_run(run) for run in document['runs']]}


def encode(document):
    return (json.dumps(render(document), ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n').encode()


def main(argv=None):
    import argparse
    from pathlib import Path
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        data = findings.decode(args.input.read_bytes())
        content = encode(data)
        with args.output.open('xb') as stream:
            stream.write(content)
    except (ValueError, TypeError, RecursionError, OverflowError, OSError) as exc:
        print(json.dumps({'status': 'failed', 'reason_code': 'sarif_export_failed',
                          'error_type': type(exc).__name__}), file=sys.stderr)
        return 1
    runs = data['runs']
    print(json.dumps({'status': 'success', 'runs': len(runs),
                      'findings': sum(e['status'] == 'fail' for r in runs for e in r['evaluations']),
                      'incomplete': sum(not r['complete'] for r in runs)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
