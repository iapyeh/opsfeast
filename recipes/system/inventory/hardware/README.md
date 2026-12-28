# Hardware baseline

Recipe `system/inventory/hardware` **0.1.5**, Python-routines **0.1.0**. This is an independently
runnable collection recipe and a member of the [Overview meal](../overview/README.md).
It calls the shared reviewed `opsfeast.inventory.service` collector; it never
owns a connection, escalates privilege itself or dispatches consumers in its body.

## Scope and execution

- Existing collection job: `hardware-baseline`; 9 declared properties.
- Target queries are bounded, read-only and selected by platform. Missing tools,
  unsupported sources and denied access remain explicit gaps, never successful zeros.
- Baseline queries prefer verified UID 0 and allow safe login fallback.
- Root-only routines: identity-linux. Actual identity is verified by the runner.
  A root-only routine never runs under a login actor when root acquisition fails.
- Synthetic control/data tests exist; native SSH/sudo/platform execution for this
  split recipe has not been established. Platform declarations describe code coverage,
  not a complete inventory or verified target prerequisites.

```sh
python -B tools/opsfeast.py inspect-recipe system/inventory/hardware --json
python -B tools/opsfeast.py recipes run system/inventory/hardware --profile main --host node --json
```

The first command is read-only discovery. The second requires the human's target,
connection/privilege and configured consumer authorization. No packages are installed.
For a no-store query or selected fields, use `inventory query --recipe system/inventory/hardware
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

- `system.architecture`
- `system.virtualization`
- `hardware.cpu_model`
- `hardware.logical_cpus`
- `hardware.memory_total_bytes`
- `hardware.vendor`
- `hardware.model`
- `hardware.serial`
- `hardware.uuid`

See [routine contract and execution](../../../../docs/recipe-routines.md),
[inventory jobs/schedules](../../../../docs/inventory-jobs.md),
[retention](../../../../docs/retention.md) and [Web selection](../../../../docs/web-recipe-menu.md).

## ESXi hardware sources

The baseline routine reads CPU brands from `esxcli hardware cpu list`, physical
memory bytes from `esxcli hardware memory get`, and host-visible SMBIOS
manufacturer, product, system serial and UUID from `esxcli hardware platform get`.
The UUID is formatted in the reported byte order. Firmware placeholders remain
gaps. A VMware virtual-platform signature identifies nested VMware. A Dell
PowerEdge identity corroborated by IPMI support and matching system and
enclosure serials is treated as bare-metal evidence. Its virtualization
field is N/A with no missing-field count. Routine Retention validates the
source evidence and preserves N/A coverage with a null value. An inconclusive platform response
leaves virtualization unconfirmed.
See the [ESXCLI hardware reference](https://developer.broadcom.com/xapis/esxcli-command-reference/latest/namespace/esxcli_hardware.html)
and [SMBIOS source notes](https://knowledge.broadcom.com/external/article/384493/hardware-information-in-esxi-host-summar.html).
The new parsers are covered by synthetic tests.

## Staged execution

Version 0.1.1 declares one Python `collect` stage under
[staged Recipe execution 0.1.0](../../../../docs/staged-recipe-execution.md).
Normal CLI runs record one execution and river across the selected hosts.
Web plates retain their own shared execution, including grouped routine workers.
Recipe scope, permissions, result/retention schemas and native verification limits
are unchanged. Earlier saved results are preserved; no migration or replay occurs.

## macOS collection

`ioreg -a -r -d 1 -c IOPlatformExpertDevice` supplies vendor, serial and UUID.
`sysctl -n kern.hv_vmm_present` reports whether the running kernel detects a VMM. A zero indicates no VMM detected; a positive result does not identify a vendor.

*Last modified: 2026-12-28 09:26:20*
