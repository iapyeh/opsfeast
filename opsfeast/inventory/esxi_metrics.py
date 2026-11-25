"""Parse read-only ESXi resource samples and native counter units."""
import csv
import math
import re

NIC_LIST = 'esxcli network nic list'
NIC_STATS = 'esxcli network nic stats get -n'
DISK_STATS = 'esxcli storage core device stats get'

# Keep the second snapshot for CPU time and project the CSV before SSH capture.
# Forward the producer's exit status through the POSIX shell pipeline.
CPU_SAMPLE = r"""( LC_ALL=C esxtop -b -d 2 -n 2; printf '\n__OPSFEAST_ESXTOP_EXIT_%s\n' "$?" ) | LC_ALL=C awk '
/^__OPSFEAST_ESXTOP_EXIT_[0-9]+$/ {
    status = substr($0, length("__OPSFEAST_ESXTOP_EXIT_") + 1) + 0
    finished = 1
    next
}
/^[[:space:]]*$/ { next }
{
    if (finished || ++records > 3) { invalid = 1; next }
    parts = split($0, chunks, ",")
    field = quoted = 0
    cell = line = separator = ""
    for (i = 1; i <= parts; i++) {
        piece = chunks[i]
        cell = quoted ? cell "," piece : piece
        quoted = (quoted + gsub(/"/, "", piece)) % 2
        if (quoted) continue
        field++
        label = cell
        sub(/"\r?$/, "", label)
        if (records == 1 && (field == 1 ||
            label ~ /\\Physical Cpu\(_Total\)\\% Processor Time$/ ||
            label ~ /\\Physical Cpu Load\\Cpu Load \((1|5|15) Minute Avg\)$/)) {
            keep[field] = 1
            last = field
            if (++selected > 5) invalid = 1
        }
        if (keep[field]) {
            if (length(cell) > 512) invalid = 1
            if (!invalid) line = line separator cell
            separator = ","
        }
        if (records > 1 && field == last) break
    }
    sub(/\r$/, "", line)
    if (quoted || (records > 1 && field < last)) invalid = 1
    if (!invalid) print line
}
END {
    if (finished && status) exit status
    if (!finished || invalid || records != 3 || selected < 2) exit 1
}'"""
CPU_TIME = r'Physical Cpu(_Total)\% Processor Time'
CPU_LOAD = {window: rf'Physical Cpu Load\Cpu Load ({window} Minute Avg)'
            for window in (1, 5, 15)}
LOAD_RATIO_PROPERTIES = {f'metrics.esxi.cpu_load_ratio_{window}m': window for window in CPU_LOAD}
TASK_LOAD_PROPERTIES = {f'metrics.load_{window}m': window for window in CPU_LOAD}
TASK_LOAD_NA = 'esxi_linux_load_not_applicable'
LOAD_RATIO_NA = 'esxi_load_ratio_not_applicable'


def cpu_sample(text):
    reader = csv.reader(text.lstrip('\ufeff').splitlines(), strict=True)
    header = next(reader, [])
    rows = [row for row in reader if row]
    if not header or not header[0].startswith('(PDH-CSV ') or len(rows) != 2 or any(
            len(row) != len(header) for row in rows):
        raise ValueError('incomplete esxtop CSV samples')

    values = {}
    for field, counter in [('busy', CPU_TIME), *CPU_LOAD.items()]:
        indexes = [i for i, column in enumerate(header) if column.endswith('\\' + counter)]
        if len(indexes) != 1:
            continue
        try:
            value = float(rows[-1][indexes[0]])
        except ValueError:
            continue
        if math.isfinite(value) and value >= 0 and (field != 'busy' or value <= 100):
            values[field] = value
    if not values:
        raise ValueError('esxtop CPU counters missing')
    return values


NIC_COUNTERS = {
    'Bytes received': ('in_octets', 'bytes'),
    'Bytes sent': ('out_octets', 'bytes'),
    'Total receive errors': ('in_errors', 'packets'),
    'Total transmit errors': ('out_errors', 'packets'),
    'Receive packets dropped': ('in_discards', 'packets'),
    'Transmit packets dropped': ('out_discards', 'packets'),
}
DISK_COUNTERS = {
    'Successful Commands': ('successful_commands', 'commands'),
    'Blocks Read': ('blocks_read', 'scsi_blocks'),
    'Blocks Written': ('blocks_written', 'scsi_blocks'),
    'Read Operations': ('read_operations', 'operations'),
    'Write Operations': ('write_operations', 'operations'),
    'Reserve Operations': ('reserve_operations', 'operations'),
    'Reservation Conflicts': ('reservation_conflicts', 'conflicts'),
    'Failed Commands': ('failed_commands', 'commands'),
    'Failed Blocks Read': ('failed_blocks_read', 'scsi_blocks'),
    'Failed Blocks Written': ('failed_blocks_written', 'scsi_blocks'),
    'Failed Read Operations': ('failed_read_operations', 'operations'),
    'Failed Write Operations': ('failed_write_operations', 'operations'),
    'Failed Reserve Operations': ('failed_reserve_operations', 'operations'),
}


def nic_names(text):
    lines = [line.split() for line in text.splitlines() if line.strip()]
    if len(lines) < 2 or lines[0][:1] != ['Name'] or any(set(word) != {'-'} for word in lines[1]):
        raise ValueError('ESXCLI NIC list header')
    names = [line[0] for line in lines[2:]]
    if any(not re.fullmatch(r'vmnic[0-9]+', name) for name in names) or len(set(names)) != len(names):
        raise ValueError('ESXCLI NIC list names')
    return names


def _counters(lines, fields):
    values, units = {}, {}
    for line in lines:
        label, _, value = line.strip().partition(':')
        if label not in fields:
            continue
        key, unit = fields[label]
        if key in values or not re.fullmatch(r'[0-9]+', value.strip()):
            raise ValueError('ESXCLI counter value')
        values[key] = int(value)
        units[key] = unit
    if not values:
        raise ValueError('ESXCLI counters missing')
    return {**values, 'units': units}


def nic_counters(text):
    return _counters(text.splitlines(), NIC_COUNTERS)


def is_nic_property(name):
    return name == 'metrics.interface_counters' or name.startswith('metrics.interfaces.')


def collect_nics(probe, probes):
    """Preserve individual command evidence and the aggregate's dependencies."""
    nics, discovery = probe(NIC_LIST, nic_names)
    if not nics:
        return [], {}, discovery
    rows, sources = [], {}
    for nic in nics:
        command = f'{NIC_STATS} {nic}'
        values, sources[nic] = probe(command, nic_counters)
        rows.append({'name': nic, 'scope': 'physical_nic', 'source': command, **(values or {})})
    available = any(row.get('units') for row in rows)
    inputs = list(sources.values())
    aggregate = {
        'id': f'probe-{len(probes) + 1}', 'command': None,
        'status': 'success' if available else 'failed',
        'reason_code': None if available else inputs[0]['reason_code'],
        'exitcode': None, 'error_type': None,
        'started_at': discovery['started_at'], 'observed_at': inputs[-1]['observed_at'],
        'input_source_ids': [discovery['id'], *(source['id'] for source in inputs)],
    }
    probes.append(aggregate)
    return rows, sources, aggregate


def disk_counters(text):
    devices = {}
    current = None
    for line in text.splitlines():
        if line.strip().startswith('Device:'):
            current = line.split(':', 1)[1].strip()
            if not current or current in devices:
                raise ValueError('ESXCLI device identity')
            devices[current] = []
        elif current is not None:
            devices[current].append(line)
    if not devices and text.strip():
        raise ValueError('ESXCLI devices missing')
    rows = [{'name': name, 'scope': 'scsi_device', 'source': DISK_STATS, **_counters(lines, DISK_COUNTERS)}
            for name, lines in devices.items()]
    if any(not {'blocks_read', 'blocks_written', 'read_operations', 'write_operations'} <= row.keys()
           for row in rows):
        raise ValueError('ESXCLI disk counters incomplete')
    return rows
