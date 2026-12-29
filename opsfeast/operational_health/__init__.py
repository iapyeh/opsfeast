"""Offline Operational Health 0.1.0 over validated OpsFeast retention records."""
from collections import defaultdict
from datetime import datetime, timezone
import json

from opsfeast import ConfigError, findings
from observation_store import timestamp
from inventory_attention import resolve
from .rules import Assessment, RULES

REFERENCE = 'feast/report/operational-health'
MYSQL = 'database/mysql/check/replication'
STORAGE = 'system/storage/inventory/disks-raid'
FS = 'system/inventory/storage-capacity'
METRICS = 'system/inventory/resource-metrics'
HARDWARE = 'system/inventory/hardware'
SOURCES = (MYSQL, STORAGE, FS, METRICS)
INVENTORY = 'inventory-routine-observations'
CONTRACTS = {
    MYSQL: ('mysql-replication', 'mysql-replication', '0.1.0'),
    STORAGE: ('disks-raid', 'disks-raid', '0.4.0'),
    FS: ('inventory-storage-capacity', INVENTORY, '0.1.0'),
    METRICS: ('inventory-resource-metrics', INVENTORY, '0.1.0'),
    HARDWARE: ('inventory-hardware', INVENTORY, '0.1.0'),
}


def source(record):
    ref = record['recipe_reference'].removeprefix('bundle:')
    definition = record.get('retention_definition') or {}
    if record['kind'] == 'observation' and ref in CONTRACTS and CONTRACTS[ref] == (
            record['recipe_id'], definition.get('contract'), definition.get('version')):
        return ref


def origin(record):
    return tuple(record['origin'][key] for key in ('instance_id', 'namespace', 'host_id'))


def validate_selection(hosts, recipes, record_ids, attention):
    for values in (hosts, recipes, record_ids):
        if (not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values)
                or len(values) != len(set(values))):
            raise ConfigError('invalid_selection')
    if set(recipes) - set(SOURCES):
        raise ConfigError('invalid_recipe')
    resolve(attention)


def generate(records, *, hosts=None, recipes=None, record_ids=None, as_of='', attention=None):
    """Last record at cutoff per host, origin and source, or explicitly pinned records."""
    hosts = [] if hosts is None else hosts
    recipes = [] if recipes is None else recipes
    record_ids = [] if record_ids is None else record_ids
    attention = {} if attention is None else attention
    validate_selection(hosts, recipes, record_ids, attention)
    cutoff = timestamp(as_of) if as_of else None
    selected, hardware = {}, defaultdict(list)
    wanted = set(record_ids)
    for record in records:
        ref = source(record)
        host = record['host_id']
        if not ref or hosts and host not in hosts:
            continue
        observed = timestamp(record['observed_at'])
        if cutoff and observed > cutoff:
            continue
        identity = (host, origin(record))
        item = (observed, record['record_id'], record)
        if ref == HARDWARE:
            hardware[identity].append(item)
            continue
        if (recipes and ref not in recipes) or (wanted and item[1] not in wanted):
            continue
        key = (*identity, ref, item[1] if wanted else '')
        if key not in selected or item[:2] > selected[key][:2]:
            selected[key] = item
    if wanted and {item[1] for item in selected.values()} != wanted:
        raise ConfigError('missing_or_excluded_record')
    now = datetime.now(timezone.utc).isoformat()
    runs = []
    for (host, identity, ref, _), (observed, rid, record) in sorted(selected.items()):
        scope = json.dumps([*identity, ref], ensure_ascii=False, separators=(',', ':'))
        check = Assessment(record, scope)
        if ref == MYSQL:
            check.replication()
        elif ref == STORAGE:
            check.storage()
        else:
            earlier = [item for item in hardware[host, identity] if item[0] <= observed]
            base = max(earlier, key=lambda v: v[:2])[2] if earlier and ref == METRICS else None
            check.metrics(ref == FS, base, attention)
        ids = sorted({r['rule_id'] for r in check.rows})
        if not ids and not check.gaps:
            check.gaps.append('no assessable evidence')
        complete = not check.gaps and all(r['status'] not in ('unknown', 'error') for r in check.rows)
        runs.append(dict(producer='OpsFeast Operational Health', assessed_at=now,
                         rules=[RULES[k] for k in ids], complete=complete, omitted=0, gaps=check.gaps,
                         evaluations=check.rows, properties=dict(host=host, recipe=ref, record_id=rid,
                         observed_at=observed, attention_override=attention if ref in (FS, METRICS) else {})))
    pairs = {(k[0], k[2]) for k in selected}
    expected = recipes or (sorted({r for _, r in pairs}) if wanted else SOURCES)
    gaps = [f'{host}: {r} unavailable' for host in sorted(hosts or {h for h, _ in pairs})
            for r in expected if (host, r) not in pairs and (not wanted or recipes)]
    if not runs or gaps:
        runs.append(dict(producer='OpsFeast Operational Health', assessed_at=now, rules=[], evaluations=[],
                         complete=False, omitted=0, gaps=gaps or ['no matching retained observations']))
    document = dict(kind='opsfeast-findings', schema_version=findings.VERSION, runs=runs)
    findings.validate(document)
    return document
