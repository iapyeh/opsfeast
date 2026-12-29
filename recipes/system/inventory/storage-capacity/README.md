# Storage capacity

Recipe `system/inventory/storage-capacity` **0.1.4**, Python-routines **0.1.0**. This is an independently
runnable collection recipe and a member of the [Overview meal](../overview/README.md).
It calls the shared reviewed `opsfeast.inventory.service` collector; it never
owns a connection, escalates privilege itself or dispatches consumers in its body.

## Scope and execution

- Existing collection job: `storage-capacity`; 13 declared properties.
- Target queries are bounded, read-only and selected by platform. Missing tools,
  unsupported sources and denied access remain explicit gaps, never successful zeros.
- Baseline queries prefer verified UID 0 and allow safe login fallback.
- Root-only routines: none. Actual identity is verified by the runner.
  A root-only routine never runs under a login actor when root acquisition fails.
- Synthetic control/data tests exist; native SSH/sudo/platform execution for this
  split recipe has not been established. Platform declarations describe code coverage,
  not a complete inventory or verified target prerequisites.

```sh
python -B tools/opsfeast.py inspect-recipe system/inventory/storage-capacity --json
python -B tools/opsfeast.py recipes run system/inventory/storage-capacity --profile main --host node --json
```

The first command is read-only discovery. The second requires the human's target,
connection/privilege and configured consumer authorization. No packages are installed.
For a no-store query or selected fields, use `inventory query --recipe system/inventory/storage-capacity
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

## Fields

- `storage.filesystems.total_bytes`
- `storage.filesystems.used_bytes`
- `storage.filesystems.available_bytes`
- `storage.filesystems.used_percent`
- `storage.filesystems.total_megabytes`
- `storage.filesystems.used_megabytes`
- `storage.filesystems.available_megabytes`
- `storage.inodes.total`
- `storage.inodes.used`
- `storage.inodes.available`
- `storage.swap.total_bytes`
- `storage.swap.used_bytes`
- `storage.swap.available_bytes`

See [routine contract and execution](../../../../docs/recipe-routines.md),
[inventory jobs/schedules](../../../../docs/inventory-jobs.md),
[retention](../../../../docs/retention.md) and [Web selection](../../../../docs/web-recipe-menu.md).

## ESXi sources

- Mounted VMFS-5 and VMFS-6 datastores use `vmkfstools -P -v 10` against their
  discovered mount paths. `Files (max/free)` gives file-object capacity and
  availability. Used is the difference. [Broadcom VMFS example](https://knowledge.broadcom.com/external/article/334859/creating-or-expanding-a-file-in-vmfs5-fa.html)
- VisorFS RAM disks use `esxcli system visorfs ramdisk list`. Available is
  Maximum Inodes minus Used Inodes. Allocated Inodes is the currently
  allocated portion and is kept in the original command output.
  [Broadcom VisorFS example](https://knowledge.broadcom.com/external/article/457137/esxi-host-unexpectedly-exits-maintenance.html)
- Counts are per mount and retain the command that supplied them. Successful
  mounts remain usable if another probe fails. Other filesystem types are
  outside inode collection scope.
- ESXi swap byte fields remain uncollected. Its system swap configuration
  and per-VM swap counters do not establish an equivalent host-wide
  total, used and available swap pool.

When the filesystem list reports a volume that cannot be opened, the routine
retries with `esxcli storage filesystem list --ignore-errors`. Recovered rows
retain that command as their source. The original error remains a scope gap
for both capacity and VMFS inode discovery. See the
[ESXCLI storage reference](https://developer.broadcom.com/xapis/esxcli-command-reference/latest/namespace/esxcli_storage.html).

## Staged execution

Version 0.1.1 declares one Python `collect` stage under
[staged Recipe execution 0.1.0](../../../../docs/staged-recipe-execution.md).
Normal CLI runs record one execution and river across the selected hosts.
Web plates retain their own shared execution, including grouped routine workers.
Recipe scope, permissions, result/retention schemas and native verification limits
are unchanged. Earlier saved results are preserved; no migration or replay occurs.

## macOS collection

`df -Pk` supplies capacity and `df -ki` supplies reported inode counts. The Recipe converts the displayed `vm.swapusage` totals to bytes. The source rounds each value to two decimal places in MiB, so the resulting byte counts are approximate.



## Export Findings and SARIF

For an offline assessment of the saved observation, open **SARIF 弱點與維運報告**
or select `{"recipes":["system/inventory/storage-capacity"]}` as the variables file for
[Operational Health 0.1.0](../../../feast/report/operational-health/README.md). The collector keeps its original output.
Review the source time and coverage before using the report. No repeat collection is needed.

*Last modified: 2026-12-29 09:31:07*
