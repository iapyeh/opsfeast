"""Offline projection of Package Security JSON 0.3.0 to SARIF 2.1.0."""
from collections import Counter

from opsfeast import findings, sarif

MEDIA_TYPE = sarif.MEDIA_TYPE
STATES = ('affected', 'unknown', 'fixed', 'not_affected')


def _require(condition):
    if not condition:
        raise ValueError('invalid_package_security_report')


def _text(value):
    _require(isinstance(value, str) and value.strip())
    return value


def _severity(values):
    # Do not interpret CVSS vectors as numeric scores.
    ratings = {'moderate': 'medium', 'negligible': 'low'}
    order = ('critical', 'high', 'medium', 'low', 'info')
    labels = [str(item.get('score')).lower() for item in values if isinstance(item, dict)]
    levels = [label if label in order else ratings.get(label, 'medium') for label in labels]
    return min(levels, key=order.index, default='medium')


def _run(report, index):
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
    evaluations = []
    for position, row in enumerate(rows):
        _require(isinstance(row, dict) and row.get('host_id') == host and row.get('status') in STATES)
        counts[row['status']] += 1
        package, version, arch, kind = (_text(row.get(key)) for key in
                                        ('package', 'installed_version', 'architecture', 'package_kind'))
        advisory = row.get('advisory_id')
        _require(advisory is not None or row['status'] == 'unknown')
        rule_id = _text(advisory) if advisory is not None else 'opsfeast.package.advisory-coverage'
        severity = row.get('severity', [])
        evidence = row.get('evidence')
        _require(isinstance(severity, list) and isinstance(evidence, dict)
                 and isinstance(evidence.get('comparisons'), list)
                 and all(isinstance(c, dict) for c in evidence['comparisons']))
        level = _severity(severity)
        if rule_id not in rules:
            rules[rule_id] = {'id': rule_id, 'title': str(row.get('summary') or '').strip() or rule_id,
                              'version': '0.3.0', 'category': 'vulnerability', 'severity': level}
        fixes = sorted({str(c.get('fixed') or c.get('upper')) for c in evidence['comparisons']
                        if c.get('fixed') or (c.get('upper_kind') == 'fixed' and c.get('upper'))})
        target = {'host_id': host, 'resource_type': kind, 'resource_id': package, 'scope': arch}
        properties = {key: row.get(key) for key in (
            'host_id', 'package', 'package_kind', 'architecture', 'installed_version', 'source_package',
            'source_version', 'purl', 'cves', 'severity', 'references', 'reason', 'evidence',
            'vendor_modified_at', 'status', 'candidate_status', 'uncertainty')}
        properties['fixed_versions'] = fixes
        status = {'affected': 'fail', 'fixed': 'pass', 'not_affected': 'pass',
                  'unknown': 'unknown'}[row['status']]
        source = {'contract': 'os-package-security-reports', 'contract_version': '0.3.0',
                  'record_id': f'package-security.json#/reports/{index}/findings/{position}',
                  'observed_at': report.get('inventory_completed_at'), 'basis': 'vendor-version',
                  'property': 'installed_version', 'actual': version}
        evaluation = {'rule_id': rule_id, 'target': target, 'status': status,
                      'reason': row.get('reason') or row['status'], 'evidence': [source],
                      'properties': properties}
        if status == 'fail':
            message = f'{host} · {package} {version} ({arch}) is affected by {rule_id}.'
            if fixes:
                message += ' Vendor fix boundaries: ' + ', '.join(fixes) + '.'
            tags = [v for v in row['cves'] if isinstance(v, str) and v.strip()] if isinstance(row.get('cves'), list) else []
            evaluation['finding'] = findings.finding(rules[rule_id], target, message, severity=level, tags=tags)
        evaluations.append(evaluation)
    _require(report.get('counts') == {state: counts[state] for state in STATES})
    complete = report['assessment_complete']
    _require(not complete or not (omitted or counts['unknown'] or report['gaps']))
    scope = {key: report.get(key) for key in (
        'host_id', 'assessed_at', 'inventory_completed_at', 'assessment_complete', 'counts',
        'omitted_findings', 'inventory_gaps', 'gaps', 'limitations')}
    return {'producer': 'OpsFeast Package Security', 'assessed_at': report.get('assessed_at'),
            'complete': complete, 'omitted': omitted, 'gaps': report['gaps'], 'properties': scope,
            'fingerprint_key': 'opsfeastPackage/v1', 'rules': list(rules.values()), 'evaluations': evaluations}


def to_findings(data):
    """Adapt saved final decisions, never reassessing candidates or consulting feeds."""
    _require(isinstance(data, dict) and data.get('kind') == 'os-package-security-reports'
             and data.get('schema_version') == '0.3.0'
             and isinstance(data.get('reports'), list) and data['reports'])
    return {'kind': 'opsfeast-findings', 'schema_version': findings.VERSION,
            'runs': [_run(report, i) for i, report in enumerate(data['reports'])]}


def convert(data):
    return sarif.render(to_findings(data))


def encode(data):
    return sarif.encode(to_findings(data))


decode = findings.decode


def download(content):
    """Build an in-memory attachment and a non-identifying Web summary."""
    return download_report(decode(content))


def download_report(data):
    output = encode(data)
    reports = data['reports']
    return output, {
        'X-Sarif-Runs': str(len(reports)),
        'X-Sarif-Affected': str(sum(r['counts']['affected'] for r in reports)),
        'X-Sarif-Unknown': str(sum(r['counts']['unknown'] for r in reports)),
        'X-Sarif-Omitted': str(sum(r['omitted_findings'] for r in reports)),
        'X-Sarif-Incomplete': str(sum(not r['assessment_complete'] for r in reports)),
    }
