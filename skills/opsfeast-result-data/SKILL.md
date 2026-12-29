---
name: opsfeast-result-data
description: Answer host-specific questions using saved observations, inventory and host notes; interpret and recover OpsFeast retained observations, prepare selected JSON exchanges, validate or combine shared data, reuse existing data/result tools and Python modules, and guide recipient-selected analysis without exposing raw execution details.
---

For questions about a named host's condition, performance, incidents or remedies, first follow [answer host questions from accumulated evidence](../../docs/host-notes.md#answer-host-questions-from-accumulated-evidence): read host notes, saved observation results and relevant inventory/retention history before giving host-specific conclusions. Distinguish historical evidence, current facts and hypotheses; report missing or inaccessible records. Chat memory alone is not a query of OpsFeast records. Local reads do not authorize fresh collection or repairs. Use recorded facts to search relevant authoritative documentation (for example, FreeBSD guidance after identifying FreeBSD). If direct and indirect information remain insufficient, ask the user for the missing facts or propose an interactive Console inspection, reusing existing authorization within scope.

For bundled Vault reader setup, use the existing init/default Vault consumer or `vault rebuild`, following [automatic Obsidian reader setup](../../docs/host-vault.md#automatic-obsidian-reader-setup). First publication copies/enables the shared CSS; later rebuilds update owned CSS while preserving unrelated appearance settings and manual disabling. Inspect/groups remain read-only or group-only for this purpose. Do not generate a parallel installer or edit human notes. Malformed settings, unmanaged reserved-name collisions and symlinks are content failures; inspect the separate content receipt. Obsidian itself is installed separately, and user-created/textbook Vaults need agent-assisted reader setup. This does not authorize a live-profile rebuild or application installation by itself.

For authoring or revising consumer Vault figures, follow [the shared figure style](../../docs/figure-style.md): Mermaid, outer frame, fit to prose width, external left-aligned `附圖：`/`Figure:` caption close to and aligned with the border, and whitespace around the whole figure. Reuse the approved reference/assets and verify the actual reader output. Existing consumer figures are not automatically restyled; change reusable renderer/templates and preserve generated-output ownership.


Use `opsfeast.py` as the public execution entrypoint: recipes run for reviewed operations/reports, inventory query/run for selective collection. The internal recipe_runner module owns shared execution/storage helpers and requires an explicit recipe. The standalone runner and snapshot inventory execution path are removed; current inventory uses descriptor 0.3.0, python-routines/recipe-meal 0.1.0 and inventory-routine-observations 0.1.0; frozen historical contracts remain readable. See [the canonical execution guide](../../docs/recipe-execution.md).


Human terminal tables automatically wrap headers and complete values to the current terminal cell width; narrow multi-column views become labeled records. Reuse the shared console_output.table helper for new checkout summaries. Use --json where supported for agent parsing; wrapped text is presentation, not a data contract. See [console output policy](../../docs/cli.md#terminal-tables-and-json) for width lookup, redirected output and limits.

Top-level `opsfeast.py -h` groups setup/profiles, hosts/access, recipes/reports, retention/consumers and Vault for discovery. Reuse these task areas in any order; no extra command prefix or execution stage is introduced.

Use the selected CLI command's `--help` to first read its purpose, whether it reads/writes local data or connects/executes, and its examples; help itself requires no profile and performs no operations. Recipe/job subcommands have their own purpose text and complete usage prefixes. Continue with the [canonical CLI guide](../../docs/cli.md#read-what-a-command-does), current schemas and selected recipe/consumer guidance before execution. This help update changes descriptions, not authorization, invocation arguments, result formats or Python APIs.

Read [recipe taxonomy and relocation](../../docs/recipe-taxonomy.md) for the current bundle, variable-depth domain/subdomain/action/name convention and default agent-created recipe location. User-specific code goes in the selected profile-root/recipes/, selected by :classified/path; shared code uses a registered external source. The bundle move preserves IDs and data contracts but removes old path selectors. Update reviewed configuration, saved jobs and exact consumer/report references explicitly; preserve historical raw/retention/event references and do not generate aliases or rewrite user data. The inventory normalizer and retention schema keep their saved digest bindings. This is directory organization, not a general move tool or a tags/category metadata API.

For collection account, missing-value diagnosis and source commands, first read optional envelope collection_evidence 0.1.0 through profile.retention.query/show or retention show RECORD_ID --profile NAME --json. It contains the actual actor and per-query command/state/reason/exit code/time, not login guesses or command output. Old observations can lack it; report missing evidence explicitly and inspect selected original raw only when diagnosis is authorized. A content rebuild cannot recollect missing values. New inventory 0.3.2 collection fixes CRLF trailer parsing and produces this metadata. Base success covers seven fields, not every extended query. Local envelope schema changed optionally; normalized inventory/exchange contracts and saved normalizer digests did not. See [local evidence and producer helpers](../../docs/retention.md#local-collection-evidence).

Vault observation pages start with only the host; historical reports end with one Collection metadata section. Historical report names are YYYYMMDDHHMMSS-title.md in UTC, without UUIDs/fractional seconds. Full rebuild routes host content under its first group (or _ungrouped) and updates all generated indexes/group links; other group memberships link to that one location. Retention paths/identity do not change. Preserve old unmanaged notes and README files; users relocate/link those deliberately after a layout/group change. Same-second/title report collisions use ordinal suffixes (-2, -3), preserving every retained record and generated source link. See [layout and regeneration limits](../../docs/host-vault.md#directory-and-ownership).

For readable Vault observations, reuse the bundled vault_content.render_observation / vault rebuild workflow described in [Vault content](../../docs/host-vault.md#recipe-retention-and-markdown). Inventory is presented in domain tables; source IDs and full record provenance are in a final disclosure section, while identity/partial warnings and collection coverage remain visible. Human-friendly capacities retain exact base units. Null, zero, false and empty collections remain distinct. Authorized rebuild replaces owned historical/latest Markdown without collection or retention changes and preserves unmanaged notes. Read structured data through retention APIs, not Markdown scraping.

For automatic retention handlers/converters, read [consumer contract 0.1.0](../../docs/retention-consumers.md) and the [bundled Vault consumer](../../consumers/vault/README.md). First discover existing programs with `consumers list --recipe system/inventory/storage-capacity --profile NAME --json` or `recipes show`. Sources are checkout consumers/NAME and Feast-local consumers/NAME; candidate discovery never activates code. Before enabling a reviewed program, verify its Python/dependencies, supported retention contracts, input sources, output ownership and authorized side effects. Register source/enabled explicitly in feast.yaml; default builtin:vault is already enabled. Author `execute(context)` with context.retention.query/show and metadata event hints, preserving partial/unknown/identity context. Outputs must tolerate at-least-once delivery, deletion and stale creation hints. Reuse the documented dispatcher rather than modifying runner, scanning raw files or writing SQL acknowledgement code. Inspect per-consumer status/attempts in content_update.consumers or `consumers inspect`; retry with `consumers dispatch [ID]`. Disabled backlog is processed after activation, while eventless historical data needs explicit application rebuild. In-process Python is not sandboxed or time-limited; no network delivery, installer or scheduler is implied.

For browser inspection of saved Retention summaries and Recipe/Console history,
use [saved-data Web views](../../docs/web-workspace.md). They preserve the selected
Profile and original observation times. For authorized host-specific deletion
of retained collections, use **系統全貌 → 清除紀錄** and confirm the exact
dates and counts. The [profiling guide](../../docs/profiling.md#http) describes
selection validation, protected observations and partial completion. For full
retained data, exports and source-ID deletion, use the Core/CLI below.

For authorized whole-execution deletion, use **活動與紀錄 → 刪除** or the
[activity deletion endpoint](../../docs/web-workspace.md#delete-saved-activity).
Confirm the Profile, exact kind/UUID selections and the removal of all linked
host results, raw files, Retention, operation journals and rivers. For a partial receipt, inspect
the committed IDs and remaining activity before confirming any retry.

For dated activity cleanup, use
[刪除截止日期（含當天）](../../docs/web-workspace.md#delete-activity-through-a-date).
Select all activity, plates, standalone Recipe executions or standalone Console
rivers. Review the Profile, Taipei date and counts by type before confirming.
Reuse the selected type and preview digest when calling the Web endpoint.

For authorized correction of unfinished standalone observation batches, use
the [interruption preview and confirmation API](../../docs/web-workspace.md#mark-unfinished-observation-batches-as-interrupted).
Review the exact Profile, date, batch count and worker evidence before confirming.
The observation receives an interruption timestamp while saved results remain
available. A later deletion requires its own preview and confirmation.

For incomplete collection, use [saved-result diagnosis](../../docs/result-diagnostics.md):
`observation result ID --profile NAME --limit 50 --json`, or the same Web diagnosis
linked from host summaries/Recipe history. Coverage gaps include unsupported and
uncollected fields; preserve original status and source times. Do not mistake a
successful property for a complete inventory or reconnect merely to explain a gap.
For already saved IP evidence, [reference recovery](../../docs/host-reference-ips.md)
provides `hosts refresh-ips --profile NAME --host HOST ... --json` and
`opsfeast.host_reference.refresh_from_saved`. This is a local metadata write,
requiring recovery scope; it verifies raw/retained provenance without changing
history. ESXi sources are IPv4-only; loopback is excluded from reference views.

# OpsFeast result data

Saved findings can be linked to exact recipes through note `recipe_references`
and classified with `tags`. Query with the selected Profile/host and recipe plus
`include_general=True`; preserve source times and evidence IDs in content.
See [the shared metadata service](../../docs/host-notes.md#relate-notes-to-recipes).


For reusable collection experience, follow [the agent workflow](../opsfeast-recipes/references/execution-experience.md).
Separate unsupported tools/features, absent optional values, access failures and
parsing/truncation. Cite result/probe IDs and original times in reviewed host notes;
never substitute old successful values or treat a note as fresh measurement.


Incomplete-field terminal counts now include exact property paths grouped by
job/reason. `value_not_reported` can mean optional attributes absent from otherwise
successful output. Linux Inventory retries a missing `ip` with standard system
directories added to PATH and can use text output on old iproute2. Preserve
the original failed probe and the successful probe's source and time.
See [capability handling and limits](../../recipes/system/inventory/overview/README.md#linux-iproute2-capabilities-042).
No historical rewrite or automatic recollection occurs.


Inventory recipe 0.4.0 job samples use inventory-job-observations 0.1.0, separate from whole-snapshot inventory/exchange. Read [inventory jobs](../../docs/inventory-jobs.md). Query structured history through retention/Core; `inventory latest --host HOST --json` is a no-write latest-attempt view per property. Preserve sample/probe times, entity keys, public YANG module revisions, source IDs, actor/identity warnings, coverage and failure gaps. `inventory query --property PROPERTY` does not store by default; `--save --note TEXT` creates a manual comparison through the same retention/consumer flow without changing schedules. New-format failed observations retain error/gap evidence and support offline replay. No old-data migration, interpolation or automatic retry is implemented. Job-history Vault names use whole-second UTC time/title with ordinal suffixes for collisions, without UUID/hash filenames. Do not use legacy snapshot exchange/CSV interfaces as if they exported this new contract.


Read [offline retention replay and deletion](../../docs/retention-replay.md). Prefer `retention ingest --profile NAME --all --dry-run --json`, then actual ingest; explicit files precede options. General new raw replays its saved snapshot; old general raw requires reviewed --recipe-dir. `retention delete-observation ID` permits only read observations; write/unknown, operation events and linked verification evidence are protected. It preserves raw/human files and rebuilds views. Use the returned source ID, keep raw digest separate, and do not infer execution mode from a revised descriptor.

## Recipe retention and content applications

Read [retention contracts](../../docs/retention.md), [offline replay/protection](../../docs/retention-replay.md) and [vault ownership](../../docs/host-vault.md). Recipe creators define/produce retention; OpsFeast manages recipes/execution and data discovery/storage. User AI agents combine retention into Markdown, graphs or web content. Vault is the bundled content application, not the data contract. Vault rebuild overwrites manifest-owned generated files even after editing or editor formatting and removes obsolete owned outputs; preserve notes in unmanaged files. Unmanaged paths and other authors' outputs retain collision protection.

1. Discover declared datasets with recipes list/show or inspect-recipe --json. Read field meanings, units, versions, limits and source-qualified references before selecting data; metadata is not execution evidence.
2. Query with `retention list/show/export --profile NAME --json`, Core `profile.retention.query/show`, or checkout `retention_store.query/show`. Annual authoritative SQLite lives in retention/; reads never initialize or connect. Preserve source times, origins, identity warnings, partial/unknown states and zero/false values.
3. Authors declare host-values 0.2.0 with dataset/field descriptions; system/inventory/overview 0.3.1 owns inventory-observations 0.1.0, its schema and registered normalizer. Discovery reads the explicit declaration; it never guesses from recipe ID. Retention snapshots 0.2.0 contain data definitions only. No markdown_template or rendered Markdown is retained.
   Read [inventory-owned data semantics](../../recipes/system/inventory/overview/README.md#recipe-owned-retention-contract) before authoring or interpreting inventory: explicit access_mode/retention declaration, recipe-local schema, normalizer/schema digests, supported versions and partial/identity limits. Registered contract/version selects shipped pure normalization; candidate main.py/retention.py is never loaded by replay. A new user-defined structured contract should use mode: portable with an embedded data_schema; product-registered bundled normalizers remain available for their own contracts. Replay never loads descriptor executable paths. Reuse runner/replay/query; include retention.schema.json in portable clone bundles. Current envelopes preserve retention_definition and source provenance.
4. Reuse offline python-report's `context.retention.query/show` and artifact/result/job support for content. [feast/report/retention-summary](../../recipes/feast/report/retention-summary/README.md) generates Markdown and HTML and combines multiple recipe references without raw access or connections. Custom renderers declare dependencies and verification; no hosting or transmission is implied.
5. Use retention ingest/delete-observation/rebuild for data and vault rebuild/groups/inspect for content. Replay does not execute recipe code. Write/unknown operations and linked evidence remain protected. Direct Core calls need explicit retention_store.operation_intent/operation_result journaling.
6. Init establishes namespace plus independent retention/vault areas. vault.auto_refresh defaults true and may be disabled. Check recipe status, retention and content_update separately; consumer failure preserves stored data and is retried with consumers dispatch; explicit vault rebuild regenerates current Vault content. Old vault SQLite layouts are rejected and preserved; use a separate profile and explicitly replay raw. Old inventory raw without snapshots, old template snapshots and structured normalizer/schema digest mismatches need a reviewed current --recipe-dir; never reclassify historical execution.

Terminal summaries now use tabulate when stdout is a TTY. For agents, explicitly add `--json` to supported diagnostic, instance, profile/check, recipe/job execution and utility commands; non-TTY output retains existing contracts. Dump/raw results/artifacts/exports remain structured. Check-access retains its existing default table. Read [the command-specific output policy](../../docs/cli.md#terminal-tables-and-json); flags change presentation only, not authorization or saved-job inputs.

Human `observation result` displays the actual inventory collection user instead of identity quality; missing or uncertain evidence displays unknown. Never infer the collector from SSH login or a selected intermediate account. TTY lists omit the long identity-warnings column. Select `--json` or --detail/--raw for preserved identity quality and full warnings; the index adds nullable collection_user without rewriting saved data. Read [collector evidence and human output](../../docs/cli.md#saved-result-collection-user).

After every OpsFeast release update, reread the installed release's current object schemas/data contracts, including hosts.yaml, before resuming work, regardless of diffs or earlier reading. Follow the [mandatory release reading list](../../docs/skill-updates.md#required-schema-reread-after-a-release-update). No reading receipt or completion verification is required.

For the public Python package, installation identity, profile/hosts snapshots, scoped sessions and Recipe su/sudo, read [opsfeast-core](../opsfeast-core/SKILL.md) and its [API guide](../../docs/core-api.md). New python-recipe 0.1.0 entrypoints receive execute(recipe); legacy python-session Session/context interfaces remain unchanged.

Start with the [central skill index](../README.md). Keep newly authored Feast-specific skills in the selected management root's `skills/`; check task-relevant source/loaded copies and agree with the user on any naming, version, instruction or loader conflict before the affected action. Follow [storage and conflict resolution](../../docs/agent-guidance.md#skill-storage-and-conflict-resolution).

Read the repository AGENTS.md, [CLI reference](../../docs/cli.md#retained-observations-and-exchange) and [canonical workflow and capability contract](../../docs/result-data.md). Use the [recipe skill](../opsfeast-recipes/SKILL.md) for authorized execution. This skill and its linked guides/schemas must be distributed together; automatic skill loading is not required.

General recipes without namespace/declarations remain raw-only. In namespace-enabled profiles, general raw with a retention snapshot supports retention ingest; old general raw needs an explicit descriptor override. The legacy observation_store inventory recovery/exchange format does not ingest general results. See [general results](../../docs/recipe-execution.md#results-failure-states-and-storage).

## Prefer existing OpsFeast capabilities

This workflow serves DevOps users and their agents, including specialized recipe authors. OpsFeast product developers must provide broad, complete and stable building blocks to reduce user-side development; see [the distinct roles and shared principle](../../docs/vision.md#distinguish-product-developers-from-devops-users). For both roles, use reviewed programs for routine repetition and reserve AI for new needs, judgment, changes and exceptions.

Before writing operational code, consult the [tool and Python module capability map](../../docs/agent-capabilities.md). Discover a suitable existing recipe/CLI workflow first; reuse documented modules for appropriate Python composition after checking current signatures and prerequisites. Implement only missing task logic and explain a concrete gap when an existing capability cannot fit. Preserve workflow validation, enabled controls, authorization and failure evidence; do not infer execution permission from availability.

Use the existing retention adapter, export/validate/combine interfaces and JSON/CSV surfaces before creating storage or exchange code. For in-process analysis reuse `observation_store.export`, `validate_exchange` and `combine`; for saved raw results/artifacts reuse `recipe_reports` lookups. Author only recipient-specific queries/transforms/rendering not covered by existing contracts; do not read host credentials for offline data processing.

Inventory raw result filenames use the UTC started_at second plus UUID (`YYYYMMDDTHHMMSSZ-inventory-system-UUID.json`). Preserve older unprefixed files; reuse observation result or recipe_reports results/show_result rather than assuming one filename prefix. Name order is start-second order only; same-second UUID ordering is arbitrary. Use stored full-precision times for interpretation and retention/exchange, and the returned result_path/result_id for lookup. See [the result reference](../../docs/cli.md#compact-execution-summaries).

## Inventory access and result capability 0.1.0

Read [the complete inventory access/results guide](../../docs/inventory-access.md) before selecting accounts, testing access, running inventory, authoring collectors or interpreting/exporting new values. It documents exact interfaces, settings, source selection, dependencies, authorization, failure/skip/fallback states, units, scope and verification limits.

- Use check-access for selected hosts.yaml login/root validation plus independent su to every other declared user and sudo as that actor unless its sudo is Boolean false. Missing su credentials are skipped and unverified; su failure prevents that actor's sudo. Inventory acquires its own bounded collection actor; use check-access for separate account diagnostics. Both require target/privilege authorization. Read the inventory job guide for current commands.
- Inventory selects at most the login account and the first other users account with sudo true/omitted, preserving YAML order. An eligible root second candidate gets su root priority; otherwise login sudo precedes second-account su/sudo. Account sudo: false disables that account's sudo and excludes it as a second candidate. Read the [canonical selection and evidence rules](../../docs/inventory-access.md#inventory-account-selection). Sudo policy is Boolean-only: true/omission enables it, and quoted "false"/"true" are rejected. Canonical sudo-password selects by presence: null/empty mean empty password; exact "false" means account-password fallback. Other disabling representations are invalid; no retry with another credential. Prefer these canonical fields; preserve legacy vars credentials and do not rewrite private configuration.
- Collection uses the bounded per-host actor policy. Failed identity/restoration stops that host; other selected hosts continue. Use check-access independently for account diagnostics; no inventory --dryrun/--force flags remain.
- Pure results are inventory.system/hardware/storage/network/software/services with fixed nullable typed fields. Raw collection_process/observations/sources preserve execution evidence. Retention/exchange preserve inventory and minimal collection_scope, omit diagnostics, and keep original times/identity quality. Old records remain valid; update strict consumers before accepting new extension fields.
- For CSV use observation_store.py export --format csv with explicit filters; null becomes an empty cell, zero stays zero, empty lists remain []. JSON is the exchange contract. For SQL query the retained payload with json_extract; for reports reuse the updated offline feast/report/execution-summary or reviewed user recipes. A later run with another account is separate history, not automatic field merging.
- Extra queries have byte/item/command/shared time bounds and platform gaps. Root does not guarantee complete visibility. No new native SSH/sudo or all-platform collection evidence follows from synthetic tests. Do not install missing tools, probe arbitrary files or transmit exports without scope.

## Available capability catalog

| Capability | Interface/version | Availability and limits |
| --- | --- | --- |
| Automatic retained inventory | opsfeast.py inventory run / recipes run → declared inventory-job-observations 0.1.0; registered job normalizer | Raw job result 0.3.0, operational local/SSH success/partial/failure gaps; SQLite via Python standard library |
| Recovery | observation_store.py ingest FILE... | Explicit local raw files in their originating Feast; no host connection |
| Shareable export | observation_store.py export; --format csv for presentation | JSON exchange 0.1.0 or fixed CSV columns, recipe/host/time selection; JSON is the exchange contract, no transmission |
| Static exchange validation | observation_store.py validate FILE | Strict record/envelope checking; no database/profile required |
| Exchange combination | observation_store.py combine FILE... | Validated union and ID deduplication; conflicts fail; no host reconciliation |
| Saved-result lookup and artifact verification | opsfeast.py observation result; recipes results list/show; recipes artifact; recipe_reports module | Read saved raw/report evidence and verified paths; no new collection or transmission |
| Offline analysis/reporting | feast/report/execution-summary or reviewed python-report recipe | Reuse local report/artifact contracts and basic views; richer renderers and recipient stores are user-selected, no bundled stage-4 database importer |

Check the selected interpreter, available tool files and chosen profile/root first. Setup does not authorize collection or sudo. Reading/exporting existing data does not authorize sending it to others. Do not read hosts.yaml credentials merely to process retained results. A missing retained database is not a successful empty inventory; propose ingestion of specifically identified local results or authorized collection as appropriate.

## Follow the four-stage workflow

1. Explain that raw execution evidence, retained observations, exchange data and analysis storage have independent contracts. Read the relevant result/retained/exchange schemas, not thousands of raw files, to choose a workflow.
2. After authorized recipe execution, inspect collection status **and** retention receipt. Runner automatically attempts stage 1 → 2. Failed/skipped/unsupported/mock results are excluded; partial retains null states. A zero exit requires complete collection and no retention failure. Source-disabled/host-disabled paths may have no report.
3. If retention failed, identify the raw result_path and retry `python -B tools/observation_store.py ingest /absolute/raw.json --profile NAME`. Explain that replay performs no remote work. Inspect stored/already_stored/skipped results and database errors; do not silently change raw files, delete the database or re-run remote operations. Backup/recovery requires its own concrete scope.
4. For sharing, determine the intended recipe, local hosts, completion-time interval and destination from the user's request. Use export with explicit filters where appropriate; absence of filters exports all retained data. Explain that device IDs and hostnames may be included. Export to a new reviewed file, validate it, confirm record count/selection and inspect for unexpected fields. Sending remains separately authorized; there is no transmission tool in this capability.
5. For A/B data, validate each received exchange before combining. Use combine to remove identical observation IDs and reject conflicting content. Preserve all different observations; equal host keys do not authorize collapsing history. Do not ingest foreign raw data as local observations.
6. For recipient analysis, inspect the exchange contract and choose the user's requested store/tool. Preserve IDs, timezones, statuses and identity quality. A missing OpsFeast importer does not block a feasible user-authorized script; report missing dependencies and test transformations with synthetic data. Do not invent a bundled import command.

## Handle identity honestly

Host means OS installation: reinstalling/changing the OS is a different host, even on the same equipment. Rotate user-assigned identity_key after reinstall/replacement; inability to detect a preserved native identifier or fallback continuity is a limitation, not an exception to this definition. IP/hostname are mutable; hardware serial/UUID links equipment and cannot detect reinstall. Linux uses an application-specific machine-id HMAC digest as a candidate, with clone/reinstall caveats. FreeBSD/macOS/ESXi currently use fallback installation identity even if hardware probes succeed. Inspect raw identity.evidence only when investigating a concrete identity problem, and keep raw execution details local.

Fallback keys namespace local host_id by source Feast UUID. They permit local history but cannot prove continuity after target replacement or cross-source equality. Read/relay identity_warning and give a concrete remedy according to probe state. Inventory identity probes use the same verified actor as collection. Account sudo is attempted by default unless Boolean false; legacy identity_sudo no longer selects collection privilege. Do not promise elevation resolves missing OS-identity contracts. No target installation marker is written.

Matching machine-derived keys are evidence, not uniqueness proof. Compare device evidence for contradictions and preserve unresolved conflicts. Do not auto-merge fallback identities, rename keys, assign all old observations to newly discovered identities, or equate lack of a new record with a host disappearing. Reviewed historical aliases and organization-wide asset mapping are not implemented.

## Maintenance and extension

Contract versions and database physical version are distinct. Never mutate schema ad hoc. New recipes need a trusted adapter, versioned retained/transfer contracts, failure and partial rules, tests and discoverable recipe capability references. No arbitrary third-party adapter is executed by ingest/validate/combine. Real sudo/SSH/ESXi support remains unverified beyond documented interfaces and synthetic tests. Preserve human records, source databases and unrelated files; retention deletion/transport/authentication remain separate operations.

Host identity_key, label and description are now supported. An explicit identity_key takes precedence and is shared across Feasts as user-assigned identity; change it after OS reinstall/replacement and coordinate its namespace. label/description are captured human text, never identity keys, and are preserved through retention/exchange. See [the canonical host configuration](../../docs/hosts-yaml.md#explicit-host-identity-and-human-readable-metadata) and [identity/metadata rules](../../docs/result-data.md#explicit-identity-and-display-metadata). MAC is not an automatic key.

## Inspect long result IDs vertically

Reuse `python -B tools/opsfeast.py observation result --detail --host HOST --root ROOT`
for a filtered saved-result index with one field: value per line, then
`python -B tools/opsfeast.py observation result RESULT_ID --detail --root ROOT` for one
complete raw result. This avoids wide filename tables without reconnecting. Nested
object fields use dotted names, arrays remain JSON and controls are escaped.
Explicit --json returns the unchanged index/raw data contract; human detail stays
vertical even through pipes. Empty indexes, invalid files, unsafe/missing IDs and
option conflicts retain explicit outcomes. Use [the canonical detail reference](../../docs/cli.md#vertical-result-details)
for syntax and verification limits. Result files and globally resolved IDs are unchanged; the old host CLI forms are removed;
no remote authorization is required or expanded by these read-only commands.

## Select saved results by short ID

Human `observation result --host HOST` displays short IDs; pass a displayed ID to
`observation result SHORT_ID --raw` or `observation result SHORT_ID --detail` using the same
--root/--profile. Offline-report artifact lookup accepts report IDs from recipes results list. For automation use --json:
index records/errors add short_id and preserve full result_id; --raw JSON and saved
files are unchanged. Prefer complete result_id for durable stored references.
Do not derive aliases by truncating filenames. Reuse the checked resolver: the alias
is a SHA-256 path prefix, at least eight lowercase hexadecimal characters, extended
for uniqueness across the entire root before filtering. Unknown/ambiguous prefixes
and unsafe paths fail explicitly. Old files need no migration/rewrite or host access.
Read [the canonical short-ID workflow and lifecycle](../../docs/cli.md#short-result-ids)
for copying/renaming, collision boundaries and synthetic verification evidence.

## Interpret human local timestamps

Human CLI tables/vertical details, HTML and TUI Details display OS-local time to seconds
(YYYY-MM-DD HH:MM:SS). Reuse these views rather than rewriting saved data. feast/report/execution-summary
0.1.2 HTML uses controller local time at generation; its portable implementation needs
no checkout display-module import. --json, observation result --raw, Original output, JSON/CSV
exports and saved data preserve original precision/offsets for analysis and hashing.
Missing/unzoned instants do not acquire an invented timezone. Read [the canonical display
policy and synthetic verification](../../docs/cli.md#human-time-display-policy) before
comparing display strings, interpreting DST or authoring another human report.

Current inventory records prioritize readability: records/SUMMARY.md indexes records/current-<title>.md, with host icons, topic-grouped values, complete name-sorted packages/services, Mermaid definitions and only nonempty Attention. Uncollected fields/sections and single cumulative I/O counters are omitted; zero/false/observed empty lists remain distinct. Full yearly reports preserve detailed sample/unit/source/time/state and collection metadata. Follow the source-report links and read structured retention instead of treating an omitted field as absence or health. See [current/report semantics](../../docs/host-vault.md#recipe-retention-and-markdown).

Current selection groups each host by origin namespace, recipe-source qualifier (the prefix before a colon, or the unqualified source) and stable recipe ID, then selects the whole record with the greatest (observed_at, record_id). Recipe-directory moves within that source therefore keep one current page without aliases or rewriting historical references. Partial results remain partial. Distinct sources, origin namespaces or recipe IDs remain independent; a shared output title still fails publication explicitly rather than silently replacing another dataset. All historical reports remain available.

Vault Contents links use Obsidian-native heading fragments: `[System](#System)` and `[Collection metadata](#Collection%20metadata)`. Heading case is preserved and spaces/non-ASCII text are URL-encoded; arbitrary HTML anchor IDs are not used. Repeated headings are given unique readable titles (for example Services details) so each link reaches one section. In Obsidian Reading view, click a Contents link; in Live Preview, use the normal follow-link gesture (Cmd-click on macOS or Ctrl-click on Windows/Linux). Other Markdown readers can use different heading-fragment conventions; this is not a universal reader-compatibility guarantee. Rebuild regenerates current and historical observation pages plus the records index from retention, without recollection. See [Obsidian internal links](https://obsidian.md/help/links).

## Read original inventory output

New inventory-job-observations data.probes includes command, stdout, stderr and explicit truncation flags. Use profile.retention.query/show or retention show RECORD_ID --profile NAME --json; inspect stream availability and source/sample times. Each stream is bounded to 262144 UTF-8 bytes. Empty strings are observed empty output; absent/null streams are unrecorded/unavailable. Current Vault records show default-closed escaped code blocks from the exact source records, including mixed-age property dependencies. Rebuild does not recollect or recover missing old output. This is inventory probe evidence, not a general connection/authentication transcript or automatic behavior for custom recipes. Reuse the [collector contract](../../docs/inventory-jobs.md) and [presentation](../../docs/host-vault.md#original-command-output) when extending consumers. The recipe owns acquisition/parsing; retention preserves validated evidence and structured samples.

## Recover batch results after terminal output scrolls away

Use `python -B tools/opsfeast.py observation --profile NAME` to list explicit batches newest first. Use `observation latest --status failed partial --profile NAME` or a fixed full/unique-prefix Observation ID to show host/collection identity/result/Result ID. --status alone implies latest and always filters displayed host results, including retention/content failures; it never searches older batches for failed hosts. latest includes running/scheduled batches, so check displayed ID/time/recipe/selectors. Whole-batch counts/outcome remain visible after filtering; storage/publication failures remain separate warnings. Raw links require an exact batch/host match; absent/deleted/ambiguous links remain a dash. Follow Result IDs with observation result. This read does not initialize, collect or write; use --json for view 0.2.0, and Core retention.runs/run for full data. Reuse checkout observation_cli.query/render when composing a viewer. See [canonical CLI rules](../../docs/cli.md#revisit-an-observation-batch) and [view schema](../../schemas/observation-view.schema.json).

## Read execution-batch evidence

Use `python -B tools/opsfeast.py inventory runs list --profile NAME --json`, then `inventory runs show RUN_UUID --profile NAME --json`, or Core/report `profile.retention.runs()/run(run_id)` and `context.retention.runs()/run(run_id)`. See [explicit run contract/lifecycle](../../docs/observation-runs.md) and [schema](../../schemas/observation-run.schema.json). These are read-only; do not query private SQLite tables or group observations by nearby timestamps. Query/show select individual retained records; run IDs require run(), including retention.run.updated consumer events.

Preserve actual selected hosts/icons, major jobs, skipped/preflight-failed targets, retention states, source/baseline IDs and stored policy/findings. Completed collection snapshots are immutable; optional selection preserves original invocation selectors and execution joins the actual command success/failure receipt. Absent old metadata stays unknown; never derive command success from collection status. Publication-failure receipts survive later rebuilds. Generated host/SUMMARY.md is the navigation entrypoint; README.md remains preserved human notes. Later settings/new observations affect current pages only. A running/pending batch can reflect interrupted persistence, and success with all targets skipped is not successful collection. A failed source record link cannot be filled from another observation. No automatic batch backfill, resume/reconciliation, pruning or import is supplied. Rebuild regenerates owned pages without modifying retention/run data or reconnecting. Read [Vault current/report/batch separation](../../docs/host-vault.md) before interpreting omissions or authoring a content consumer.

For a failed/partial saved result, prefer `python -B tools/opsfeast.py observation result RESULT_ID --profile NAME` before --detail/--raw. Use the completion-table ID and the original profile/root. This read-only diagnosis shows execution/receipt errors and relevant failed-probe excerpts; successful output and arbitrary data are omitted. --limit defaults 5 (1–50); --json returns projection 0.1.0 with explicit clipped/omitted counts. Read success returns 0 independently of collection outcome. Missing key/message/source evidence remains unknown, not an inferred root cause. See [diagnosis syntax and evidence rules](../../docs/cli.md#diagnose-a-saved-failure); reuse checkout result_diagnostics.diagnose/format_diagnosis when composing a viewer. No retry, collection or mutation is implied.

## Host results under observation

Use `opsfeast.py observation result [RESULT_ID]` for host history/diagnosis, `observation result RESULT_ID --detail` for full vertical evidence, and `--raw` for the original complete JSON. No ID lists host history with --host/--recipe-id/--status filters; --json returns structured index/diagnosis (selected --detail returns complete JSON). Use the original root/profile; successful reads return 0 independently of saved failure. Explicit --html exports a new index or selected --detail file without overwriting. These commands perform no collection or retry. `recipes results` is now offline-report-only; old host forms and --host are removed. Files and Result IDs remain unchanged. See [canonical modes, failures and verification limits](../../docs/cli.md#host-result-history-and-modes).

## Database replication observations

For [database/mysql/check/replication](../../recipes/database/mysql/check/replication/README.md), read the registered [mysql-replication 0.1.0 schema](../../recipes/database/mysql/check/replication/retention.schema.json), then use `opsfeast.py retention list --profile NAME --recipe database/mysql/check/replication --host HOST --json` or profile.retention.query/show. Data lives in instances with independent timestamps, server identities, channels, saved lag/source findings and sanitized probes. It is a general structured recipe dataset, not inventory exchange input; do not send it to inventory-only ingest/parsers. Credentials and arbitrary database error/SQL-row text are excluded. Null lag, unknown cleanup and not_configured are not healthy/zero. Source verification is explicitly not performed. Vault current/full pages consume the same retained data; rebuild does not connect or reevaluate saved policy. Sharing/export never authorizes transmission. Use the [exploration workflow](../opsfeast-recipes/references/exploration-to-recipe.md) when turning a new question into a complete recipe/config/retention/consumer delivery.

## Distinguish service accounts from OS collection accounts

Completion and compact observation views now share [role-aware identity display](../../docs/cli.md#role-aware-collection-identity).
For MySQL replication, DB (one instance) or DB INSTANCE (multiple instances) labels the recorded CURRENT_USER() account;
SSH labels the successful final-hop login when no observed OS actor is available.
Neither supplies a missing effective UID. View 0.2.0 adds identity_evidence while
collection_identity and result-index collection_user retain OS-only semantics.
Old raw results are interpreted read-only; missing raw evidence stays unknown.
Use the original observation ID for comparison and do not reconnect merely to fill
identity columns. Service/hardware identity_quality meanings are not interchanged.

## Replication health is the primary reading cue

Read [the Vault replication presentation policy](../../docs/host-vault.md#replication-status-must-be-visible-first).
Current pages place a visible status before Contents, with instance counts and
separate status/findings per instance/channel. Symbols plus HEALTHY/UNHEALTHY/
UNKNOWN/NOT CONFIGURED words work without color; Obsidian callouts highlight danger.
Summary is based on saved findings, not live checks or recomputed delay policy.
Unknown cleanup/partial evidence cannot establish healthy replication. Use existing
retention readers and authorized vault rebuild rather than reconnecting or editing
owned Markdown by hand; raw/retention and human notes must remain unchanged.

Replication completion and observation tables use recorded health findings rather
than PASS. See [health labels and failure semantics](../../docs/cli.md#replication-completion-health). Preserve the collection status, exit code and
retention/content failure evidence; UNKNOWN is not healthy.

## Batch consumers and recipe finalization

For a current-state publisher, reuse the [explicit batch consumer interface](../../docs/retention-consumers.md#batch-delivery-for-current-state-publishers)
rather than adding a recipe/runner-specific publication branch. Declare delivery:
batch and implement execute_batch(context), reading context.events and the shared
retention facade. Event mode keeps execute(context). Both modes retain per-event
attempts, acknowledgements and at-least-once retry; failures never become success.
Builtin Vault uses batch delivery. Do not delete skipped-host history, bypass locks
or alter timeout merely to speed completion. Recipe TTY/--verbose stderr reports
finalization stages and total seconds; --quiet suppresses it. Per-host completed
messages precede that work. Two final dispatches preserve collection and command
outcome publication; they are not one rebuild per selected host. Inspect consumers
and delivery receipts for failures/backlog, without rerunning host operations.


## Backup observations and service effects

For `backup-files-check` 0.1.0 read [backup checks](../../docs/backup-file-checks.md), its [schema](../../schemas/backup-files-check.schema.json) and [consumer policy](../../consumers/backup-check/README.md). Preserve saved date/zone/threshold, actor, scan completeness, nullable presence and full findings. Expiry is strictly greater than the filename-date threshold; zero-length presence is valid. Partial file lists are lower bounds. Use retention query/show/export instead of parsing Vault or issuing new scans.

Read [services](../../docs/services.md) before handling notification/todo data. It is separate authoritative storage under services/, with [object](../../schemas/service-object.schema.json) and [configuration](../../schemas/services.schema.json) contracts 0.1.0. Consumer `context.services` restricts effects to permitted live evidence IDs; historical ingest/replay and older events cannot create current objects. Do not bypass the facade or reinterpret an old observation as current. Retention, policy, projection and provider receipts are distinct. Generated Services Markdown is a projection; update objects with current revision and actor through the platform API/CLI.


## Independent observation and retention transfers

Read [portable data contracts](../../docs/portable-contracts.md), [unit/manifest schemas and workflow](../../docs/portability.md). Use profile.transfer or `opsfeast.py transfer`: list/show/export, import-plan/import, archive-plan/archive/resume and receipts. Observation raw evidence and retained structured data are independent selectable units; do not require producer code merely to read imported data. Repeated --id/--kind/--host and exact --recipe select scope. Merge deduplicates; replace changes only included conflicting identities, preserving unrelated data and original origin. Read the current plan/digest before mutation. Imported retention appears through the Core retention reader with qualified host IDs; use transfer show for complete foreign raw evidence, schema, context and attachments.

Archive is verified external copy followed by selected source removal, SQLite compaction and data-only view repair. Days use an exclusive UTC source-time cutoff; archive-plan persists fixed membership. Archive apply accepts that plan, not a fresh selection. Review protected operation evidence/shared attachments and reported bytes/compaction separately. Preserve archive receipts, batch/audit/service links and human notes. Resume interrupted cleanup only after checking the package. Data import/replacement has before-image recovery; use import-recovery-plan/import-recover instead of manual SQL. Imports and archive repair never execute custom consumers/adapters or emit current incidents. No compatibility migration, network transfer, automated archival schedule or recovery-package cleanup is supplied.


## Interpret assessments and execution actors

Read [saved assessment/account contracts](../../docs/recipe-results-and-accounts.md) when interpreting raw, retained or batch evidence. Prefer the exact saved verified actual actor; keep login identity distinct. Preserve optional assessment and execution_identity through export/import. Recipe labels/severity do not override fixed failure/partial states or authorize current incidents from historical data.

Read [disks-raid 0.4.0](../../recipes/system/storage/inventory/disks-raid/README.md) through retention CLI/Core readers. policy contains expected_disks by semantic purpose, boot_policy and independent expected_raids; no FQDD is a count-settings key. disk_groups are Data/Boot/Unknown physical inventory only, with expected/observed/total/completeness/count state, physical IDs and observed controller references. Physical rows keep role, usage, tray/address, state/capacity and source-supported health. Spare/unconfigured/standalone disks remain counted even without a VD. Virtual rows and MD arrays have separate identity/count/health/level/capacity evidence; do not infer RAID membership from a physical Online state.

A complete physical total can stay known while role assignment is unavailable; role count_status is then UNVERIFIED. A failed RAID query does not erase known physical inventory/health. LSU provides only member-location lower bounds, never a complete installed-disk total. Preserve unknown states, exact vendor units, original sample times and saved policies/findings through export/replay. Earlier observations retain their own schema/scope/assessment; recollect for 0.4.0 instead of migrating/reinterpreting historical data. Sharing does not authorize transmission.

## Reference addresses versus historical samples

For the last successfully saved host IP list, use `opsfeast.py hosts list --profile
NAME --json`, `hosts show HOST --profile NAME --json` or Core
`profile.hosts.reference_ips(HOST_ID)`. These read a small profile-local reference
rather than raw files/SQL/history, do not connect and never change SSH settings.
Failed collection preserves old reference values/time. This differs intentionally
from latest-attempt inventory gaps. For historical/quality analysis use retention
query/show; replay/import/deletion/Vault rebuild do not update reference metadata.
See [contract, source/namespace scope and verification limits](../../docs/host-reference-ips.md).

## Profiling retained host evidence

Use [profiling 0.1.0](../../docs/profiling.md) for a read-only eight-domain coverage
view: `opsfeast.py profiling show --profile NAME --host HOST --json`, or
`opsfeast.profiling.inspect_host(profile, host_id)`. Follow `next_offset` for
properties and use retention show for full values: previews cap 20 samples and
2,000 characters per value. Original namespace/reference/definition boundaries
and newer failed attempts stay explicit. Complete enumeration is not freshness or
health. The supported inventory and specialized contract versions are listed below;
diagnose raw-only failures through saved results. The Web host 系統全貌 tab
groups latest retained observations by saved recipe path and displays saved
data directly. Both reads operate locally.

## Specialized profiling evidence

Profiling now integrates disks-raid 0.4.0, mysql-replication 0.1.0,
linux-local-accounts 0.1.0 and linux-process-snapshot 0.1.0, alongside inventory jobs.
Use the profiling CLI or Python coverage view. Latest specialized attempts are scoped
to namespace/Host ID/exact reference/definition digest; MySQL preserves instance
labels. Unknown/not-applicable empty storage arrays are not complete enumeration;
query completeness is independent of health. Current read projections are labeled
separately from saved producer field definitions. Values/previews retain original
times and record IDs; follow retention show for full data. Raw-only failures cannot
invalidate old retention automatically; inspect recipe results too. No producer
code is imported during these reads. See [provider semantics](../../docs/profiling.md).


## Policy evidence and source basis

The [policy profiling guide](../../docs/linux-policy-profiling.md) adds five
portable 0.1.0 contracts: linux-ssh-policy, linux-sudo-policy, linux-firewall-policy,
linux-time-sync, linux-logging-config. Same profiling CLI/Python interfaces;
opening views never collects. Samples can have configured/effective/runtime/context
basis; evidence includes source scope and safe argv/timing/exit/termination metadata,
never raw streams. Preserve this basis rather than interpreting all values as
currently effective settings. Defaults/arguments/unsupported configs may be omitted;
complete applies only to the declared projection. Use original source times and
retention show for full data, recipe results for outer raw-only failure. A time
report saying unsynchronized or a policy query marked partial is not an execution
failure to hide, nor authorization to repair or retry under another account.

## Web menu execution receipts

The [recipe menu](../../docs/web-recipe-menu.md) now starts explicitly confirmed
selections through the existing runner. Its installation-data recipe-runs records
are progress/confirmation/receipt evidence, not a second retention store or a new
observation schema. Read the returned raw result ID and retention/content receipts
through existing result-data interfaces; do not infer successful retention from
worker exit alone. Interrupted/stopped workers leave remote cleanup unknown and
must never be replayed merely by opening history.

## Report artifact viewing and integrity

Use [Web artifact readers](../../docs/web-recipe-menu.md#view-and-download-report-artifacts)
or checkout opsfeast.report_view.list_reports/show_report/read_artifact. Readers
reuse recipe_reports' saved result/declaration/path/hash checks, bound files to
16 MiB and verify the exact bytes served. Metadata presence does not prove current
integrity. Missing/changed/symlink/oversize files remain explicit failures; do not
regenerate them silently. HTML preview is static/opaque-sandboxed, Markdown/JSON
and SVG are inert text, original downloads are attachments. No retention write,
consumer dispatch or host connection is part of viewing.


## Recipe-specific retained history

The [recipe page](../../docs/web-recipe-menu.md#recipe-pages-defaults-categories-and-user-meals) distinguishes collection declarations, actual historical records, recent raw attempts and report artifacts. Use recipe-detail/record with the exact Profile/reference/record ID; full reads are bounded to 16 MiB. Preserve dataset completeness and source time; unavailable is not empty. Viewing never collects again.


## Independent inventory records and checkpoints

New [routine inventory retention](../../docs/recipe-routines.md#durable-evidence-and-consumers) is per child recipe, preserving field IDs, sample times, actors/permissions, meal/capture IDs, policy and cleanup. Query exact child references or use the Overview latest view; never relabel historical records. Meal receipts link children; incomplete routine_checkpoints remain raw evidence and cannot be ingested as completed observations. Use public readers; no view, rebuild or interrupted-run diagnosis authorizes recollection.

## Inventory child consumers and reports

Use [the inventory dependency map](../../docs/inventory-consumers.md) for current
child references, exact report filters, subscription/read-filter updates and
unchanged historical ownership. Vault already subscribes to all observations;
backup-check has no inventory dependency. Retention-summary keeps exact filters;
execution-summary 0.1.3 preserves child/meal outcomes and routine/connection evidence.
Saved-result collection_user is unknown for mixed/unverified routine actors. Existing
Overview-only filters are not aliases for children; private configuration and
historical records are never rewritten automatically. These read/presentation
interfaces require no host access; explicit report, dispatch or rebuild writes
need the human's corresponding scope.

The [Web execution page](../../docs/web-recipe-menu.md#execution-page-and-return-navigation) identifies incomplete tasks and lazily reads saved result diagnosis for exact missing properties/reasons inside task cards. Reuse GET `/api/v1/results/diagnosis` with exact Profile and result ID; missing evidence remains explicit. The shared progress area is grouped bounded runner output, not another authoritative chronological stream. Recipes → Execution history reads installation-owned run records without retrying or collecting.

## Host-note document bundles

For a host report with images/scripts/data, use [document bundles 0.1.0](../../docs/host-note-attachments.md). Read `host_notes.inspect` to select exact Profile/host/note UUID, then reuse checkout `opsfeast.note_bundles.inspect/read_file/export` instead of filesystem guesses; retrieve necessary files after reading summaries. Attachment titles/entry names join note search, not package full text. Report evidence age and missing/digest-failed content. Reviewed local writes use `create(..., source=reviewed_directory_or_zip, entry="index.md", expected_revision=..., title=...)` or the documented JSON module CLI; human-authorized saves do not grant execution. Preserve the note index and `.host-note-attachments/` together; reread conflicts/uncertain writes and report cleanup receipts without automatic retries/garbage collection. Web supports safe Markdown images and explicit opaque-sandbox HTML/three.js; external CDN/API and workers are unsupported. The canonical guide owns versions, dependencies, byte limits, API examples and browser verification scope.

## OS package security evidence

For [Operational Health 0.1.0](../../recipes/feast/report/operational-health/README.md), use
`python -B tools/opsfeast.py recipes run feast/report/operational-health --profile main --json`
or open `/sarif`. This writes new reports for retained MySQL replication, disk/RAID,
filesystem and resource observations without connecting. Use `--vars-file selection.json`
for hosts, groups, recipes, record_ids, as_of and attention. Inspect gaps and incomplete
runs separately from violations. Keep original evidence private and never refresh it
on report-only authorization.

For [Rule, Evaluation and Finding 0.1.0](../../docs/findings.md), use `from opsfeast import findings, sarif`, `findings.validate(document)` and `sarif.render(document)`. For saved Findings use `python -B -m opsfeast.sarif --input package-security.findings.json --output review.sarif` with a new output path. Exit 0 reports run, finding and incomplete counts. Invalid input or I/O exits 1 with sanitized JSON stderr. Preserve unknown and error coverage, report evidence gaps and keep data local. Only Package Security currently supplies this bundled artifact.

For [SARIF 2.1.0](../../docs/os-package-security.md#sarif-210), use the saved attachment or convert an existing 0.3.0 report offline with `python -B -m opsfeast.package_security sarif --input package-security.json --output package-security.sarif`. Web offers `/sarif` for files up to 16 MiB. Use a new output path, report incomplete coverage and preserve the source JSON. Do not rerun collection or publish data for a conversion request.

Read [OS package security 0.3.0](../../docs/os-package-security.md) for the new portable inventory shape, immutable vendor snapshots and report artifacts. Prefer explicit raw `os-package-inventory` results plus `vendor-advisories` inputs to `feast/report/package-security`. Do not reinterpret old basic software properties, arbitrary retention envelopes or inferred latest observations. Check collection/retention receipts independently, preserve hashes/source times and final unknown reasons, and distinguish affected findings from report-generation success. Offline reanalysis never authorizes recollection, feed download or patching.

## Full Profile backups versus retained-data transfer

[Profile backup 0.1.0](../../docs/profile-management.md) copies private configuration, notes/attachments, observations, retained data and generated content together. It is different from portable observation/recipe transfer and may contain host credentials. Reuse `opsfeast.profile_transfer` and the documented authenticated Web endpoints, not a new tar/SQL script. Imported history remains history; no consumer/host actions are replayed. External dependencies are not bundled. Recoverable Profile deletion does not permanently purge data. Daily Web reads follow the default Profile; explicit agent reads remain scoped.

## Package security workflow evidence

[Workflow 0.1.0](../../docs/package-security-meal.md) produces portable `os-package-security-run` data with full `package_snapshot`, per-stage receipts and saved report IDs. CLI `data_is_summary: true` means `data` is intentionally bounded, not a truncated inventory; read the saved raw/retained data for package rows. `reports` references normal saved artifacts, whose source digests bind exact inventory and advisory snapshots. Acquisition gaps keep assessment incomplete, and independent content delivery failure does not erase successful collection/report evidence. Reanalysis alone never authorizes host/network acquisition.

For collector 0.2.0 platform prerequisites, fixed native commands, `platform_details`,
`package_kind`, `packages_complete` and version limits, read [OS package platform support](../../docs/os-package-platforms.md).
Reuse the collector for ESXi VIB/component metadata, FreeBSD base/kernel patch identity
and Proxmox VE product identification; missing commands remain explicit gaps. Older
0.1.0 inventory inputs must be recollected for the current report; do not rewrite
or delete old evidence. Inventory remains 0.2.0; report/run service 0.3.0 also provides native vendor advisory adapters.


For native vendor acquisition/assessment, read [vendor security 0.3.0](../../docs/native-vendor-security.md).
Reuse `opsfeast.package_security.advisories.fetch/import_local/load` and
`analysis.assess`, or prefer the existing host-selected meal. FreeBSD uses
VuXML pkg ordering plus separate installed/running kernel and userland targets;
Proxmox uses staff PSAs and confirmed package/product branches; ESXi uses the
official paginated read-only search API and same-update build matrices.
`vendor_advisory_urls` is an optional official-source override in the meal;
missing/failed/unparsed/ambiguous/stale evidence stays unknown. Inspect stage,
retention and linked report receipts. No host execution or remediation follows
from source inspection, download or offline reporting.

For [Recipe activity names](../../docs/web-workspace.md#recipe-activity-names), reuse the workspace logs API and
`opsfeast.recipe_activity` presentation helpers. Display saved picker/meal titles
with the exact recipe reference as secondary evidence. New Web runs snapshot
names; existing history is resolved read-only and never replayed or rewritten.

Activity summaries separate host completion, collection/advisory/report stages and
retention/downstream receipts. The list uses saved run metadata; selecting an entry
reads at most six incomplete-host result files and shows at most 20 incomplete hosts
with explicit omission counts. Missing raw evidence stays unknown. JSON remains in
the closed advanced disclosure. Reuse `recipe_activity.activity_summary` and the
existing workspace logs API; reads never reconnect, retry or rewrite observations.
Web date/time rendering uses the shared `formatDateTime`/`formatTime` helpers with
Asia/Taipei, seconds and the 00–23 hour cycle, including execution and Console views.

## Staged execution receipts and provenance

Use the [receipt contract](../../docs/staged-recipe-execution.md#post-collection-execution-receipts)
when reading saved staged inventory or single-host operations. The raw
`execution_receipt` 0.1.0 contains execution ID/status/river separately from observed
data. Invocation responses also project those receipt values at the top level.
Reuse `retention_replay.raw_digest` rather than hashing the whole JSON: receipt
finalization must preserve provenance and replay identity. Existing top-level
workflow evidence still contributes to its original digest; do not remove it,
rewrite history or rerun a host operation to obtain a receipt.

*Last modified: 2026-12-29 09:31:07*
