# Linux visible process snapshot

## Function, purpose and scope

Collect scoped Linux facts for administrators and agents without requiring a
custom per-host parser. Recipe version 0.1.2, python-recipe 0.1.0 and descriptor
0.3.0; portable retention contract follows the recipe ID at version 0.1.0.

Reads the collector-visible /proc PID namespace: PID, start ticks, parent,
name/state, real/effective UID/GID, threads, source-reported RSS/virtual bytes,
cumulative user/system CPU ticks and executable-link evidence. It does not read
cmdline, environment, process memory or open-file contents and sends no signals.
Start ticks plus PID and available boot_id help compare snapshots; the Host ID
remains user-managed. Missing boot identity, vanished/inaccessible processes,
changed PID identity and limits stay explicit. A missing executable is unavailable,
not automatically malicious; a deleted executable is a source fact, not a verdict.
RSS is the source-reported snapshot, not a precise accounting of shared memory.
This is not event history, CPU percentage, I/O rate or complete container discovery.

## Implementation choice

The supplied Core Recipe session runs one fixed Python stdlib probe as an
SSHScript 7.0.1 managed job with argv, stdin and a total command deadline. No SSH connections,
password retries, privilege loops or target script files are created by the body.
Target Python 3.8+ and controller Python 3.11+ are required. The shared
[Linux profile service](../../../../../opsfeast/linux_profile.py) and
[probe](../../../../../opsfeast/linux_profile_probe.py) are bundled product modules;
a packaged copy requires a product release providing service 0.1.0. They are not
a standalone installed plugin or automatic loader. The public SSHScript contract
is the bundled [7.0.1 source snapshot](../../../../../skills/sshscript/SOURCE.json),
commit b8d7c8fe88b4096e8a58e6609ba805ee2bf41049; see its Agent/API guides.

## Inspect, authorize and execute

```sh
python -B tools/opsfeast.py inspect-recipe system/process/inventory/snapshot --json
python -B tools/opsfeast.py recipes run system/process/inventory/snapshot --profile NAME --host HOST --json
```

Inspection is static. Execution connects and needs the user's host/read scope.
The recipe defaults to the supplied login actor and performs no elevation. An
explicitly configured runner execution account is separate authority; inspect raw
execution_identity and the payload's target effective_uid. No target dependency
is installed. Unsupported platforms return unsupported; unavailable python3 or
transport/invalid-output failures are raw failures, not empty successful data.

Variables:

- max_items: 1–5000, default 1000, per dataset / attempted processes.
- command_timeout_seconds: 1–120, default 20, capped by the recipe timeout.

The probe caps each process stat/status file at 32 KiB and reserves time inside
the command deadline to transfer the result. It scans procfs once and sends a
manifest followed by ordered, compressed batches, each containing up to 128 KiB
of JSON before compression. The controller checks batch offsets and counts before
saving a single snapshot. Incomplete
transfers fail acquisition. Item/time, process changes, permission and parsing
gaps within a valid snapshot still mark its dataset incomplete. Large populations
may need a higher max_items value. Defaults neither enable schedules nor run other
recipes.

## Retention, interpretation and Web

Each dataset has source/scope, target observed_at, items, complete, reasons and
attempted/unavailable counts. The payload includes target sampling start/end and
an independent controller acquisition interval. Target clock correctness is not
assumed. Complete means enumeration of the declared visible scope, not a global
host completeness or health claim. Optional process fields can remain null even
when enumeration succeeds. Valid metadata plus dataset failures is a partial
collection; wholly invalid/missing responses are failed and not retained by the
current general runner. Inspect raw-result history for those failures.

The recipe returns final data; its descriptor embeds the strict portable schema.
The platform owns raw persistence, retention validation and consumer dispatch,
with independent receipts. Generic consumers may use the dataset immediately.
Web **Hosts -> host -> 系統全貌** and profiling show read the same saved evidence
through the shared [profiling service](../../../../../docs/profiling.md), which
bounds previews and exposes source record IDs. Opening the viewer never collects.
Use retention show RECORD_ID for all fields/instances. No historical data is migrated.

## Verification and limits

Public tests in tests/test_linux_profile.py cover synthetic files/procfs, redaction,
permission/malformed/race/limit behavior, descriptor/schema agreement, runner raw
and retention delivery, large and interrupted batch transfers, and shared
profiling values. Python probe functions run
locally against fixture directories; no native Linux or managed SSH execution is
claimed. Query semantics follow [Linux procfs](https://www.kernel.org/doc/html/latest/filesystems/proc.html)
and the [Linux passwd format](https://man7.org/linux/man-pages/man5/passwd.5.html).
See the [bundle coverage review](../../../../../docs/profiling-coverage.md) for
remaining discovery/policy/event gaps and staged delivery.


Reproduce the shared collector and retention tests without host access:

```sh
python -B -m unittest discover -s tests -p 'test_linux_profile.py'
python -B -m unittest discover -s tests -p 'test_profiling_sources.py'
python -B -m unittest discover -s tests -p 'test_profiling_web.py'
```

The full local delivery regression passed 1,340 Python and 74 JavaScript tests.
Native Linux/SSH and target Python 3.8 execution remain unverified.

## Staged execution

Version 0.1.1 declares one Python `collect` stage under
[staged Recipe execution 0.1.0](../../../../../docs/staged-recipe-execution.md).
Normal CLI runs record one execution and river across the selected hosts.
Web plates retain their own shared execution, including grouped routine workers.
Recipe scope, permissions, result/retention schemas and native verification limits
are unchanged. Earlier saved results are preserved; no migration or replay occurs.

*Last modified: 2026-11-25 12:43:57*
