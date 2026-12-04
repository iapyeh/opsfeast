# Vault retention consumer

`builtin:vault` (ID vault) implements [consumer contract 0.1.0](../../docs/retention-consumers.md) with default activation. It subscribes to observation creation/deletion, operation creation, and batch updates and deletions across sources. It declares delivery: batch; execute_batch(context) delegates once per nonempty
dispatch snapshot to host_vault.rebuild, while each event keeps its own durable
receipt and retry count. Failed rebuilds leave all selected events retryable; explicit vault rebuild uses that same renderer without creating/acknowledging events.

Requirements are Python 3.11+, OpsFeast initialization dependencies, a namespace-enabled profile, valid hosts.yaml, retention read access and writable owned Vault output. No connection, SSHScript execution or model is needed. Plain Markdown tables work without a plugin; Mermaid fences render natively in Obsidian; other readers need Mermaid support. No additional Obsidian plugin, MCP server or new collection is needed. The renderer consumes current inventory-routine-observations 0.1.0, historical inventory-job-observations 0.1.0, historical inventory-observations 0.1.0, host-values 0.2.0, operation evidence and explicit observation-run 0.1.0.

## Figure authoring

When adding or revising diagrams, follow [the shared figure style](../../docs/figure-style.md) for Mermaid, outer borders, prose-column width, external caption prefix/alignment and spacing. Reuse its working reference/assets, change the renderer rather than generated pages, and verify the actual presentation. The full textbook layout is the target convention; current Mermaid consumer output is not automatically upgraded by that guidance.

## Reader assets

Every full bundled rebuild also performs [automatic Obsidian reader setup](../../docs/host-vault.md#automatic-obsidian-reader-setup). The shipped template installs into `.obsidian/snippets/`, initially enables its name in `appearance.json`, and records CSS ownership in `.reader-assets.json`. Other settings/snippets remain intact; later disabling is respected. Reader collisions, invalid preferences and symlink paths fail this consumer without changing retained evidence. Reopen an already-open Vault to load new settings. This does not install Obsidian or retrofit all frame/caption rules.

## Views and ownership

[Vault layout and ownership](../../docs/host-vault.md#directory-and-ownership) defines the primary-group host tree, generated host/SUMMARY.md entrypoint, preserved human README.md notes, records/SUMMARY.md, current-title pages, yearly reports/operations and Observations timestamp pages. Read [current/report separation](../../docs/host-vault.md#recipe-retention-and-markdown) before extending presentation: current pages omit unreadable fields, show complete name-sorted packages/services and optional diagrams; full reports preserve detailed values/states/units/source times and collection metadata. Partial/identity warnings, zero/false and observed empty collections remain meaningful. Current title collisions still fail; equal-second historical report/batch names use ordinal suffixes rather than UUID/hash filenames.

Current inventory records also show [original command output](../../docs/host-vault.md#original-command-output) in default-closed escaped code blocks. Use retained data.probes/source_probes with their actual source record/time, never read raw files to reconstruct old output. Empty/unavailable/truncated streams remain distinct; shared probes are deduplicated per source record.

Current inventory Attention uses current exact-reference recipe vars; rebuilding can apply threshold changes without collection. [Batch pages](../../docs/observation-runs.md#attention-evidence-and-vault-pages) use saved host membership, outcomes, policy/findings and source links. The index displays original Targets selectors and command success/failure from the execution receipt; absent old metadata is Not recorded. Per-run metadata/duration precedes Contents; Hosts tables link the host name to its source report and show Status/Collection jobs. Failed storage/publication is a warning rather than a Retention column. Empty Attention is omitted. Never infer old batches by time proximity, read raw results to fill missing collection evidence or reevaluate historical warnings using newer settings/data. A deleted record leaves an unavailable reference without a dangling report link.

vault_content.build/render_observation supplies presentation and host_vault publishes owned Markdown with separate manifests. Regeneration replaces edited owned files and removes stale owned outputs; unmanaged notes and other owners remain protected. Human README notes are not moved on primary-group changes. Rebuild is atomic per file, not across the whole Vault; repeated events rebuild current persisted state idempotently.

## Configure and recover

Disable delivery in feast.yaml with `consumers: {vault: {source: builtin:vault, enabled: false}}` or `vault: {auto_refresh: false}`. Other consumers remain independent; retention and completed run snapshots are preserved.

```sh
python -B tools/opsfeast.py vault rebuild --profile main --json
python -B tools/opsfeast.py consumers inspect vault --profile main --json
python -B tools/opsfeast.py consumers dispatch vault --profile main --json
```

Rendering/ownership failures preserve committed retention/run data and produce a separate retryable receipt. Enabling after a disabled period processes matching journal backlog. Explicit rebuild regenerates current output independently of event acknowledgements. Old records without run membership remain ungrouped; no automatic migration or recollection occurs.

For another content application, declare a separate reviewed consumer, source and output owner, then explicitly enable it. Use context.retention.query/show for records and runs()/run(run_id) for execution batches; a run event's record_id is a run UUID. Do not add application-specific branches to runner or storage. Synthetic tests verify dispatch/rollback, read-only inputs, policy snapshots, ownership, collisions, links and current-view rendering. Native SSH/privilege-policy behavior, external hosting and universal editor compatibility are not established by these tests.

## Database replication views

Builtin Vault also consumes the registered mysql-replication 0.1.0 dataset from [database/mysql/check/replication](../../recipes/database/mysql/check/replication/README.md). Current MySQL replication pages show every configured instance/channel with saved health, lag, source and cleanup uncertainty. Full historical reports include all sanitized retained fields and fixed-query evidence, without credentials or arbitrary SQL/error text. Rebuild uses saved findings and public retention input only; it does not inspect databases or verify source catch-up. Existing activation, manifests, deletion and human-note protection apply.

## Read existing result entrypoints

The checkout helper host_vault.result_locations(root, host=..., record_id=...) returns existing manifest-owned index/host/current paths without publication, database writes or host connections. Current pages are latest views, not proof of the supplied historical attempt. Callers first inspect delivery receipts; completion does not expose stale pages as a successful failed/disabled delivery. Missing pages are omitted; unsafe paths and invalid config/record lookups can raise. recipes run uses these destinations only in human TTY completion, preserving JSON/pipe contracts.

## Replication status presentation

MySQL/MariaDB current pages place [role-specific replication health](../../docs/host-vault.md#replication-status-must-be-visible-first)
before Contents, with an explicit status heading, Obsidian success/danger/warning
callout, counts and per-instance badges. Instance/channel detail tables have only
two columns. Unhealthy findings are prominent; unknown/not-configured/cleanup
uncertainty stay distinct and never imply success. Reports keep the complete
sanitized payload. Rendering does not rerun probes or modify retention policy/data.


## Backup and service views

Vault renders [backup-files-check 0.1.0](../../docs/backup-file-checks.md) current summaries and complete historical file lists with saved policy and explicit partial states. The separate [service presentation adapter](../../docs/service-adapters.md) owns Services pages and source-report links; the retention Vault consumer does not own notification/todo lifecycle or send mail. Keep their receipts distinct and mutate service objects only through the platform API/CLI.

## Independent inventory children

The existing all-observation subscriptions already cover every child; no selector
rewrite or extra consumer is needed. Current pages retain independent source/recipe
identity. The host index selects the latest attempted OS-name property and links
its actual source report, including an unknown value after a newer failed attempt.
Attention can use saved as-of hardware baselines across children in the same
host/origin namespace. It starts with saved effective policy, then applies any
current exact-child Attention override; source IDs/references/times stay visible.
Historical records/events are not relabeled. See [dependencies and adoption](../../docs/inventory-consumers.md).

*Last modified: 2026-11-30 12:15:00*
