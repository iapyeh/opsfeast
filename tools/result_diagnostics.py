"""Read-only, bounded failure evidence for saved operation/report results."""
import json
import re

from console_output import cell
from recipe_reports import result_path, show_result
from opsfeast import ConfigError
from opsfeast.inventory import esxi_hardware, esxi_metrics, esxi_storage
from opsfeast.recipe_command_view import saved_probe_command
from opsfeast.recipe_command_trace import bounded


def excerpt(value):
    if not isinstance(value,str) or not value:
        return None
    lines=value.splitlines()
    selected=lines[:4]
    text='\n'.join(selected)
    clipped=len(lines)>4 or len(text)>400
    return {'text':text[:400],'clipped':clipped}


def sample_probe_evidence(probe):
    command = saved_probe_command(probe)
    if command is None:
        return {}
    evidence = {'command': command, 'exitcode': probe.get('exitcode')}
    for name in ('stdout', 'stderr'):
        value = probe.get(name)
        if isinstance(value, str) and (value or name == 'stdout'):
            text, clipped = bounded(value, 8192)
            evidence[name] = {'text': text, 'clipped': clipped}
        if probe.get(name + '_truncated'):
            evidence[name + '_truncated'] = True
    return evidence


def coverage_gaps(raw):
    """Group incomplete requested properties, including platform support gaps."""
    probes = {p.get('id'): p for p in (raw.get('probes') or []) if isinstance(p, dict)}
    grouped = {}
    groups = raw.get('groups')
    if not isinstance(groups, list): return []
    for group in groups:
        samples = group.get('samples') or []
        block_samples = {}
        for sample in samples:
            name = sample.get('property', '')
            if name.startswith('storage.block_devices.'):
                block_samples.setdefault(name, []).append(sample)
        def ipv4_only(c):
            return raw.get('platform') == 'esxi' and c.get('property','').startswith('network.ipv6.') and probes.get(c.get('source_id'),{}).get('command') == 'esxcli network ip interface ipv4 get'
        coverage_by_field = {c['property']: c for c in group.get('coverage') or []}
        incomplete = {name: c for name, c in coverage_by_field.items() if not c.get('complete') or ipv4_only(c)}
        for sample in samples:
            name = sample.get('property', 'unknown')
            if (sample.get('reason_code') == esxi_metrics.LOAD_RATIO_NA
                    and coverage_by_field.get(name, {}).get('complete')):
                continue
            if sample.get('status') != 'success':
                incomplete.setdefault(name, sample)
        for name, coverage in incomplete.items():
            source_id = coverage.get('source_id')
            probe = probes.get(source_id, {})
            bad = next((s for s in samples if s.get('property') == name and s.get('status') != 'success'), {})
            reason = 'ipv6_not_collected' if ipv4_only(coverage) else bad.get('reason_code') or probe.get('reason_code') or 'value_not_reported'
            if (raw.get('platform') == 'esxi' and name in ('network.routes', 'network.dns_servers', 'network.listening_endpoints')
                    and probe.get('status') == 'not_supported' and not probe.get('command')):
                reason = 'network_not_collected'
            if raw.get('platform') == 'esxi' and reason == 'unsupported_platform_or_probe' and probe.get('command') == 'uname -s':
                if name.startswith('storage.inodes.'):
                    reason = 'esxi_inodes_not_collected'
                elif name.startswith('storage.swap.'):
                    reason = 'esxi_swap_pool_not_collected'
            if (raw.get('platform') == 'esxi' and name == 'system.virtualization'
                    and reason == 'value_not_reported' and probe.get('command') == esxi_hardware.PLATFORM
                    and probe.get('status') == 'success'):
                # Reinterpret only an intact, successful saved hardware response.
                if not probe.get('stdout_truncated'):
                    try:
                        _, evidence_reason = esxi_hardware.virtualization(
                            esxi_hardware.platform_fields(probe.get('stdout') or ''))
                        reason = evidence_reason or esxi_hardware.UNCONFIRMED
                    except ValueError:
                        reason = esxi_hardware.UNCONFIRMED
                else:
                    reason = esxi_hardware.UNCONFIRMED
            device_samples = block_samples.get(name, [])
            missing = [s for s in device_samples if s.get('status') != 'success']
            if missing and all(s.get('keys', {}).get('name') for s in missing):
                esxi_size = raw.get('platform') == 'esxi' and name == esxi_storage.SIZE_PROPERTY
                processors = esxi_storage.saved_processors(probes, source_id) if esxi_size else set()
                collected = {s.get('keys', {}).get('name') for s in device_samples if s.get('status') == 'success'} - {None}
                missing_devices = {s['keys']['name'] for s in missing} - processors
                for sample in missing:
                    device = sample['keys']['name']
                    identifier = sample.get('source_id') or source_id
                    evidence = probes.get(identifier, {})
                    cause = sample.get('reason_code') or evidence.get('reason_code') or reason
                    if device in processors:
                        cause = esxi_storage.PROCESSOR_CAPACITY_NA
                    elif esxi_size and cause == esxi_storage.PROCESSOR_CAPACITY_NA:
                        cause = 'value_not_reported'
                    # A device list and its counts apply to exactly one property.
                    key = (group.get('id'), identifier, cause, name)
                    row = grouped.setdefault(key, {
                        'job': group.get('id'), 'source_id': identifier, 'reason_code': cause,
                        'observed_at': evidence.get('observed_at', sample.get('observed_at')),
                        'properties': [name], 'devices': [],
                    })
                    if saved_probe_command(evidence):
                        row['has_source_command'] = True
                    if collected and cause != esxi_storage.PROCESSOR_CAPACITY_NA:
                        row['device_coverage'] = {'collected': len(collected), 'missing': len(missing_devices)}
                    row['devices'].append(device)
                continue
            sources = [(source_id, probe, reason)]
            if reason in ('network_scope_incomplete', 'storage_scope_incomplete'):
                failed = [probes[child] for child in probe.get('input_source_ids', [])
                          if child in probes and probes[child].get('status') != 'success']
                if failed:
                    sources = [(child['id'], child, child.get('reason_code') or reason) for child in failed]
            for identifier, evidence, cause in sources:
                key = (group.get('id'), identifier, cause)
                row = grouped.setdefault(key, {'job': group.get('id'), 'source_id': identifier, 'reason_code': cause,
                                               'observed_at': evidence.get('observed_at', coverage.get('observed_at')),
                                               'properties': []})
                if cause not in ('ipv6_not_collected', 'esxi_inodes_not_collected', 'esxi_swap_pool_not_collected', esxi_metrics.TASK_LOAD_NA) and isinstance(identifier, str) and saved_probe_command(evidence):
                    row['has_source_command'] = True
                row['properties'].append(name)
    for row in grouped.values():
        row['properties'] = sorted(set(row['properties']))
        if 'devices' in row:
            devices = sorted(set(row['devices']))
            row['devices'] = devices[:20]
            if len(devices) > 20:
                row['omitted_devices'] = len(devices) - 20
    return list(grouped.values())


def collected_samples(raw, offset, *, properties=None):
    """Return one page of successful inventory samples, scoped to this result."""
    samples = ((group, sample) for group in (raw.get('groups') or [])
               for sample in (group.get('samples') or [])
               if sample.get('status') == 'success' and 'value' in sample
               and (properties is None or sample.get('property') in properties))
    definitions = raw.get('property_definitions') or {}
    entries = []
    count = 0
    for group, sample in samples:
        if offset <= count < offset + 50:
            value = sample['value']
            value_text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            name = sample.get('property')
            entry = {'job': group.get('id'), 'property': name,
                            'keys': sample.get('keys') or {}, 'value_text': value_text[:2048],
                            'value_truncated': len(value_text) > 2048,
                            'observed_at': sample.get('observed_at')}
            if name in esxi_metrics.LOAD_RATIO_PROPERTIES:
                entry.update(unit=definitions.get(name, {}).get('unit'), source_id=sample.get('source_id'))
            entries.append(entry)
        count += 1
    return {'items': entries, 'total': count,
            'next_offset': offset + len(entries) if offset + len(entries) < count else None}


def recovered_inventory_probes(raw, probes):
    """Identify known fallback chains in older results without complete provenance."""
    path = 'PATH="$PATH:/usr/sbin:/sbin" '
    path_retries = {}
    text_retries = {}
    for args in ('address show', 'route show table all'):
        original = 'ip -j ' + args
        path_retries[path + original] = original
        for prefix in ('', path):
            text_retries[prefix + 'LC_ALL=C ip ' + args] = (prefix + original, 'j')
    columns = 'NAME,TYPE,SIZE,FSTYPE,MOUNTPOINT,MODEL'
    text_retries['LC_ALL=C lsblk -b -P -o ' + columns] = ('lsblk -b -J -o ' + columns, 'J')

    used = {row.get('source_id') for group in (raw.get('groups') or [])
            for key in ('coverage', 'samples') for row in (group.get(key) or [])}
    recovered = set()
    for index in range(len(probes) - 1, 0, -1):
        current = probes[index]
        command = current.get('command')
        if not isinstance(command, str) or (current.get('status') != 'success' and index not in recovered):
            continue
        previous = probes[index - 1]
        prior_id = previous.get('id')
        if (prior_id and prior_id in used) or previous.get('status') != 'unavailable':
            continue
        # Routine receipts concatenate independent probe lists and prefix their IDs.
        first, second = (str(probe.get('id', '')).partition('-probe-') for probe in (previous, current))
        if first[1] and second[1] and first[0] != second[0]:
            continue
        if command in path_retries and previous.get('command') == path_retries[command]:
            if previous.get('exitcode') == 127 and previous.get('reason_code') == 'command_not_found':
                recovered.add(index - 1)
        if command in text_retries:
            attempted, option = text_retries[command]
            if previous.get('command') == attempted and previous.get('reason_code') == 'command_failed':
                pattern = rf'''(?:option\s+["']?-{option}["']?\s+is\s+unknown|(?:invalid|unrecognized) option.*["']{option}["'])'''
                stderr = previous.get('stderr')
                if isinstance(stderr, str) and re.search(pattern, stderr, re.I):
                    recovered.add(index - 1)
    return recovered


def unresolved_probe_ids(raw, probes, coverage):
    """Use final property provenance when all requested groups provide it."""
    groups = raw.get('groups') or []
    if not groups or any(not group.get('coverage') for group in groups):
        return None
    by_id = {probe.get('id'): probe for probe in probes}
    samples = [sample for group in groups for sample in (group.get('samples') or [])]
    sources = [entry.get('source_id') for group in groups for entry in group['coverage']]
    sources.extend(sample.get('source_id') for sample in samples)
    if any(not source or source not in by_id for source in sources):
        return None
    pending = [gap['source_id'] for gap in coverage]
    pending.extend(sample.get('source_id') for sample in samples if sample.get('status') != 'success')
    unresolved = set()
    while pending:
        source = pending.pop()
        if source in unresolved:
            continue
        unresolved.add(source)
        pending.extend(by_id.get(source, {}).get('input_source_ids') or [])
    return unresolved


def diagnose(root, identifier, *, limit=5, kind=None, sample_offset=None):
    """Use known evidence fields, never search arbitrary payloads or reconnect."""
    if type(limit) is not int or not 1<=limit<=50:
        raise ConfigError('diagnosis limit must be between 1 and 50')
    if sample_offset is not None and (type(sample_offset) is not int or sample_offset < 0):
        raise ConfigError('invalid collected sample offset')
    raw=show_result(root,identifier,kind=kind)
    samples = {} if sample_offset is None else {'collected_samples': collected_samples(raw, sample_offset)}
    resolved=result_path(root,identifier).relative_to(root).as_posix()
    issues=[]
    def add(stage,reason=None,error_type=None,**details):
        issues.append(dict(stage=stage,reason_code=reason,error_type=error_type,**details))
    errors=raw.get('execution_errors') or []
    for error in errors:
        if isinstance(error,dict):
            add(error.get('stage','execution'),error.get('reason_code'),error.get('error_type') or error.get('type'))
    if raw.get('cleanup_error') and not any(i['stage']=='cleanup' for i in issues):
        add('cleanup','cleanup_failed',raw['cleanup_error'])
    for key in ('retention','content_update','operation_recording'):
        receipt=raw.get(key) or {}
        if receipt.get('status')=='failed':
            add(key,receipt.get('reason_code') or key+'_failed',receipt.get('error_type'))
            for consumer in receipt.get('consumers',[]):
                if isinstance(consumer,dict) and consumer.get('status')=='failed':
                    add(key,consumer.get('reason_code'),consumer.get('error_type'),consumer=consumer.get('consumer'))
    access=raw.get('access') or {}
    if access.get('degraded'):
        add('access','fallback_user')
    probes=raw.get('probes')
    if not isinstance(probes,list):
        probes=(raw.get('collection_process') or {}).get('probes',raw.get('sources',[]))
    probes=[p for p in probes if isinstance(p,dict)]
    probes_by_id = {probe['id']: probe for probe in probes if probe.get('id')}
    coverage = coverage_gaps(raw)
    unresolved = unresolved_probe_ids(raw, probes, coverage)
    recovered = recovered_inventory_probes(raw, probes) if unresolved is None else set()
    skipped=0
    failed_ids=set()
    for index,probe in enumerate(probes):
        if index in recovered:
            continue
        state=probe.get('status')
        if state is None:
            if probe.get('exitcode')==0 and not probe.get('error'):
                continue
            if probe.get('exitcode') is None and not probe.get('error'):
                continue
            state='failed'
        error=probe.get('error') if isinstance(probe.get('error'),dict) else {}
        reason=probe.get('reason_code') or error.get('code')
        if reason in ('network_scope_incomplete', 'storage_scope_incomplete') and probe.get('input_source_ids'):
            continue
        if state in ('skipped','not_supported','unsupported') or (state=='not_attempted' and reason in (None,'not_attempted')) or reason=='unsupported_platform_or_probe':
            skipped+=1
            continue
        if state=='success':
            continue
        if unresolved is not None and probe.get('id') not in unresolved:
            continue
        # Synthetic acquisition gaps merely repeat the outer execution error.
        if not probe.get('command') and errors:
            continue
        failed_ids.add(probe.get('id'))
        add('probe',reason or state,probe.get('error_type') or error.get('type'),probe_id=probe.get('id'),
            command=probe.get('command'),exitcode=probe.get('exitcode'),
            stdout=excerpt(probe.get('stdout')),stderr=excerpt(probe.get('stderr')),
            stdout_truncated=probe.get('stdout_truncated',False),stderr_truncated=probe.get('stderr_truncated',False))
    gaps={}
    for group in raw.get('groups',[]):
        for sample in group.get('samples',[]):
            if sample.get('status')!='success':
                reason=sample.get('reason_code')
                if (sample.get('property') == esxi_storage.SIZE_PROPERTY and
                        any(row['source_id'] == sample.get('source_id')
                            and sample.get('keys', {}).get('name') in row.get('devices', []) for row in coverage)):
                    continue
                if (sample.get('property') == 'system.virtualization' and
                        any(row['source_id'] == sample.get('source_id') and row['reason_code'] in (esxi_hardware.BARE_METAL, esxi_hardware.UNCONFIRMED)
                            for row in coverage)):
                    continue
                if reason in ('unsupported_platform_or_probe','network_scope_incomplete','storage_scope_incomplete','esxi_swap_pool_not_collected','esxi_load_normalized','esxi_memory_semantics_differ',esxi_metrics.TASK_LOAD_NA,esxi_metrics.LOAD_RATIO_NA) or sample.get('source_id') in failed_ids or errors:
                    continue
                key=(sample.get('source_id'),reason)
                gaps.setdefault(key,set()).add(sample.get('property','unknown'))
    for (source,reason),properties in gaps.items():
        add('samples',reason or 'value_not_reported',probe_id=source,properties=sorted(properties),
            **sample_probe_evidence(probes_by_id.get(source, {})))
    selected=issues[:limit]
    ipv6_empty = next(({'source_id': probe['id'], 'command': probe['command']}
                       for probe in probes if probe.get('id') and probe.get('command')
                       and probe.get('status') == 'success' and probe.get('reason_code') == 'ipv6_no_addresses'), None)
    successful_commands = {p.get('command'): p['id'] for p in probes
                           if p.get('id') and isinstance(p.get('command'), str) and p.get('status') == 'success'}
    network_empty = []
    if raw.get('platform') == 'esxi':
        for group in raw.get('groups') or []:
            for sample in group.get('samples') or []:
                if sample.get('status') != 'success' or sample.get('property') not in ('network.routes', 'network.dns_servers', 'network.listening_endpoints'):
                    continue
                value = sample.get('value')
                if not isinstance(value, list):
                    continue
                for scope in value:
                    if (isinstance(scope, dict) and scope.get('entries') == [] and isinstance(scope.get('stack'), str)
                            and isinstance(scope.get('command'), str) and scope['command'] in successful_commands):
                        network_empty.append({'property': sample['property'], 'stack': scope['stack'],
                                              'family': scope.get('family'),
                                              'source_id': successful_commands[scope['command']]})
    notes=[]
    if any(i['error_type'] for i in selected if i['stage']!='probe'):
        notes.append('Exception messages and source locations were not recorded; the exact failing key or line cannot be recovered from this result.')
    if not issues and not coverage and raw.get('status')!='success':
        notes.append('No specific failure evidence was recorded. The result does not establish a successful collection.')
    ignored_reasons = {
        esxi_hardware.BARE_METAL, esxi_storage.PROCESSOR_CAPACITY_NA,
        'esxi_swap_pool_not_collected', 'esxi_load_normalized', 'esxi_memory_semantics_differ',
        esxi_metrics.TASK_LOAD_NA,
    }
    esxi_load = collected_samples(raw, 0, properties=esxi_metrics.LOAD_RATIO_PROPERTIES)['items'] if raw.get('platform') == 'esxi' else []
    for row in esxi_load:
        row['has_source_command'] = bool(saved_probe_command(next((p for p in probes if p.get('id') == row['source_id']), {})))
    return {'diagnosis_version':'0.1.0','result_id':resolved,'requested_id':identifier,
            'host_id':raw.get('host_id'),'status':raw.get('status'),'reason_code':raw.get('reason_code'),
            'probe_count':len(probes),'unsupported_or_unattempted':skipped,'issue_count':len(issues),
            'shown_count':len(selected),'omitted_count':len(issues)-len(selected),'issues':selected,'notes':notes,
            'coverage_gap_count':len({(row['job'], name) for row in coverage if row['reason_code'] not in ignored_reasons for name in row['properties']}),
            'only_ignored_fields': bool(coverage) and not issues and all(
                row['reason_code'] in ignored_reasons for row in coverage),
            'coverage_gaps':coverage[:limit], 'omitted_coverage_groups':max(0,len(coverage)-limit),
            **({'ipv6_empty': ipv6_empty} if ipv6_empty else {}),
            **({'network_empty': network_empty} if network_empty else {}),
            **({'esxi_load_samples': esxi_load} if esxi_load else {}), **samples}


def format_diagnosis(report):
    lines=['Result: '+cell(report['requested_id'])[:200], 'Host: '+cell(report.get('host_id') or 'Not recorded')[:200],
           'Status: '+cell(report.get('status') or 'unknown')[:100]+
           (' ('+cell(report['reason_code'])[:200]+')' if report.get('reason_code') else ''),
           'Problems: '+str(report['issue_count'])+'; unsupported/not attempted probes: '+str(report['unsupported_or_unattempted'])]
    if not report['issues'] and report.get('status')=='success':
        lines += ['No unresolved failures.']
    for index,issue in enumerate(report['issues'],1):
        title=' / '.join(cell(value) for value in (issue['stage'],issue.get('error_type'),issue.get('reason_code')) if value)
        lines += ['',str(index)+'. '+title[:400]]
        for name in ('command','probe_id','exitcode','consumer'):
            if issue.get(name) is not None:
                lines += ['   '+name+': '+cell(issue[name])[:400]]
        if issue.get('properties'):
            properties=issue['properties']
            lines += ['   properties: '+', '.join(cell(p) for p in properties[:5])+(' …' if len(properties)>5 else '')]
        for stream in ('stderr','stdout'):
            evidence=issue.get(stream)
            if evidence:
                lines += ['   '+stream+':',*['     '+cell(line) for line in evidence['text'].splitlines()]]
                if evidence['clipped'] or issue.get(stream+'_truncated'):
                    lines += ['     [excerpt/capture truncated; inspect the saved probe for available output]']
            elif issue.get(stream+'_truncated'):
                lines += ['   '+stream+': capture truncated; output unavailable']
    if report['omitted_count']:
        lines += ['',str(report['omitted_count'])+' more problems omitted; increase --limit (maximum 50).']
    if report.get('coverage_gaps'):
        lines += ['', 'Incomplete requested properties: '+str(report['coverage_gap_count'])]
        for gap in report['coverage_gaps']:
            lines += ['  '+cell(gap['job'])+' / '+cell(gap['reason_code']), '    '+', '.join(cell(p) for p in gap['properties'])]
            if scope := gap.get('device_coverage'):
                lines.append(f"    Partial device coverage ({scope['collected']} collected, {scope['missing']} missing)")
            if devices := gap.get('devices'):
                suffix = f" (+{gap['omitted_devices']} more)" if gap.get('omitted_devices') else ''
                lines.append('    Devices: '+', '.join(cell(device) for device in devices)+suffix)
        if report['omitted_coverage_groups']:
            lines += [str(report['omitted_coverage_groups'])+' more gap groups omitted; increase --limit (maximum 50).']
    if report['notes']:
        lines += ['',*report['notes']]
    if report.get('ipv6_empty'):
        lines += ['', 'VMkernel IPv6 addresses: query completed, no addresses returned.']
    for scope in report.get('network_empty', []):
        family = ' ' + cell(scope['family']) if scope.get('family') else ''
        lines += [f"{cell(scope['property'])}{family} ({cell(scope['stack'])}): query completed, no entries returned."]
    return '\n'.join(lines)
