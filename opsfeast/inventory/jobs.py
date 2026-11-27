"""Selective command collection for inventory job observations. No storage/network setup."""
from datetime import datetime, timezone
import ipaddress
import json
import math
from pathlib import Path
import re
import runpy
import time

from opsfeast.inventory import esxi_hardware, esxi_metrics, esxi_network, esxi_storage, macos

VERSION = '0.1.0'
ROOT = Path(__file__).resolve().parent
CATALOG = runpy.run_path(str(ROOT / 'properties.py'))
DETAILS = runpy.run_path(str(ROOT / 'details.py'))
BASE = runpy.run_path(str(ROOT / 'main.py'))
CAPTURE = runpy.run_path(str(ROOT / 'capture.py'))


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def collect(actor, host, jobs, properties=None, *, timeout=30, budget=90, platform_observation=None):
    """Only selected properties are measured; shared probes retain original times."""
    specs = CATALOG['PROPERTIES']
    names = list(properties) if properties is not None else [n for n, s in specs.items() if s['job'] in jobs]
    if any(n not in specs or specs[n]['job'] not in jobs for n in names):
        raise ValueError('unknown property or property outside selected jobs')
    report = {'host_id': host, 'started_at': now(), 'groups': [], 'probes': []}
    deadline = time.monotonic() + budget
    cache = {}

    def probe(command, parser=DETAILS['text_value']):
        if command in cache:
            return cache[command]
        item = {'id': 'probe-' + str(len(report['probes']) + 1), 'command': command,
                'started_at': now(), 'observed_at': now(), 'status': 'failed',
                'reason_code': None, 'exitcode': None, 'error_type': None}
        report['probes'].append(item)
        value = None
        try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                item['reason_code'] = 'budget_exhausted'
            else:
                output,reason = CAPTURE['capture'](actor,command,min(timeout,remaining),item)
                if reason:
                    item['reason_code']=reason
                elif item['exitcode']:
                    item['reason_code']='command_not_found' if item['exitcode']==127 else 'command_failed'
                else:
                    value = parser(output)
                    json.dumps(value, allow_nan=False)
                    if isinstance(value, list) and len(value) > 2000:
                        raise ValueError('item_limit')
                    item['status'] = 'success'
        except Exception as exc:
            item.update(reason_code='timeout' if isinstance(exc, TimeoutError) or type(exc).__name__ == 'CommandTimeoutError' else 'probe_or_parse_failed', error_type=type(exc).__name__)
        finally:
            if not item.pop('_captured_time',False):item['observed_at'] = now()
        cache[command] = (value if item['status'] == 'success' else None, item)
        return cache[command]

    if platform_observation is None:kernel,kernel_source=probe('uname -s')
    else:
        kernel,kernel_source=platform_observation
        report['probes'].append(kernel_source);report['started_at']=min(report['started_at'],kernel_source['started_at'])
        cache['uname -s']=(kernel,kernel_source)
    platform = {'Linux': 'linux', 'Darwin': 'macos', 'FreeBSD': 'freebsd', 'VMkernel': 'esxi'}.get(kernel)
    report['platform'] = platform
    esxi_fields = set(names) & {
        'network.interfaces.state', 'network.interfaces.name', 'network.interfaces.mac',
        'network.interfaces.mtu', 'network.routes', 'network.dns_servers', 'network.listening_endpoints',
    } if platform == 'esxi' else set()
    mac_fields = {name for name in names if name.startswith(('storage.filesystems.', 'storage.block_devices.'))
                  or name in ('hardware.vendor', 'hardware.serial', 'hardware.uuid', 'system.virtualization',
                              'network.listening_endpoints')} if platform == 'macos' else set()
    fields = set()
    for name in names:
        if name in esxi_fields or name in mac_fields:
            continue
        parts = name.split('.')
        if parts[0] in DETAILS['FIELDS'] and parts[1] in DETAILS['FIELDS'][parts[0]]:
            fields.add((parts[0], parts[1]))
        if name.startswith('network.ipv4.') or (platform != 'esxi' and name.startswith('network.ipv6.')):
            fields.add(('network','interfaces'))
    esxi_inode_fields = {name for name in names if name.startswith('storage.inodes.')} if platform == 'esxi' else set()
    block_fields = {name.rsplit('.', 1)[-1] for name in names if name.startswith('storage.block_devices.')} if platform == 'esxi' else set()
    extent_fields = block_fields & {'fstype', 'mountpoint'}
    esxi_direct_filesystems = platform == 'esxi' and (
        bool(esxi_inode_fields or extent_fields) or ('storage', 'filesystems') in fields
    )
    if esxi_direct_filesystems:
        fields.discard(('storage', 'filesystems'))
    old = BASE['new_report'](host, 'local')
    if platform:
        DETAILS['collect'](actor, old, platform, timeout, budget=max(0, deadline-time.monotonic()), fields=fields)
    extra_sources = {}
    if 'collection_process' in old:
        for source in old['collection_process']['probes']:
            pair = (source['section'], source['field'])
            if pair not in fields:
                continue
            item = {'id': 'probe-' + str(len(report['probes']) + 1),
                    'command': source.get('command'), 'started_at': source.get('started_at', report['started_at']),
                    'observed_at': source['observed_at'], 'status': source['status'],
                    'reason_code': source.get('reason_code'), 'exitcode': source.get('exitcode'),
                    'error_type': source.get('error_type')}
            if source.get('capture_id'):item['capture_id']=source['capture_id']
            item.update({key:source[key] for key in ('stdout','stderr','stdout_truncated','stderr_truncated') if key in source})
            report['probes'].append(item)
            extra_sources[pair] = item
    def unavailable(reason='unsupported_platform_or_probe'):
        return None, dict(kernel_source, status='unsupported', reason_code=reason)
    def meminfo(text):
        return {k: int(v.split()[0]) * 1024 for k, v in DETAILS['pairs'](text).items() if v.endswith('kB')}
    def inode_rows(text):
        rows = DETAILS['table'](text, ('source','total','used','available','percent','mountpoint'), header=True)
        for row in rows:
            for key in ('total','used','available'):
                row[key] = DETAILS['integer'](row[key])
        return rows
    def cpu(text):
        values = [int(v) for v in text.splitlines()[0].split()[1:9]]
        if len(values) < 4:
            raise ValueError('CPU columns')
        return values
    def counters(text):
        rows = []
        columns = ['reads_completed','reads_merged','read_sectors_512_bytes','read_milliseconds',
                   'writes_completed','writes_merged','written_sectors_512_bytes','write_milliseconds',
                   'io_in_progress','io_milliseconds','weighted_io_milliseconds',
                   'discards_completed','discards_merged','discarded_sectors_512_bytes','discard_milliseconds',
                   'flushes_completed','flush_milliseconds']
        for line in text.splitlines():
            parts = line.split()
            if len(parts)<14:
                raise ValueError('diskstats columns')
            values = [int(value) for value in parts[3:]]
            if min(values)<0:
                raise ValueError('negative disk counter')
            rows.append({'major':int(parts[0]),'minor':int(parts[1]),'name':parts[2],
                         **dict(zip(columns,values)), 'sector_size_bytes':512})
        return rows
    def netdev(text):
        rows = []
        for line in text.splitlines():
            if ':' not in line:
                continue
            name,values = line.rsplit(':',1)
            counts = [int(v) for v in values.split()]
            if len(counts) != 16:
                raise ValueError('netdev columns')
            rows.append({'name':name.strip(), **{key:counts[index] for key,index in
                [('in_octets',0),('out_octets',8),('in_errors',2),('out_errors',10),('in_discards',3),('out_discards',11)]}})
        return rows
    esxi_nic_rows, esxi_nic_sources, esxi_network_source = [], {}, None
    if platform == 'esxi' and any(map(esxi_metrics.is_nic_property, names)):
        esxi_nic_rows, esxi_nic_sources, esxi_network_source = esxi_metrics.collect_nics(probe, report['probes'])
    base_values = {}
    esxi_inode_sources = {}
    if esxi_direct_filesystems:
        filesystems, filesystem_source, filesystem_coverage = esxi_storage.collect_filesystems(
            probe, lambda text: DETAILS['esxi_filesystems'](text, include_type=True))
        for name in names:
            if name.startswith('storage.filesystems.'):
                base_values[name] = filesystems, filesystem_source
        if esxi_inode_fields:
            inodes, inode_source, esxi_inode_sources = esxi_storage.collect_inodes(
                probe, report['probes'], filesystems, filesystem_source, filesystem_coverage)
            base_values.update(dict.fromkeys(esxi_inode_fields, (inodes, inode_source)))
    for command, parser, columns in (
            (esxi_hardware.PLATFORM, esxi_hardware.platform_fields, esxi_hardware.PLATFORM_FIELDS),
            (esxi_hardware.CPU, esxi_hardware.cpu_model, {'hardware.cpu_model': None}),
            (esxi_hardware.MEMORY, esxi_hardware.physical_memory, {'hardware.memory_total_bytes': None})):
        selected = columns.keys() & names if platform == 'esxi' else set()
        if selected:
            value, source = probe(command, parser)
            for name in selected:
                column = columns[name]
                field_value = value.get(column) if column and value else value
                field_source = source
                if name == 'system.virtualization' and value is not None:
                    field_value, reason = esxi_hardware.virtualization(value)
                    if reason:
                        field_source = dict(source, reason_code=reason)
                base_values[name] = field_value, field_source
    processors = set()
    if block_fields & {'name', 'type', 'model', 'size'}:
        devices = probe(esxi_storage.DEVICES, esxi_storage.device_rows)
        base_values.update({f'storage.block_devices.{field}': devices for field in block_fields & {'name', 'type', 'model'}})
    if 'size' in block_fields:
        base_values[esxi_storage.SIZE_PROPERTY] = probe(esxi_storage.CAPACITIES, esxi_storage.device_sizes)
        processors = esxi_storage.processor_names(devices[0])
    if extent_fields:
        extents, extent_source = probe(esxi_storage.EXTENTS, esxi_storage.vmfs_extents)
        mapped, missing = (None, True) if filesystems is None or extents is None else esxi_storage.mounted_extents(filesystems, extents)
        source = esxi_storage.composite_source(
            report['probes'], [filesystem_source, filesystem_coverage, extent_source],
            available=mapped is not None, incomplete=missing or filesystem_coverage['status'] != 'success')
        base_values.update({f'storage.block_devices.{field}': (mapped, source) for field in extent_fields})
    def esxi_uncollected(reason):
        source = {
            'id': f"probe-{len(report['probes']) + 1}", 'command': None,
            'started_at': kernel_source['started_at'], 'observed_at': kernel_source['observed_at'],
            'status': 'unsupported', 'reason_code': reason,
            'exitcode': None, 'error_type': None,
        }
        report['probes'].append(source)
        return None, source
    if platform == 'esxi':
        if any(name.startswith('storage.swap.') for name in names):
            swap_result = esxi_uncollected(esxi_storage.SWAP_REASON)
        memory_fields = {'metrics.memory_available_bytes', 'metrics.memory_pressure'} & set(names)
        if memory_fields:
            base_values.update(dict.fromkeys(memory_fields, esxi_uncollected('esxi_memory_semantics_differ')))
    if 'network.interfaces.state' in esxi_fields:
        base_values['network.interfaces.state'] = probe(esxi_network.NIC_STATE, esxi_network.nic_states)
    vmk_fields = esxi_fields & {'network.interfaces.name', 'network.interfaces.mac', 'network.interfaces.mtu'}
    if vmk_fields:
        interface_result = probe(esxi_network.VMK_INTERFACES, esxi_network.vmkernel_interfaces)
        base_values.update(dict.fromkeys(vmk_fields, interface_result))
    scoped_fields = esxi_fields & {'network.routes', 'network.dns_servers', 'network.listening_endpoints'}
    if scoped_fields:
        stacks, discovery = probe(esxi_network.NETSTACKS, esxi_network.netstacks)
        if 'network.routes' in scoped_fields:
            base_values['network.routes'] = esxi_network.collect_scopes(probe, report['probes'], stacks, discovery, [
                ('esxcli network ip route ipv4 list', 'ipv4', esxi_network.routes),
                ('esxcli network ip route ipv6 list', 'ipv6', esxi_network.routes),
            ])
        if 'network.dns_servers' in scoped_fields:
            base_values['network.dns_servers'] = esxi_network.collect_scopes(probe, report['probes'], stacks, discovery, [
                (esxi_network.DNS, None, esxi_network.dns_servers),
            ])
        if 'network.listening_endpoints' in scoped_fields:
            base_values['network.listening_endpoints'] = esxi_network.collect_scopes(
                probe, report['probes'], stacks, discovery, [
                    (esxi_network.CONNECTIONS, None, esxi_network.listening_endpoints),
                ])
    mac_disk_models = {}
    if 'storage.block_devices.model' in mac_fields:
        devices, source = probe('diskutil list -plist', macos.block_devices)
        if devices is not None:
            devices = [dict(row) for row in devices if row['type'] == 'disk']
            for row in devices[:32]:
                row['model'], mac_disk_models[row['name']] = probe(
                    'diskutil info -plist ' + row['name'], macos.disk_model)
        base_values['storage.block_devices.model'] = devices, source
    for name in names:
        if name in mac_fields:
            if name.startswith('storage.filesystems.'):
                base_values[name] = probe('LC_ALL=C df -Pk', macos.df)
            elif name.startswith('storage.block_devices.') and name != 'storage.block_devices.model':
                base_values[name] = probe('diskutil list -plist', macos.block_devices)
            elif name == 'storage.block_devices.model':
                continue
            elif name.startswith('hardware.'):
                values, source = probe('ioreg -a -r -d 1 -c IOPlatformExpertDevice', macos.hardware)
                base_values[name] = (values or {}).get(name.rsplit('.',1)[1]), source
            elif name == 'system.virtualization':
                base_values[name] = probe('sysctl -n kern.hv_vmm_present', macos.virtualization)
            else:
                base_values[name] = probe(macos.ENDPOINTS, macos.endpoints)
        elif name == 'system.platform':
            base_values[name] = (platform, kernel_source) if platform else unavailable()
        elif name == 'system.kernel_name':
            base_values[name] = (kernel, kernel_source)
        elif name in ('system.hostname','system.kernel_release','system.architecture','system.kernel_version'):
            base_values[name] = probe('uname ' + {'system.hostname':'-n','system.kernel_release':'-r','system.architecture':'-m','system.kernel_version':'-v'}[name])
        elif name in ('system.system_name','system.system_version'):
            if platform == 'linux':
                values, source = probe('cat /etc/os-release', BASE['parse_os_release'])
                base_values[name] = ((values or {}).get('NAME' if name.endswith('system_name') else 'VERSION_ID'), source)
            elif platform == 'macos':
                base_values[name] = probe('sw_vers ' + ('-productName' if name.endswith('system_name') else '-productVersion'))
            elif platform == 'freebsd':
                base_values[name] = ('FreeBSD', kernel_source) if name.endswith('system_name') else probe('freebsd-version -u')
            elif platform == 'esxi':
                base_values[name] = ('VMware ESXi', kernel_source) if name.endswith('system_name') else probe('vmware -v')
        elif name.startswith('storage.inodes.') and name not in esxi_inode_fields:
            base_values[name] = (
                probe('LC_ALL=C df -Pi', inode_rows) if platform == 'linux' else
                probe('LC_ALL=C df -ki', lambda text: macos.df(text, inodes=True)) if platform == 'macos' else
                unavailable())
        elif name.startswith('storage.swap.'):
            if platform == 'macos':
                values, source = probe('LC_ALL=C sysctl -n vm.swapusage', macos.swap)
                base_values[name] = (values or {}).get(name.rsplit('.',1)[1]), source
                continue
            values, source = (
                probe('cat /proc/meminfo', meminfo) if platform == 'linux' else
                swap_result if platform == 'esxi' else unavailable()
            )
            total, free = (values or {}).get('SwapTotal'), (values or {}).get('SwapFree')
            value = {'total_bytes':total, 'available_bytes':free, 'used_bytes': total-free if total is not None and free is not None else None}[name.split('.')[-1]]
            base_values[name] = value, source
        elif name.startswith('metrics.') and name not in base_values:
            if name in esxi_metrics.LOAD_RATIO_PROPERTIES and platform != 'esxi':
                reason = esxi_metrics.LOAD_RATIO_NA if platform else kernel_source['reason_code'] or 'unsupported_platform_or_probe'
                base_values[name] = unavailable(reason)
            elif platform == 'esxi' and name in esxi_metrics.TASK_LOAD_PROPERTIES:
                base_values[name] = unavailable(esxi_metrics.TASK_LOAD_NA)
            elif platform == 'esxi' and (name == 'metrics.cpu_utilization_percent' or name in esxi_metrics.LOAD_RATIO_PROPERTIES):
                values, source = probe(esxi_metrics.CPU_SAMPLE, esxi_metrics.cpu_sample)
                counter = esxi_metrics.LOAD_RATIO_PROPERTIES.get(name, 'busy')
                base_values[name] = (values or {}).get(counter), source
            elif platform == 'esxi' and name == 'metrics.disk_counters':
                base_values[name] = probe(esxi_metrics.DISK_STATS, esxi_metrics.disk_counters)
            elif platform == 'esxi' and esxi_metrics.is_nic_property(name):
                rows = esxi_nic_rows if name != 'metrics.interface_counters' else [
                    row for row in esxi_nic_rows if row.get('units')]
                base_values[name] = (rows if rows or esxi_network_source['status'] == 'success' else None,
                                     esxi_network_source)
            elif platform == 'macos':
                if name in esxi_metrics.TASK_LOAD_PROPERTIES:
                    values, source = probe('LC_ALL=C sysctl -n vm.loadavg', macos.load)
                    base_values[name] = (values or {}).get(name), source
                elif name == 'metrics.cpu_utilization_percent':
                    base_values[name] = probe('LC_ALL=C top -l 2 -s 1 -n 0', macos.cpu)
                elif name == 'metrics.disk_counters':
                    base_values[name] = probe('LC_ALL=C iostat -Id -c 1', macos.disk_counters)
                elif name == 'metrics.interface_counters' or name.startswith('metrics.interfaces.') and name != 'metrics.interfaces.in_discards':
                    base_values[name] = probe('LC_ALL=C netstat -ibdn', macos.interface_counters)
                else:
                    base_values[name] = unavailable('macos_metric_no_equivalent_source')
            elif platform != 'linux':
                base_values[name] = unavailable()
            elif name.startswith('metrics.interfaces.'):
                base_values[name] = probe('cat /proc/net/dev', netdev)
            elif name.startswith('metrics.load_'):
                values, source = probe('cat /proc/loadavg', lambda t: [float(v) for v in t.split()[:3]])
                base_values[name] = ((values or [None]*3)[{'metrics.load_1m':0,'metrics.load_5m':1,'metrics.load_15m':2}[name]], source)
            elif name.startswith('metrics.memory_'):
                if name == 'metrics.memory_pressure':
                    def pressure(text):
                        rows = []
                        for line in text.splitlines():
                            parts = line.split()
                            values = dict(p.split('=',1) for p in parts[1:])
                            rows.append({'kind':parts[0],**{'avg_'+str(window)+'s_percent':float(values['avg'+str(window)]) for window in (10,60,300)},
                                         'total_stall_microseconds':int(values['total'])})
                        return rows
                    base_values[name] = probe('cat /proc/pressure/memory',pressure)
                else:
                    values, source = probe('cat /proc/meminfo', meminfo)
                    base_values[name] = (values or {}).get('MemTotal' if name.endswith('total_bytes') else 'MemAvailable'), source
            elif name == 'metrics.cpu_utilization_percent':
                first, src1 = probe('cat /proc/stat', cpu)
                remaining = deadline-time.monotonic()
                if first is None or remaining <= .25:
                    base_values[name] = unavailable('CPU_sample_window_unavailable')
                else:
                    time.sleep(.2)
                    cache.pop('cat /proc/stat', None)
                    second, src2 = probe('cat /proc/stat', cpu)
                    src2['window_started_at'] = src1['observed_at']
                    src2['input_source_ids'] = [src1['id']]
                    value = None
                    if second is not None and len(first) == len(second):
                        delta = [b-a for a,b in zip(first, second)]
                        if min(delta) >= 0 and sum(delta) > 0:
                            value = 100 * (sum(delta)-delta[3]-(delta[4] if len(delta)>4 else 0))/sum(delta)
                    base_values[name] = value, src2
            else:
                base_values[name] = probe('cat /proc/diskstats', counters) if name == 'metrics.disk_counters' else probe('cat /proc/net/dev', netdev)
        elif name.startswith('sensors.'):
            if platform != 'linux':
                base_values[name] = unavailable()
            else:
                fans = name == 'sensors.fans'
                command = ('found=0; for f in ' + ('/sys/class/hwmon/hwmon*/fan*_input' if fans else '/sys/class/thermal/thermal_zone*/temp') +
                           '; do [ -r "$f" ] || continue; found=1; printf "%s " "$f"; cat "$f" || exit; done; [ "$found" = 1 ]')
                def sensors(text):
                    return [{'sensor':line.split()[0], 'value':float(line.split()[1])/(1 if fans else 1000), 'unit':'rpm' if fans else 'celsius'} for line in text.splitlines()]
                base_values[name] = probe(command, sensors)
    # Boot estimate uses the same uptime probe and preserves its original time.
    if 'system.boot_time' in names:
        source = extra_sources.get(('system','uptime_seconds'))
        if source is None and platform:
            # Boot time depends on uptime even when only the estimate was requested.
            dependency = BASE['new_report'](host, 'local')
            DETAILS['collect'](actor, dependency, platform, timeout, budget=max(0,deadline-time.monotonic()), fields={('system','uptime_seconds')})
            p = next(p for p in dependency['collection_process']['probes'] if p['field']=='uptime_seconds')
            source = dict(p, id='probe-'+str(len(report['probes'])+1))
            report['probes'].append(source)
            uptime = dependency['inventory']['system']['uptime_seconds']
        else:
            uptime = old.get('inventory',{}).get('system',{}).get('uptime_seconds')
        from datetime import timedelta
        estimate = None
        if source and uptime is not None:
            try:
                estimate = (datetime.fromisoformat(source['observed_at']) - timedelta(seconds=uptime)).isoformat()
            except OverflowError:
                # A duration outside the timestamp range cannot establish a boot estimate.
                pass
        base_values['system.boot_time'] = estimate, source or unavailable()[1]
    ipv6_properties = {name for name in names if name.startswith('network.ipv6.')} if platform == 'esxi' else set()
    if ipv6_properties:
        ipv6_rows, ipv6_source = probe('esxcli network ip interface ipv6 address list', DETAILS['esxi_ipv6_interfaces'])
        if ipv6_rows == []:
            if (ipv6_source.get('stderr') or '').strip():
                ipv6_rows = None
                ipv6_source.update(status='failed', reason_code='probe_or_parse_failed')
            else:
                ipv6_source['reason_code'] = 'ipv6_no_addresses'

    def project(name):
        spec = specs[name]
        if name in ipv6_properties:
            value, source = ipv6_rows, ipv6_source
        elif name in base_values:
            value, source = base_values[name]
        else:
            section, field, *_ = name.split('.')
            if section == 'network' and field in ('ipv4','ipv6'):
                field = 'interfaces'
            value = old.get('inventory',{}).get(section,{}).get(field)
            source = extra_sources.get((section,field), unavailable()[1])
        rows = []
        if spec['column'] and isinstance(value,list):
            seen = set()
            for row in value:
                if not isinstance(row, dict):
                    continue
                if name.startswith(('network.ipv4.','network.ipv6.')):
                    try:
                        address = ipaddress.ip_address(str(row.get('address','')).split('%')[0])
                    except ValueError:
                        continue
                    if address.version != (4 if name.startswith('network.ipv4.') else 6):
                        continue
                    row = dict(row,address=str(address))
                # BSD ether rows describe the MAC, not an IP address.
                column = spec['column']
                cell = row.get(column)
                if name == 'network.interfaces.mac' and row.get('kind') == 'ether' and cell is None:
                    cell = row.get('address')
                if platform == 'macos' and name in ('network.interfaces.mac', 'network.interfaces.address',
                                                     'network.interfaces.kind') and cell is None:
                    continue
                if name == 'network.interfaces.address' and row.get('kind') == 'ether':
                    continue
                if name == 'network.interfaces.prefix_length' and (
                        row.get('kind') == 'ether' or
                        row.get('address') is None and row.get('kind') not in ('inet', 'inet6')):
                    continue
                keys = {key:row[key] for key in spec['keys'] if row.get(key) is not None}
                if spec['module']=='openconfig-system' and row.get('mountpoint') is not None:
                    keys = {'name':row['mountpoint']}
                if name.startswith('storage.filesystems.') and name.endswith('_megabytes') and cell is not None:
                    cell = cell//1000000
                if name == 'network.interfaces.state' and cell is not None:
                    cell = {'UP':'up','DOWN':'down','UNKNOWN':'unknown','DORMANT':'dormant','LOWERLAYERDOWN':'lower-layer-down','NOTPRESENT':'not-present','TESTING':'testing'}.get(cell)
                token = json.dumps([keys,cell], sort_keys=True)
                if token in seen:
                    continue
                seen.add(token)
                rows.append((keys,cell))
        elif spec['column'] and value is None:
            rows = [({}, None)]
        elif spec['column']:
            rows = [({}, None)]
        else:
            rows = [({}, value)]
        is_esxi_nic = platform == 'esxi' and esxi_metrics.is_nic_property(name)
        is_extent = name.startswith('storage.block_devices.') and name.rsplit('.', 1)[-1] in extent_fields
        if (is_esxi_nic or name in ipv6_properties or name in esxi_fields or is_extent) and spec['column'] and value == []:
            rows = []
        samples = []
        for keys,cell in rows:
            sample_source = esxi_nic_sources.get(keys.get('name'), source) if is_esxi_nic else source
            if name == 'storage.block_devices.model':
                sample_source = mac_disk_models.get(keys.get('name'), source)
            if name in esxi_inode_fields:
                sample_source = esxi_inode_sources.get(keys.get('name'), source)
            if name == 'storage.filesystems.used_percent' and isinstance(cell,str):
                try:
                    cell = float(cell.rstrip('%'))
                except ValueError:
                    cell = None
            if spec['type']=='number' and type(cell) in (int,float):
                cell = round(cell,6) if math.isfinite(cell) else None
            from inventory_property_types import matches
            ignored_processor = name == esxi_storage.SIZE_PROPERTY and keys.get('name') in processors
            reason = esxi_storage.PROCESSOR_CAPACITY_NA if ignored_processor else sample_source.get('reason_code')
            good = not ignored_processor and sample_source.get('status') == 'success' and cell is not None and matches(spec,cell)
            samples.append({'property':name, 'keys':keys, 'value':cell if good else None,
                'status':'success' if good else 'unavailable', 'reason_code':None if good else reason or ('invalid_property_value' if cell is not None else 'value_not_reported'),
                'observed_at':sample_source['observed_at'], 'source_id':sample_source['id']})
        complete = source.get('status') == 'success' and all(s['status']=='success' for s in samples)
        if not is_esxi_nic:
            complete = complete and (cell if rows else value) is not None
        elif name == 'metrics.interface_counters':
            complete = complete and all(len(row.get('units', {})) == len(esxi_metrics.NIC_COUNTERS)
                                        for row in esxi_nic_rows)
        if name in scoped_fields:
            complete = complete and source['reason_code'] is None
        if name in esxi_inode_fields or is_extent:
            complete = complete and source['reason_code'] is None
        if esxi_direct_filesystems and name.startswith('storage.filesystems.'):
            source = filesystem_coverage
            complete = complete and source['status'] == 'success'
        if platform == 'esxi' and name == esxi_storage.SIZE_PROPERTY and samples:
            complete = source['status'] == 'success' and all(
                s['status'] == 'success' or s['reason_code'] == esxi_storage.PROCESSOR_CAPACITY_NA for s in samples)
        if name == 'system.virtualization' and source.get('reason_code') == esxi_hardware.BARE_METAL:
            complete = True
        if (source.get('reason_code') == esxi_metrics.TASK_LOAD_NA and name in esxi_metrics.TASK_LOAD_PROPERTIES
                or source.get('reason_code') == esxi_metrics.LOAD_RATIO_NA and name in esxi_metrics.LOAD_RATIO_PROPERTIES):
            complete = True
        return samples, {'property':name, 'complete':complete,
                         'source_id':source['id'], 'observed_at':source['observed_at']}
    for job in jobs:
        group = {'id':job, 'title':CATALOG['JOBS'][job]['title'], 'started_at':report['started_at'],
                 'observed_at':now(), 'samples':[], 'coverage':[]}
        for name in names:
            if specs[name]['job'] == job:
                samples, coverage = project(name)
                group['samples'].extend(samples)
                group['coverage'].append(coverage)
        states = [s['status'] for s in group['samples']]
        complete = all(c['complete'] for c in group['coverage'])
        group['status'] = 'success' if complete else 'partial' if 'success' in states else 'failed'
        report['groups'].append(group)
    report['observed_at'] = now()
    report['status'] = 'success' if all(g['status']=='success' for g in report['groups']) else 'partial' if any(g['status'] in ('success','partial') for g in report['groups']) else 'failed'
    source = extra_sources.get(('network', 'interfaces'))
    if platform in ('linux', 'freebsd', 'macos', 'esxi') and source and source['status'] == 'success':
        from opsfeast.host_reference import from_interfaces
        try:
            report['reference_ips'] = from_interfaces(old['inventory']['network']['interfaces'],
                                                      source['observed_at'], source['id'],
                                                      collected_families=(4,) if platform == 'esxi' else (4, 6))
        except ValueError:
            # Unparsed/invalid source rows must never clear a previous good reference.
            pass
    return report
