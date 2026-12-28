"""Offline projection of Package Security JSON 0.3.0 to SARIF 2.1.0."""
from collections import Counter
import hashlib
import json

SCHEMA = 'https://json.schemastore.org/sarif-2.1.0.json'
MEDIA_TYPE = 'application/sarif+json'
STATES = ('affected', 'unknown', 'fixed', 'not_affected')


def _require(condition):
    if not condition:
        raise ValueError('invalid_package_security_report')


def _text(value):
    _require(isinstance(value, str) and value.strip())
    return value


def _level(severity):
    # A CVSS vector or a missing rating is not a numeric score.
    ratings = {'critical': 'error', 'high': 'error', 'medium': 'warning',
               'moderate': 'warning', 'low': 'note', 'negligible': 'note'}
    levels = [ratings.get(str(item.get('score')).lower(), 'warning')
              for item in severity if isinstance(item, dict)]
    return max(levels, key=('note', 'warning', 'error').index, default='warning')


def _run(report):
    _require(isinstance(report, dict) and report.get('schema_version') == '0.3.0'
             and report.get('kind') == 'os-package-vulnerability-report')
    host = _text(report.get('host_id'))
    rows = report.get('findings')
    _require(isinstance(rows, list) and type(report.get('finding_count')) is int
             and report['finding_count'] == len(rows))
    _require(isinstance(report.get('counts'), dict)
             and all(type(n) is int for n in report['counts'].values()))
    omitted = report.get('omitted_findings')
    _require(type(omitted) is int and omitted >= 0 and isinstance(report.get('gaps'), list)
             and type(report.get('assessment_complete')) is bool)
    counts = Counter()
    rules = {}
    results = []
    for row in rows:
        _require(isinstance(row, dict) and row.get('host_id') == host and row.get('status') in STATES)
        counts[row['status']] += 1
        package, version, arch, kind = (_text(row.get(key)) for key in
                                        ('package', 'installed_version', 'architecture', 'package_kind'))
        if row['status'] != 'affected':
            continue
        rule = _text(row.get('advisory_id'))
        severity = row.get('severity', [])
        evidence = row.get('evidence')
        _require(isinstance(severity, list) and isinstance(evidence, dict)
                 and isinstance(evidence.get('comparisons'), list)
                 and all(isinstance(c, dict) for c in evidence['comparisons']))
        if rule not in rules:
            rules[rule] = {'id': rule, 'shortDescription': {'text': str(row.get('summary') or rule)}}
        fixes = sorted({str(c.get('fixed') or c.get('upper')) for c in evidence['comparisons']
                        if c.get('fixed') or (c.get('upper_kind') == 'fixed' and c.get('upper'))})
        message = f'{host} · {package} {version} ({arch}) is affected by {rule}.'
        if fixes:
            message += ' Vendor fix boundaries: ' + ', '.join(fixes) + '.'
        identity = json.dumps([host, kind, package, arch, rule], ensure_ascii=False)
        properties = {key: row.get(key) for key in (
            'host_id', 'package', 'package_kind', 'architecture', 'installed_version', 'source_package',
            'source_version', 'purl', 'cves', 'severity', 'references', 'reason', 'evidence')}
        properties['fixed_versions'] = fixes
        if isinstance(row.get('cves'), list):
            properties['tags'] = sorted({v for v in row['cves'] if isinstance(v, str) and v})
        results.append({
            'ruleId': rule, 'level': _level(severity),
            'message': {'text': message.replace('{', '{{').replace('}', '}}')},
            'locations': [{'logicalLocations': [{'name': package, 'fullyQualifiedName': f'{host}/{kind}/{package}/{arch}',
                                                'kind': 'package'}]}],
            'partialFingerprints': {'opsfeastPackage/v1': hashlib.sha256(identity.encode()).hexdigest()},
            'properties': properties,
        })
    _require(report.get('counts') == {state: counts[state] for state in STATES})
    complete = report['assessment_complete']
    _require(not complete or not (omitted or counts['unknown'] or report['gaps']))
    scope = {key: report.get(key) for key in (
        'host_id', 'assessed_at', 'inventory_completed_at', 'assessment_complete', 'counts',
        'omitted_findings', 'inventory_gaps', 'gaps', 'limitations')}
    run = {'tool': {'driver': {'name': 'OpsFeast Package Security', 'rules': list(rules.values())}},
           'properties': scope, 'results': results}
    if not complete:
        warning = f"Incomplete assessment. Unknown: {counts['unknown']}. Omitted: {omitted}."
        run['invocations'] = [{'executionSuccessful': True, 'toolExecutionNotifications': [
            {'level': 'warning', 'message': {'text': warning}}]}]
    return run


def convert(data):
    """One run per source assessment, without consulting hosts, feeds or the clock."""
    _require(isinstance(data, dict) and data.get('kind') == 'os-package-security-reports'
             and data.get('schema_version') == '0.3.0'
             and isinstance(data.get('reports'), list) and data['reports'])
    return {'$schema': SCHEMA, 'version': '2.1.0', 'runs': [_run(r) for r in data['reports']]}


def encode(data):
    return (json.dumps(convert(data), ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n').encode()


def decode(content):
    def unique(pairs):
        obj = dict(pairs)
        _require(len(obj) == len(pairs))
        return obj
    return json.loads(content.decode('utf-8'), object_pairs_hook=unique, parse_constant=lambda _: _require(False))


def download(content):
    """Build an in-memory attachment and a non-identifying Web summary."""
    data = decode(content)
    output = encode(data)
    reports = data['reports']
    return output, {
        'X-Sarif-Runs': str(len(reports)),
        'X-Sarif-Affected': str(sum(r['counts']['affected'] for r in reports)),
        'X-Sarif-Unknown': str(sum(r['counts']['unknown'] for r in reports)),
        'X-Sarif-Omitted': str(sum(r['omitted_findings'] for r in reports)),
        'X-Sarif-Incomplete': str(sum(not r['assessment_complete'] for r in reports)),
    }
