# Rule, Evaluation and Finding contracts 0.1.0

Ask your agent “Use the saved Findings file to export SARIF locally. Report
incomplete runs separately and leave the original evidence unchanged.”

The [JSON Schema](../schemas/findings.schema.json) defines one data-only
`opsfeast-findings` envelope, version `0.1.0`. Its local definitions cover
rules, targets, evidence, evaluations and findings. Use this contract for
reviewed Recipes that already make decisions and for independent analysis of
explicit saved observations. Producers own policy, applicability, evidence
selection and redaction. The renderer never executes a check.

## Select the input

- New Package Security reports include `package-security.findings.json`. Select
  the exact report and verify artifact integrity. Keep source JSON alongside it.
- For a saved `package-security.json` 0.3.0, use the [existing CLI or Web converter](os-package-security.md#sarif-210).
  Python callers can adapt it with `opsfeast.package_security.sarif.to_findings(data)`
  and validate the resulting document before consuming it.
- Other producers can use the example below. Inventory, raw execution receipts
  and whole-recipe [assessment labels](recipe-results-and-accounts.md) do not
  identify individual decisions by themselves. Never infer findings from
  execution success, use a different observation implicitly or reconnect to
  fill missing evidence during export.

## Export a shared document

From the checkout or installed environment, choose an existing directory and
a new output name.

```sh
python -B -m opsfeast.sarif --input package-security.findings.json --output review.sarif
```

The CLI validates UTF-8 JSON, rejects duplicate keys and creates the output
exclusively after rendering. Exit 0 gives JSON stdout with `status`, `runs`,
`findings` and `incomplete` (number of incomplete runs). Exit 1 gives sanitized
JSON stderr on invalid data or file errors. Argument errors exit 2. Review
the input contract or choose another output name before retrying. No Profile,
network, external schema lookup or registration is required. Review identifiers,
versions, evidence and custom properties before sharing either file.

## Produce and validate

This synthetic example illustrates a producer with an existing observation.
Replace the sample condition with reviewed checks for the source contract,
scope, age and coverage. A missing or unusable observation needs an explicit
unknown or error decision.

```python
from opsfeast import findings, sarif

rule = dict(id="example.storage.usage", version="1.0.0", title="Storage usage",
            category="capacity", severity="high", remediation="Review growth and capacity.")
target = dict(host_id="node", resource_type="filesystem", resource_id="/srv", scope="local")
time = "2026-12-28T01:00:00Z"
source = dict(contract="example-usage", contract_version="1.0.0", record_id="sample-1",
              observed_at=time, basis="runtime", property="used_percent", actual=96, expected="< 90")
over = source["actual"] >= 90
decision = dict(rule_id=rule["id"], status="fail" if over else "pass", target=target,
                reason="at_or_above_limit" if over else "below_limit", evidence=[source])
if over:
    decision["finding"] = findings.finding(rule, target, "Usage reached 96% on /srv.")
run = dict(producer="Example", assessed_at=time, complete=True, omitted=0, gaps=[],
           rules=[rule], evaluations=[decision])
document = dict(kind="opsfeast-findings", schema_version=findings.VERSION, runs=[run])
findings.validate(document)
log = sarif.render(document)
content = sarif.encode(document)
```

These are Python module interfaces. `findings.decode(bytes)` parses JSON.
`findings.validate(document)` checks structure and cross-record invariants,
raising `ConfigError` for contract violations. Both renderer functions validate
before returning a dictionary or UTF-8 bytes respectively. Use normal
[report artifacts](recipe-experience.md) for authorized persistence. Keep
runner status, collection, cleanup, retention and content receipts independent.

## Interpretation

- **Run** represents one assessment at a timezone-aware instant. Each run
  owns a rule catalog and its evaluations. Preserve source observation times
  separately. Mark coverage incomplete for unknowns, errors, gaps or omissions.
  Record skipped scope in gaps where relevant. Zero evaluations prove nothing.
- **Rule** is versioned metadata. Use one unique stable ID within a run and
  an explicit category and default severity. Change the ID when the meaning
  changes incompatibly. Description, references and remediation are optional.
- **Evaluation** refers to one declared rule, identifies an exact target and
  gives a reason. Use `pass` for demonstrated compliance, `fail` for a demonstrated
  violation, `unknown` for insufficient evidence, `not_applicable` for excluded
  scope and `error` for a failed check. Pass and fail require evidence. Each
  evidence entry has a source contract/version, source record identifier,
  observation time and basis. Multiple entries can support a single decision.
- **Finding** is embedded only in a failed evaluation. It inherits the rule,
  target and evidence. `findings.finding(rule, target, message, severity=..., tags=...)`
  defaults to rule severity. Its fingerprint hashes the UTF-8 JSON array of
  host ID, resource type, resource ID, scope and rule ID with Python's default
  separators and `ensure_ascii=False`. Use `findings.fingerprint(rule_id, target)`.
  Values, messages and times can change without changing identity. Compare
  within the same installation, Profile and compatible policy scope only.
  An absent result cannot establish resolution.
- **SARIF 2.1.0** preserves runs and rule metadata. Failed evaluations become
  results with logical locations and partial fingerprints. Critical/high map
  to error, medium to warning and low/info to note. Inspect
  `run.properties.opsfeast.counts` for all five states. Incomplete runs emit a
  notification. Evaluation errors mark the SARIF invocation unsuccessful.
  Run and evaluation properties may carry JSON domain details. The keys
  `opsfeast` and `tags` are reserved. Only failed rows export per-row details.
  Keep the original document for other decisions. The default fingerprint key
  is `opsfeastFinding/v1`. Producers with an established identity may declare
  their stable key on the run.

## Operational Health

For [Operational Health 0.1.0](../recipes/feast/report/operational-health/README.md), use
`python -B tools/opsfeast.py recipes run feast/report/operational-health --profile main --json`
or open `/sarif`. This writes new reports for retained MySQL replication, disk/RAID,
filesystem and resource observations without connecting. Use `--vars-file selection.json`
for hosts, groups, recipes, record_ids, as_of and attention. Inspect gaps and incomplete
runs separately from violations. Keep original evidence private and never refresh it
on report-only authorization.

The checkout API `from opsfeast.operational_health import generate` accepts
validated retention envelopes. For example, use
`generate(records, recipes=["system/inventory/storage-capacity"])` and
`sarif.encode(document)`. Add new producers with their own contract/version
checks and target/evidence mapping. Never parse Alert display text.
The authenticated same-origin `POST /api/v1/reports/sarif` also accepts a
Findings document as JSON up to 16 MiB. It validates fingerprints and returns
`findings.sarif` with X-Sarif-Source set to findings, plus Runs, Incomplete,
Affected (failed evaluations), Unknown, Errors and Omitted counts.
Invalid input returns HTTP 422. The summary JSON is not a Findings document.

## Package Security mapping

Recipe 0.3.3 adapts the saved final vendor decision. Affected maps to fail.
Fixed and not_affected map to pass for that specific advisory comparison.
Unknown remains unknown, even when a provisional candidate was affected.
Original state, uncertainty, fix boundaries and vendor evidence remain in
evaluation properties. The source record is a pointer into the accompanying
Package Security JSON. The rule ID is the advisory ID, or
`opsfeast.package.advisory-coverage` for unmatched unknowns. Rule version
0.3.0 identifies the assessment contract. Vendor revision and snapshot evidence
remain separate. Package architecture supplies scope. Existing
`opsfeastPackage/v1` fingerprints remain stable.

The first bundled producer is Package Security. A general policy interpreter,
rule installation, historical issue lifecycle, other bundled adapters and
automatic notifications are outside this delivery. The Web converter accepts
Package Security JSON. Use the shared CLI for Findings documents. Synthetic
[contract tests](../tests/test_findings.py) and [package tests](../tests/test_package_sarif.py)
do not certify third-party SARIF viewer behavior.

*Last modified: 2026-12-29 09:31:07*
