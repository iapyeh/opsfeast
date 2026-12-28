"""Public synthetic inventory jobs, utility, schedules and retention regressions."""
from inventory_output_fixture import framed
from contextlib import contextmanager, redirect_stdout
import copy
import csv
from datetime import datetime, timedelta
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import inventory_jobs as service
import inventory_schedule as schedule
import inventory_cron as cron
import inventory_cli as cli
import retention_store as store
import retention_replay as replay
from opsfeast import ConfigError
import test_host_vault as vault_fixtures


class Actor:
    def __init__(self):
        self.commands = []
        self.fail = set()
        self.percent = 82
    def exec_command(self,argv,**kwargs):
        script = argv[-1]
        self.commands.append(script)
        code = 127 if any(command in script for command in self.fail) else 0
        if 'uname -s' in script: text='Linux\n'
        elif 'uname -n' in script:text='synthetic-node\n'
        elif 'uname -r' in script:text='6.1\n'
        elif 'uname -v' in script:text='synthetic build\n'
        elif 'uname -m' in script:text='x86_64\n'
        elif 'df -Pk' in script:text=f'Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/example 100 82 18 {self.percent}% /\n'
        elif 'df -Pi' in script:text='Filesystem Inodes IUsed IFree IUse% Mounted on\n/dev/example 100 2 98 2% /\n'
        elif '/proc/meminfo' in script:text='MemTotal: 1000 kB\nMemAvailable: 500 kB\nSwapTotal: 100 kB\nSwapFree: 25 kB\n'
        elif '/proc/uptime' in script:text='123.4 20\n'
        elif 'ip -j address' in script:text=json.dumps([{'ifname':'eth0','address':'02:00:00:00:00:01','mtu':1500,'operstate':'UP','addr_info':[{'local':'192.0.2.1','prefixlen':24},{'local':'2001:db8::1','prefixlen':64}]}])
        elif '/proc/net/dev' in script:text='Inter-| Receive | Transmit\n eth0: 100 1 2 3 0 0 0 0 200 4 5 6 0 0 0 0\n'
        elif '/proc/loadavg' in script:text='0.1 0.2 0.3 1/100 5\n'
        elif '/etc/os-release' in script:text='NAME="Synthetic Distribution"\nVERSION_ID="1.0"\n'
        else:text=''
        return SimpleNamespace(stdout=framed(script,text+f'\n__OPSFEAST_EXIT_{code}\n'),stderr='',exitcode=0)


class InventoryJobTests(unittest.TestCase):
    setUp = vault_fixtures.VaultTests.setUp
    enable = vault_fixtures.VaultTests.enable

    def test_macos_saved_network_and_capacity_have_unique_keys_and_native_units(self):
        class MacActor(Actor):
            def exec_command(self, argv, **kwargs):
                command = argv[-1]
                outputs = {
                    'uname -s': 'Darwin\n',
                    'ifconfig -a': (
                        'en0: flags=8863<UP> mtu 1500\n'
                        '\tether 02:00:00:00:00:01\n'
                        '\tinet 192.0.2.1 netmask 0xffffff00\n'
                        '\tinet6 fe80::1%en0 prefixlen 64\n'
                        '\tstatus: active\n'
                    ),
                    'df -Pk': ('Filesystem 1024-blocks Used Available Capacity Mounted on\n'
                               'map auto_home 100 25 75 25% /Example Mount\n'),
                    'df -ki': ('Filesystem 1024-blocks Used Available Capacity iused ifree %iused Mounted on\n'
                               'map auto_home 0 0 0 100% 0 0 - /Example Mount\n'),
                    'sysctl -n vm.swapusage': 'total = 4.00M used = 1.50M free = 2.50M (encrypted)\n',
                }
                for prefix, output in outputs.items():
                    if prefix in command:
                        return SimpleNamespace(stdout=framed(command, output + '\n__OPSFEAST_EXIT_0\n'),
                                               stderr='', exitcode=0)
                raise AssertionError(f'unexpected fixture command {command}')

        self.enable()
        cases = (
            {'network.interfaces.mac': '02:00:00:00:00:01', 'network.interfaces.mtu': 1500,
             'network.ipv4.prefix_length': 24, 'network.ipv6.prefix_length': 64},
            {'storage.filesystems.total_bytes': 102400, 'storage.inodes.total': 0,
             'storage.swap.used_bytes': 1572864},
        )
        for fields in cases:
            receipt = self.acquire(MacActor(), properties=list(fields), save=True)
            self.assertEqual(receipt['retention']['status'], 'stored')
            samples = receipt['groups'][0]['samples']
            self.assertEqual({s['property']: s['value'] for s in samples}, fields)
            if 'network.interfaces.mac' in fields:
                mac, = [s for s in samples if s['property'] == 'network.interfaces.mac']
                self.assertEqual(mac['keys'], {'name': 'en0'})

    def test_macos_scope_keeps_native_counters_and_socket_states(self):
        from opsfeast.inventory import macos

        stats = macos.interface_counters(
            'Name Mtu Network Address Ipkts Ierrs Ibytes Opkts Oerrs Obytes Coll Drop\n'
            'en0 1500 <Link#4> 02:00:00:00:00:01 1 2 3 4 5 6 7 8\n'
            'en0 1500 192.0.2 192.0.2.1 11 - 30 44 - 60 - -\n')
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]['in_octets'], 3)
        self.assertEqual(stats[0]['out_discards'], 8)
        self.assertNotIn('in_discards', stats[0])
        disk, = macos.disk_counters('disk0\n KB/t xfrs MB\n 1.0 45 6.25\n')
        self.assertEqual((disk['transfers'], disk['units']['transferred_mib']), (45, 'MiB'))
        sockets = macos.endpoints(
            'Active Internet connections (including servers)\n'
            'tcp4 0 0 *.443 *.* LISTEN\n'
            'tcp4 0 0 192.0.2.1.63000 192.0.2.2.443 ESTABLISHED\n'
            'udp6 0 0 *.5353 *.*\n'
            'udp4 0 0 *.0 *.*\n'
            'udp4 0 0 192.0.2.1.63000 192.0.2.2.443\n')
        self.assertEqual([(s['port'],s['state']) for s in sockets], [(443, 'LISTEN'), (5353, 'BOUND')])

    def test_esxi_storage_inodes_keep_per_mount_sources_and_leave_swap_uncollected(self):
        from opsfeast.inventory.jobs import collect
        from result_diagnostics import coverage_gaps

        mount = '/vmfs/volumes/01234567-89abcdef-0123-456789abcdef'
        other = '/vmfs/volumes/11234567-89abcdef-0123-456789abcdef'

        class EsxiActor(Actor):
            def exec_command(self, argv, **kwargs):
                script = argv[-1]
                self.commands.append(script)
                code = 0
                if 'uname -s' in script:
                    output = 'VMkernel'
                elif 'esxcli storage filesystem list' in script:
                    output = (
                        'Mount Point  Volume Name  UUID  Mounted  Type  Size  Free\n'
                        '-----------  -----------  ----  -------  ----  ----  ----\n'
                        f'{mount}  Example volume  {mount.rsplit("/", 1)[-1]}  true  VMFS-6  100  50\n'
                        f'{other}  Other volume  {other.rsplit("/", 1)[-1]}  true  VMFS-5  100  50\n'
                    )
                elif 'system visorfs ramdisk list' in script:
                    output = (
                        'Ramdisk Name  Maximum Inodes  Allocated Inodes  Used Inodes  Mount Point\n'
                        '------------  --------------  ----------------  -----------  -----------\n'
                        'tmp           8192            256               12           /tmp\n'
                    )
                elif f'vmkfstools -P -v 10 {mount}' in script:
                    output = 'VMFS-6.82 file system\nFiles (max/free) : 16384/16248\n'
                elif f'vmkfstools -P -v 10 {other}' in script:
                    output, code = '', 1
                else:
                    raise AssertionError(f'unexpected command: {script}')
                return SimpleNamespace(stdout=framed(script, output + f'\n__OPSFEAST_EXIT_{code}\n'),
                                       stderr='', exitcode=0)

        properties = ['storage.filesystems.total_bytes', 'storage.inodes.total',
                      'storage.inodes.used', 'storage.inodes.available', 'storage.swap.total_bytes']
        legacy = runpy.run_path(str(ROOT / 'recipes/system/inventory/overview/jobs.py'))['collect']
        for collector in (collect, legacy):
            with self.subTest(collector=collector.__module__):
                actor = EsxiActor()
                result = collector(actor, 'fixture', ['storage-capacity'], properties)
                self.assertEqual(result['status'], 'partial')
                self.assertEqual(sum('esxcli storage filesystem list' in c for c in actor.commands), 1)
                self.assertEqual(sum('vmkfstools' in c for c in actor.commands), 2)
                probes = {p['id']: p for p in result['probes']}
                samples = {(s['property'], s['keys'].get('name', s['keys'].get('mountpoint'))): s
                           for s in result['groups'][0]['samples']}
                self.assertEqual(samples['storage.filesystems.total_bytes', mount]['value'], 100)
                for key, counts in ((mount, (16384, 136, 16248)), ('/tmp', (8192, 12, 8180))):
                    for field, count in zip(('total', 'used', 'available'), counts):
                        sample = samples[f'storage.inodes.{field}', key]
                        self.assertEqual(sample['value'], count)
                        expected = 'vmkfstools' if key == mount else 'visorfs ramdisk list'
                        self.assertIn(expected, probes[sample['source_id']]['command'])
                gaps = {row['reason_code']: row for row in coverage_gaps(result)}
                self.assertTrue(gaps['command_failed']['has_source_command'])
                self.assertIn(other, probes[gaps['command_failed']['source_id']]['command'])
                self.assertFalse(gaps['esxi_swap_pool_not_collected'].get('has_source_command', False))

    def test_esxi_resource_counters_keep_native_units_and_per_nic_sources(self):
        class EsxiActor(Actor):
            def exec_command(self, argv, **kwargs):
                script = argv[-1]
                self.commands.append(script)
                code = 0
                if 'uname -s' in script:
                    output = 'VMkernel\n'
                elif 'network nic list' in script:
                    output = 'Name    Driver\n------  ------\nvmnic0  example\nvmnic1  example\n'
                elif 'stats get -n vmnic0' in script:
                    output = 'Bytes received: 10\nBytes sent: 20\nTotal receive errors: 1\nTotal transmit errors: 0\nReceive packets dropped: 2\nTransmit packets dropped: 3\n'
                elif 'stats get -n vmnic1' in script:
                    output, code = '', 1
                elif 'esxtop -b' in script:
                    output = (
                        r'"(PDH-CSV 4.0) (UTC)(0)","\\fixture\Physical Cpu(_Total)\% Processor Time",'
                        r'"\\fixture\Physical Cpu Load\Cpu Load (1 Minute Avg)"' '\n'
                        '"first","0","0.1"\n"second","31.5","1.25"\n'
                    )
                elif 'storage core device stats get' in script:
                    output = 'synthetic-device\n   Device: synthetic-device\n   Blocks Read: 9\n   Blocks Written: 12\n   Read Operations: 3\n   Write Operations: 4\n'
                else:
                    self.fail(f'unexpected command: {script}')
                return SimpleNamespace(stdout=framed(script, output + f'\n__OPSFEAST_EXIT_{code}\n'), stderr='', exitcode=0)

        from opsfeast.inventory.jobs import collect
        from opsfeast.inventory.esxi_metrics import LOAD_RATIO_PROPERTIES, TASK_LOAD_NA
        from result_diagnostics import coverage_gaps, diagnose
        legacy = runpy.run_path(str(ROOT / 'recipes/system/inventory/overview/jobs.py'))['collect']
        properties = ['metrics.disk_counters', 'metrics.interface_counters',
                      'metrics.interfaces.in_octets', 'metrics.cpu_utilization_percent', 'metrics.load_1m',
                      'metrics.memory_pressure']
        for collector in (collect, legacy):
            with self.subTest(collector=collector):
                actor = EsxiActor()
                report = collector(actor, 'node', ['resource-metrics'], properties)
                self.assertEqual(report['status'], 'partial')
                samples = report['groups'][0]['samples']
                probes = {item['id']: item for item in report['probes']}
                disk, aggregate, first, second, cpu, load, pressure = samples
                self.assertEqual(disk['value'][0]['units']['blocks_read'], 'scsi_blocks')
                self.assertEqual(disk['value'][0]['units']['read_operations'], 'operations')
                self.assertNotIn('sector_size_bytes', disk['value'][0])
                self.assertEqual(aggregate['value'][0]['units']['in_octets'], 'bytes')
                self.assertEqual(aggregate['value'][0]['units']['in_discards'], 'packets')
                self.assertEqual(first['keys'], {'name': 'vmnic0'})
                self.assertEqual(first['value'], 10)
                self.assertEqual(probes[first['source_id']]['command'], 'esxcli network nic stats get -n vmnic0')
                self.assertEqual(second['keys'], {'name': 'vmnic1'})
                self.assertEqual(second['reason_code'], 'command_failed')
                self.assertEqual(cpu['value'], 31.5)
                self.assertEqual(load['reason_code'], TASK_LOAD_NA if collector is collect else 'esxi_load_normalized')
                self.assertIsNone(load['value'])
                self.assertEqual(probes[load['source_id']]['command'], 'uname -s' if collector is collect else probes[cpu['source_id']]['command'])
                self.assertEqual(pressure['reason_code'], 'esxi_memory_semantics_differ')
                self.assertEqual(sum('esxtop -b' in c for c in actor.commands), 1)
                self.assertFalse(report['groups'][0]['coverage'][1]['complete'])
                self.assertIn(first['source_id'], probes[aggregate['source_id']]['input_source_ids'])

        self.enable()
        receipt = self.acquire(EsxiActor(), properties=[*properties, *LOAD_RATIO_PROPERTIES], save=True)
        self.assertEqual(receipt['retention']['status'], 'stored')
        stored = store.query(self.root)['records'][0]['data']
        disk = next(s for s in stored['groups'][0]['samples'] if s['property'] == 'metrics.disk_counters')
        self.assertEqual(disk['value'][0]['units']['blocks_read'], 'scsi_blocks')
        one, five, fifteen = LOAD_RATIO_PROPERTIES
        samples = {s['property']: s for s in stored['groups'][0]['samples']}
        self.assertEqual(samples[one]['value'], 1.25)
        self.assertEqual(stored['property_definitions'][one]['unit'], 'ratio')
        self.assertEqual(samples[one]['source_id'], samples['metrics.cpu_utilization_percent']['source_id'])
        self.assertEqual(samples[one]['observed_at'], samples['metrics.cpu_utilization_percent']['observed_at'])
        gaps = coverage_gaps(dict(stored, platform='esxi'))
        self.assertEqual({p for g in gaps if g['reason_code'] == 'value_not_reported'
                          for p in g['properties'] if p in LOAD_RATIO_PROPERTIES}, {five, fifteen})
        result = diagnose(self.root, 'observations/recipe-run-' + receipt['source_observation_id'] + '.json', sample_offset=0)
        native, = result['esxi_load_samples']
        self.assertEqual((native['property'], native['value_text'], native['unit']), (one, '1.25', 'ratio'))
        self.assertTrue(native['has_source_command'])

    def test_linux_load_retains_tasks_and_esxi_ratios_are_not_applicable(self):
        from opsfeast.inventory.esxi_metrics import LOAD_RATIO_PROPERTIES
        from result_diagnostics import coverage_gaps

        self.enable()
        actor = Actor()
        name = 'metrics.load_1m'
        receipt = self.acquire(actor, properties=[name, *LOAD_RATIO_PROPERTIES], save=True)
        self.assertEqual(receipt['retention']['status'], 'stored')
        stored = store.query(self.root)['records'][0]['data']
        samples = {s['property']: s for s in stored['groups'][0]['samples']}
        self.assertEqual(samples[name]['value'], 0.1)
        self.assertEqual(stored['property_definitions'][name]['unit'], 'tasks')
        self.assertTrue(all(samples[prop]['value'] is None for prop in LOAD_RATIO_PROPERTIES))
        self.assertFalse(coverage_gaps(stored))
        self.assertFalse(any('esxtop' in cmd for cmd in actor.commands))

    def test_esxtop_projects_wide_csv_and_preserves_exit_status(self):
        from opsfeast.inventory.esxi_metrics import CPU_LOAD, CPU_SAMPLE, CPU_TIME, cpu_sample

        host_prefix = r'\\fixture' + chr(92)
        counters = [host_prefix + counter for counter in (CPU_TIME, *CPU_LOAD.values())]
        ignored = [f'VM {i}, "synthetic" ' + 'x' * 85 for i in range(3000)]
        header = ['(PDH-CSV 4.0) (UTC)(0)', *ignored[:2], *counters, *ignored[2:]]
        rows = io.StringIO()
        writer = csv.writer(rows, quoting=csv.QUOTE_ALL)
        writer.writerow(header)
        writer.writerow(['first', 'comma, "quoted"', '', 12, 1.2, 2.2, 3.2, *ignored[2:]])
        writer.writerow(['second', 'comma, "quoted"', '', 37.25, 0.1, 0.2, 0.3, *ignored[2:]])
        self.assertGreater(len(rows.getvalue().encode()), 262144)

        with TemporaryDirectory() as directory:
            esxtop = Path(directory) / 'esxtop'
            esxtop.write_text('#!/bin/sh\ncat\n')
            esxtop.chmod(0o700)
            env = {**os.environ, 'PATH': directory + os.pathsep + os.environ['PATH']}
            result = subprocess.run(['/bin/sh', '-c', CPU_SAMPLE], input=rows.getvalue(),
                                    env=env, capture_output=True, text=True, check=True)
            self.assertLess(len(result.stdout.encode()), 1024)
            self.assertEqual(cpu_sample(result.stdout), {'busy': 37.25, 1: 0.1, 5: 0.2, 15: 0.3})
            self.assertNotIn('synthetic', result.stdout)

            esxtop.write_text('#!/bin/sh\ncat\nexit 42\n')
            result = subprocess.run(['/bin/sh', '-c', CPU_SAMPLE], input=rows.getvalue(),
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 42)

    def test_esxi_runtime_uses_uptime_microseconds_for_both_fields(self):
        class EsxiActor(Actor):
            def __init__(self, uptime):
                super().__init__()
                self.uptime = uptime

            def exec_command(self, argv, **kwargs):
                script = argv[-1]
                self.commands.append(script)
                data = 'VMkernel' if 'uname -s' in script else self.uptime
                return SimpleNamespace(stdout=framed(script,data+'\n__OPSFEAST_EXIT_0\n'),
                                       stderr='',exitcode=0)

        for directory in (ROOT/'opsfeast/inventory', service.BUNDLE):
            collect = runpy.run_path(str(directory/'jobs.py'))['collect']
            for properties in (['system.uptime_seconds','system.boot_time'], ['system.boot_time']):
                with self.subTest(directory=directory,properties=properties):
                    actor = EsxiActor('1234567')
                    report = collect(actor, 'synthetic', ['system-runtime'], properties=properties)
                    samples = {sample['property']:sample for sample in report['groups'][0]['samples']}
                    source = next(p for p in report['probes'] if p['command']=='esxcli system stats uptime get')
                    expected_boot = datetime.fromisoformat(source['observed_at']) - timedelta(seconds=1.234567)
                    self.assertEqual(samples['system.boot_time']['value'], expected_boot.isoformat())
                    self.assertTrue(all(sample['source_id']==source['id'] for sample in samples.values()))
                    if 'system.uptime_seconds' in properties:
                        self.assertEqual(samples['system.uptime_seconds']['value'], 1.234567)
                    self.assertEqual(len(actor.commands), 2)
            failed = collect(EsxiActor('invalid'), 'synthetic', ['system-runtime'])
            self.assertTrue(all(sample['status']=='unavailable' for sample in failed['groups'][0]['samples']))

    def test_esxi_filesystems_use_vmware_volume_inventory(self):
        header = 'Mount Point  Volume Name  UUID  Mounted  Type  Size  Free\n'
        separator = '-----------  -----------  ----  -------  ----  ----  ----\n'
        output = (header + separator
                  + '/vmfs/volumes/uuid-a  Main datastore  uuid-a  true  VMFS-6  1000  333\n'
                  + 'Offline datastore  uuid-b  false  VMFS-6  0  0\n'
                  + 'uuid-c  false  VMFS-6  0  0\n')

        class EsxiActor(Actor):
            def exec_command(self, argv, **kwargs):
                script = argv[-1]
                if 'uname -s' in script or 'esxcli storage filesystem list' in script:
                    self.commands.append(script)
                    data = 'VMkernel\n' if 'uname -s' in script else output
                    return SimpleNamespace(stdout=framed(script, data+'\n__OPSFEAST_EXIT_0\n'),
                                           stderr='', exitcode=0)
                if 'storage core device list' in script:
                    data = 'naa.fixture\n   Device Type: Direct-Access\n   Model: Example\n'
                    return SimpleNamespace(stdout=framed(script, data+'\n__OPSFEAST_EXIT_0\n'),
                                           stderr='',exitcode=0)
                return super().exec_command(argv, **kwargs)

        expected = {'source':'uuid-a','mountpoint':'/vmfs/volumes/uuid-a',
                    'total_bytes':1000,'used_bytes':667,'available_bytes':333,'used_percent':67}
        properties = ['storage.filesystems.'+key for key in expected]
        for directory in (ROOT/'opsfeast/inventory', service.BUNDLE):
            with self.subTest(directory=directory):
                collect = runpy.run_path(str(directory/'jobs.py'))['collect']
                actor = EsxiActor()
                report = collect(actor, 'synthetic', ['storage-layout','storage-capacity'],
                                 properties=properties+['storage.block_devices.name'])
                samples = {sample['property']:sample for group in report['groups'] for sample in group['samples']}
                self.assertEqual({key:samples['storage.filesystems.'+key]['value'] for key in expected}, expected)
                self.assertEqual(samples['storage.block_devices.name']['value'], 'naa.fixture')
                self.assertEqual(sum('esxcli storage filesystem list' in command for command in actor.commands), 1)
                self.assertFalse(any('df -P' in command for command in actor.commands))
                parse = runpy.run_path(str(directory/'details.py'))['esxi_filesystems']
                self.assertEqual(parse(header+separator), [])
                with self.assertRaises(ValueError):
                    parse(output+'/vmfs/volumes/bad bad true VMFS-6 100 101\n')

    def test_esxi_native_hardware_and_storage_fallback_preserve_source_scope(self):
        from opsfeast.inventory import jobs, esxi_hardware as hw, esxi_storage as st
        from result_diagnostics import coverage_gaps

        uuid = '01234567-89abcdef-0123-456789abcdef'
        mount = '/vmfs/volumes/' + uuid
        output = {
            'uname -s': 'VMkernel',
            hw.PLATFORM: ('Platform Information\n   UUID: ' + uuid +
                          '\n   Vendor Name: VMware, Inc.\n   Product Name: VMware Virtual Platform\n'
                          '   Serial Number: Default String'),
            hw.CPU: 'CPU: 0\n   Brand: Model A\nCPU: 1\n   Brand: Model A',
            hw.MEMORY: '   Physical Memory: 17179869184 Bytes',
            st.DEVICES: 'naa.fixture\n   Device Type: Direct-Access\n   Model: Example SSD',
            st.CAPACITIES: ('Device  Physical Blocksize  Logical Blocksize  Logical Block Count  Size  Format Type\n'
                            '------  ------------------  -----------------  -------------------  ----  -----------\n'
                            'naa.fixture  4096  512  10  0 MiB  512e\n'
                            'eui.fixture  0  0  0  0 MiB  Unknown'),
            st.EXTENTS: ('Volume Name  VMFS UUID  Extent Number  Device Name  Partition\n'
                         '-----------  ---------  -------------  -----------  ---------\n'
                         f'Volume with spaces  {uuid}  0  naa.fixture  3'),
            st.FILESYSTEMS_RETRY: ('Mount Point  Volume Name  UUID  Mounted  Type  Size  Free\n'
                                   '-----------  -----------  ----  -------  ----  ----  ----\n'
                                   f'{mount}  Store  {uuid}  true  VMFS-6  100  35'),
            st.FILESYSTEMS: 'Cannot open volume: fixture',
        }

        class EsxiActor(Actor):
            def exec_command(self, argv, **kwargs):
                script = argv[-1]
                self.commands.append(script)
                command = next(c for c in sorted(output, key=len, reverse=True) if c in script)
                code = int(command == st.FILESYSTEMS)
                return SimpleNamespace(stdout=framed(script, f'{output[command]}\n__OPSFEAST_EXIT_{code}\n'),
                                       stderr='', exitcode=0)

        properties = ['hardware.vendor', 'hardware.model', 'hardware.uuid', 'hardware.serial',
                      'hardware.cpu_model', 'hardware.memory_total_bytes', 'system.virtualization',
                      'storage.filesystems.total_bytes', 'storage.block_devices.name',
                      'storage.block_devices.type', 'storage.block_devices.model', 'storage.block_devices.size',
                      'storage.block_devices.fstype', 'storage.block_devices.mountpoint']
        result = jobs.collect(EsxiActor(), 'synthetic', ['hardware-baseline', 'storage-capacity', 'storage-layout'],
                              properties)
        samples = {s['property']: s for g in result['groups'] for s in g['samples']
                   if s['keys'].get('name') != 'eui.fixture'}
        probes = {p['id']: p for p in result['probes']}
        self.assertEqual(samples['hardware.uuid']['value'], '01234567-89ab-cdef-0123-456789abcdef')
        self.assertIsNone(samples['hardware.serial']['value'])
        self.assertEqual(samples['system.virtualization']['value'], 'vmware')
        self.assertEqual(samples['hardware.cpu_model']['value'], 'Model A')
        self.assertEqual(samples['hardware.memory_total_bytes']['value'], 17179869184)
        self.assertEqual(samples['storage.block_devices.size']['value'], 5120)
        unknown = next(s for g in result['groups'] for s in g['samples'] if s['keys'].get('name') == 'eui.fixture')
        self.assertEqual((unknown['value'], unknown['status'], unknown['reason_code']),
                         (None, 'unavailable', 'value_not_reported'))
        self.assertEqual(samples['storage.block_devices.type']['value'], 'Direct-Access')
        self.assertEqual(samples['storage.block_devices.mountpoint']['keys'], {'name': 'naa.fixture:3'})
        self.assertEqual(samples['storage.block_devices.fstype']['value'], 'VMFS-6')
        filesystem = samples['storage.filesystems.total_bytes']
        self.assertEqual(filesystem['value'], 100)
        self.assertEqual(probes[filesystem['source_id']]['command'], st.FILESYSTEMS_RETRY)
        self.assertTrue(any(probes[gap['source_id']]['command'] == st.FILESYSTEMS and gap['has_source_command']
                            for gap in coverage_gaps(result) if gap['reason_code'] == 'command_failed'))

    def acquire(self,actor,**kwargs):
        from routine_transport_fixture import connection,root
        names=kwargs.get('properties') or []
        known=service.catalog()
        selected=set(kwargs.get('jobs') or [known['properties'][n]['job'] for n in names if n in known['properties']])
        if len(selected)==1 and not kwargs.get('prepared') and all(n in known['properties'] for n in names):
            from opsfeast import read_yaml,REPOSITORY_RECIPES
            for descriptor in (REPOSITORY_RECIPES/'system/inventory').glob('*/recipe.yaml'):
                metadata=read_yaml(descriptor)
                if metadata.get('inventory',{}).get('job') in selected:
                    kwargs.setdefault('reference','system/inventory/'+descriptor.parent.name);break
        with patch('opsfeast.routine_execution.connected',lambda *args:connection(actor,*args)), patch('root_access.root_actor',root):
            return service.collect_host(self.root,'node',session_class=Actor,**kwargs)

    def test_no_store_only_selected_probe_no_files_or_schedule_state(self):
        before = {str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        actor=Actor()
        result=self.acquire(actor,properties=['storage.filesystems.used_percent'])
        self.assertEqual(result['status'],'success',result)
        self.assertEqual(sum('uname -s' in cmd for cmd in actor.commands), 2)  # login routing and root observation
        self.assertEqual(len(actor.commands), 3)
        self.assertTrue(any('df -Pk' in c for c in actor.commands))
        self.assertFalse(any('/proc/' in c for c in actor.commands))
        self.assertIsNone(result['result_path'])
        after={str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before,after)
        self.assertEqual(result['groups'][0]['samples'][0]['value'],82)

    def test_save_manual_comparison_retains_equal_samples_separate_histories(self):
        self.enable()
        actor=Actor()
        first=self.acquire(actor,properties=['storage.filesystems.used_percent'],save=True)
        actor.percent=40
        second=self.acquire(actor,properties=['storage.filesystems.used_percent'],save=True,note='After synthetic log cleanup')
        third=self.acquire(actor,properties=['storage.filesystems.used_percent'],save=True)
        for result in (first,second,third):
            self.assertEqual(result['retention']['status'],'stored',result)
            self.assertEqual(result['content_update']['status'],'success',result)
        records=store.query(self.root)['records']
        self.assertEqual(len(records),3)
        values=[r['data']['groups'][0]['samples'][0]['value'] for r in records]
        self.assertEqual(values,[82,40,40])
        self.assertEqual(len({r['record_id'] for r in records}),3)
        self.assertEqual(records[1]['data']['note'],'After synthetic log cleanup')
        self.assertFalse((self.root/'.inventory-state.json').exists())
        self.assertEqual(replay.ingest(self.root,[Path(second['result_path'])])['files'][0]['status'],'already_stored')

    def test_failed_probe_leaves_null_and_reason_no_old_fill(self):
        self.enable()
        actor=Actor()
        self.acquire(actor,properties=['storage.filesystems.used_percent'],save=True)
        actor.fail.add('df -Pk')
        result=self.acquire(actor,properties=['storage.filesystems.used_percent'],save=True)
        self.assertEqual(result['status'],'failed')
        self.assertEqual(result['retention']['status'],'stored',result)
        sample=result['groups'][0]['samples'][0]
        self.assertIsNone(sample['value'])
        self.assertEqual(sample['reason_code'],'command_not_found')
        self.assertEqual(len(store.query(self.root)['records']),2)
        self.assertEqual(replay.ingest(self.root,[Path(result['result_path'])])['files'][0]['status'],'already_stored')

    def test_empty_enumeration_is_distinct_from_failure(self):
        actor=Actor()
        result=self.acquire(actor,properties=['network.listening_endpoints'])
        self.assertEqual(result['groups'][0]['samples'][0]['value'],[])
        self.assertTrue(result['groups'][0]['coverage'][0]['complete'])

    def test_shared_probe_runs_once_and_preserves_source_times(self):
        result=self.acquire(Actor(),properties=['storage.filesystems.used_percent','storage.filesystems.available_bytes'])
        samples=result['groups'][0]['samples']
        self.assertEqual(len(samples),2)
        self.assertEqual(samples[0]['source_id'],samples[1]['source_id'])
        self.assertEqual(samples[0]['observed_at'],samples[1]['observed_at'])

    def test_standard_ip_family_and_interface_state_projection(self):
        actor=Actor()
        result=self.acquire(actor,properties=['network.ipv4.address','network.ipv6.address'])
        samples=result['groups'][0]['samples']
        self.assertEqual([s['value'] for s in samples],['192.0.2.1','2001:db8::1'])
        self.assertEqual(sum('uname -s' in cmd for cmd in actor.commands), 2)  # login routing and root observation
        self.assertEqual(len(actor.commands), 3)
        state=self.acquire(Actor(),properties=['network.interfaces.state'])
        self.assertEqual(state['groups'][0]['samples'][0]['value'],'up')
        self.assertEqual(len(state['groups'][0]['samples']),1)

    def test_interface_prefix_applies_only_to_address_rows(self):
        class AddressActor(Actor):
            def __init__(self, addresses):
                super().__init__()
                self.addresses = addresses

            def exec_command(self, argv, **kwargs):
                script = argv[-1]
                if 'ip -j address' not in script:
                    return super().exec_command(argv, **kwargs)
                rows = [{'ifname':'tap0', 'link_type':'ether', 'addr_info':[]},
                        {'ifname':'bridge0', 'link_type':'ether', 'addr_info':self.addresses}]
                return SimpleNamespace(stdout=framed(script, json.dumps(rows)+'\n__OPSFEAST_EXIT_0\n'),
                                       stderr='', exitcode=0)

        from opsfeast.inventory.jobs import collect
        legacy = runpy.run_path(str(ROOT/'recipes/system/inventory/overview/jobs.py'))['collect']
        address = {'family':'inet', 'local':'192.0.2.1'}
        for collector in (collect, legacy):
            for addresses, values, complete in (([], [], True),
                    ([dict(address, prefixlen=24)], [24], True), ([address], [None], False)):
                with self.subTest(collector=collector, addresses=addresses):
                    report = collector(AddressActor(addresses), 'node', ['network-configuration'],
                                       ['network.interfaces.prefix_length'])
                    group = report['groups'][0]
                    self.assertEqual([s['value'] for s in group['samples']], values)
                    self.assertTrue(all(s['keys']['name']=='bridge0' for s in group['samples']))
                    self.assertEqual(group['coverage'][0]['complete'], complete)

    def test_kernel_os_name_not_distribution_name(self):
        result=self.acquire(Actor(),properties=['system.kernel_name','system.system_name'])
        specs=service.catalog()['properties']
        self.assertEqual(specs['system.kernel_name']['module'],'ietf-system')
        self.assertEqual(specs['system.system_name']['module'],'opsfeast-inventory')
        self.assertEqual({s['property']:s['value'] for s in result['groups'][0]['samples']},
                         {'system.kernel_name':'Linux','system.system_name':'Synthetic Distribution'})

    def test_unknown_property_or_job_rejected_before_connect(self):
        with patch.object(service,'connected',side_effect=AssertionError('must not connect')):
            for options in ({'properties':['bogus']},{'jobs':['bogus']},{'jobs':['system-runtime'],'properties':['system.hostname']}):
                with self.subTest(options=options),self.assertRaises(ConfigError):
                    service.collect_host(self.root,'node',**options)

    def test_due_failure_advances_normal_interval_without_retry(self):
        self.enable()
        with (self.root/'hosts.yaml').open('a') as stream:
            stream.write('default:\n  recipes:\n    system/inventory/overview: {enabled: true}\n')
        (self.root/'inventory.yaml').write_text(json.dumps({'schema_version':'0.1.0','defaults':{},'hosts':{'node':{'enabled':True,'jobs':{}}}}))
        calls=[]
        def fail(root,host,**options):
            calls.append(options['jobs'])
            return {'host_id':host,'status':'failed','groups':[]}
        first=service.dispatch(self.root,at='2026-10-20T00:00:00+00:00',collect=fail)
        self.assertEqual(len(calls),1)
        self.assertNotIn('hardware-sensors',calls[0])
        second=service.dispatch(self.root,at='2026-10-20T00:00:30+00:00',collect=fail)
        self.assertEqual(second['hosts'],[])
        service.dispatch(self.root,at='2026-10-20T00:01:00+00:00',collect=fail)
        self.assertEqual(calls[1],['resource-metrics'])

    def test_no_enabled_hosts_no_collection_and_dry_run_no_writes(self):
        before=set(self.root.rglob('*'))
        with patch.object(service,'collect_host',side_effect=AssertionError('no collection')):
            result=service.dispatch(self.root,dry_run=True)
        self.assertEqual(result['hosts'],[])
        self.assertEqual(before,set(self.root.rglob('*')))

    def test_interval_override_and_validation(self):
        data=service.catalog()
        value={'defaults':{'storage-capacity':{'interval':'1h'}},'hosts':{'node':{'jobs':{'storage-capacity':{'interval':'5m'}}}}}
        self.assertEqual(schedule.effective(data,value,'node')['storage-capacity']['interval'],300)
        for invalid in (True,0,-1,59,float('nan'),'2x','0m'):
            with self.subTest(value=invalid),self.assertRaises(ConfigError):schedule.interval(invalid)
        self.assertEqual(schedule.interval('7d'),604800)

    def test_dispatch_lock_prevents_overlaps(self):
        with schedule.lock(self.root) as first:
            self.assertTrue(first)
            self.assertEqual(service.dispatch(self.root)['reason_code'],'dispatcher_already_running')

    def test_state_and_config_symlinks_rejected(self):
        for name,operation in [('.inventory-state.json',lambda:schedule.read_state(self.root)),
                               ('inventory.yaml',lambda:schedule.settings(self.root,service.catalog(),{'node':{}})),
                               ('.inventory-dispatch.lock',lambda:service.dispatch(self.root))]:
            path=self.root/name
            path.symlink_to(self.root/'hosts.yaml')
            with self.subTest(name=name),self.assertRaises(ConfigError):operation()
            path.unlink()

    def test_schema_bound_definitions_and_sample_source_checks(self):
        self.enable()
        raw=self.acquire(Actor(),properties=['storage.filesystems.used_percent'],save=True)
        normalizer=runpy.run_path(str(service.BUNDLE/'job_retention.py'))
        data=store.query(self.root)['records'][0]['data']
        bad=copy.deepcopy(data)
        bad['groups'][0]['samples'][0]['observed_at']='2000-01-01T00:00:00.000000+00:00'
        with self.assertRaises(ConfigError):normalizer['validate'](bad)
        bad=copy.deepcopy(data)
        bad['groups'][0]['samples'][0]['value']=101
        with self.assertRaises(ConfigError):normalizer['validate'](bad)
        bad=copy.deepcopy(data)
        bad['definition_sha256']='0'*64
        with self.assertRaises(ConfigError):normalizer['validate'](bad)

    def test_counter_samples_use_standard_nodes_and_entity_keys(self):
        result=self.acquire(Actor(),properties=['metrics.interfaces.in_octets','metrics.interfaces.out_octets'])
        samples=result['groups'][0]['samples']
        self.assertEqual([s['value'] for s in samples],[100,200])
        self.assertEqual(samples[0]['keys'],{'name':'eth0'})
        self.assertEqual(service.catalog()['properties'][samples[0]['property']]['module'],'ietf-interfaces')

    def test_all_help_is_without_profile_connections_or_writes(self):
        with patch.object(cli,'resolve_root',side_effect=AssertionError('help must not resolve')):
            for command in ('describe','query','run','configure','status','dispatch','cron'):
                with redirect_stdout(io.StringIO()),self.assertRaises(SystemExit) as result:
                    cli.main([command,'--help'])
                self.assertEqual(result.exception.code,0)

    def test_public_catalog_matches_executable_definition(self):
        from opsfeast.inventory.properties import catalog
        generated=runpy.run_path(str(service.BUNDLE/'properties.py'))['catalog']()
        self.assertEqual(catalog(),service.catalog())
        self.assertEqual(len(generated['jobs']),11)
        self.assertEqual(json.loads((service.BUNDLE/'job-retention.schema.json').read_text())['property_catalog'],generated)

    def test_latest_view_preserves_other_properties_and_failed_gaps(self):
        self.enable()
        actor=Actor()
        first=self.acquire(actor,properties=['storage.filesystems.used_percent','storage.filesystems.available_bytes'],save=True)
        actor.percent=40
        second=self.acquire(actor,properties=['storage.filesystems.used_percent'],save=True)
        view=service.latest_groups(store.query(self.root)['records'])
        samples=[s for group in view for s in group['samples']]
        self.assertEqual({s['property']:s['value'] for s in samples},
                         {'storage.filesystems.used_percent':40,'storage.filesystems.available_bytes':18*1024})
        self.assertEqual(len({g['source_record_id'] for g in view}),2)
        actor.fail.add('df -Pk')
        third=self.acquire(actor,properties=['storage.filesystems.used_percent'],save=True)
        view=service.latest_groups(store.query(self.root)['records'])
        values={s['property']:s['value'] for g in view for s in g['samples']}
        self.assertIsNone(values['storage.filesystems.used_percent'])
        self.assertEqual(values['storage.filesystems.available_bytes'],18*1024)

    def test_connection_failure_is_saved_as_an_attempt_without_fake_values(self):
        self.enable()
        @contextmanager
        def broken(*args,**kwargs):
            raise OSError('synthetic secret must not be retained')
            yield
        with patch.object(service,'connected',broken):
            result=service.collect_host(self.root,'node',properties=['system.hostname'],save=True,session_class=Actor)
        self.assertEqual(result['status'],'failed')
        self.assertEqual(result['retention']['status'],'stored',result)
        self.assertNotIn('synthetic secret',Path(result['result_path']).read_text())
        self.assertIsNone(result['groups'][0]['samples'][0]['value'])

    def test_configure_changes_settings_without_collection_or_auto_enabling_host(self):
        with patch.object(service,'collect_host',side_effect=AssertionError('no collection')),redirect_stdout(io.StringIO()):
            code=cli.main(['configure','--root',str(self.root),'--host','node','--job','storage-capacity','--interval','5m','--json'])
        self.assertEqual(code,0)
        data=schedule.settings(self.root,service.catalog(),{'node':{}})
        self.assertFalse(data['hosts']['node']['enabled'])
        self.assertEqual(data['hosts']['node']['jobs']['storage-capacity']['interval'],300)

    def test_shared_memory_and_swap_probe_has_one_source(self):
        actor=Actor()
        result=self.acquire(actor,properties=['metrics.memory_available_bytes','storage.swap.used_bytes'])
        # Shared new probes are cached across job boundaries.
        self.assertEqual(sum('/proc/meminfo' in command for command in actor.commands),1)
        values={s['property']:s['value'] for g in result['groups'] for s in g['samples']}
        self.assertEqual(values['metrics.memory_available_bytes'],500*1024)
        self.assertEqual(values['storage.swap.used_bytes'],75*1024)

    def test_standard_prefix_limits_and_public_memory_mapping(self):
        from inventory_property_types import matches
        data=service.catalog()['properties']
        self.assertTrue(matches(data['network.ipv4.prefix_length'],32))
        self.assertFalse(matches(data['network.ipv4.prefix_length'],33))
        self.assertFalse(matches(data['network.ipv6.address'],'fe80::1%eth0'))
        self.assertTrue(matches(data['system.hostname'],'synthetic-node.example'))
        self.assertFalse(matches(data['system.hostname'],'name with spaces'))
        self.assertEqual(data['hardware.memory_total_bytes']['module'],'openconfig-system')
        self.assertIn('address',data['network.ipv6.address']['key_paths'])

    def test_parallel_dispatch_is_bounded_and_attempts_precede_connections(self):
        self.enable()
        import threading
        (self.root/'hosts.yaml').write_text(json.dumps({'default':{'recipes':{'system/inventory/overview':{'enabled':True}}},'hosts':{name:{'connection':{'local':True}} for name in ('node','other')}}))
        data=service.catalog()
        defaults={job:{'enabled':job=='system-runtime'} for job in data['jobs']}
        (self.root/'inventory.yaml').write_text(json.dumps({'schema_version':'0.1.0','defaults':defaults,
            'hosts':{'node':{'enabled':True},'other':{'enabled':True}}}))
        barrier=threading.Barrier(2)
        def acquire(root,host,**options):
            state=schedule.read_state(root)
            self.assertEqual(len(state['targets']),2)
            barrier.wait(timeout=3)
            if host=='node':raise RuntimeError('synthetic hidden failure')
            return {'host_id':host,'status':'success','groups':[{'id':'system-runtime','status':'success'}]}
        result=service.dispatch(self.root,threads=2,at='2026-10-20T00:00:00+00:00',collect=acquire)
        self.assertEqual([r['status'] for r in result['hosts']],['failed','success'])
        self.assertEqual(len(list((self.root/'inventory-errors').glob('*.json'))),1)
        again=service.dispatch(self.root,threads=2,at='2026-10-20T00:00:01+00:00',collect=acquire)
        self.assertEqual(again['hosts'],[])

    def test_cpu_window_links_both_samples_and_does_not_report_a_counter_as_a_rate(self):
        class CPUActor(Actor):
            def __init__(self):super().__init__();self.reads=0
            def exec_command(self,argv,**kwargs):
                if 'cat /proc/stat' not in argv[-1]:return super().exec_command(argv,**kwargs)
                self.reads+=1
                text='cpu 1000 0 500 8000 500 0 0 0' if self.reads==1 else 'cpu 1010 0 510 8080 500 0 0 0'
                return SimpleNamespace(stdout=framed(argv[-1],text+'\n\n__OPSFEAST_EXIT_0\n'),stderr='',exitcode=0)
        actor=CPUActor()
        with patch('time.sleep'):
            result=self.acquire(actor,properties=['metrics.cpu_utilization_percent'])
        self.assertEqual(actor.reads,2)
        self.assertEqual(result['groups'][0]['samples'][0]['value'],20)
        source=result['probes'][-1]
        self.assertIn('window_started_at',source)
        self.assertEqual(source['input_source_ids'],[result['probes'][-2]['id']])

    def test_inode_and_megabyte_projections_preserve_zero_and_exact_byte_property(self):
        result=self.acquire(Actor(),properties=['storage.inodes.used','storage.filesystems.total_megabytes','storage.filesystems.total_bytes'])
        samples={s['property']:s for g in result['groups'] for s in g['samples']}
        self.assertEqual(samples['storage.inodes.used']['value'],2)
        self.assertEqual(samples['storage.inodes.used']['keys'],{'name':'/'})
        self.assertEqual(samples['storage.filesystems.total_megabytes']['value'],0)
        self.assertEqual(samples['storage.filesystems.total_megabytes']['status'],'success')
        self.assertEqual(samples['storage.filesystems.total_bytes']['value'],102400)

    def test_linux_pressure_and_disk_counter_units_and_missing_source(self):
        class MetricsActor(Actor):
            def exec_command(self,argv,**kwargs):
                if '/proc/pressure/memory' in argv[-1]:text='some avg10=0.01 avg60=0.02 avg300=0.03 total=40\n'
                elif '/proc/diskstats' in argv[-1]:text='8 0 synthetic-disk '+' '.join(str(v) for v in range(1,18))+'\n'
                else:return super().exec_command(argv,**kwargs)
                return SimpleNamespace(stdout=framed(argv[-1],text+'\n__OPSFEAST_EXIT_0\n'),stderr='',exitcode=0)
        result=self.acquire(MetricsActor(),properties=['metrics.memory_pressure','metrics.disk_counters'])
        values={s['property']:s['value'] for g in result['groups'] for s in g['samples']}
        self.assertEqual(values['metrics.memory_pressure'][0]['total_stall_microseconds'],40)
        self.assertEqual(values['metrics.disk_counters'][0]['read_sectors_512_bytes'],3)
        self.assertEqual(values['metrics.disk_counters'][0]['sector_size_bytes'],512)
        actor=Actor();actor.fail.add('/proc/pressure/memory')
        missing=self.acquire(actor,properties=['metrics.memory_pressure'])
        self.assertEqual(missing['status'],'failed')
        self.assertIsNone(missing['groups'][0]['samples'][0]['value'])


class CronTests(unittest.TestCase):
    def test_install_preserves_entries_idempotent_and_removable(self):
        current='MAILTO=""\n0 2 * * * /usr/bin/true\n'
        original=current
        def run(argv,**kwargs):
            nonlocal current
            if argv==['crontab','-l']:return SimpleNamespace(returncode=0,stdout=current,stderr='')
            current=kwargs['input']
            return SimpleNamespace(returncode=0,stdout='',stderr='')
        root=Path('/tmp/synthetic feast')
        self.assertTrue(cron.update(root,'install',run=run)['changed'])
        self.assertTrue(current.startswith(original))
        self.assertFalse(cron.update(root,'install',run=run)['changed'])
        self.assertEqual(current.count(cron.marker(root)),1)
        cron.update(root,'remove',run=run)
        self.assertEqual(current,original)

    def test_percent_paths_are_escaped_for_cron_and_newlines_rejected(self):
        self.assertIn(r'\%',cron.command(Path('/tmp/100%example')))
        with self.assertRaises(ConfigError):cron.command(Path('/tmp/new\nline'))

    def test_read_failure_does_not_overwrite_existing_crontab_or_echo_stderr(self):
        calls=[]
        def run(argv,**kwargs):
            calls.append(argv)
            return SimpleNamespace(returncode=2,stdout='',stderr='synthetic hidden context')
        with self.assertRaises(ConfigError) as error:cron.update(Path('/tmp/synthetic'),'install',run=run)
        self.assertEqual(calls,[['crontab','-l']])
        self.assertNotIn('synthetic hidden context',str(error.exception))


if __name__=='__main__':unittest.main()
