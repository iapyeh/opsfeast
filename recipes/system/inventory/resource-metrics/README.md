# Resource utilization

Recipe `system/inventory/resource-metrics` **0.1.5**, Python-routines **0.1.0**. This is an independently
runnable collection recipe and a member of the [Overview meal](../overview/README.md).
It calls the shared reviewed `opsfeast.inventory.service` collector; it never
owns a connection, escalates privilege itself or dispatches consumers in its body.

## Scope and execution

- Existing collection job: `resource-metrics`; 17 declared properties.
- Target queries are bounded, read-only and selected by platform. Missing tools,
  unsupported sources and denied access remain explicit gaps, never successful zeros.
- Baseline queries prefer verified UID 0 and allow safe login fallback.
- Root-only routines: none. Actual identity is verified by the runner.
  A root-only routine never runs under a login actor when root acquisition fails.
- Synthetic tests cover selection, collection and retention. The ESXi commands
  below were checked separately over native SSH with the login account.

```sh
python -B tools/opsfeast.py inspect-recipe system/inventory/resource-metrics --json
python -B tools/opsfeast.py recipes run system/inventory/resource-metrics --profile main --host node --json
```

The first command is read-only discovery. The second requires the human's target,
connection/privilege and configured consumer authorization. No packages are installed.
For a no-store query or selected fields, use `inventory query --recipe system/inventory/resource-metrics
--host node --property PROPERTY --json`; add `--save` only to retain it. Standalone
and composed execution use the same host-level executor. Selecting this recipe
explicitly selects its fields; hardware sensors still stay outside the default
Overview meal.

## Options and retained results

Profile/default/group/host recipe vars apply to this **exact reference**. Inputs:
`command_timeout_seconds` (positive per-command limit), `collection_budget_seconds`
(positive per-recipe budget) and `attention` (the existing typed inventory policy).
Invocation values override configured values. The runner rejects unknown variables
before connecting. No secret values belong in generated output.

Each recipe saves its own raw result and `inventory-routine-observations` **0.1.0**
retention, with original source times, property definitions, namespace/Host ID,
per-routine permission/actor/status, connection restoration and cleanup evidence.
Collection, retention and consumer delivery have independent receipts. A meal links
these records; it does not create an anonymous duplicate Overview observation.
Reading retained data or rebuilding consumers never reconnects to hosts.

## ESXi counter coverage

The baseline routine uses `esxcli network nic list` and one
`esxcli network nic stats get -n VMNIC` per physical NIC. Octet counters are
bytes; error and discard counters count packets. Keyed values retain the exact
per-NIC probe and sample time. The aggregate includes which NIC commands
contributed and remains partial when a NIC or counter is unavailable.

`esxcli storage core device stats get` supplies device-scoped cumulative SCSI
statistics. Rows include the source and units for their reported counters.
Block counts stay in SCSI blocks; no sector size or byte conversion is assumed.
ESXi CPU utilization uses aggregate physical CPU processor time from the
second snapshot of `esxtop -b -d 2 -n 2`. The native 1/5/15-minute load ratios
are stored as numeric `metrics.esxi.cpu_load_ratio_1m`, `metrics.esxi.cpu_load_ratio_5m`
and `metrics.esxi.cpu_load_ratio_15m` values with unit `ratio`, the source probe's
observed time, and its command and saved CSV. The ESXi Shell projects those
columns with awk before transport. A value of 1 represents the host's
CPU capacity and a ratio can exceed 1. See the [ESXi YANG model](opsfeast-esxi-metrics.yang).

The Linux `metrics.load_*` fields retain unit `tasks` and are N/A on ESXi.
The native ESXi fields are N/A on other detected operating systems. When a
selected ESXi ratio cannot be read, only that missing native ratio counts
as a load collection gap. In the Web plate, expand the task for the
collected ratios and their source command. Earlier observations retain
their original fields. The available-memory and PSI
fields remain uncollected when ESXi only exposes free memory or its own
memory state. The new CSV parser has synthetic verification.
See [Broadcom's esxtop metric definitions](https://knowledge.broadcom.com/external/article/382249/using-esxtop-and-interpreting-esxtop-sta.html).

The three ESXCLI queries were checked over SSH on ESXi 6.5.0 and 7.0.3.
Parser and collection tests cover the recorded shapes and failure behavior.
See the vendor's [NIC statistics](https://knowledge.broadcom.com/external/article/341594/troubleshooting-and-understanding-physic.html)
and [storage command reference](https://developer.broadcom.com/xapis/esxcli-command-reference/latest/namespace/esxcli_storage.html).

## Fields

- `metrics.load_1m`
- `metrics.load_5m`
- `metrics.load_15m`
- `metrics.esxi.cpu_load_ratio_1m`
- `metrics.esxi.cpu_load_ratio_5m`
- `metrics.esxi.cpu_load_ratio_15m`
- `metrics.cpu_utilization_percent`
- `metrics.memory_available_bytes`
- `metrics.disk_counters`
- `metrics.interface_counters`
- `metrics.memory_pressure`
- `metrics.interfaces.in_octets`
- `metrics.interfaces.out_octets`
- `metrics.interfaces.in_errors`
- `metrics.interfaces.out_errors`
- `metrics.interfaces.in_discards`
- `metrics.interfaces.out_discards`

See [routine contract and execution](../../../../docs/recipe-routines.md),
[inventory jobs/schedules](../../../../docs/inventory-jobs.md),
[retention](../../../../docs/retention.md) and [Web selection](../../../../docs/web-recipe-menu.md).

## Staged execution

Version 0.1.1 declares one Python `collect` stage under
[staged Recipe execution 0.1.0](../../../../docs/staged-recipe-execution.md).
Normal CLI runs record one execution and river across the selected hosts.
Web plates retain their own shared execution, including grouped routine workers.
Recipe scope, permissions, result/retention schemas and native verification limits
are unchanged. Earlier saved results are preserved; no migration or replay occurs.

## macOS collection

Load comes from the 1/5/15-minute unnormalized `vm.loadavg` values. CPU busy percentage uses the second `top` sample. `iostat -Id -c 1` supplies cumulative disk transfers and rounded MiB across reads and writes. `netstat -ibdn` supplies one link row per interface for cumulative bytes, errors and transmit queue drops. Receive discards, available memory and PSI remain unavailable from these probes.



## Export Findings and SARIF

For an offline assessment of the saved observation, open **SARIF 弱點與維運報告**
or select `{"recipes":["system/inventory/resource-metrics"]}` as the variables file for
[Operational Health 0.1.0](../../../feast/report/operational-health/README.md). The collector keeps its original output.
Review the source time and coverage before using the report. No repeat collection is needed.

*Last modified: 2026-12-29 09:31:07*
