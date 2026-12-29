"""Convert validated Findings or legacy package reports in memory."""
from collections import Counter
from opsfeast import findings, sarif
from opsfeast.package_security import sarif as packages


def download(content):
    data = findings.decode(content)
    if not isinstance(data, dict) or data.get('kind') != 'opsfeast-findings':
        return packages.download_report(data)
    output = sarif.encode(data)
    runs = data['runs']
    counts = Counter(e['status'] for r in runs for e in r['evaluations'])
    return output, {
        'X-Sarif-Source': 'findings',
        'X-Sarif-Runs': str(len(runs)),
        'X-Sarif-Affected': str(counts['fail']),
        'X-Sarif-Unknown': str(counts['unknown']),
        'X-Sarif-Errors': str(counts['error']),
        'X-Sarif-Omitted': str(sum(r['omitted'] for r in runs)),
        'X-Sarif-Incomplete': str(sum(not r['complete'] for r in runs)),
    }
