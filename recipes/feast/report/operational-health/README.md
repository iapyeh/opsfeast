# Operational Health 0.1.0

Ask an agent “Use the saved observations for group db as of 2026-10-24 12:00 UTC.
Report replication and capacity findings, list coverage gaps separately and
give me the HTML and SARIF paths. Do not connect or refresh observations.”

This bundled Python report reads a namespace-enabled Profile with the local
retention reader. Use Python 3.11+, PyYAML 6.0.3 and this OpsFeast checkout.
No SSHScript Session, target tools, network, sudo, new library or model is
needed. It writes a new local report directory, artifacts and execution
receipts. It does not update observations, publish reports or run collectors.

## Generate a report

For any of the four source Recipes, open a saved observation and choose
**用這筆資料產生 SARIF**. The report page pins its host, recipe and record
ID. Review the selection and confirm generation. If the record is gone,
the report fails rather than substituting a different observation.

In **SARIF 弱點與維運報告** at `/sarif`, select one or more analysis areas,
all retained hosts or explicit hosts/groups and an optional local cutoff.
Confirm the new local report. Follow the execution link if interrupted.
Download SARIF or Findings directly or open the full report on the plate.
An expired login or an unavailable result requires checking history before
another attempt. The authenticated artifact reader checks integrity and has
a 16 MiB limit per file. Larger files remain available on the controller.

For CLI execution, omit the variables file to use configured defaults.
Use report variables for filters. Do not supply host execution flags or
`--input` files.

```sh
python -B tools/opsfeast.py inspect-recipe feast/report/operational-health --json
python -B tools/opsfeast.py recipes run feast/report/operational-health --profile main --json
python -B tools/opsfeast.py recipes run feast/report/operational-health --profile main --vars-file selection.json --json
```

Example selection.json for an existing group, with an explicit reanalysis policy.

```json
{
  "groups": ["db"],
  "recipes": ["database/mysql/check/replication", "system/inventory/storage-capacity"],
  "as_of": "2026-10-24T12:00:00Z",
  "attention": {"thresholds":{"filesystem_used_percent":{"warning":80,"critical":90}}}
}
```

- `hosts` and `groups` are arrays of IDs. Their union uses current group
  membership. With both empty, select matching retained hosts, including
  historical or disabled hosts. An unknown or empty group fails selection.
- `recipes` accepts the four exact bundle paths below. Empty selects all.
  Use a one-element array to report on a single collector.
- `as_of` accepts a timezone-aware ISO timestamp inclusive, or an empty
  string for latest. For each host, original installation/namespace/host and
  recipe, choose the newest retained record, breaking ties by record ID.
  This assesses a snapshot, with no freshness guarantee or trend inference.
- `record_ids` pins exact retained primary observations instead of latest.
  Multiple IDs retain independent runs. Missing, excluded or unsupported IDs
  fail the report. Hardware baselines are selected separately.
- `attention` defaults to an empty override. A partial override merges with
  the saved policy for each inventory observation. Profile recipe defaults
  also apply. Use the [attention limits](../../../../docs/inventory-jobs.md#attention-thresholds).
  Disabled assessment is a coverage gap. Invalid limits fail selection.
  Changing a threshold creates new results and never rewrites history.

## Rules and applicability

Each row below names a saved contract and the rules with version 1.0.0.
Only confirmed violations become SARIF results. Passes require evidence.
Unverified counts, missing samples and unverifiable health remain unknown.
An incomplete report can contain confirmed problems.

| Source | Rule IDs | Decisions |
| --- | --- | --- |
| database/mysql/check/replication · mysql-replication 0.1.0 | OPS-MYSQL-001 through 006 | I/O thread, SQL thread, reported errors, delay above saved maximum, unexpected source, required channel missing |
| system/storage/inventory/disks-raid · disks-raid 0.4.0 | OPS-DISK-001 through 003 | Reported drive health, explicit RACADM failure prediction, configured count per disk role |
| Same disk observation | OPS-RAID-001 through 005 | Volume health, volume count, missing boot mirror, invalid mirror, reported controller fault |
| system/inventory/storage-capacity · inventory-routine-observations 0.1.0 | OPS-FS-001 | Reported filesystem use at or above 90/95 percent by default |
| system/inventory/resource-metrics · inventory-routine-observations 0.1.0 | OPS-CPU-001, OPS-MEM-001, OPS-LOAD-001 | CPU at or above 90/95 percent, memory available at or below 10/5 percent, five-minute load per logical CPU at or above 1/2 by default |

Replication uses instance and channel identity. A trailing slash denotes
the default channel. Required-channel loss is an instance decision because
the retained reason does not identify each missing name. An unconfigured
replica alone is not a failure. Query errors, incomplete status and unconfirmed
cleanup remain distinct. No row consistency or source catch-up is asserted.
A predicted failure is reported once. Count, layout and device health remain
independent. Missing or partial device enumeration cannot establish coverage.

Memory and load require the latest retained `system/inventory/hardware`
observation at or before the metric record for the same host and origin.
A missing, failed, newer or unusable baseline prevents that decision.
Evidence records both source times and identifiers. A single high sample
does not establish sustained overload. Warning maps to medium and critical
to critical without changing the resource fingerprint.

## Outputs and verification

The execution result points to five files under its new artifacts directory.
`operational-health.json` contains counts, source selections and gaps.
`operational-health.findings.json` preserves the complete
[Findings 0.1.0](../../../../docs/findings.md) document.
`operational-health.sarif` is SARIF 2.1.0. HTML and Markdown present
the decisions. A successful run means generation succeeded. Check
`incomplete`, `counts` and `gaps` before interpreting zero findings.
Empty selection produces an incomplete run. Failed raw executions without
retention are outside this report. Review host IDs, origins, source names,
mounts and device identifiers before sharing.

[Implementation](../../../../opsfeast/operational_health/__init__.py) and
[rules](../../../../opsfeast/operational_health/rules.py) are checkout modules.
[Tests](../../../../tests/test_operational_health.py) use synthetic inputs,
real retention adapters and the offline report runner. No live host,
database, hardware or third-party SARIF importer is verified by these tests.

*Last modified: 2026-12-29 09:33:47*
