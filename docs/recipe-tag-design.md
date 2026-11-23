# Recipe discovery tags

This design records the Bundle trial and the first release of Asset, Action and Topic discovery in the Web Recipes index. The [Web usage and response contract](web-recipe-menu.md#browse-by-asset-action-and-topic) describes the shipped scope. The [path taxonomy](recipe-taxonomy.md) documents recipe locations and selectors. Named filter groups, Trigger and Execution remain design proposals.

## Asset categories

Assign every asset that the recipe directly observes, assesses or manages. A report with a fixed subject uses that subject even when it reads saved evidence. A report that accepts arbitrary recipe results can have zero Asset tags.

| ID | Category | Scope |
| --- | --- | --- |
| `hardware` | Hardware and virtual resources | Physical devices, CPU/RAM, sensors, hypervisors and VM specifications. |
| `system-platform` | System platform and base software | BIOS/UEFI, OS, kernel, host-wide settings, OS-managed packages and system libraries. Firmware inventory may also describe the hardware. |
| `network` | Network | Interfaces, addressing, routing, DNS, traffic policy, endpoints and network equipment. |
| `storage` | Storage and filesystems | Disk media, RAID, storage pools, volumes, filesystems, mounts and capacity. |
| `applications` | Runtimes and applications | Language environments and their packages, services, processes, application systems and workloads. |
| `data` | Data files and databases | Datasets, database contents and data operations such as replication, backup and recovery. |
| `identity-access` | Identity, credentials and access | Accounts, groups, authentication, privileges, keys, tokens, certificates and secret stores. |
| `asset-management` | Asset management information | Ownership, asset numbers, acquisition, warranty, contracts, licensing and administrative lifecycle records. |

Use a second Asset tag when a person browsing that tab would find independently useful evidence or an operation on that asset. Running via SSH, reading a file, returning an account ID or saving a result is common implementation behavior. A disk's physical identity and its RAID membership are both discoverable. An OS package inventory describes platform installation evidence. An inventory of a specific Python environment describes an application runtime. Database service health belongs under applications. Database replication belongs under data, with an applications tag only when the recipe separately covers service operation.

## Action and Topic

Action describes the work delivered. Topic describes the subject of that work. Multiple actions are appropriate when each represents a meaningful operation or deliverable. Conditional actions belong in discovery metadata when they are a documented capability. The execution review determines whether the selected inputs enable the action.

| Action | When to use it |
| --- | --- |
| `inventory` | Collect structured facts, including configuration and state. |
| `check` | Answer a bounded diagnostic question or evaluate a condition, such as connection identity, TCP reachability or replication lag. |
| `audit` | Assess evidence against a declared policy, standard or compliance baseline. |
| `report` | Produce a report intended for review, including offline reports. Routine result saving and default result views need only the recipe's substantive actions. |
| `initialize`, `create`, `configure`, `upgrade`, `rotate`, `decommission` | Initialize an environment, create an asset, apply settings, upgrade software, replace material in a rotation, or retire an asset. |
| `cleanup`, `backup`, `restore`, `notify` | Remove obsolete material, make a backup, perform a restore, or send a notification. Checking backup presence is `check` with the `recovery` topic. An isolated test that actually restores data can also use `restore`. |

| Topic group | Proposed Topic IDs |
| --- | --- |
| Operations | `configuration`, `status`, `metrics`, `logs`, `notifications`, `time-sync` |
| Software and workloads | `packages`, `processes`, `vulnerabilities` |
| Storage and data protection | `capacity`, `raid`, `replication`, `recovery` |
| Identity and security | `accounts`, `access-control`, `keys`, `tokens`, `certificates`, `compliance` |
| OpsFeast records | `execution-history`, `retained-observations` |

`status` covers meaningful observed state. `metrics` covers a dedicated quantitative observation, and `capacity` narrows discovery to size and usage. Treat `acl` as a future detail of `access-control` if distinct ACL recipes make it useful. Use `certificates` for certificate material and `compliance` for formal certification or compliance evidence. Use `configuration` for the subject formerly called `conf`. Reading settings is `inventory` and applying settings is `configure`.

Offer Lifecycle, Maintenance, Security, and Data protection and recovery as optional named filter groups. For example, Lifecycle groups initialization through retirement. Maintenance groups status, metrics, logs, notifications and cleanup. Security groups vulnerabilities, access control, keys, tokens, certificates and compliance. Data protection and recovery groups replication and recovery with backup and restore actions. A recipe may match several groups.

Keep Trigger and Execution available as future dimensions. `manual`, `scheduled` and `event-driven` describe invocation. A configured cron schedule belongs to the job that uses it. `one-shot` and `persistent` describe how long the recipe itself runs. A recipe that checks a daemon can be a one-shot job. `initialize` describes setup work, and applications can already be found by asset.

## Browsing and assignment

The Recipes index exposes eight Asset choices in the same dropdown as Action and Topic. Each dimension matches any selected value, and dimensions combine with AND. Selecting Storage, Check and RAID finds the disk/RAID recipe. Selecting Inventory instead also finds it because the recipe delivers both actions. Clearing the Asset choices and selecting Report exposes generic and asset-specific reports. Search and filters apply to the runnable group. The unavailable group displays the full set of unavailable entries.

Use stable tag IDs with translatable labels. Review tags against the definition, scope and published outputs. Treat directory and title keywords as suggestions during assignment. A curated meal has its own visible tags based on its normal purpose and enabled members. Keep the member list accessible for optional scope. Tags support discovery. The exact recipe reference still identifies selections, and execution review still supplies targets, privileges and side effects.

## Bundle trial

Static review of the `recipe.yaml` definitions under `recipes/` at `0caa08e`, using the linked recipe guides and the [inventory collection plan](../recipes/system/inventory/overview/collection-plan.md). The catalog for this trial contains 27 recipes and one descriptor-defined meal. The package security entry presented as a meal in the menu is an operation recipe in its descriptor. A dash means zero tags in that dimension.

| Bundle reference | Asset | Action | Topic | Reason |
| --- | --- | --- | --- | --- |
| [database/mysql/check/replication](../recipes/database/mysql/check/replication/README.md) | data | check | replication, status | Replica channels, lag and expected source. |
| [feast/report/execution-summary](../recipes/feast/report/execution-summary/README.md) | — | report | execution-history | Formats selected execution records across possible subjects. |
| [feast/report/package-security](../recipes/feast/report/package-security/README.md) | system-platform | check, report | packages, vulnerabilities | Compares saved OS package versions with vendor advisories and emits a report. |
| [feast/report/retention-summary](../recipes/feast/report/retention-summary/README.md) | — | report | retained-observations | Summarizes retained observations across possible subjects. |
| [system/access/inventory/ssh-policy](../recipes/system/access/inventory/ssh-policy/README.md) | identity-access, applications | inventory | configuration, access-control | Projects sshd settings and authentication policy. |
| [system/account/check/identity](../recipes/system/account/check/identity/README.md) | identity-access | check | accounts | Answers which account the connection is using. |
| [system/account/inventory/local-users](../recipes/system/account/inventory/local-users/README.md) | identity-access | inventory | accounts | Enumerates scoped local users and groups. |
| [system/account/inventory/sudo-policy](../recipes/system/account/inventory/sudo-policy/README.md) | identity-access | inventory | access-control | Projects the selected actor's privileges. |
| [system/inventory/hardware](../recipes/system/inventory/hardware/README.md) | hardware | inventory | — | Hardware baseline, including visible virtualization identity. |
| [system/inventory/hardware-sensors](../recipes/system/inventory/hardware-sensors/README.md) | hardware | inventory | metrics | Temperature and fan measurements. |
| [system/inventory/network-configuration](../recipes/system/inventory/network-configuration/README.md) | network | inventory | configuration | Interface settings, addresses and resolver data. |
| [system/inventory/network-state](../recipes/system/inventory/network-state/README.md) | network | inventory | status | Interface state and observed routes. |
| [system/inventory/overview](../recipes/system/inventory/overview/README.md) | hardware, system-platform, network, storage, applications | inventory | — | Broad meal based on its enabled members. Sensors are optional. |
| [system/inventory/resource-metrics](../recipes/system/inventory/resource-metrics/README.md) | hardware, system-platform, network, storage | inventory | metrics | CPU/memory, host load and pressure, interface and disk counters. |
| [system/inventory/services](../recipes/system/inventory/services/README.md) | applications, network | inventory | status | Service state and listening or bound endpoints are both outputs. |
| [system/inventory/software](../recipes/system/inventory/software/README.md) | system-platform | inventory | packages | Observes OS-managed installed items. |
| [system/inventory/storage-capacity](../recipes/system/inventory/storage-capacity/README.md) | storage | inventory | capacity, metrics | Filesystem capacity and usage, inode and swap figures. |
| [system/inventory/storage-layout](../recipes/system/inventory/storage-layout/README.md) | storage | inventory | — | Observes block devices and mounted filesystem layout. |
| [system/inventory/system-runtime](../recipes/system/inventory/system-runtime/README.md) | system-platform | inventory | status | Uptime and boot context. |
| [system/inventory/system](../recipes/system/inventory/system/README.md) | system-platform | inventory | configuration | Host and platform identity, kernel and timezone. |
| [system/logging/inventory/configuration](../recipes/system/logging/inventory/configuration/README.md) | system-platform, applications | inventory | configuration, logs | System and application logging settings and destinations. |
| [system/network/check/port](../recipes/system/network/check/port/README.md) | network | check | — | Tests bounded TCP reachability. |
| [system/network/inventory/firewall-policy](../recipes/system/network/inventory/firewall-policy/README.md) | network | inventory | configuration, status, access-control | Configured and active network traffic policy. |
| [system/process/inventory/snapshot](../recipes/system/process/inventory/snapshot/README.md) | applications | inventory | processes, status | Current processes, state and per-process counters. |
| [system/software/check/package-security](../recipes/system/software/check/package-security/README.md) | system-platform | inventory, check, report | packages, vulnerabilities | Inventories OS packages, checks vendor advisories and produces reports. |
| [system/software/inventory/os-packages](../recipes/system/software/inventory/os-packages/README.md) | system-platform | inventory | packages | Acquires an OS package snapshot that can feed security checks. |
| [system/storage/inventory/disks-raid](../recipes/system/storage/inventory/disks-raid/README.md) | hardware, storage | inventory, check | raid, status | Physical media inventory and separate RAID health and expected-count checks. |
| [system/time/inventory/synchronization](../recipes/system/time/inventory/synchronization/README.md) | system-platform | inventory | configuration, status, time-sync | Host clock configuration and observed synchronization state. |

## Overlaps and gaps

| Asset category | Bundle entries |
| --- | ---: |
| Hardware and virtual resources | 5 |
| System platform and base software | 10 |
| Network | 7 |
| Storage and filesystems | 5 |
| Runtimes and applications | 5 |
| Data files and databases | 1 |
| Identity, credentials and access | 4 |
| Asset management information | 0 |

Counts include the Overview meal and allow an entry to match multiple Asset categories. By action, Inventory has 22 entries, Check has 6 and Report has 4.

- **Asset overlaps.** Six entries warrant multiple tabs. Physical disks and resource metrics cross real asset boundaries. The service-state recipe delivers service and endpoint evidence. Logging spans system and application settings. SSH policy describes both daemon configuration and authentication. Host firewall policy stays in Network with the cross-cutting Access control topic. Network transport alone adds no Asset tag to SSH policy or time synchronization.
- **Asset coverage.** Data has one entry, MySQL/MariaDB replication. Asset management has zero. This sample has no dedicated data-file, backup/restore, asset ownership, warranty or licensing recipe. The inventory Overview covers five tabs. Generic execution and retention summaries remain discoverable under All and Report. These results support keeping eight tabs without a separate Observability or Reports asset. Monitoring tools themselves fit under Applications, while logs, metrics and reports have their own discovery routes.
- **Action overlaps.** Inventory and Check both apply to disks/RAID. The package-security workflow genuinely supplies Inventory, Check and Report. Its snapshot collector supplies Inventory alone. This bundle exercises only Inventory, Check and Report. Audit, lifecycle changes, cleanup, backup, restore and notifications remain provisional vocabulary. Policy collectors project settings or evidence and require an explicit policy comparison to earn Audit.
- **Topic overlaps.** Configuration and Status can both apply when a recipe exposes configured and observed state. Metrics and Capacity can both apply to filesystem utilization. Replication, RAID and Recovery describe distinct subjects. Access control spans identity policies and firewall rules even when the Asset tab differs.
- **Topic gaps.** Packages, Vulnerabilities, Accounts, Processes, Capacity, RAID and Time sync all have concrete bundle examples. Execution history and Retained observations distinguish the two generic reports. Keep Notifications, Recovery, Keys, Tokens, Certificates and Compliance available for future trial. Add an ACL-specific or Connectivity topic when the catalog contains enough distinct entries to benefit from filtering. Today's TCP port recipe is discoverable through Network and Check.

*Last modified: 2026-11-23 14:03:44*
