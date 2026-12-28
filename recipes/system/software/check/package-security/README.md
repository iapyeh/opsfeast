# OS package security workflow

For [bundled collection accounts](../../../../../docs/recipe-results-and-accounts.md#bundled-collection-accounts), review possible su/sudo before execution. Host-wide queries prefer verified UID 0. Check actual actor evidence and gaps even when the command succeeds.

This operation recipe powers the **OS package security meal** in the Recipes menu. It borrows the selected host session, collects a complete package snapshot, acquires matching vendor advisories on the controller and generates saved HTML/Markdown/JSON/SARIF 2.1.0 vulnerability reports. It does not patch packages.

Read [the end-to-end workflow](../../../../../docs/package-security-meal.md) for inputs, cache, authorization, failure states, native platform limits and report links.

Version 0.3.0 consumes inventory 0.2.0 with [native platform details](../../../../../docs/os-package-platforms.md). Vendor snapshots remain 0.1.0. FreeBSD VuXML/base SAs, Proxmox VE PSA and ESXi VMSA matching is available, with native branch and coverage limits.


Read [native vendor security](../../../../../docs/native-vendor-security.md) for automatic
source selection, explicit official URLs/imports and unsupported predicates.

See [SARIF 2.1.0 export](../../../../../docs/os-package-security.md#sarif-210) for Web download and offline conversion of existing JSON reports. The fifth artifact [package-security.findings.json](../../../../../docs/findings.md) carries all rule evaluations, including non-failures.

## Staged execution

Version 0.3.3 declares one Python `execute` stage under
[staged Recipe execution 0.1.0](../../../../../docs/staged-recipe-execution.md).
Normal CLI runs record one execution and river across the selected hosts.
Web plates retain their own shared execution, including grouped routine workers.
Recipe scope, permissions, result/retention schemas and native verification limits
are unchanged. Earlier saved results are preserved; no migration or replay occurs.

*Last modified: 2026-12-28 15:49:44*
