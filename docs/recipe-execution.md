# Execute and author Python-session recipes

All bundled Recipes now declare [staged execution](staged-recipe-execution.md). The outer Python stage records lifecycle/river evidence while preserving each current runner, permission policy and retention contract. Offline reports use controller scope without hosts; Web plates have one generated parent execution across their workers. Existing user/external Recipes and historical data are preserved.

For the proposed unified Recipe architecture and Python-style specification plans,
read [Recipe flow design](recipe-flow-design.md). Virtual plans remain review
artifacts; [Python workflows](python-workflows.md) separately implements reviewed
Python with delayed connection and an active-agent browser handoff. No virtual-plan
interpreter or automatic provider broker is shipped.

New raw adds source_observation_id and execution_access_mode; general results also capture retention_snapshot before connection/code execution. These are additive [replay context fields](../schemas/raw-retention-context.schema.json). [Offline replay](retention-replay.md) uses the original snapshot by default, preserving execution classification independently of an author override.

## Retention and operation journals

[Namespace-enabled profiles](retention.md) add opt-in typed host-values 0.2.0 retention with dataset/field descriptions and explicit units to general recipes. Write/unknown general recipes persist intent before connections/code and append outcome after cleanup. Missing access_mode means unknown; read skips the operation journal. Retention/audit failure yields explicit failure; content update has a separate receipt and never changes recipe status, and no automatic raw cleanup occurs. Profiles without namespace retain the legacy raw-only general-recipe behavior described below.

Use `tools/opsfeast.py recipes run` to execute one explicitly selected recipe on explicitly selected hosts. Inventory uses descriptor 0.3.0 with [python-routines and recipe-meal 0.1.0](recipe-routines.md); general recipes use the Python-session/Core contracts or the linked python-workflow contract. The [recipes list/show/run surface](recipe-experience.md) uses the internal recipe_runner module; offline python-report 0.1.0 uses recipes run without Session/host selection. Both use the selected interpreter, Python 3.11+, PyYAML 6.0.3 and matching SSHScript import/distribution 7.0.1. Review the actual recipe and dependencies before authorized execution; this interface is not a sandbox or approval mechanism.

Start with the [recipes skill](../skills/opsfeast-recipes/SKILL.md), [CLI reference](cli.md#operational-recipe-execution) and [source/input rules](recipe-sources.md). Check the selected Feast and environment with `check` and `check_environment.py`; these checks do not execute recipes or install missing dependencies. Inspect the descriptor and entrypoint statically with `inspect-recipe /absolute/recipe/path --json`. Compatible metadata does not prove target dependencies, safety or successful operation.

## Select a recipe and provide inputs

From the checkout, using the selected interpreter:

```sh
python -B tools/opsfeast.py recipes run system/network/check/port --host rms3 --root ~/Download/testops --var port=8888
python -B tools/opsfeast.py recipes run :system/network/check/port --host rms3 --profile main --vars-file /path/to/inputs.json
python -B tools/opsfeast.py recipes run company:system/network/check/port --group web --var port=443 --threads 2
python -B tools/opsfeast.py recipes run system/inventory/overview --host rms3 --var command_timeout_seconds=10
```

The second example requires a reviewed compatible recipe already present at the Feast's `recipes/system/network/check/port`; the third requires a registered reviewed company source. Source forms, enabled flags and host/group/all/exclude selection are shared with inventory. A recipe need not be listed under a host for explicit --host execution. Exact-reference settings merge default/group/host vars; bulk/group execution additionally requires the resolved enabled flag. Existing selection lists keep first-matching overrides; see the [policy guide](recipe-sources.md). There is no fallback to another source or recipe. The internal recipe_runner.run(root, host, recipe=REFERENCE) requires an explicit recipe and routes inventory through inventory_jobs.collect_host; there is no snapshot fallback.

`--var NAME=VALUE` may repeat with unique names. Declared string inputs are literal text, including empty text, `true`, leading zeros and additional equals signs. Other types use JSON syntax: `port=8888`, `enabled=false`, `scale=1.5`, `'items=[1,2]'`, `'options={"mode":"basic"}'`. Use shell quoting for spaces, arrays and objects. No shell interpolation is performed by the input parser. Duplicate --var names are errors; supply the final value once.

`--vars-file` accepts one readable UTF-8 JSON file containing an object, for example `{"port":8888}`. Its path is relative to the shell directory, with `~` expansion; it is explicit local input data and need not be inside the Feast. Duplicate object keys, non-finite values, invalid JSON and non-object roots are rejected. CLI assignments override file values regardless of option order. Required/type/range/unknown-key validation follows the [typed input contract](recipe-sources.md#variables-and-implementation-context).

Precedence is recipe defaults → source vars → resolved default/group/host recipe vars → invocation inputs. Nested mappings merge and lists/scalars replace, with an independent copy per host. Within invocation inputs, --var replaces the same variable from --vars-file before that merge; see [exact precedence](recipe-sources.md#variables-and-implementation-context). Invalid effective inputs are rejected before that host's Session is created or entrypoint is loaded. Batch hosts remain independent: one host's preflight failure does not cancel others; target-name/configuration selection errors and invalid vars-file syntax fail before any host executes. Bulk targets honor host/source/recipe enabled gates; explicit --host overrides all three for that target, without allowing a disabled jump host or bypassing input/path validation. Per-invocation overrides do not rewrite hosts.yaml. Namespace-enabled CLI operations persist one [explicit observation run](observation-runs.md), including preflight failures and skipped target evidence; collection, retention and content receipts remain independent. Parameter values may be sensitive: use a private input file for secrets rather than shell arguments/history; provenance records arbitrary variable names rather than values (inventory separately saves its nonsecret validated Attention policy), while recipe-owned output must avoid disclosure.

## Core Recipe execution 0.1.0

New recipes may declare runner.contract python-recipe, runner.version 0.1.0 and define synchronous execute(recipe). This is a separate explicit contract; [Core API](core-api.md#runner-integration-and-migration) defines Recipe fields, session ownership, root/su/sudo scopes, instance metadata and cleanup evidence. Descriptor 0.3.0, typed inputs, selection, common results and storage behavior are shared. See [system/account/check/identity](../recipes/system/account/check/identity/README.md) for a complete example. General python-session/python-report contracts remain independent; current inventory uses the routine/meal contract linked above.

For authorized root-only work, call `with recipe.root() as root:` then `root("id -u", check=True)`. It uses the shared ordered account policy and raises RootUnavailableError if root is unavailable after safe restoration. The yielded value is a callable console, not a Recipe. See [the full example, prerequisites and failure rules](core-api.md#automatic-root-console). Generic recipes never acquire root merely by being invoked.

## Descriptor 0.3.0 and Python-session 0.1.0

A general recipe uses a simple unique ID other than the reserved inventory-system ID, one Python entrypoint, a literal matching VERSION and typed inputs:

```yaml
descriptor_version: 0.3.0
id: my-check
version: 1.0.0
runner:
  contract: python-session
  version: 0.1.0
  entrypoint: main.py
inputs:
  variables:
    port: {type: integer, required: true, minimum: 1, maximum: 65535}
output:
  schema_version: 1.0.0
```

`output.schema_version` versions the recipe-owned data; the runner validates the common result envelope, not a recipe-specific JSON Schema. `runner` accepts only contract/version/entrypoint; `output` accepts only schema_version. Entrypoints are .py files inside their own recipe directory, without absolute/traversing paths or escaping symlinks. Python helpers must also remain there. The runner statically validates VERSION, the execute signature and input definitions without importing the recipe. It records descriptor, entrypoint and Python bundle hashes; these establish provenance, not publisher trust or immutability during execution. Avoid modifying recipe files during a run.

Optional platforms.planned/implemented/tested lists are declarations for inspection, not dispatch rules. This contract uses one entrypoint and rejects inventory-style implementations. It does not probe host facts or select platform code automatically. Recipe authors check needed platform/dependency capabilities through their reviewed code and return unsupported/failed when unavailable. Use the [inventory routine/meal contract](recipe-routines.md) for current inventory; preserve its recipe-owned field and retention definitions.

Declare dependencies, permissions, side effects, implementation choice, applicability and verification evidence as described in [authoring](recipe-authoring.md). Additional descriptive fields are documentation data, not automatically enforced permission or dependency-installation rules. [Explicit-file pack/unpack](recipe-experience.md#portable-recipe-bundles) prepares verified recipe candidates. There is no automatic installer, extension overlay or alternative operational backend loader.

## Entrypoint and available capabilities

```python
VERSION = "1.0.0"

def execute(session, *, context, timeout):
    result = session.exec_command(
        ["some-reviewed-program", str(context.vars["port"])],
        check=False, command_timeout=timeout,
    )
    if result.exitcode != 0:
        return {"status": "failed", "reason_code": "command_failed",
                "message": "The check command failed.", "data": {}}
    return {"status": "success", "reason_code": "check_complete",
            "message": "The check completed.", "data": {"output": result.stdout}}
```

The runner passes the already selected local or SSH Session, `RecipeContext(host_id, vars)` and a positive timeout. It owns connection plans/jumps and strict Session cleanup. The recipe must not close the borrowed Session or reconnect by loading credentials itself. Remote settings retain the existing host-key/authentication semantics. This interface remains SSHScript-based; recipes may invoke reviewed CLIs/SDKs inside their implementation, but there is no independent backend runner.

Only a synchronous execute accepting the Session positional argument and context/timeout keywords is supported; other required arguments are rejected statically. Runtime VERSION and callable presence are checked again after loading. Entrypoint loading is serialized because runpy changes process import state; executions can run concurrently with separate Sessions and contexts. Avoid mutable shared state, process-wide settings and conflicting file writes. Sibling imports are not automatically added to sys.path: keep a small recipe self-contained, or load explicit reviewed helpers relative to `__file__` using standard Python facilities. Review all dependencies and helpers.

The timeout controls connection stages and is supplied as the per-command budget; it is not a whole-recipe deadline. Recipes must apply it to their operations and clean up their own jobs/resources. Arbitrary Python executes in the controller process without isolation, and no forced interruption or process-termination guarantee is provided. Print diagnostics to stderr, keep stdout reserved for runner result output (terminal tables, or JSON with --json/non-TTY output), and avoid secret-bearing exception/output text. Read the [SSHScript skill](../skills/sshscript/SKILL.md) and task-relevant references before using its APIs.

## Results, failure states and storage

execute returns four required fields and may add `assessment` (label/severity/summary) as described in [results and accounts](recipe-results-and-accounts.md), or an `activity_summary`:

| Field | Contract |
| --- | --- |
| status | success, partial, failed, skipped or unsupported |
| reason_code | Nonempty machine-readable string, defined by the recipe |
| message | Nonempty human-readable explanation |
| data | Object of finite plain JSON data with string object keys, defined and tested by the recipe |
| activity_summary | Optional nonblank plain text of at most 512 characters for the Web activity list. Include only information suitable for the activity log. |

For example, a Recipe returning `status: "partial"` can also return
`activity_summary: "The report was written, but delivery could not be verified."`
when its own evidence supports that statement. OpsFeast saves this field with
the host result and its observation receipt, including child Recipe receipts
from meals. The Web displays the saved text alongside the status. Omit the
field when the Recipe has no explanation to publish. It has no effect on status,
exit code or Retention classification.

A successful diagnostic may observe an unhealthy service. For system/network/check/port, a refused connection is a completed check with status success, data.reachable false and reason_code port_refused; read the observation as well as execution status. Timeout/network errors remain failed with reachable null. Each recipe must document how to interpret its outcomes.

The runner adds `run_contract: 0.1.0`, recipe-owned schema_version, host_id, started_at/completed_at UTC timestamps, runtime/evidence_kind, source/version/digest provenance, variable names, hops, host metadata and execution_errors. Result-validation failure produces failed/invalid_result and discards the invalid returned payload. Loading/connection/execute exceptions produce failed/execution_failed with exception type/stage, without custom exception text. Cleanup failure produces failed/cleanup_failed while preserving valid collected data. Recipe-returned partial/skipped/unsupported states remain explicit. Preflight failures do not fabricate a raw report.

Completed attempts are atomically saved at `<management-root>/observations/recipe-run-<UUID>.json`; with --json or non-TTY stdout, output provides result_path, status/reason/message and data for a single host, or ordered per-host summaries including data for batches. Saved batch completion also prints a shared Observation ID, inspectable with observation ID/latest and host --status filters. Terminal completion shows host, collection identity, result and result id (a short ID accepted by observation result; a dash for unsaved/excluded targets); use the [saved-result viewing workflow](cli.md#inspect-one-hosts-saved-execution) for details. Output/save errors return nonzero. Arbitrary recipe code can still write or print beyond these conventions: this is not an output sandbox.

General recipes without a retention declaration carry `retention: {status: skipped, reason_code: no_retention_adapter}`. Declared host-values use the [retention interface](retention.md), independent of inventory storage/exchange. General retention does not run inventory identity/sudo probes or enter the inventory exchange payload; inventory retains its current raw → retained flow. Recipes requiring new retention adapters must define reviewed versioned data contracts before support is added. Use ordinary JSON tools to inspect general raw results; observation_store inventory ingest does not accept them.

Exit 0 requires every attempted host's status to be success, with no retention/content failure or degraded access. Partial/failed/skipped/unsupported returns 1; usage errors return 2. No automatic retry or fallback implementation runs after failure.

## Verification and extension

[Public synthetic tests](../tests/test_general_recipes.py) cover CLI/file precedence, input types/bounds/isolation, descriptor/signature/path validation, static inspection, general execution, connection/loading/result/cleanup failure, result storage and inventory coexistence. The bundled [port recipe](../recipes/system/network/check/port/README.md) has synthetic probe/command tests; no real SSH, native su/sudo or target TCP probe was performed for this change. A fresh agent should inspect, review and execute through the documented CLI within the user's scope, without inventing a standalone --host interface for main.py.

To add another Python-session recipe, use a new ID, implement this entrypoint/result contract, declare typed inputs and target dependencies, publish synthetic success/failure/boundary tests, and register a reviewed source when external. If this interface cannot express a required backend, platform dispatch or result capability, document the gap and propose an explicitly versioned extension rather than guessing support.

Terminal presentation does not change recipe return values or saved reports. See
[compact execution summaries](cli.md#compact-execution-summaries) for unknown actors,
retention/fallback outcomes and existing offline host-specific inspection.

## Unified entrypoint verification (2026-10-20)

The complete suite passed 763 tests on CPython 3.11.15, 3.13.13 and 3.14.4. test_recipe_runner.py verifies the removed standalone CLI, explicit recipe requirement, job delegation without a second access gate, rejection of snapshot/write inventory descriptors before connection, registered-path resolution, independent UTC filenames and durable raw preservation on receipt failure. Existing suites cover general Python-session/Core execution, concurrency/progress, reports, results, saved jobs, retention/replay and Vault.

Native macOS with SSHScript 5.0.0 verified selective utility queries without profile writes and two independent saved observations with retention/Vault delivery. No remote SSH or native Linux/FreeBSD/ESXi/su/sudo result follows from this evidence. Wheel/sdist builds and installed-package tests are local checks, not publication. No private host was enabled for cron.

## Registered structured output from general recipes

General recipes may declare a supported registry-bound structured retention contract as well as scalar host-values. `retain_general` dispatches to existing structured normalization/storage after checking operational success/partial and namespace availability. Snapshots bind schema and normalizer digests; unknown contracts or candidate/schema drift fail explicitly. The [MySQL replication recipe](../recipes/database/mysql/check/replication/README.md) supplies mysql-replication 0.1.0, multiple instances/channels, safe execution evidence and the builtin Vault consumer. No database-specific runner branch or data migration is required.

## Human completion and agent handoff

TTY completion includes existing raw JSON and successfully published Vault entrypoints in addition to Result/Observation IDs. Latest-state pages and exact-attempt raw files remain distinct; missing or failed content is reported explicitly. JSON/non-TTY reports keep their existing schema. Read [the completion location rules](cli.md#recipe-completion-result-locations). When creating a recipe for a user, complete the [private configuration, copy/paste invocation and results handoff](../skills/opsfeast-recipes/references/exploration-to-recipe.md#finish-the-user-handoff-not-just-the-program), applying already-authorized known settings rather than making the user reconstruct them.

## Proxy environment evidence

The shared connection adapter applies [proxy environment policy 0.1.0](process-environment.md)
for local proxies, including first jumps and SSH config proxies. Inherited NO_COLOR
is normalized for the proxy; explicit per-connection string/null overrides are
available. Raw report hops retain value-free policy/source/action/presence metadata
for attempted connections. This is not remote-shell environment configuration and
does not change recipe variables, retained dataset schemas or execution outcome
interpretation. Reuse the runner-owned Session rather than modifying os.environ
or reconnecting. Failed proxy startup/cleanup remains failure; no automatic retry
with the original environment is performed.

## Display observed identities by role

Completion no longer requires an OS UID to display any known account. Shared
console_output.execution_identities(raw)/execution_identity(raw) project supported
recorded evidence: actual OS actor, MySQL replication instance CURRENT_USER()
grant account, and final-hop authenticated SSH login. Database identities are
labeled DB for one instance or DB INSTANCE for multiple instances; login fallback is labeled SSH and never described as the
OS collector. Multiple instances preserve unknown entries independently. Recipes
should preserve service-authenticated identity in their reviewed data contract;
this is not a generic instruction to expose vars, credentials or arbitrary data.
Before dropping recipe/connection metadata, the runner projects identity_evidence
from the complete report into each compact completion summary, including JSON and
non-TTY output. Rendering a full raw report alone is not an end-to-end test of
recipes run. The current service extractor supports mysql-replication only. Adding another
service requires a reviewed identity source and tests. No connection, schema/
normalizer migration or old-data rewrite is needed for this presentation change.

Replication completion and observation tables use recorded health findings rather
than PASS. See [health labels and failure semantics](cli.md#replication-completion-health). Preserve the collection status, exit code and
retention/content failure evidence; UNKNOWN is not healthy.

## Batch finalization progress

Per-host completed messages precede batch result journaling and content publication;
they do not mean the CLI has finished. TTY or --verbose runs show [finalizing]
messages on stderr for recording host results, publishing retained content and
recording/publishing the command outcome, followed by total finalization seconds.
--quiet suppresses these messages; JSON stdout remains machine-readable. Each
skipped result remains in observation history. The Vault batch consumer processes
many queued events with one rebuild per dispatch, retaining individual receipts.
Completed collection and command outcome normally require two final dispatches;
earlier host-level updates and other consumers remain independent. This does not
change execution/skip/exit-code policy, SQLite lock timeout or file-lock behavior.
See [consumer batching](retention-consumers.md#batch-delivery-for-current-state-publishers).

## Shared service effects from operational recipes

Python-recipe code can use scoped `recipe.services`; retention consumers use the evidence-restricted `context.services`. The [backup-check module](backup-file-checks.md) produces registered backup-files-check 0.1.0 retention and an opt-in consumer applies notification/todo policy independently. Live operational local/SSH retention events record effects eligibility atomically; historical replay cannot create new service objects through that facade. Failures before retainable evidence are execution failures, not automatically missing-backup notifications.

Consumer finalization also attempts service projection/delivery dispatch and returns its own content_update.services receipt. Keep collection status, cleanup, retention, consumer and provider outcomes distinct. Direct service lifecycle writes do not automatically publish. Read [shared services and authorization](services.md) before enabling outbound routes; neither a todo nor dispatch executes the scheduled operational work.


## Pinned portable recipe execution

General Python operations and offline reports now execute from complete temporary source snapshots created under the installation lock. The report preserves the original installed reference and records the actual pinned code/descriptor evidence; updates cannot mix files within that execution. New user domains can return final data under mode: portable with an embedded schema; replay/import performs data-only validation, never candidate normalization. Read [portable contracts](portable-contracts.md) and [installation/recovery/controller limits](portability.md). Native inventory jobs retain their existing bundled collection route.


## Recipe assessments and selected accounts

Python-recipe runners support inherited `execution: {via: login|su|sudo, user: ...}` before calling the body. See [bundled collection accounts](recipe-results-and-accounts.md#bundled-collection-accounts) for the root preference and exceptions. Optional recipe-owned `assessment` provides label/severity/summary independently of fixed status and exit codes. Read [results and accounts](recipe-results-and-accounts.md) for configuration, exact stdin/job semantics, failure precedence and evidence limits.


## Routine and meal execution

[Python-routines / recipe-meal 0.1.0](recipe-routines.md) are implemented through the shared runner. Standalone and composed inventory use one executor; Web selections group compatible opted-in routines per host. Other recipe tools remain independent. Descriptor-defined permissions are enforced by verified actor acquisition before each routine body; arbitrary Python still requires review. Read the canonical contract for typed inputs, phase/stop behavior, checkpoints, retention and current policy limits.

## Bounded summaries and generated report references

Python operational results may include optional `summary` (finite JSON object, at most 65,536 encoded characters) and `reports` (up to 32 objects with exactly `result_id` and `status`). A report ID must match `reports/32-lowercase-hex/result.json`; the runner verifies it resolves to a saved report in the same Profile and has the declared status. These are references to outputs, not arbitrary files or input execution directives. The saved raw/retained `data` stays complete; CLI output explicitly uses `summary` as `data` and sets `data_is_summary: true` when supplied. Web task receipts retain `reports` and offer artifact links. Offline python-report output fields remain unchanged. The [package-security workflow](package-security-meal.md) is the bundled example.

## Delayed connection workflows

Reviewed browser/routine/command recipes may use `python-workflow` 0.1.0 and
`execute(*, context, timeout)`. No host connection opens before explicit
`context.connect()`. Read [Python workflows](python-workflows.md) for the context,
login-only policy, bounded browser handoff, operation guard, availability and
failure/result contracts. This is reviewed Python, not an interpreter for virtual
plans. An active browser-capable agent is required for browser steps; Web does not
automatically supply or wake one. Execution remains separately authorized.

*Last modified: 2026-12-28 09:28:47*
