# Storage layout

Recipe `system/inventory/storage-layout` **0.1.5**, Python-routines **0.1.0**. This is an independently
runnable collection recipe and a member of the [Overview meal](../overview/README.md).
It calls the shared reviewed `opsfeast.inventory.service` collector; it never
owns a connection, escalates privilege itself or dispatches consumers in its body.

## Scope and execution

- Existing collection job: `storage-layout`; 8 declared properties.
- Target queries are bounded, read-only and selected by platform. Missing tools,
  unsupported sources and denied access remain explicit gaps, never successful zeros.
- Baseline queries prefer verified UID 0 and allow safe login fallback.
- Root-only routines: none. Actual identity is verified by the runner.
  A root-only routine never runs under a login actor when root acquisition fails.
- Synthetic control/data tests exist; native SSH/sudo/platform execution for this
  split recipe has not been established. Platform declarations describe code coverage,
  not a complete inventory or verified target prerequisites.

```sh
python -B tools/opsfeast.py inspect-recipe system/inventory/storage-layout --json
python -B tools/opsfeast.py recipes run system/inventory/storage-layout --profile main --host node --json
```

The first command is read-only discovery. The second requires the human's target,
connection/privilege and configured consumer authorization. No packages are installed.
For a no-store query or selected fields, use `inventory query --recipe system/inventory/storage-layout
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

- `storage.filesystems.source`
- `storage.filesystems.mountpoint`
- `storage.block_devices.name`
- `storage.block_devices.type`
- `storage.block_devices.size`
- `storage.block_devices.fstype`
- `storage.block_devices.mountpoint`
- `storage.block_devices.model`

See [routine contract and execution](../../../../docs/recipe-routines.md),
[inventory jobs/schedules](../../../../docs/inventory-jobs.md),
[retention](../../../../docs/retention.md) and [Web selection](../../../../docs/web-recipe-menu.md).

## ESXi device and datastore scope

`esxcli storage core device list` supplies device identifiers, models, and the
reported SCSI device type. `esxcli storage core device capacity list` supplies
exact bytes as logical block count times logical block size. A device without
a usable logical block size or count retains its ID with unavailable capacity.
Other rows from the same response retain their values. A matching
`Processor` device type makes capacity N/A for that device and satisfies
coverage without assigning a value. A reported zero block count with a valid
block size (for example, a CD-ROM with no media) remains zero bytes.
`esxcli storage vmfs extent list` links mounted VMFS-5/6 UUIDs to backing
partitions. Filesystem type and mount point are keyed by device and partition
(e.g. `naa.example:3`), including each extent of a multi-extent datastore.
Other filesystem types can still appear in the separate filesystem inventory.
Both storage Recipes retain the original list error when `--ignore-errors`
recovers readable mounts. The fallback and joins are covered by synthetic tests.
See the [ESXCLI storage reference](https://developer.broadcom.com/xapis/esxcli-command-reference/latest/namespace/esxcli_storage.html)
and [device capacity example](https://knowledge.broadcom.com/external/article/403976).

## Staged execution

Version 0.1.1 declares one Python `collect` stage under
[staged Recipe execution 0.1.0](../../../../docs/staged-recipe-execution.md).
Normal CLI runs record one execution and river across the selected hosts.
Web plates retain their own shared execution, including grouped routine workers.
Recipe scope, permissions, result/retention schemas and native verification limits
are unchanged. Earlier saved results are preserved; no migration or replay occurs.

## macOS collection

`df -Pk` preserves spaces in device labels and mount paths. `diskutil list -plist` provides partition, APFS container, volume and mounted snapshot records. The Recipe records reported sizes and mount points, and queries `diskutil info -plist DEVICE` for up to 32 whole disks when the model field is selected. APFS sizes can refer to shared storage. Snapshot size and metadata absent from the source remain unavailable.

*Last modified: 2026-12-28 09:26:20*
