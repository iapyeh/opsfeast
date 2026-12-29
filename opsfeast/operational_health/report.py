"""Five local artifacts. Do not copy probes, SQL, serials or credentials."""
from collections import Counter
from datetime import datetime
from html import escape
import json
from zoneinfo import ZoneInfo

from opsfeast import findings, sarif


def render(document, directory):
    encoded = sarif.encode(document)
    runs = document['runs']
    rows = [row for run in runs for row in run['evaluations']]
    counts = Counter(row['status'] for row in rows)
    gaps = []
    for run in runs:
        props = run.get('properties')
        prefix = f"{props['host']} · {props['recipe']} · " if props else ''
        gaps.extend(prefix + gap for gap in run['gaps'])
    summary = dict(schema_version='0.1.0', kind='operational-health', assessed_at=runs[0]['assessed_at'],
                   counts={state:counts[state] for state in findings.STATES},
                   incomplete=sum(not r['complete'] for r in runs), runs=len(runs), gaps=gaps,
                   sources=[run['properties'] for run in runs if 'properties' in run])
    headers = ['Host', 'Observed (UTC)', 'Rule', 'Resource', 'Result', 'Severity', 'Evidence', 'Record']
    table = []
    for run in runs:
        titles = {r['id']: r['title'] for r in run['rules']}
        for row in run['evaluations']:
            target = row['target']
            proof = row['evidence'][0]
            table.append([target['host_id'], proof['observed_at'], row['rule_id']+' '+titles[row['rule_id']],
                          target['resource_id'], row['status'], row.get('finding', {}).get('severity','—'),
                          f"{row['reason']} · {proof['actual']} / expected {proof['expected']}", proof['record_id']])
    order = ('fail', 'error', 'unknown', 'pass', 'not_applicable')
    table.sort(key=lambda row: order.index(row[4]))
    title = 'Operational Health'
    note = ' · '.join(f'{s} {n}' for s,n in summary['counts'].items()) + f" · incomplete runs {summary['incomplete']}"
    stamp = datetime.now(ZoneInfo('Asia/Taipei')).strftime('%Y-%m-%d %H:%M:%S')
    footer = 'Last modified: '+stamp
    web = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;color:#1e3731;max-width:76rem;margin:auto;padding:1.25rem;overflow-wrap:anywhere}}
h1{{margin:0}}header{{border-bottom:3px solid #00715a}}section{{padding:.8rem 1rem;background:#fff5de;margin:1rem 0}}
article{{border-bottom:1px solid #c9dbd6;padding:1rem 0}}h2,h3,p{{margin:.3rem 0}}
.fail,.error{{color:#a32525}}.unknown{{color:#875005}}.pass{{color:#00634f}}
small,footer{{color:#52685e}}footer{{margin-top:1.8rem}}
</style></head><body><header><h1>{title}</h1><p>{note}</p>
<small>Assessed {escape(summary['assessed_at'])} · Retained observations only</small></header>"""
    if gaps:
        web += '<section><h2>Coverage gaps</h2>'+''.join('<p>'+escape(g)+'</p>' for g in gaps)+'</section>'
    for state in order:
        if not counts[state]:
            continue
        web += f'<h2 class="{state}">{state.replace("_", " ").title()} ({counts[state]})</h2>'
        for values in table:
            if values[4] != state:
                continue
            host, observed, rule, resource, _, severity, proof, record = map(escape, values)
            label = '' if severity == '—' else f' · {severity}'
            web += (f'<article><h3>{host} · {resource}{label}</h3><p>{rule}</p><p>{proof}</p>'
                    f'<small>Observed {observed}</small><details><summary>Source record</summary>'
                    f'<code>{record}</code></details></article>')
    web += '<footer>'+footer+'</footer></body></html>'

    def md(value):
        return ''.join(f'&#{ord(c)};' if c in r'\|<>[]`*_&' else c for c in ' '.join(value.splitlines()))

    markdown = f'# {title}\n\n{note}\n\n'+''.join('- '+md(g)+'\n' for g in gaps)
    markdown += '\n| '+' | '.join(headers)+' |\n|'+' --- |'*len(headers)+'\n'
    markdown += ''.join('| '+' | '.join(map(md,row))+' |\n' for row in table)+f'\n*{footer}*\n'
    files = [('html','text/html',web.encode()), ('md','text/markdown',markdown.encode()),
             ('json','application/json',json.dumps(summary,ensure_ascii=False).encode()),
             ('findings.json','application/json',json.dumps(document,ensure_ascii=False).encode()),
             ('sarif',sarif.MEDIA_TYPE,encoded)]
    artifacts = []
    for extension, media, content in files:
        name = 'operational-health.'+extension
        with (directory/name).open('xb') as stream:
            stream.write(content)
        artifacts.append(dict(path=name,title=title+' · '+extension,media_type=media))
    return summary, artifacts
