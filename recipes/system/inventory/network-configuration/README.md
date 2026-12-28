# Network configuration

Recipe `system/inventory/network-configuration` **0.1.4**, Python-routines **0.1.0**. This is an independently
runnable collection recipe and a member of the [Overview meal](../overview/README.md).
It calls the shared reviewed `opsfeast.inventory.service` collector; it never
owns a connection, escalates privilege itself or dispatches consumers in its body.

## Scope and execution

- Existing collection job: `network-configuration`; 11 declared properties.
- Target queries are bounded, read-only and selected by platform. Missing tools,
  unsupported sources and denied access remain explicit gaps, never successful zeros.
- Baseline queries prefer verified UID 0 and allow safe login fallback.
- Root-only routines: none. Actual identity is verified by the runner.
  A root-only routine never runs under a login actor when root acquisition fails.
- Synthetic control/data tests exist; native SSH/sudo/platform execution for this
  split recipe has not been established. Platform declarations describe code coverage,
  not a complete inventory or verified target prerequisites.

```sh
python -B tools/opsfeast.py inspect-recipe system/inventory/network-configuration --json
python -B tools/opsfeast.py recipes run system/inventory/network-configuration --profile main --host node --json
```

The first command is read-only discovery. The second requires the human's target,
connection/privilege and configured consumer authorization. No packages are installed.
For a no-store query or selected fields, use `inventory query --recipe system/inventory/network-configuration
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

On ESXi, the recipe reads VMkernel IPv6 addresses and prefix lengths using the
[ESXCLI address list command](https://developer.broadcom.com/xapis/esxcli-command-reference/latest/namespace/esxcli_network.html).
Both IPv6 fields share that command's evidence. A successful empty list completes
both fields with zero samples. Failed queries and unrecognized output leave
coverage gaps. Earlier results that skipped IPv6 still report it as uncollected.
Reference IP recovery continues to use the independent ESXi IPv4 source.

For ESXi VMkernel interface names, MAC addresses and MTUs, the recipe reads
`esxcli network ip interface list`. DNS sources come from
`esxcli network ip dns server list` for each discovered TCP/IP stack. ESXi DNS
samples contain one object per successful query with `stack`, `command`, and
`entries` in resolver order. Empty entries represent a successful query with no
configured servers. Failed queries leave coverage incomplete and retain their
command evidence. If stack discovery fails, the recipe still tries the default
stack and records incomplete coverage.
[ESXi DNS reference](https://knowledge.broadcom.com/external/article/384865)

## Fields

- `network.interfaces.name`
- `network.interfaces.mac`
- `network.interfaces.mtu`
- `network.interfaces.address`
- `network.interfaces.prefix_length`
- `network.interfaces.kind`
- `network.ipv4.address`
- `network.ipv4.prefix_length`
- `network.ipv6.address`
- `network.ipv6.prefix_length`
- `network.dns_servers`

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

`ifconfig -a` supplies per-interface MAC and MTU and separate IPv4 and IPv6 address rows. IPv4 hexadecimal netmasks and IPv6 prefix lengths are decoded. The link-level MAC is saved once per interface.

*Last modified: 2026-12-28 09:26:20*
