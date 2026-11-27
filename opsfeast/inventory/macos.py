"""Read-only Darwin inventory sources and their native units."""
from decimal import Decimal
import ipaddress
import plistlib
import re


PACKAGE_INFO = "LC_ALL=C pkgutil --regexp --pkg-info '.*'"

def package_receipts(text):
    receipts = {}
    for line in text.splitlines():
        key, _, value = line.partition(':')
        value = value.strip()
        if key == 'package-id' and value:
            receipt = {'name': value, 'version': None, 'kind': 'installer-receipt'}
            receipts[value] = receipt
        elif key == 'version' and value and receipts:
            receipt['version'] = value
    if not receipts and text.strip():
        raise ValueError('pkgutil returned no receipt IDs')
    return list(receipts.values())


def df(text, *, inodes=False):
    """Parse from the numeric columns, preserving spaces in both mount names."""
    result = []
    lines = text.splitlines()
    if not lines or not lines[0].startswith('Filesystem') or ('%iused' in lines[0]) != inodes:
        raise ValueError('unexpected macOS df header')
    inode_columns = r'\s+(\d+)\s+(\d+)\s+(?:\d+%|-)' if inodes else ''
    pattern = re.compile(r'^(.+?)\s+(\d+)\s+(\d+)\s+(-?\d+)\s+(\d+)%' + inode_columns + r'\s+(.+)$')
    for line in lines[1:]:
        match = pattern.fullmatch(line)
        if not match:
            raise ValueError('unexpected macOS df row')
        source, total, used, available, percent, *tail = match.groups()
        row = dict(source=source, mountpoint=tail[-1], total_bytes=int(total)*1024,
                   used_bytes=int(used)*1024, available_bytes=int(available)*1024, used_percent=int(percent))
        if inodes:
            iused, ifree = map(int, tail[:2])
            row.update(total=iused+ifree, used=iused, available=ifree)
        result.append(row)
    if not result:
        raise ValueError('no macOS filesystem rows')
    return result


def interfaces(text):
    """Combine per-link attributes with each address and its actual prefix."""
    devices = []
    for line in text.splitlines():
        header = re.match(r'^([^:\s]+): flags=.*\bmtu (\d+)\b', line)
        if header:
            data = dict(name=header[1], mtu=int(header[2]), state='UNKNOWN')
            addresses = []
            devices.append((data, addresses))
            continue
        if not devices:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        kind, value = parts[:2]
        if kind == 'ether':
            data['mac'] = value
        elif kind == 'status:':
            data['state'] = {'active': 'UP', 'inactive': 'DOWN'}.get(value, 'UNKNOWN')
        elif kind in ('inet', 'inet6'):
            address = ipaddress.ip_address(value.split('%')[0])
            if address.version != (4 if kind == 'inet' else 6):
                raise ValueError('macOS address family mismatch')
            prefix = None
            if kind == 'inet' and 'netmask' in parts:
                mask = ipaddress.IPv4Address(int(parts[parts.index('netmask')+1], 0))
                prefix = ipaddress.IPv4Network(f'0.0.0.0/{mask}').prefixlen
                if ipaddress.IPv4Network(f'0.0.0.0/{prefix}').netmask != mask:
                    raise ValueError('noncontiguous macOS netmask')
            elif kind == 'inet6' and 'prefixlen' in parts:
                prefix = ipaddress.IPv6Network(f'::/{parts[parts.index("prefixlen")+1]}').prefixlen
            addresses.append(dict(kind=kind, address=str(address), prefix_length=prefix))
    if not devices:
        raise ValueError('no macOS interface headers')
    return [dict(device, **address) for device, addresses in devices for address in addresses or [{}]]


def hardware(text):
    result, = plistlib.loads(text.encode())
    vendor = result.get('manufacturer')
    if isinstance(vendor, bytes):
        vendor = vendor.rstrip(b'\0').decode()
    return dict(vendor=vendor or None, serial=result.get('IOPlatformSerialNumber'),
                uuid=result.get('IOPlatformUUID'))


def virtualization(text):
    return {'0': 'none', '1': 'virtual-machine'}[text.strip()]


def block_devices(text):
    rows = {}
    def walk(items, kind):
        for item in items:
            name = item['SnapshotBSD' if kind == 'snapshot' else 'DeviceIdentifier']
            if not re.fullmatch(r'disk\d+(?:s\d+)*', name):
                raise ValueError('unexpected macOS disk identifier')
            row_type = 'apfs-container' if kind == 'disk' and 'APFSVolumes' in item else kind
            rows[name] = dict(name=name, type=row_type, size=item.get('Size'),
                              mountpoint=item.get('SnapshotMountPoint' if kind == 'snapshot' else 'MountPoint'),
                              fstype='apfs' if kind in ('volume', 'snapshot') else None)
            walk(item.get('Partitions', []), 'partition')
            walk(item.get('APFSVolumes', []), 'volume')
            walk(item.get('MountedSnapshots', []), 'snapshot')
    walk(plistlib.loads(text.encode())['AllDisksAndPartitions'], 'disk')
    return list(rows.values())


def disk_model(text):
    return plistlib.loads(text.encode()).get('MediaName') or None


def swap(text):
    match = re.fullmatch(r'total\s*=\s*([\d.]+)([KMGTP])\s+used\s*=\s*([\d.]+)([KMGTP])'
                         r'\s+free\s*=\s*([\d.]+)([KMGTP])(?:\s+\(encrypted\))?', text.strip())
    if not match:
        raise ValueError('unexpected macOS swap counters')
    fields = match.groups()
    return {key: int(Decimal(amount) * 1024**('KMGTP'.index(unit)+1))
            for key, amount, unit in zip(('total_bytes', 'used_bytes', 'available_bytes'), fields[::2], fields[1::2])}


def load(text):
    match = re.fullmatch(r'\{\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\}', text.strip())
    if not match:
        raise ValueError('unexpected macOS load averages')
    return dict(zip(('metrics.load_1m', 'metrics.load_5m', 'metrics.load_15m'), map(float, match.groups())))


def cpu(text):
    samples = re.findall(r'^CPU usage: [\d.]+% user, [\d.]+% sys, ([\d.]+)% idle\s*$', text, re.M)
    if len(samples) != 2 or not 0 <= float(samples[1]) <= 100:
        raise ValueError('missing macOS CPU sample window')
    return 100-float(samples[1])


def disk_counters(text):
    devices, header, values = [line.split() for line in text.splitlines() if line.strip()]
    if header != ['KB/t', 'xfrs', 'MB'] * len(devices) or len(values) != len(header):
        raise ValueError('unexpected macOS iostat columns')
    return [dict(name=name, transfers=int(values[i*3+1]), transferred_mib=float(values[i*3+2]),
                 units={'transfers': 'operations', 'transferred_mib': 'MiB'})
            for i, name in enumerate(devices)]


def interface_counters(text):
    lines = text.splitlines()
    fields = {'Ibytes':'in_octets', 'Obytes':'out_octets', 'Ierrs':'in_errors',
              'Oerrs':'out_errors', 'Drop':'out_discards'}
    header = lines[0].split() if lines else []
    if header[:4] != ['Name', 'Mtu', 'Network', 'Address'] or not fields.keys() <= set(header):
        raise ValueError('unexpected macOS netstat interface table')
    rows = {}
    for line in lines[1:]:
        parts = line.split()
        if len(parts) < 3 or not re.fullmatch(r'<Link#\d+>', parts[2]):
            continue
        name = parts[0].removesuffix('*')
        # The link address is sometimes blank. Counters remain right aligned.
        if len(parts) not in (len(header), len(header)-1):
            raise ValueError('unexpected macOS link counter row')
        counters = dict(zip(header[4:], parts[-len(header[4:]):]))
        values = {out: int(counters[key]) for key,out in fields.items() if counters[key].isdigit()}
        if not values or name in rows:
            raise ValueError('invalid macOS link counters')
        rows[name] = dict(name=name, **values, units={
            key: 'bytes' if key.endswith('octets') else 'packets' for key in values})
    if not rows:
        raise ValueError('no macOS link counters')
    return list(rows.values())


ENDPOINTS = 'LC_ALL=C netstat -an -p tcp && LC_ALL=C netstat -an -p udp'


def endpoints(text):
    if not any(line.startswith('Active Internet connections') for line in text.splitlines()):
        raise ValueError('missing macOS Internet socket table')
    rows = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts or not re.fullmatch(r'(tcp|udp)[46]?', parts[0]):
            continue
        transport, receive, send, local, peer, *state = parts
        host, sep, port = local.rpartition('.')
        if not sep or not port.isdecimal() or not 0 < int(port) <= 65535:
            continue
        if transport.startswith('tcp') and state == ['LISTEN']:
            protocol, status = 'tcp', 'LISTEN'
        elif transport.startswith('udp') and peer == '*.*':
            protocol, status = 'udp', 'BOUND'
        else:
            continue
        family = transport[-1] if transport[-1] in '46' else None
        rows[transport, local] = dict(protocol=protocol, state=status, family=family, local=local,
                                     address=host, port=int(port), peer=peer, recv_queue=int(receive), send_queue=int(send))
    return list(rows.values())
