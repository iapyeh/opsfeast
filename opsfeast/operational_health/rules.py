"""Decisions over allowlisted fields of validated retained observations."""
from math import isfinite

from opsfeast import findings
from inventory_attention import resolve, threshold_level
from observation_store import timestamp

RULES = {}


def catalog(domain, category, entries):
    for index, (severity, title) in enumerate(entries, 1):
        key = f'OPS-{domain}-{index:03}'
        RULES[key] = dict(id=key, version='1.0.0', category=category, severity=severity, title=title)


catalog('MYSQL', 'replication', [
    ('high', 'Replication I/O thread not running'),
    ('high', 'Replication SQL thread not running'),
    ('high', 'Replication error reported'),
    ('medium', 'Replication delay exceeds policy'),
    ('high', 'Unexpected replication source'),
    ('high', 'Required replication channel missing')])
catalog('DISK', 'storage', [
    ('critical', 'Physical drive reported unhealthy'),
    ('critical', 'Physical drive failure predicted'),
    ('high', 'Physical disk count mismatch')])
catalog('RAID', 'storage', [
    ('critical', 'RAID volume reported unhealthy'),
    ('high', 'RAID volume count mismatch'),
    ('critical', 'Required boot mirror missing'),
    ('critical', 'Invalid boot mirror configuration'),
    ('high', 'Storage controller reported unhealthy')])
catalog('FS', 'capacity', [('medium', 'Filesystem use at or above limit')])
catalog('CPU', 'performance', [('medium', 'CPU utilization at or above limit')])
catalog('MEM', 'capacity', [('medium', 'Available memory at or below limit')])
catalog('LOAD', 'performance', [('medium', 'Five-minute load per CPU at or above limit')])


def evidence(record, field, actual, expected, observed=None):
    declaration = record['retention_definition']
    return dict(contract=declaration['contract'], contract_version=declaration['version'],
                record_id=record['record_id'], observed_at=observed or record['observed_at'],
                recipe=record['recipe_reference'], basis='retained', property=field,
                actual=actual, expected=expected)


class Assessment:
    def __init__(self, record, scope):
        self.record = record
        self.data = record['data']
        self.scope = scope
        self.rows = []
        self.gaps = []

    def add(self, code, kind, resource, field, actual, expected, state, *, reason=None,
            at=None, severity=None, extra=None):
        rule = RULES['OPS-' + code]
        target = dict(host_id=self.record['host_id'], resource_type=kind,
                      resource_id=resource, scope=self.scope)
        proof = evidence(self.record, field, actual, expected, at)
        row = dict(rule_id=rule['id'], target=target, status=state, reason=reason or field,
                   evidence=[proof] + (extra or []))
        if state == 'fail':
            message = f"{rule['title']} on {resource}. Observed {actual}, expected {expected}."
            row['finding'] = findings.finding(rule, target, message, severity=severity)
        self.rows.append(row)

    def replication(self):
        limit = self.data['policy']['max_delay_seconds']
        for instance in self.data['instances']:
            name = instance['instance']
            at = instance['observed_at']
            if instance['cleanup'] != 'confirmed':
                self.gaps.append(f'{name}: cleanup unconfirmed')
            reason = instance['reason']
            missing = reason == 'expected_channel_missing'
            state = ('fail' if missing else 'error' if reason in ('query_failed', 'probe_failed', 'timeout')
                     else 'unknown' if instance['health'] == 'unknown' and not instance['channels']
                     else 'not_applicable')
            if state != 'not_applicable' or not instance['channels']:
                self.add('MYSQL-006', 'mysql-instance', name, 'expected_channels', reason,
                         'all required channels present', state, at=at, reason=reason)
            for ch in instance['channels']:
                # Empty channel denotes the default. Keep it distinct from a literal "default".
                resource = f"{name}/{ch['channel']}" if ch['channel'] else f'{name}/'
                for code, field in [('001', 'io_running'), ('002', 'sql_running')]:
                    value = ch[field]
                    self.add('MYSQL-'+code, 'mysql-channel', resource, field, value, 'Yes',
                             'unknown' if value is None else 'pass' if value == 'Yes' else 'fail', at=at)
                errors = [ch['last_io_errno'], ch['last_sql_errno']]
                state = ('fail' if 'replication_error' in ch['reasons'] or ch.get('error_text') or any(errors)
                         else 'unknown' if None in errors else 'pass')
                self.add('MYSQL-003', 'mysql-channel', resource, 'replication_errors',
                         dict(codes=errors, error_reported=state == 'fail'), 'no errors', state, at=at)
                delay = ch['delay_seconds']
                self.add('MYSQL-004', 'mysql-channel', resource, 'delay_seconds', delay, f'<= {limit}',
                         'unknown' if delay is None else 'fail' if delay > limit else 'pass', at=at)
                source, expected = ch['source_host'], ch['expected_source']
                self.add('MYSQL-005', 'mysql-channel', resource, 'source_host', source, expected,
                         'not_applicable' if not expected else 'unknown' if not source else
                         'pass' if source == expected else 'fail', at=at)
                if ch['health'] == 'unknown' or 'incomplete_status' in ch['reasons']:
                    self.gaps.append(f'{resource}: incomplete channel status')

    def storage(self):
        data = self.data
        states = {'HEALTHY':'pass', 'UNHEALTHY':'fail', 'UNKNOWN':'unknown'}
        counts = {'MATCH':'pass', 'MISMATCH':'fail', 'UNVERIFIED':'unknown', 'NOT CONFIGURED':'not_applicable'}
        for key, entry in data['coverage'].items():
            if entry['status'] not in ('complete', 'not_applicable'):
                self.gaps.append(f"{key}: {entry['status']}")
        for disk in data['physical_drives']:
            resource = f"{disk.get('controller') or disk.get('logical_device') or '-'}/{disk['address']}"
            prediction = disk['health_reason'] == 'racadm_failure_predicted'
            if not prediction:
                self.add('DISK-001', 'physical-drive', resource, 'health', disk['health'], 'HEALTHY',
                         states[disk['health']], reason=disk['health_reason'])
            flag = (disk.get('details') or {}).get('FailurePredicted')
            if prediction or flag is not None:
                self.add('DISK-002', 'physical-drive', resource, 'FailurePredicted', flag, 'No',
                         'fail' if prediction else 'pass' if str(flag).lower() in ('no','false','0') else 'unknown')
        for group in data['disk_groups']:
            self.add('DISK-003', 'disk-group', group['role'], 'observed', group['observed'],
                     group['expected'], counts[group['count_status']], reason=group['count_status'])
        for volume in data['virtual_drives'] + data['md_arrays']:
            key = (volume.get('id') or volume.get('path') or volume.get('logical_device')
                   or volume.get('summary', {}).get('DG/VD'))
            if key is None:
                self.gaps.append('RAID volume identity unavailable')
                continue
            self.add('RAID-001', 'raid-volume', f"{volume.get('controller') or '-'}/{key}",
                     'health', volume['health'], 'HEALTHY', states[volume['health']], reason=volume['health_reason'])
        raid = data['summary']['raid_volumes']
        self.add('RAID-002', 'raid-set', 'volumes', 'observed', raid['observed'], raid['expected'],
                 counts[raid['count_status']], reason=raid['count_status'])
        if raid['health'] == 'UNKNOWN':
            self.gaps.append('RAID health unverified')
        if data['summary']['physical_disks']['health'] == 'UNKNOWN':
            self.gaps.append('physical health unverified')
        codes = {item['code']: item['severity'] for item in data['findings']}
        required = any(g['role']=='boot' and g['expected'] is not None for g in data['disk_groups'])
        missing = 'boot_mirror_missing' in codes
        presence = ('not_applicable' if not required else 'fail' if missing else
                    'unknown' if not raid['enumeration_complete'] else 'pass')
        layout = ('not_applicable' if missing or not required else 'fail' if 'boot_mirror_invalid' in codes
                  else 'unknown' if 'boot_mirror_unverified' in codes else presence)
        for code, state, field in [('003', presence, 'boot_mirror_missing'), ('004', layout, 'boot_mirror_invalid')]:
            self.add('RAID-'+code, 'raid-set', 'boot', field, field in codes, False, state)
        controller = codes.get('controller_health_requires_attention')
        self.add('RAID-005', 'controller-set', 'controllers', 'controller_health_requires_attention',
                 controller, 'no reported faults', 'fail' if controller == 'critical' else
                 'unknown' if controller or data['coverage']['controllers']['status'] != 'complete'
                 else 'pass' if data['controllers'] else 'not_applicable')

    def metrics(self, capacity, baseline, override):
        from recipe_settings import merge
        policy = resolve(merge(self.data['attention_policy'], override))
        if not policy['enabled']:
            self.gaps.append('attention disabled')
            return
        connection = self.data.get('connection_evidence', {})
        if connection and (not connection['cleanup_verified'] or not connection['restoration_verified']):
            self.gaps.append('collection cleanup or restoration unconfirmed')
        if self.data['status'] != 'success':
            self.gaps.append('partial inventory coverage')
        specs = [('FS', 'storage.filesystems.used_percent', 'filesystem_used_percent', None)] if capacity else [
            ('CPU', 'metrics.cpu_utilization_percent', 'cpu_utilization_percent', None),
            ('MEM', 'metrics.memory_available_bytes', 'memory_available_percent', 'hardware.memory_total_bytes'),
            ('LOAD', 'metrics.load_5m', 'load_5m_per_cpu', 'hardware.logical_cpus')]
        for code, field, metric, denominator in specs:
            limits = policy['thresholds'][metric]
            for sample in samples(self.record, field) or [{}]:
                keys = sample.get('keys', {})
                resource = (keys.get('mountpoint') or keys.get('name')) if capacity else metric
                value = number(sample)
                at = sample.get('observed_at') or self.record['observed_at']
                extra = []
                if denominator:
                    bases = samples(baseline, denominator) if baseline else []
                    base = bases[0] if len(bases)==1 else {}
                    total = number(base)
                    if base:
                        extra.append(evidence(baseline, denominator, total, '> 0', base.get('observed_at')))
                    if value is None or not total or timestamp(base['observed_at']) > timestamp(at):
                        value = None
                    else:
                        value = value / total * (100 if code == 'MEM' else 1)
                if not resource or value is None or not isfinite(value) or (code != 'LOAD' and value > 100):
                    state, severity = 'unknown', None
                else:
                    level = threshold_level(metric, value, policy['thresholds'])
                    state = 'fail' if level else 'pass'
                    severity = 'critical' if level == 'critical' else 'medium'
                self.add(code+'-001', 'filesystem' if capacity else 'host-metric', resource or 'unidentified',
                         metric, value, limits, state, at=at, severity=severity, extra=extra)
                if denominator:
                    self.rows[-1]['properties'] = {'sample_property': field, 'sample_value': number(sample)}


def samples(record, field):
    return [s for g in record['data']['groups'] for s in g['samples'] if s['property'] == field]


def number(sample):
    value = sample.get('value')
    if sample.get('status') == 'success' and type(value) in (int, float) and isfinite(value) and value >= 0:
        return value
