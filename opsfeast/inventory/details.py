"""Bounded, allowlisted inventory details 0.1.0; no environment/argv/file crawl."""
from datetime import datetime, timezone
import csv
import io
import ipaddress
import json
import math
from pathlib import Path
import runpy
import re
import shlex
import time

VERSION = '0.1.0'
FIELDS = {
    'system': ('hostname', 'platform', 'system_name', 'system_version', 'kernel_name', 'kernel_release', 'architecture', 'uptime_seconds', 'timezone', 'virtualization'),
    'hardware': ('cpu_model', 'logical_cpus', 'memory_total_bytes', 'vendor', 'model', 'serial', 'uuid'),
    'storage': ('filesystems', 'block_devices'),
    'network': ('interfaces', 'routes', 'dns_servers', 'listening_endpoints'),
    'software': ('packages',),
    'services': ('services',),
}
MAX_OUTPUT = 262144
MAX_ITEMS = 2000
CAPTURE = runpy.run_path(str(Path(__file__).with_name("capture.py")))


def empty():
    return {section: {field: None for field in fields} for section, fields in FIELDS.items()}


def validate(data):
    if not isinstance(data, dict) or set(data) != set(FIELDS):
        raise ValueError('inventory sections differ from contract')
    for section, fields in FIELDS.items():
        if not isinstance(data[section], dict) or set(data[section]) != set(fields):
            raise ValueError('inventory fields differ from contract')
        for field, value in data[section].items():
            if value is not None:
                expected = list if section in ('storage', 'network', 'software', 'services') else (int, float) if field == 'uptime_seconds' else int if field in ('logical_cpus', 'memory_total_bytes') else str
                if not isinstance(value, expected) or isinstance(value, bool):
                    raise ValueError('inventory field type mismatch')
                if isinstance(value, (int, float)) and value < 0:
                    raise ValueError('negative inventory capacity')
            if value is not None and not isinstance(value, (str, int, float, list)) or isinstance(value, bool):
                raise ValueError('invalid inventory value')
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError('nonfinite inventory value')
            if isinstance(value, str) and (len(value) > MAX_OUTPUT or '\x00' in value):
                raise ValueError('invalid inventory text')
            if isinstance(value, list):
                if len(value) > MAX_ITEMS or any(not isinstance(row, dict) or any(not isinstance(k, str) or v is not None and not isinstance(v, (str, int, float, bool)) for k, v in row.items()) for row in value):
                    raise ValueError('invalid inventory table')
    json.dumps(data, allow_nan=False)
    return data


def csv_text(data):
    """Long-form portable CSV; missing values are empty cells, never NULL."""
    validate(data)
    stream = io.StringIO(newline='')
    writer = csv.writer(stream)
    writer.writerow(('section', 'field', 'item', 'attribute', 'value'))
    def cell(value):
        # Protect text opened by spreadsheet programs; numeric values stay numeric.
        if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
            return "'" + value
        return '' if value is None else value
    for section, values in data.items():
        for field, value in values.items():
            if isinstance(value, list):
                if not value:
                    writer.writerow((section, field, '', '', '[]'))
                for index, row in enumerate(value):
                    for key, item in row.items():
                        writer.writerow((section, field, index, cell(key), cell(item)))
            else:
                writer.writerow((section, field, '', '', cell(value)))
    return stream.getvalue()


def integer(text):
    value = int(text.strip())
    if value < 0:
        raise ValueError('negative capacity')
    return value


def lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


def pairs(text):
    return {key.strip(): value.strip() for line in text.splitlines() if ':' in line for key, value in [line.split(':', 1)]}


def text_value(text):
    value = text.strip()
    if not value or '\x00' in value:
        raise ValueError('missing text')
    return value


def table(text, columns, *, header=False):
    rows = lines(text)[1:] if header else lines(text)
    result = []
    for line in rows:
        values = line.split(None, len(columns) - 1)
        if len(values) != len(columns):
            raise ValueError('malformed table')
        result.append(dict(zip(columns, values)))
    return result


def filesystems(text):
    result = table(text, ('source', 'total_kib', 'used_kib', 'available_kib', 'used_percent', 'mountpoint'), header=True)
    for row in result:
        for key in ('total_kib', 'used_kib', 'available_kib'):
            row[key.replace('_kib', '_bytes')] = integer(row.pop(key)) * 1024
    return result


def esxi_uptime_seconds(text):
    micros = text.strip()
    if not re.fullmatch(r'[0-9]{1,20}', micros) or int(micros) >= 2**64:
        raise ValueError('invalid ESXi uptime')
    return int(micros) / 1_000_000


def esxi_filesystems(text, *, include_type=False):
    rows = lines(text)
    header = r'Mount Point\s+Volume Name\s+UUID\s+Mounted\s+Type\s+Size\s+Free'
    if not rows or not re.fullmatch(header, rows[0]):
        raise ValueError('unexpected ESXi filesystem table')
    if len(rows) < 2 or not re.fullmatch(r'[-\s]+', rows[1]):
        raise ValueError('missing ESXi filesystem table separator')
    result = []
    for line in rows[2:]:
        columns = line.rsplit(None, 5)
        source, mounted, filesystem_type, size, free = columns[-5:]
        if mounted.lower() == 'false':
            continue
        if mounted.lower() != 'true':
            raise ValueError('invalid ESXi mount status')
        if len(columns) != 6 or not columns[0].startswith('/'):
            raise ValueError('missing ESXi mount point')
        mountpoint = columns[0].split(None, 1)[0]
        total = integer(size)
        available = integer(free)
        if available > total:
            raise ValueError('ESXi free space exceeds capacity')
        used = total - available
        result.append({'source': source, 'mountpoint': mountpoint, 'total_bytes': total,
                       'available_bytes': available, 'used_bytes': used,
                       'used_percent': (used * 100 + total - 1) // total if total else None})
        if include_type:
            result[-1]['filesystem_type'] = filesystem_type
    return result


def packages(text):
    return table(text, ('name', 'version'))


def linux_interfaces(text):
    rows = []
    for item in json.loads(text):
        for address in item.get('addr_info', []) or [None]:
            rows.append({'name': item['ifname'], 'mac': item.get('address'), 'mtu': item.get('mtu'),
                         'state': item.get('operstate'), 'address': address.get('local') if address else None,
                         'kind': address.get('family') if address else item.get('link_type'),
                         'prefix_length': address.get('prefixlen') if address else None})
    return rows


def linux_text_interfaces(text):
    """Parse iproute2 address text when its JSON option is unavailable."""
    rows, current, addresses = [], None, []
    def finish():
        if current is not None:
            rows.extend(dict(current, **address) for address in addresses or [{}])
    for line in text.splitlines():
        header = re.match(r'^\d+: ([^:]+):\s+<[^>]*>.*?\bmtu (\d+)\b(.*)$', line)
        if header:
            finish()
            state = re.search(r'\bstate (\S+)', header[3])
            current = {'name': header[1].split('@', 1)[0], 'mtu': int(header[2]),
                       'state': state[1] if state else None, 'mac': None}
            addresses = []
        elif re.match(r'^\d+:', line):
            raise ValueError('malformed interface header')
        elif line.strip():
            if current is None: raise ValueError('interface data without header')
            parts = line.split()
            if parts[0].startswith('link/'):
                current['kind'] = parts[0].removeprefix('link/')
                if len(parts) > 1 and parts[1] != 'brd':
                    current['mac'] = parts[1]
            elif parts[0] in ('inet', 'inet6'):
                address = ipaddress.ip_interface(parts[1])
                if address.version != (4 if parts[0] == 'inet' else 6):
                    raise ValueError('address family mismatch')
                addresses.append({'address': str(address.ip), 'prefix_length': address.network.prefixlen,
                                  'kind': parts[0]})
    finish()
    if not rows: raise ValueError('no interface headers')
    return rows


def linux_devices(text):
    rows = []
    def walk(items):
        for item in items:
            rows.append({key: item.get(key) for key in ('name', 'type', 'size', 'fstype', 'mountpoint', 'model')})
            walk(item.get('children', []))
    walk(json.loads(text)['blockdevices'])
    return rows


def linux_pair_devices(text):
    """Read the explicit six-column lsblk --pairs interface, including hex escapes."""
    expected = {'NAME', 'TYPE', 'SIZE', 'FSTYPE', 'MOUNTPOINT', 'MODEL'}
    def unescape(value):
        parts = re.split(r'(\\x[0-9a-fA-F]{2})', value)
        return b''.join(bytes([int(p[2:],16)]) if re.fullmatch(r'\\x[0-9a-fA-F]{2}',p)
                        else p.encode('utf-8') for p in parts).decode('utf-8')
    rows = []
    for line in lines(text):
        values = {}
        for token in shlex.split(line):
            key, separator, value = token.partition('=')
            if not separator or key in values: raise ValueError('invalid lsblk pair')
            values[key] = unescape(value)
        if set(values) != expected or not values['NAME'] or not values['TYPE']:
            raise ValueError('missing lsblk columns')
        rows.append({key.lower(): integer(value) if key=='SIZE' else value or None
                     for key,value in values.items()})
    if not rows: raise ValueError('no block device rows')
    return rows


def esxi_ipv6_interfaces(text):
    """Parse ESXCLI VMkernel IPv6 addresses and numeric netmasks."""
    rows = lines(text)
    if not rows:
        return []
    if rows[0].lower().split() != ['interface', 'address', 'netmask', 'type', 'status']:
        raise ValueError('unrecognized ESXi IPv6 header')
    entries = []
    for line in rows[1:]:
        if set(line) <= {'-', ' ', '\t'}:
            continue
        fields = line.split()
        if len(fields) != 5 or not re.fullmatch(r'vmk[0-9]+', fields[0]):
            raise ValueError('invalid ESXi IPv6 row')
        address = ipaddress.IPv6Address(fields[1])
        if not re.fullmatch(r'[0-9]{1,3}', fields[2]) or int(fields[2]) > 128:
            raise ValueError('invalid ESXi IPv6 prefix length')
        entries.append({'name': fields[0], 'address': str(address), 'prefix_length': int(fields[2])})
    return entries


def bsd_interfaces(text):
    rows = []
    name = None
    for line in text.splitlines():
        if line and not line[0].isspace():
            name = line.split(':', 1)[0]
        values = line.split()
        if name and values and values[0] in ('inet', 'inet6', 'ether'):
            rows.append({'name': name, 'kind': values[0], 'address': values[1]})
    return rows


def dns(text):
    return [{'address': row.split()[1]} for row in text.splitlines() if row.strip().startswith('nameserver ') and len(row.split()) >= 2]


def collect(session, report, platform, timeout, *, budget=90, fields=None):
    data = empty()
    process = {'contract_version': VERSION, 'scope': 'environment-visible-to-effective-account',
               'started_at': datetime.now(timezone.utc).isoformat(), 'probes': [],
               'limits': {'total_seconds': budget, 'command_seconds': timeout, 'output_bytes': MAX_OUTPUT, 'items': MAX_ITEMS}}
    report.update(inventory_contract_version=VERSION, inventory=data, collection_process=process)
    for field in FIELDS['system'][:7]:
        data['system'][field] = report['observations'][field]['value']
    deadline = time.monotonic() + budget
    def probe(section, field, command, parser=text_value):
        if fields is not None and (section, field) not in fields:
            return
        item = {'section': section, 'field': field, 'status': 'not_attempted', 'command': command,
                'started_at': datetime.now(timezone.utc).isoformat(),
                'observed_at': datetime.now(timezone.utc).isoformat()}
        process['probes'].append(item)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            item['reason_code'] = 'total_budget_exhausted'
            return
        try:
            output,reason = CAPTURE['capture'](session,command,min(timeout,remaining),item)
            if reason:
                item.update(status='truncated' if reason=='output_limit' else 'failed',
                            reason_code='probe_shell_failed' if reason=='shell_failed' else reason)
                return
            if item['exitcode'] != 0:
                item.update(status='unavailable', reason_code='command_not_found' if item['exitcode'] == 127
                            else 'command_not_executable' if item['exitcode'] == 126 else 'command_failed')
                return
            value = parser(output)
            if isinstance(value, list) and len(value) > MAX_ITEMS:
                item.update(status='truncated', reason_code='item_limit')
                return
            data[section][field] = value
            item['status'] = 'success'
        except Exception as exc:
            item.update(status='failed', error_type=type(exc).__name__,
                        reason_code='parse_failed' if isinstance(exc, (ValueError, KeyError, TypeError)) else 'probe_execution_failed')
        finally:
            if not item.pop('_captured_time',False):item['observed_at'] = datetime.now(timezone.utc).isoformat()
    if platform == 'esxi':
        probe('storage', 'filesystems', 'LC_ALL=C esxcli storage filesystem list', esxi_filesystems)
    else:
        probe('storage', 'filesystems', 'LC_ALL=C df -Pk', filesystems)
    probe('system', 'timezone', 'date +%Z')
    def last_probe(section, field):
        return next((p for p in reversed(process['probes']) if p['section']==section and p['field']==field), {})

    def option_unavailable(section, field, option):
        source = last_probe(section, field)
        return source.get('reason_code')=='command_failed' and bool(re.search(
            r'(?:option\s+[\"\x27]?'+re.escape(option)+r'[\"\x27]?\s+is\s+unknown|(?:invalid|unrecognized) option.*[\"\x27]'+re.escape(option.lstrip('-'))+r'[\"\x27])',
            source.get('stderr',''), re.I))
    def linux_ip(field, args, json_parser, text_parser):
        prefix = ''
        probe('network', field, 'ip -j ' + args, json_parser)
        if last_probe('network', field).get('reason_code') == 'command_not_found':
            prefix = 'PATH="$PATH:/usr/sbin:/sbin" '
            probe('network', field, prefix + 'ip -j ' + args, json_parser)
        if option_unavailable('network', field, '-j'):
            probe('network', field, prefix + 'LC_ALL=C ip ' + args, text_parser)

    if platform == 'linux':
        probe('system', 'uptime_seconds', 'cat /proc/uptime', lambda t: float(t.split()[0]))
        probe('system', 'virtualization', 'systemd-detect-virt', text_value)
        probe('hardware', 'cpu_model', 'cat /proc/cpuinfo', lambda t: text_value(pairs(t).get('model name', pairs(t).get('Processor', ''))))
        probe('hardware', 'logical_cpus', 'getconf _NPROCESSORS_ONLN', integer)
        probe('hardware', 'memory_total_bytes', 'cat /proc/meminfo', lambda t: integer(pairs(t)['MemTotal'].split()[0]) * 1024)
        for field, path in (('vendor', 'sys_vendor'), ('model', 'product_name'), ('serial', 'product_serial'), ('uuid', 'product_uuid')):
            probe('hardware', field, 'cat /sys/class/dmi/id/' + path)
        probe('storage', 'block_devices', 'lsblk -b -J -o NAME,TYPE,SIZE,FSTYPE,MOUNTPOINT,MODEL', linux_devices)
        if option_unavailable('storage', 'block_devices', '-J'):
            probe('storage', 'block_devices', 'LC_ALL=C lsblk -b -P -o NAME,TYPE,SIZE,FSTYPE,MOUNTPOINT,MODEL', linux_pair_devices)
        linux_ip('interfaces', 'address show', linux_interfaces, linux_text_interfaces)
        linux_ip('routes', 'route show table all',
                 lambda text: [{k: v for k, v in row.items() if k in ('dst', 'gateway', 'dev', 'protocol', 'scope', 'prefsrc', 'metric', 'table')} for row in json.loads(text)],
                 lambda text: [{'entry': row} for row in lines(text)])
        probe('network', 'listening_endpoints', 'LC_ALL=C ss -H -lntu', lambda t: table(t, ('protocol', 'state', 'recv_queue', 'send_queue', 'local', 'peer')))
        probe('software', 'packages', "if command -v dpkg-query >/dev/null; then dpkg-query -W -f='${Package} ${Version}\\n'; elif command -v rpm >/dev/null; then rpm -qa --qf '%{NAME} %{VERSION}-%{RELEASE}\\n'; else exit 127; fi", packages)
        probe('services', 'services', 'LC_ALL=C systemctl list-units --type=service --all --no-legend --no-pager --plain', lambda t: table(t, ('name', 'load', 'active', 'sub', 'description')))
    elif platform in ('macos', 'freebsd'):
        probe('hardware', 'logical_cpus', 'sysctl -n hw.ncpu', integer)
        probe('hardware', 'memory_total_bytes', 'sysctl -n ' + ('hw.memsize' if platform == 'macos' else 'hw.physmem'), integer)
        probe('hardware', 'cpu_model', 'sysctl -n ' + ('machdep.cpu.brand_string' if platform == 'macos' else 'hw.model'))
        probe('system', 'uptime_seconds', 'sysctl -n kern.boottime; date +%s', lambda t: max(0, int(t.splitlines()[-1]) - int(re.search(r'sec\s*=\s*(\d+)', t)[1])))
        from opsfeast.inventory.macos import interfaces as macos_interfaces
        probe('network', 'interfaces', 'ifconfig -a', macos_interfaces if platform == 'macos' else bsd_interfaces)
        probe('network', 'routes', 'LC_ALL=C netstat -rn', lambda t: [{'entry': row} for row in lines(t)])
        if platform == 'freebsd':
            probe('software', 'packages', "pkg query -a '%n %v'", packages)
            probe('services', 'services', 'service -e', lambda t: [{'name': row} for row in lines(t)])
            for field, name in (('vendor', 'maker'), ('model', 'product'), ('serial', 'serial'), ('uuid', 'uuid')):
                probe('hardware', field, 'kenv -q smbios.system.' + name)
            probe('storage', 'block_devices', 'sysctl -n kern.disks', lambda t: [{'name': row} for row in t.split()])
        else:
            probe('hardware', 'model', 'sysctl -n hw.model')
            from opsfeast.inventory.macos import PACKAGE_INFO, package_receipts
            probe('software', 'packages', PACKAGE_INFO, package_receipts)
            if last_probe('software', 'packages').get('status') not in ('success', 'not_attempted', None):
                probe('software', 'packages', 'pkgutil --pkgs',
                      lambda t: [{'name': row, 'version': None, 'kind': 'installer-receipt'} for row in lines(t)])
            probe('services', 'services', 'launchctl list', lambda t: table(t, ('pid', 'exit_status', 'name'), header=True))
    elif platform == 'esxi':
        from opsfeast.host_reference import esxi_ipv4_interfaces
        probe('system', 'uptime_seconds', 'esxcli system stats uptime get', esxi_uptime_seconds)
        probe('hardware', 'logical_cpus', 'esxcli hardware cpu global get', lambda t: integer(pairs(t)['CPU Threads']))
        probe('software', 'packages', 'esxcli software vib list', lambda t: [{'entry': row} for row in lines(t)])
        probe('network', 'interfaces', 'esxcli network ip interface ipv4 get', esxi_ipv4_interfaces)
        probe('services', 'services', 'chkconfig --list', lambda t: [{'entry': row} for row in lines(t)])
    if platform != 'esxi':
        probe('network', 'dns_servers', 'cat /etc/resolv.conf', dns)
    # Unimplemented or inapplicable probes are visible in process only.
    attempted = {(p['section'], p['field']) for p in process['probes']}
    for section, fields in FIELDS.items():
        for field in fields:
            if (section, field) not in attempted and not (section == 'system' and field in FIELDS['system'][:7]):
                stamp=datetime.now(timezone.utc).isoformat()
                process['probes'].append({'section': section, 'field': field, 'status': 'not_supported',
                    'started_at':stamp,'observed_at':stamp,'reason_code':'unsupported_platform_or_probe'})
    validate(data)
    process['finished_at'] = datetime.now(timezone.utc).isoformat()
    return data
