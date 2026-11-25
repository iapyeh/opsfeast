"""Read-only ESXi inode-equivalent counts for VMFS and VisorFS mounts."""
import re


FILESYSTEMS = 'LC_ALL=C esxcli storage filesystem list'
FILESYSTEMS_RETRY = FILESYSTEMS + ' --ignore-errors'
DEVICES = 'esxcli storage core device list'
CAPACITIES = 'esxcli storage core device capacity list'
PROCESSOR_CAPACITY_NA = 'esxi_processor_capacity_not_applicable'
SIZE_PROPERTY = 'storage.block_devices.size'
EXTENTS = 'esxcli storage vmfs extent list'
RAMDISKS = 'LC_ALL=C esxcli system visorfs ramdisk list'
VMFS_MOUNT = re.compile(r'/vmfs/volumes/[0-9a-f]{8}-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{12}', re.I)
SWAP_REASON = 'esxi_swap_pool_not_collected'


def collect_filesystems(probe, parser):
    filesystems, source = probe(FILESYSTEMS, parser)
    coverage = source
    if source['reason_code'] == 'command_failed' and 'Cannot open volume' in (
            (source.get('stdout') or '') + (source.get('stderr') or '')):
        def parse_readable(text):
            # Some builds still print per-volume warnings with --ignore-errors.
            rows = (line for line in text.splitlines() if not line.lstrip().startswith(
                ('Error getting data for filesystem on ', 'Cannot open volume:')))
            return parser('\n'.join(rows))

        recovered, retry = probe(FILESYSTEMS_RETRY, parse_readable)
        if recovered:
            filesystems, source = recovered, retry
    return filesystems, source, coverage


def device_rows(text):
    rows = {}
    current = None
    for line in text.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            current = line.strip().removesuffix(':')
            if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_.:-]*', current) or current in rows:
                raise ValueError('invalid ESXCLI device ID')
            rows[current] = {'name': current}
        elif current is not None:
            key, _, value = line.strip().partition(':')
            field = {'Device Type': 'type', 'Model': 'model'}.get(key)
            if field and value.strip():
                rows[current][field] = value.strip()
    if not rows or not any('type' in row for row in rows.values()):
        raise ValueError('ESXCLI device table missing')
    return list(rows.values())


def processor_names(devices):
    return {row['name'] for row in devices or [] if row.get('type', '').casefold() == 'processor'}


def saved_processors(probes, source_id):
    """Correlate capacity and device type from the same collection routine."""
    def valid(probe, command):
        return (probe.get('command') == command and probe.get('status') == 'success'
                and probe.get('exitcode') == 0 and not probe.get('stdout_truncated')
                and isinstance(probe.get('stdout'), str))

    capacity = probes.get(source_id, {})
    if not valid(capacity, CAPACITIES):
        return set()
    prefix, separator, _ = source_id.rpartition('probe-')
    if not separator:
        return set()
    typed = [probe for identifier, probe in probes.items()
             if isinstance(identifier, str) and identifier.rpartition('probe-')[:2] == (prefix, separator)
             and valid(probe, DEVICES)]
    if len(typed) != 1:
        return set()
    try:
        return processor_names(device_rows(typed[0]['stdout'])) & {
            row['name'] for row in device_sizes(capacity['stdout'])}
    except ValueError:
        return set()


def table_rows(text, header):
    rows = [line.strip() for line in text.splitlines() if line.strip()]
    if len(rows) < 2 or not re.fullmatch(header, rows[0]) or not re.fullmatch(r'[-\s]+', rows[1]):
        raise ValueError('unexpected ESXCLI table')
    return rows[2:]


def device_sizes(text):
    rows = table_rows(text, r'Device\s+Physical Blocksize\s+Logical Blocksize\s+Logical Block Count\s+Size(?:\s+Format Type)?')
    result = []
    for line in rows:
        name, *columns = line.split(None, 4)
        size = None
        if len(columns) >= 3:
            _, blocksize, blocks = columns[:3]
            if blocksize.isdecimal() and blocks.isdecimal() and int(blocksize) > 0:
                size = int(blocksize) * int(blocks)
        result.append({'name': name, 'size': size})
    return result


def vmfs_extents(text):
    rows = table_rows(text, r'Volume Name\s+VMFS UUID\s+Extent Number\s+Device Name\s+Partition')
    extents = []
    for line in rows:
        _, uuid, extent, device, partition = line.rsplit(None, 4)
        if not extent.isdecimal() or not partition.isdecimal():
            raise ValueError('invalid ESXCLI extent')
        extents.append((uuid, f'{device}:{partition}'))
    return extents


def mounted_extents(filesystems, extents):
    vmfs = {row['source']: row for row in filesystems if row['filesystem_type'] in ('VMFS-5', 'VMFS-6')}
    rows = []
    for uuid, part in extents:
        if uuid in vmfs:
            fs = vmfs[uuid]
            rows.append(dict(name=part, fstype=fs['filesystem_type'], mountpoint=fs['mountpoint']))
    incomplete = vmfs.keys() - {uuid for uuid, _ in extents}
    return rows, bool(incomplete)


def composite_source(probes, sources, *, available, incomplete, empty_reason=None):
    source = {
        'id': f'probe-{len(probes) + 1}', 'command': None, 'exitcode': None, 'error_type': None,
        'started_at': min(s['started_at'] for s in sources), 'observed_at': max(s['observed_at'] for s in sources),
        'status': 'success' if available else 'failed',
        'reason_code': 'storage_scope_incomplete' if incomplete else empty_reason,
        'input_source_ids': list(dict.fromkeys(s['id'] for s in sources)),
    }
    probes.append(source)
    return source


def inode_counts(mountpoint, total, used):
    if not 0 <= used <= total:
        raise ValueError('invalid inode counts')
    return dict(mountpoint=mountpoint, total=total, used=used, available=total - used)


def vmfs_inodes(text, mountpoint):
    match = re.search(r'^\s*Files \(max/free\)\s*:\s*([0-9]+)/([0-9]+)\s*$', text, re.M)
    if not match:
        raise ValueError('VMFS did not report file-object counts')
    total, free = map(int, match.groups())
    return inode_counts(mountpoint, total, total - free)


def ramdisk_inodes(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 2 or not re.fullmatch(r'[-\s]+', lines[1]):
        raise ValueError('missing VisorFS table')
    header = re.split(r'\s{2,}', lines[0])
    if header[-4:] != ['Maximum Inodes', 'Allocated Inodes', 'Used Inodes', 'Mount Point']:
        raise ValueError('missing VisorFS inode columns')
    rows = []
    for line in lines[2:]:
        total, allocated, used, mountpoint = line.rsplit(None, 4)[-4:]
        if not mountpoint.startswith('/') or not 0 <= int(used) <= int(allocated) <= int(total):
            raise ValueError('invalid VisorFS inode row')
        rows.append(inode_counts(mountpoint, int(total), int(used)))
    return rows


def collect_inodes(probe, probes, filesystems, discovery, coverage):
    rows, by_mount = [], {}
    inputs = [discovery, coverage]
    invalid_mount = False
    ramdisks, ramdisk_source = probe(RAMDISKS, ramdisk_inodes)
    inputs.append(ramdisk_source)
    for row in ramdisks or []:
        rows.append(row)
        by_mount[row['mountpoint']] = ramdisk_source
    for filesystem in filesystems or []:
        mount = filesystem['mountpoint']
        if filesystem['filesystem_type'] not in ('VMFS-5', 'VMFS-6'):
            continue

        if not VMFS_MOUNT.fullmatch(mount):
            # Never interpolate a malformed discovery path into a shell command.
            invalid_mount = True
            continue
        row, source = probe(f'LC_ALL=C vmkfstools -P -v 10 {mount}',
                            lambda text, mount=mount: vmfs_inodes(text, mount))
        inputs.append(source)
        if row is not None:
            rows.append(row)
            by_mount[mount] = source
    incomplete = invalid_mount or any(source['status'] != 'success' for source in inputs)
    source = composite_source(probes, inputs, available=bool(rows), incomplete=incomplete,
                              empty_reason=None if rows else 'value_not_reported')
    return rows or None, source, by_mount
