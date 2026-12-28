# OS package vendor vulnerability report

Offline vendor-native version assessment with affected/fixed/not-affected/unknown evidence; no safe-host verdict.

Read the [package-security workflow](../../../../docs/os-package-security.md) for inputs, authorization, versioned contracts, source provenance and platform/verification limits.

Version 0.3.0 consumes inventory 0.2.0 with [native platform details](../../../../docs/os-package-platforms.md). Vendor snapshots remain 0.1.0. FreeBSD VuXML/base SAs, Proxmox VE PSA and ESXi VMSA matching is available, with native branch and coverage limits.


Read [native vendor security](../../../../docs/native-vendor-security.md) for automatic
source selection, explicit official URLs/imports and unsupported predicates.

See [SARIF 2.1.0 export](../../../../docs/os-package-security.md#sarif-210) for Web download and offline conversion of existing JSON reports. The fifth artifact [package-security.findings.json](../../../../docs/findings.md) carries all rule evaluations, including non-failures.

## Staged execution

Version 0.3.3 declares one Python `report` stage under
[staged Recipe execution 0.1.0](../../../../docs/staged-recipe-execution.md).
Offline generation records a controller-scoped execution and river without host targets.
Web plates retain their own shared execution, including grouped routine workers.
Recipe scope, permissions, result/retention schemas and native verification limits
are unchanged. Earlier saved results are preserved; no migration or replay occurs.

*Last modified: 2026-12-28 15:49:44*
