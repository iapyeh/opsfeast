"""Read-only ESXCLI network sources for ESXi Inventory recipes."""
import ipaddress
import re
import shlex

NIC_STATE = 'LC_ALL=C esxcli network nic list'
VMK_INTERFACES = 'esxcli network ip interface list'
NETSTACKS = 'esxcli network ip netstack list'
DNS = 'esxcli network ip dns server list'
CONNECTIONS = 'esxcli network ip connection list'


def _table(text):
    lines = [line.split() for line in text.splitlines() if line.strip()]
    if len(lines) < 2 or not all(set(word) == {'-'} for word in lines[1]):
        raise ValueError('unrecognized ESXCLI table')
    return lines[0], lines[2:]


def nic_states(text):
    columns, rows = _table(text)
    prefix = ['Name', 'PCI', 'Device', 'Driver']
    has_admin = columns[4:6] == ['Admin', 'Status']
    label = 6 if has_admin else 4
    if columns[:4] != prefix or columns[label:label + 2] != ['Link', 'Status']:
        raise ValueError('unrecognized ESXCLI NIC columns')
    index = 4 if has_admin else 3
    result = []
    seen = set()
    for row in rows:
        if (len(row) <= index or not re.fullmatch(r'vmnic[0-9]+', row[0])
                or row[0] in seen or row[index].upper() not in ('UP', 'DOWN')):
            raise ValueError('invalid ESXCLI NIC link state')
        seen.add(row[0])
        result.append({'name': row[0], 'state': row[index].upper()})
    return result


def vmkernel_interfaces(text):
    rows = {}
    current = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if re.fullmatch(r'vmk[0-9]+', line):
            if line in rows:
                raise ValueError('duplicate VMkernel interface')
            current = rows.setdefault(line, {'name': line})
        elif current is not None:
            key, _, value = line.partition(':')
            value = value.strip()
            if key == 'MAC Address':
                current['mac'] = value
            elif key == 'MTU':
                current['mtu'] = int(value)
        else:
            raise ValueError('unrecognized ESXCLI VMkernel interface')
    return list(rows.values())


def netstacks(text):
    keys = [match.group(1).strip() for match in re.finditer(r'^\s*Key:[ \t]*(.+)$', text, re.M)]
    if (not 1 <= len(keys) <= 64 or len(set(keys)) != len(keys)
            or any(not re.fullmatch(r'[ -~]{1,128}', key) for key in keys)):
        raise ValueError('invalid or incomplete ESXCLI TCP/IP stack listing')
    return keys


def routes(text):
    if not text.strip():
        return []
    columns, rows = _table(text)
    if columns not in (['Network', 'Netmask', 'Gateway', 'Interface'],
                       ['Network', 'Netmask', 'Gateway', 'Interface', 'Source']):
        raise ValueError('unrecognized ESXCLI route columns')
    if any(len(row) != len(columns) for row in rows):
        raise ValueError('incomplete ESXCLI route row')
    return [dict(zip((column.lower() for column in columns), row)) for row in rows]


def dns_servers(text):
    match = re.fullmatch(r'\s*DNSServers:[ \t]*(.*?)\s*', text, re.S)
    if not match:
        raise ValueError('unrecognized ESXCLI DNS output')
    return [str(ipaddress.ip_address(value)) for value in re.split(r'[,\s]+', match[1]) if value]


def listening_endpoints(text):
    if not text.strip():
        return []
    columns, rows = _table(text)
    if columns[:10] != ['Proto', 'Recv', 'Q', 'Send', 'Q', 'Local', 'Address', 'Foreign', 'Address', 'State']:
        raise ValueError('unrecognized ESXCLI connection columns')
    endpoints = []
    for row in rows:
        protocol = row[0].lower()
        if protocol in ('ip', 'ip6', 'raw'):
            continue
        if len(row) < 5 or protocol not in ('tcp', 'tcp6', 'udp', 'udp6'):
            raise ValueError('unrecognized ESXCLI connection row')
        tcp = protocol.startswith('tcp')
        if tcp:
            if len(row) < 6:
                raise ValueError('missing ESXCLI TCP state')
            if row[5].upper() != 'LISTEN':
                continue
        local, peer = row[3:5]
        address, separator, port = local.rpartition(':')
        if not address or not separator or not re.fullmatch(r'[0-9]{1,5}', port) or int(port) > 65535:
            raise ValueError('invalid ESXCLI local endpoint')
        if not tcp and int(port) == 0:
            continue
        endpoints.append({'protocol': protocol, 'state': 'LISTEN' if tcp else 'BOUND',
                          'local': local, 'peer': peer})
    return endpoints


def collect_scopes(probe, probes, stacks, discovery, queries):
    """Retain each successful query, including empty results, with stack provenance."""
    results, sources = [], [discovery]
    for stack in stacks or ['defaultTcpipStack']:
        for base, family, parser in queries:
            command = f'{base} --netstack={shlex.quote(stack)}'
            entries, source = probe(command, parser)
            sources.append(source)
            if entries == [] and (source.get('stderr') or '').strip():
                source.update(status='failed', reason_code='probe_or_parse_failed')
            if source['status'] == 'success':
                scope = {'stack': stack, 'command': command, 'entries': entries}
                if family is not None:
                    scope['family'] = family
                results.append(scope)
    incomplete = any(source['status'] != 'success' for source in sources)
    aggregate = {
        'id': f'probe-{len(probes) + 1}', 'command': None,
        'status': 'success' if results else 'failed',
        'reason_code': 'network_scope_incomplete' if incomplete else None,
        'exitcode': None, 'error_type': None,
        'started_at': discovery['started_at'], 'observed_at': max(s['observed_at'] for s in sources),
        'input_source_ids': [source['id'] for source in sources],
    }
    probes.append(aggregate)
    return results or None, aggregate
