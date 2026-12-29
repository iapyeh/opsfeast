---
name: opsfeast-hosts
description: Maintain OpsFeast hosts.yaml and profiles, initialize host platform facts, and diagnose connections or configured su/sudo access when requested. Use for host-specific questions and evidence lookup, host configuration, Python configuration loading and diagnostics; recipe authoring belongs to opsfeast-recipes.
---

For a [single saved setting](../../docs/web-hosts.md#test-a-saved-host-or-account),
direct a signed-in administrator to `/hosts?host=web-01&view=settings`.
Use **測試連線** for login only or the declared account's su or sudo button.
Non-login sudo requires su first. Confirm the saved scope and review restoration
and cleanup. This replaces the latest Web check and cannot establish collection readiness.

For a human-run [connection and privilege check](../../docs/web-hosts.md#connection-and-privilege-checks),
open `/hosts?view=access`. Review enabled hosts, a group or an explicit list before
confirming login, su and sudo. The page shows the latest in-memory result and
eligible UID 0 paths. It never starts a check on open. A successful account
outside the collector's candidate set does not establish root readiness.
For authorized agent execution, use `python -B tools/opsfeast.py check-access --all --profile NAME --json --quiet`
or narrow the selector. Web 0.1.0 is for signed-in humans. Review cleanup and
unknown outcomes before repeating a check. Configuration review alone grants no connections.

For [single-file host transfer 0.1.0](../../docs/web-hosts.md#single-file-host-transfer-010), link the administrator to **主機與群組 → 匯入／匯出** on /hosts. Explain scope, conflict handling, backup and Secret conversion. Ask the human to review changes and enter credentials in Web. Never collect the file or password in chat.

For [Secrets management 0.1.0](../../docs/web-hosts.md#manage-host-secrets-010), link the human to `/hosts?view=secrets` on the running origin. Confirm the default Profile and explain per-action administrator verification. Let the human enter, reveal or copy passwords privately. Do not capture the dialog, inspect the clipboard or submit secrets through agent tools. Ask for the non-sensitive outcome only. On uncertain writes, check metadata before any repeat. A passing integrity check does not verify remote access.

For plaintext password conversion, direct the human administrator to **Hosts** → **將明文密碼轉為 Secret** → **預覽轉換**. Follow [host secret conversion 0.1.0](../../docs/web-hosts.md#host-secret-conversion-010). Review the Profile, key custody and scheduled consumers first. Confirm one source in Web, then preview again. Never retrieve passwords or submit conversion on the human’s behalf.

For normal first-use setup, follow [include and launch the Web workspace](../../docs/getting-started.md#include-and-launch-the-web-workspace). Include Web dependencies, persistent installation data, available/saved loopback port, startup, HTTP checks and long-lived process ownership in the concrete plan. Once that plan is approved, start Web with the selected interpreter, verify the actual ready URL, give the human a clickable address and keep the service running after the reply. Preserve existing identity/admin/Profile data; do not assume a fixed port or run host operations. Clone-only scope remains read-only setup planning; an explicit CLI-only/no-Web choice takes precedence. Missing process persistence is a blocker to explain, not permission to omit Web silently. Before handing off an installation without an administrator, require `/api/v1/setup` to report `agent_control_available: true`; HTTP 200 alone is insufficient. Immediately issue a private first-account Web link using the retained controller `admin.setup-form` and the approved first-use scope; do not ask for credentials in chat or wait for a copied prompt. The human fills credentials only in Web; check `/api/v1/setup` for completion without retrieving secrets. Link issue is not account completion. Preserve existing accounts; expired links require reissue, not reset. Follow the canonical private first-account form workflow in the administrator guide. If browser-only startup blocked onboarding, follow the copyable recovery instruction in the original chat, preserving data/port and reconciling active work before a restart.

For questions about a named host's condition, performance, incidents or remedies, first follow [answer host questions from accumulated evidence](../../docs/host-notes.md#answer-host-questions-from-accumulated-evidence): read host notes, saved observation results and relevant inventory/retention history before giving host-specific conclusions. Distinguish historical evidence, current facts and hypotheses; report missing or inaccessible records. Chat memory alone is not a query of OpsFeast records. Local reads do not authorize fresh collection or repairs. Use recorded facts to search relevant authoritative documentation (for example, FreeBSD guidance after identifying FreeBSD). If direct and indirect information remain insufficient, ask the user for the missing facts or propose an interactive Console inspection, reusing existing authorization within scope.

Use `opsfeast.py` as the public execution entrypoint: recipes run for reviewed operations/reports, inventory query/run for selective collection. The internal recipe_runner module owns shared execution/storage helpers and requires an explicit recipe. The standalone runner and snapshot inventory execution path are removed; inventory uses descriptor 0.3.0, inventory-jobs 0.1.0 and inventory-job-observations 0.1.0. See [the canonical execution guide](../../docs/recipe-execution.md).

## Exact-reference recipe policy

For agent-directed Console root work, [login-account sudo is the default](../../docs/console-agent.md#choose-the-actor-for-an-authorized-root-switch)
after the human authorizes root. An omitted sudo key permits this attempt; only
Boolean false disables it by configuration. Do not ask the human to choose the
account again or default to su root. Handle actual failures with their evidence,
without credential/account retries. This does not replace inventory's separately
documented automatic actor-selection contract.


For recipe-linked host notes, use structured `recipe_references` and `tags` with
[documented exact filters](../../docs/host-notes.md#relate-notes-to-recipes).
Before execution use `host-notes --profile NAME --host HOST list --recipe REF --include-general`.
Review general/unlabelled constraints too; tags narrow by AND and never authorize
execution. Preserve omitted metadata on updates; explicit `[]` clears it.


Before and after agent-led inventory, follow [execution experience](../opsfeast-recipes/references/execution-experience.md).
Read host notes and saved attempts before connecting; preserve source/actor/time,
review new lessons with the human, and use the existing revision-checked notes
service. Verified general methods should improve the reviewed recipe rather than
remaining private workarounds. No per-host automatic command cache is implemented.


For old Linux iproute2 rejecting `-j`, use bundled inventory 0.4.2's
[capability-specific text collector](../../recipes/system/inventory/overview/README.md#linux-iproute2-capabilities-042).
Read saved probe stderr before diagnosing missing IPs; unsupported command
options differ from permission failures and absent addresses. The fix does not
repair historical observations or authorize fresh collection. Partial terminal
summaries list exact incomplete properties; inspect the printed result ID locally.


For [proxy command changes](../../docs/web-hosts.md#ssh-proxy-commands), select the host that owns the proxy. Guide the human to **設定 → 連線設定 → 代理命令**. Opening the settings page displays the saved command automatically. Keep it private. The nearby **儲存主機設定** saves all pending host edits. The snapshot exposes `has_proxy_command`. Authorized CLI updates take `connection.proxy_command` as a nonblank string or null for removal. Check jump conflicts and the revision. Never echo command contents or connect on configuration authority.

If a host editor reports an expired session, direct the human to **重新登入（新分頁）**, then back to the original tab for an explicit retry. A page left open after a Web restart can still show the previous administrator label. Keep private values out of chat. Do not replay a save or run the proxy.

For real Web/CLI host creation, group autocomplete/updates and confirmed configuration deletion, use [host settings 0.3.0](../../docs/web-hosts.md). Reuse `opsfeast.host_settings.inspect/mutate` or its JSON CLI; require explicit profile/revision and deletion confirmation. For account declarations, `changes.users` normally adds/updates `{"sudo": BOOLEAN}` or removes an entry with null; preserve hidden credentials through the shared patch service. The snapshot lists only explicitly declared accounts, separately from `login_user`. The account patch never connects or accepts password values or recipe variables.
Preserve private source backups and fail on unsupported aliases.

For local password changes, direct the human to the host's
[account editor](../../docs/web-hosts.md#account-declarations-030) under **設定 → 已宣告帳號 → 編輯**.
Keep credentials private in Web. **密碼已儲存** confirms an independent write.
Closing or cancelling cannot undo it. **儲存變更** applies pending sudo or
password removal choices only. If refresh fails, reload before retrying.

For an explicitly authorized SSH key migration, confirm the operator has verified
key login. Inspect `has_password` and preserve the current sudo policy. For
example, with sudo disabled use `{"users":{"auditor":{"sudo":false,"forget_password":true}}}`
as update changes. See [account editing and cleanup](../../docs/web-hosts.md#account-declarations-030).
After account or host removal or import, check `secret_cleanup`. An
`unconfirmed` result means the configuration was saved but cleanup is uncertain.
Do not repeat the write or delete files or Keychain entries manually.

Before editing execution settings, read [recipe sources and policy](../../docs/recipe-sources.md). Use default/group/host recipes mappings keyed by exact filesystem references, with enabled/vars; bare PATH and bundle:PATH are the same bundle key, :PATH is profile-only, NAME:PATH is a registered source. Do not flatten paths or substitute descriptor IDs. Discover references with `python -B tools/opsfeast.py recipes list --profile NAME --json`. Mappings merge by leaf; lists replace, explicit false wins and the first resolved group wins overlapping leaves. Recipes default disabled; new init enables bundled inventory explicitly, preserving existing configs.

For bulk/group or scheduled execution, host, source and resolved recipe must all be enabled (plus schedule opt-in/due checks). Explicit recipe/inventory --host overrides those three gates for that target only; invalid references/vars/paths and disabled jump hosts still fail. This rule does not change host diagnostics or standalone Core connect. check validates all mapping references/basic declared inputs, including disabled/unused entries; business validation belongs to each recipe. Existing selection lists are not a bulk enabled opt-in. Changing execution enablement does not remove retention or hide current pages. Use [migration actions](../../docs/migration.md#recipe-policy-and-observation-runs) when updating existing workflows.


Human terminal tables automatically wrap headers and complete values to the current terminal cell width; narrow multi-column views become labeled records. Reuse the shared console_output.table helper for new checkout summaries. Use --json where supported for agent parsing; wrapped text is presentation, not a data contract. See [console output policy](../../docs/cli.md#terminal-tables-and-json) for width lookup, redirected output and limits.

Vault's primary-group path follows the first ordered resolved membership. After changing group order, full vault rebuild updates generated host pages and links; groups only updates membership links. Ungrouped/archived hosts use _ungrouped. Human notes stay at their existing paths and need deliberate relocation/linking; retention identity/storage never follows group moves. See [Vault layout](../../docs/host-vault.md#directory-and-ownership).

Top-level `opsfeast.py -h` groups setup/profiles, hosts/access, recipes/reports, retention/consumers and Vault for discovery. Reuse these task areas in any order; no extra command prefix or execution stage is introduced.

Use the selected CLI command's `--help` to first read its purpose, whether it reads/writes local data or connects/executes, and its examples; help itself requires no profile and performs no operations. Recipe/job subcommands have their own purpose text and complete usage prefixes. Continue with the [canonical CLI guide](../../docs/cli.md#read-what-a-command-does), current schemas and selected recipe/consumer guidance before execution. This help update changes descriptions, not authorization, invocation arguments, result formats or Python APIs.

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

# OpsFeast 主機設定維護

Host notes remain escaped plain text. The Web reader preserves line breaks, repeated spaces and indentation through shared CSS, wrapping long lines to fit the panel; do not convert note content to HTML or rewrite stored text to repair display. See [host notes](../../docs/host-notes.md).

For periodic inventory, use the [inventory job guide](../../docs/inventory-jobs.md). The separate profile-root inventory.yaml controls explicit scheduled-host enablement and job intervals; hosts.yaml still owns connections, source registrations and host enabled controls. `inventory configure` changes scheduling settings only; it does not connect or install cron. Configuration/schedule inspection does not authorize collection. Do not put inventory job intervals into undeclared hosts.yaml keys.


## Recipe retention and content applications

Read [retention contracts](../../docs/retention.md), [offline replay/protection](../../docs/retention-replay.md) and [vault ownership](../../docs/host-vault.md). Recipe creators define/produce retention; OpsFeast manages recipes/execution and data discovery/storage. User AI agents combine retention into Markdown, graphs or web content. Vault is the bundled content application, not the data contract.

1. Discover declared datasets with recipes list/show or inspect-recipe --json. Read field meanings, units, versions, limits and source-qualified references before selecting data; metadata is not execution evidence.
2. Query with `retention list/show/export --profile NAME --json`, Core `profile.retention.query/show`, or checkout `retention_store.query/show`. Annual authoritative SQLite lives in retention/; reads never initialize or connect. Preserve source times, origins, identity warnings, partial/unknown states and zero/false values.
3. Authors declare host-values 0.2.0 with dataset/field descriptions; system/inventory/overview 0.4.0 owns inventory-job-observations 0.1.0 (older inventory-observations remain read/replay contracts), its schema and registered normalizer. Discovery reads the explicit declaration; it never guesses from recipe ID. Retention snapshots 0.2.0 contain data definitions only. No markdown_template or rendered Markdown is retained.
   Read [inventory-owned data semantics](../../recipes/system/inventory/overview/README.md#recipe-owned-retention-contract) before authoring or interpreting inventory: explicit access_mode/retention declaration, recipe-local schema, normalizer/schema digests, supported versions and partial/identity limits. Registered contract/version selects shipped pure normalization; candidate main.py/retention.py is never loaded by replay. A new user-defined structured contract should use mode: portable with an embedded data_schema; product-registered bundled normalizers remain available for their own contracts. Replay never loads descriptor executable paths. Reuse runner/replay/query; include retention.schema.json in portable clone bundles. Current envelopes preserve retention_definition and source provenance.
4. Reuse offline python-report's `context.retention.query/show` and artifact/result/job support for content. [feast/report/retention-summary](../../recipes/feast/report/retention-summary/README.md) generates Markdown and HTML and combines multiple recipe references without raw access or connections. Custom renderers declare dependencies and verification; no hosting or transmission is implied.
5. Use retention ingest/delete-observation/rebuild for data and vault rebuild/groups/inspect for content. Replay does not execute recipe code. Write/unknown operations and linked evidence remain protected. Direct Core calls need explicit retention_store.operation_intent/operation_result journaling.
6. Init establishes namespace plus independent retention/vault areas. vault.auto_refresh defaults true and may be disabled. Check recipe status, retention and content_update separately; content failure preserves stored data and is repaired with vault rebuild. Old vault SQLite layouts are rejected and preserved; use a separate profile and explicitly replay raw. Old inventory raw without snapshots, old template snapshots and structured normalizer/schema digest mismatches need a reviewed current --recipe-dir; never reclassify historical execution.

Terminal summaries now use tabulate when stdout is a TTY. For agents, explicitly add `--json` to supported diagnostic, instance, profile/check, recipe/job execution and utility commands; non-TTY output retains existing contracts. Dump/raw results/artifacts/exports remain structured. Check-access retains its existing default table. Read [the command-specific output policy](../../docs/cli.md#terminal-tables-and-json); flags change presentation only, not authorization or saved-job inputs.

After every OpsFeast release update, reread the installed release's current object schemas/data contracts, including hosts.yaml, before resuming work, regardless of diffs or earlier reading. Follow the [mandatory release reading list](../../docs/skill-updates.md#required-schema-reread-after-a-release-update). No reading receipt or completion verification is required.

For the public Python package, installation identity, profile/hosts snapshots, scoped sessions and Recipe su/sudo, read [opsfeast-core](../opsfeast-core/SKILL.md) and its [API guide](../../docs/core-api.md). New python-recipe 0.1.0 entrypoints receive execute(recipe); legacy python-session Session/context interfaces remain unchanged.

Start with the [central skill index](../README.md). Keep newly authored Feast-specific skills in the selected management root's `skills/`; check task-relevant source/loaded copies and agree with the user on any naming, version, instruction or loader conflict before the affected action. Follow [storage and conflict resolution](../../docs/agent-guidance.md#skill-storage-and-conflict-resolution).

初次設定環境時先依 [初次使用指南](../../docs/getting-started.md) 檢查 Python、依賴與授權範圍，完成初始化後告知使用者應設定的主機、帳號與 recipes。需要準備或檢查公開 SSHScript skill 時依 [下載與更新指南](../../docs/skill-updates.md)；檢查不自動替換快照或升級套件。本 skill 與連結的 Markdown 可直接閱讀，不要求特定 agent loader。

使用者指南與設定規格位於 [docs/hosts-yaml.md](../../docs/hosts-yaml.md)。開始設定工作時閱讀它；不要自行建立另一套欄位語意。這是 repository 內的 skill，使用時保留 repository 結構。若要獨立安裝，需一併打包指南並調整此連結；目前未提供 skill 安裝工具。

Repository 提供 [tools/opsfeast.py](../../tools/opsfeast.py)：使用安裝 PyYAML 的 Python 執行 `init [名稱或路徑]` 建立樣板，或 `check [管理根目錄]` 做唯讀檢查；`dump <設定路徑> [管理根目錄]` 可輸出 include 合併後的指定設定（JSON 縮排 4 格），例如 `dump hosts.host-01 <管理根目錄>`。Dump 只做載入檢查，不等同完整 check，並會原樣輸出選取值，包括密碼欄位。使用者要求實際測試連線時，可用 `test-connection <host-id> [管理根目錄]`，需要 SSHScript 7.0.1，只在指定目標執行 hostname 與 date；先讀使用者指南中的工具範圍。For the implemented inventory/Python-session runner, see the [execution contract](../../docs/recipe-execution.md). 先確認 repository 的實際狀態，使用已存在的驗證入口。只做人工審閱或 YAML 語法檢查時，明確區分它們與完整語意驗證，不虛構 CLI、schema 或成功執行結果。

Use tools/opsfeast.py for new commands. Existing CLI/configuration names remain supported; see [rename compatibility](../../docs/migration.md). Profiles select private Feast instances; [ecosystem terminology](../../docs/ecosystem.md) distinguishes these from planned Buffet exchanges.

Host and users.<account>.icon are optional display metadata. Configure global/named-account defaults only in entry hosts.yaml: default.icon.user/host (built-ins 👤/🍎) and default.users.<account>.icon. Configure per-group icon defaults in groups.<name>.icon.user/host in entry or included YAML. Account precedence is explicit host-account icon, named-account default, first defined group user value in host group order, global user default, 👤. Host precedence is explicit icon, first defined group host value in host group order, global host default, 🍎. Host membership remains group. Include files inherit these settings. Optional default.users.<account>.email is a string without NUL, readable with `python -B tools/opsfeast.py dump default.users.operator.email --profile NAME`; it is metadata only, not inherited or used for mail. No generic property merge or account creation occurs. Console/TUI labels show icons; JSON identifiers stay plain. Explicit icon values must be exactly one Unicode Symbol code point; null, empty, letters/digits/whitespace and multi-code-point emoji fail loading. Do not rewrite YAML to materialize the default or use icon as identity. See [canonical icon and metadata rules](../../docs/hosts-yaml.md#global-and-account-icons).

## Load configuration when writing Python tools

Before generating code that consumes `hosts.yaml`, read [the Python configuration interface and standalone example](../../docs/hosts-yaml.md#read-host-configuration-from-python). Reuse `opsfeast.Validator` and `resolve_root` from the trusted checkout's `tools/` at runtime, with the selected Feast root/profile and host ID as invocation inputs. Do not replace the operational loader with a separate YAML parser or copy current host addresses, users, jumps or credentials into generated source. This preserves include/path/duplicate checks and lets later settings changes take effect without regenerating code. Loading and static validation do not connect or authorize execution; preserve enabled controls and avoid outputting secret-bearing settings.

For runner-managed recipes, use the supplied Session and `context.host_id`/`context.vars`; the runner already loads configuration and handles connections. Do not reconnect by parsing credentials, and do not assume `context.host`, `context.config` or `context.root` exists. Declare task-specific inputs through the [Python-session contract](../../docs/recipe-execution.md). The standalone import interface requires Python/PyYAML and an explicit tools import path; it is a checkout-level interface, not an installed stable SDK. Follow the linked guide for errors, data fields and synthetic verification.

## Prefer existing OpsFeast capabilities

This workflow serves DevOps users and their agents, including specialized recipe authors. OpsFeast product developers must provide broad, complete and stable building blocks to reduce user-side development; see [the distinct roles and shared principle](../../docs/vision.md#distinguish-product-developers-from-devops-users). For both roles, use reviewed programs for routine repetition and reserve AI for new needs, judgment, changes and exceptions.

Before writing operational code, consult the [tool and Python module capability map](../../docs/agent-capabilities.md). Discover a suitable existing recipe/CLI workflow first; reuse documented modules for appropriate Python composition after checking current signatures and prerequisites. Implement only missing task logic and explain a concrete gap when an existing capability cannot fit. Preserve workflow validation, enabled controls, authorization and failure evidence; do not infer execution permission from availability.

Use existing profile/configuration tools and `Validator` instead of another YAML parser or embedded host settings. Reuse host-init cache and diagnostic/access workflows for authorized probes rather than guessing platform facts or building a second credential/privilege/session lifecycle. See [diagnostics](../../docs/host-diagnostics.md) and [inventory access](../../docs/inventory-access.md); static configuration reads remain connection-free.

## Inventory access and result capability 0.1.0

Read [the complete inventory access/results guide](../../docs/inventory-access.md) before selecting accounts, testing access, running inventory, authoring collectors or interpreting/exporting new values. It documents exact interfaces, settings, source selection, dependencies, authorization, failure/skip/fallback states, units, scope and verification limits.

- Check-access host labels include the configured icon (default 🍎) in tables, exclusions and progress; JSON IDs stay unchanged. Check-access now defaults to a tabulate status/host/test/user/reason table with PASS/❌ FAIL/SKIP on stdout (requires tabulate[widechars] 0.10.0, including wcwidth) and flushed per-host stderr progress. Use `python -B tools/opsfeast.py check-access --all --json --quiet` for the full machine-readable report without progress; existing JSON consumers must add --json. The verified login is shown when available; unresolved/configured accounts are not verified identities. Excluded/disabled targets remain explicit. See [output and migration](../../docs/inventory-access.md#check-access-without-collection).
- Use check-access for selected hosts.yaml login/root validation plus independent su to every other declared user and sudo as that actor unless its sudo is Boolean false. Missing su credentials are skipped and unverified; su failure prevents that actor's sudo. Inventory acquires its own bounded collection actor; use check-access for separate account diagnostics. Both require target/privilege authorization. Read the inventory job guide for current commands.
- Inventory selects at most the login account and the first other users account with sudo true/omitted, preserving YAML order. An eligible root second candidate gets su root priority; otherwise login sudo precedes second-account su/sudo. Account sudo: false disables that account's sudo and excludes it as a second candidate. Read the [canonical selection and evidence rules](../../docs/inventory-access.md#inventory-account-selection). Sudo policy is Boolean-only: true/omission enables it, and quoted "false"/"true" are rejected. Canonical sudo-password selects by presence: null/empty mean empty password; exact "false" means account-password fallback. Other disabling representations are invalid; no retry with another credential. Prefer these canonical fields; preserve legacy vars credentials and do not rewrite private configuration.
- Collection uses the bounded per-host actor policy. Failed identity/restoration stops that host; other selected hosts continue. Use check-access independently for account diagnostics; no inventory --dryrun/--force flags remain.
- Pure results are inventory.system/hardware/storage/network/software/services with fixed nullable typed fields. Raw collection_process/observations/sources preserve execution evidence. Retention/exchange preserve inventory and minimal collection_scope, omit diagnostics, and keep original times/identity quality. Old records remain valid; update strict consumers before accepting new extension fields.
- For CSV use observation_store.py export --format csv with explicit filters; null becomes an empty cell, zero stays zero, empty lists remain []. JSON is the exchange contract. For SQL query the retained payload with json_extract; for reports reuse the updated offline feast/report/execution-summary or reviewed user recipes. A later run with another account is separate history, not automatic field merging.
- Extra queries have byte/item/command/shared time bounds and platform gaps. Root does not guarantee complete visibility. No new native SSH/sudo or all-platform collection evidence follows from synthetic tests. Do not install missing tools, probe arbitrary files or transmit exports without scope.

## Beginner setup and handoff

For user-facing setup explanations, follow the [conversation-language guidance](../../docs/getting-started.md#conversation-language): explicit user language first, then reliably known OS display language, otherwise ask; an English tool interface does not imply English replies. Keep repository documents and structured output under their own rules.

After a concrete local setup proposal, explicitly offer to execute it and ask whether to proceed in the user's reply language. Agreement authorizes that exact local setup; carry it out rather than assigning the commands to the user or repeating an already granted approval. Explain any actual tool/access blocker and the specific help needed. Setup agreement does not authorize connections or recipes. See [the first-use handoff](../../docs/first-use.md#3-review-the-plan-and-authorize-local-initialization).

For a fresh workspace, follow [agent-led checkout bootstrap](../../docs/getting-started.md#agent-led-checkout-bootstrap): clone only within the prompt's scope, preserve existing workspace files, verify and reuse an existing clone without updating it, and explicitly read newly acquired guidance. Clone authorization does not authorize software installation or initialization. Confirm workspace and actual checkout paths from context; use the checkout as the working directory and place a newly approved environment at `<checkout>/.venv`, without requiring project reopening. Ask only for genuinely missing/ambiguous context or a destination conflict. Reuse user-selected environments and call the selected interpreter directly with -B. Follow [getting started](../../docs/getting-started.md) for the approval handoff and optional Bash/Zsh activation.

Prefer an existing compatible, working Python and follow [dependency evidence and Python reuse](../../docs/getting-started.md#dependency-evidence-and-python-reuse). Separate requirements-file packages from Python distribution/system dependencies. For each proposed extra system package, identify its actual consumer and failure evidence or official distribution/OS dependency metadata; state whether the package manager handles it automatically. Do not independently preinstall presumed libraries such as expat or build tools. Missing PyYAML in another interpreter does not justify replacing the selected environment. Genuine repairs remain within the user's concrete scope, without repeating an already granted approval.

For a first host, read [Connect your first host](../../docs/first-host.md) before the complete reference. Ask only for missing address, login account, authentication method and required jumps. Help prepare one host and tell the user where to fill secrets locally. Preserve unrelated hosts/includes/comments; identify host.example as synthetic. Run configuration check within scope. Start authorized connection testing with test-connection; introduce su/sudo, test-host and inventory only when needed and authorized.

For an initial setup handoff, first complete [Web startup and verification](../../docs/getting-started.md#include-and-launch-the-web-workspace), provide the actual clickable URL and retain the agreed running process.

Always include the optional interactive Home in a successful setup/host-configuration handoff, alongside CLI commands. Check Textual in the selected interpreter; if missing, explain `requirements-tui.txt` and propose its authorized installation. For a checkout .venv and Bash/Zsh user, give the actual checkout `cd` command, `source tools/activate.sh`, then `python -B tools/opsfeast.py`; otherwise give the actual selected interpreter command. Explain source versus direct execution and that activation only changes the user's current shell. Home browses local data; Hosts → host → Enter → test-connection is a connecting action within that host's scope. Do not claim the user's shell was activated by an agent subprocess. On a missing-environment error, compare its expected path rather than recreating or selecting a different environment silently. See [the interface handoff](../../docs/first-use.md#use-the-cli-or-try-the-interactive-home).

At setup/configuration completion, supply exact copyable terminal commands and agent prompts with the actual quoted checkout path, interpreter, profile and selected host ID. Provide a local check first, then applicable connection/inventory steps with purpose, side effects, success evidence and failure stopping points. If selection is missing, provide the check and ask for the host. Do not claim proposed commands were run or execute beyond existing authorization. The first-host guide contains canonical beginner examples; CLI remains the argument/result reference.

## Command reference

The current host connection, platform and account diagnostics use SSHScript; they do not offer backend selection. For new recipes or operational workflows, follow the [tool selection workflow](../../docs/recipe-authoring.md#choose-execution-tools): prefer SSHScript when suitable, respecting user-selected tools and environment constraints. Configuration-only maintenance does not require an SSHScript Session or justify adding one for demonstration.

Read the [CLI reference](../../docs/cli.md) when choosing, explaining or running opsfeast.py commands. It is the shared administrator/agent manual for all subcommands, root/profile argument forms, output and exit codes. Use the detailed guides below only for the configuration/diagnostic mode needed.

## Host initialization and account diagnostics

For connection/platform/account checks, read [host diagnostics](../../docs/host-diagnostics.md). New diagnostics require matching SSHScript import/distribution 7.0.1. Read the bundled public SSHScript skill, Agent Guide and authenticated-console API sections before privilege tests; reuse already-read applicable material. Setup/configuration requests alone do not authorize connections, proxies, su/sudo or recipe execution. Apply the user's existing authorization without asking again.

Choose the narrowest command that satisfies the request:

| Request | Command from repository root |
| --- | --- |
| Check login and hostname/date | `python -B tools/opsfeast.py test-connection HOST [ROOT]` |
| Refresh platform facts | `python -B tools/opsfeast.py host-init HOST --root ROOT` |
| Check login and refresh facts | `python -B tools/opsfeast.py test-connection HOST ROOT --host-init` |
| Check configured host capabilities | `python -B tools/opsfeast.py test-host HOST --root ROOT` |
| Independent su targets | `python -B tools/opsfeast.py test-su HOST user2 user3 --root ROOT` |
| Two independent su chains | `python -B tools/opsfeast.py test-su HOST --chain user2 user3 --chain user3 user2 --root ROOT` |
| Login-account sudo | `python -B tools/opsfeast.py test-sudo HOST --root ROOT` |
| Other sudo actors | `python -B tools/opsfeast.py test-sudo HOST user2 user3 --run-as root --root ROOT` |

Use the selected interpreter instead of assuming `python`. New commands accept `--root` or `--profile`, not a positional management root; omit both for the default profile. Existing test-connection retains its positional root. `--timeout` is per stage/command, not a whole-run deadline.

- Host-init also records optional login-PATH python3 version/sys.executable. Missing or failed Python probes do not invalidate successful OS discovery; no interpreter installation/search or privilege switch occurs. Recipes use the read-only [recipe.host_info dictionary](../../docs/core-api.md#saved-host-information), without requiring inventory. Rerun host-init after OS/Python/PATH changes or to populate absent Python fields; the user specifies other environments and owns freshness.
- Direct host-init and test-connection --host-init refresh facts. Test-host reuses successful target-matching facts, otherwise probes; failed latest refresh never becomes a reused success. Show cache/probe provenance and original observation time. Endpoint reinstallation or external SSH-config changes require explicit refresh; the cache has no age expiry.
- Test-host includes login checks, platform initialization, enabled connection-account sudo using the selected password or passwordless policy, and independent su to other declared accounts. It does not enumerate accounts or test chains. This is the explicit exception to ordinary configuration work never selecting su targets automatically.
- Test-sudo usernames are actors; omitted means the actual connection identity, and --run-as selects the sudo target (default root). Another actor requires verified su entry first. Distinguish failed su prerequisites from an attempted sudo failure.
- For sudo use the canonical account field-presence rules in the access guide. For su select the first non-null credential: users.<target>.vars.su.password, host vars.su.password only for the actual connection account, then users.<target>.password. Test-su excludes the connection account, so host su overrides do not apply to its targets. Apply this rule to independent tests, chain steps and su prerequisites for other sudo actors. Preserve empty strings; reject invalid selected values; never retry lower-priority credentials after an entry failure. Report the source without the value. See [credential precedence](../../docs/host-diagnostics.md#credential-precedence). Diagnostics select the target with --run-as; they do not read vars.sudo.user. Standalone test-sudo and test-host can test enabled passwordless sudo.
- Test-su requires targets excluding the actual connection account. Space-separated targets are independent; each repeated --chain is an independent ordered chain. Do not mix forms. Missing required credentials are skipped; failed/skipped predecessors prevent remaining chain steps. Other groups use fresh sessions and continue.
- Report verified identities, entry/command/cleanup failures and skipped reasons separately. Shell sudo success does not establish command-specific privileges or prove password consumption. Test-host partial/skipped can return exit code zero; inspect JSON statuses rather than treating zero as all tests verified. Native SSH/su/sudo support has not been established by synthetic tests.

## Profile lifecycle

Use attach PATH [--profile NAME] for existing directories (the former add command is removed), init [NAME] to create/reuse a Feast, and use NAME to choose the default. Init without a name means main. Detach NAME removes only a registration and preserves all directory contents; never detach main, auto-delete missing registrations or auto-attach a directory just because it exists. Detaching the current default requires a registered usable main and changes the fallback/removal in one atomic registry write. If main is absent/invalid, fail without modifications; explicitly repair it or use another profile before detaching. Profiles basic available/missing/invalid/unavailable status is not full configuration or connection evidence. Read the [profile guide](../../docs/profiles.md#detach-a-registration) and [CLI reference](../../docs/cli.md); registry operations do not authorize host execution.

## 工作入口與編輯範圍

連線診斷可加 `--verbose`（進度）、`--debug`（篩選後的有效設定）及 `--traceback`（不含原文、source 與 locals 的堆疊）。JSON 的 hops 與 error.hop 區分每跳；key_source 指出 identity_file 從哪一個 parent 主機讀取。這些是 Ops 自己的診斷，不等同啟用 SSHScript 原始 DEBUG log。診斷寫 stderr，TTY stdout uses tables; use --json for JSON；不要為了除錯回貼密碼、代理命令或 token，也不要只憑提示就聲稱已找到根因。

- 以使用者提供的管理根目錄為入口，讀取其中的 `hosts.yaml`。沒有明確根目錄時，依工具所在 checkout 的 `.opsfeast.yaml` 使用預設 profile，或使用 --profile NAME 選取；缺少登記或位置無效時明確回報，不自行改查其他目錄。無參數 init 新建 feasts/main，具名 init 新建 feasts/<name>；帶路徑分隔符的參數是自訂路徑。既有目錄用 attach <directory> 驗證登記，不能為了登記執行 init 改動它。新增不切換預設；use NAME 才切換。名稱衝突須詢問使用者，非互動時以 --profile 指定選定名稱。細節見 [管理環境指南](../../docs/profiles.md)。
- 確認要建立、修改或查詢的主機 ID 與目標。已提供的資料不重複詢問；只詢問會影響結果的缺漏。
- 先讀既有入口及相關 include，保留主機 ID、分檔方式、註解與不相關設定。修改主機定義所在的來源檔案，不在入口建立重複主機作為覆寫。
- 真實資料寫入使用者的管理環境；repository 文件和範例只使用合成資料。維護 OpsFeast 文件不代表可修改 SSHScript library；遵守當前目錄的 AGENTS.md。
- 設定維護請求不自動授權 SSH 連線、執行 recipes、修改遠端主機或發布資料。使用者已授權的操作依既有範圍進行，不重複要求授權。

## 不可改變的設定語意

- Host-level `group` is an optional non-empty string or list of non-empty group names; one host may belong to multiple groups, including memberships declared in included files. Omitted/empty lists mean no membership; a scalar is treated as a one-element list for selection without rewriting stored configuration. Reject the former groups field with a migration hint, including when both names are present. Groups select targets through the shared CLI selection path and do not inherit connection settings, variables or recipes. Read [host groups](../../docs/hosts-yaml.md#host-groups) and the [runner reference](../../docs/cli.md#operational-recipe-execution) for mixed host/group unions, explicit --host/--group options, required recipe selection, exclusive --all and deduplication. test-connection and check-access also support group/all selection; narrower diagnostics keep their own documented selectors. Group/all selection does not authorize execution.
- `hosts` 的鍵是穩定主機 ID；`connection.hostname` 是 DNS 或 IP。
- 新建的 init 樣板包含 `localhost: {connection: {local: true}, users: {}, vars: {}, recipes: {}}`。本機 connection 只接受 `local: true`，不建立 SSH 連線，不能作為跳板或混用 SSH 欄位；既有設定仍保留，不自行覆寫。
- 明確 SSH 連線可使用 `connection.proxy_command` 非空字串，不能與同一層的 `via` 或 `ssh_config_alias` 混用。命令原樣保存，不展開 `%h`、`%p` 或 shell 變數；使用具體目標值。check 只驗證設定；明確要求 test-connection 時可啟動代理並測試連線。
- proxy_command 建立資料通道；目標 SSH 驗證仍使用 connection.user 與該 host 對應 users 帳號的 password。提供密碼且未設定 identity_file 時，test-connection 停用 agent 與自動搜尋金鑰。沒有對應帳號或 password 時，不借用其他帳號密碼、不自動新增帳號，使用私鑰或 agent／預設金鑰，驗證失敗則回報失敗。代理程式自己的憑證不自動取用 users 中的 SSH 密碼。
- `via: {host: bastion}` 引用載入後的 `hosts.bastion.connection`。也接受巢狀明確連線；不能把主機引用與覆寫欄位混用。
- `ssh_config_alias` 引用 SSH config 的 `Host`，不是 YAML 主機 ID。每層 alias 與明確連線欄位互斥；YAML 與 SSH config 的跳板衝突不得默默忽略。建議使用 YAML 主機引用以保留可搬移拓樸。
- `connection.user` 保持單一 SSH 登入帳號名稱；host 層 `users` 是以實際帳號名稱為鍵的 mapping，Account fields now include password, vars, sudo and sudo-password; read the canonical access policy before editing them. 帳號變數不與 host vars 合併；users 可省略，connection.user 不強制有 users 項目。Explicit test-su selects its targets; check-access independently tests declared non-login users as documented in the access guide. Account order never defines a su chain.可用 `dump hosts.<主機>.users.<帳號>` 取得資料，現有 `vars.sudo` 語意不變。
- `vars` 是各主機原樣、保留型別的輸入 mapping，不從跳板繼承，不插值、不深層合併、不自動轉成 shell 或環境變數。
- `vars.sudo.user` 是 sudo 的目標帳號；`vars.sudo.password` 是驗證密碼，通常屬於登入帳號。初版可保存明文；不自動輸出這些值到日誌、觀測或紀錄。
- 根層 `include` 是明確的本機 YAML 路徑清單，可遞迴，不接受 glob、URL 或 `!include`。同一實際檔案只載入一次；載入中的循環必須報錯。
- 重複 mapping 鍵或跨檔案主機 ID 都報錯，沒有載入優先級或覆寫。一般 YAML parser 可能默默採最後一個鍵；驗證時需確認使用的 parser 能拒絕重複鍵，否則揭露檢查限制。
- Use direct reference-keyed recipes mappings and the policy above. Existing host selector lists remain readable for static selection/first-matching vars but do not enable bulk execution. Do not use a selector object or glob as a new mapping key; no source fallback occurs.
- `recipes` 是選取 mapping 的清單：`recipe` 指完整 recipe 目錄；`directory` 選直接子目錄，只有 `recursive: true` 時遞迴；`glob` 比對 recipe 目錄，`*`、`?` 不跨 `/`，`**` 可跨層級。
- 每個 recipe 目錄含 `recipe.yaml`，不直接把任意檔案當 recipe。依選取清單順序及組內路徑排序展開；同一實際目錄保留第一次，同一來源內不同目錄同 ID 報錯，不同來源可有相同 ID；空匹配報錯。
- `${...}` 目前是原樣字串；不加入未定案的版本、全域 vars、exclude 或變數存取 API。

## 路徑與引用檢查

Include 的相對路徑以**宣告它的 YAML 所在目錄**為基準。Recipe 的 `recipes/...` 固定以工具所在 checkout 為基準，無需複製到 instance；其餘相對路徑（例如 `./recipes/...`）才以宣告 YAML 的目錄為基準。維持來源檔案資訊，不能合併後一律改用入口 YAML 的目錄。

Include 與自訂 recipe 以管理根目錄為邊界；repository recipe 以工具所在 checkout 的 recipes 目錄為邊界。 Registered named sources permit external recipe roots, but never widen include/output boundaries; profile :paths remain inside profile recipes/.解析相對路徑、`..` 與符號連結後，實際路徑必須仍在各自邊界內；recipe 的絕對路徑可位於這兩個邊界內。不可因此放寬 include 或結果輸出的邊界。用路徑元件而非字串前綴檢查。Glob 或遞迴選取不能先搜尋外部再過濾，每個結果也需檢查邊界。新設定優先用相對路徑。

這個邊界不適用於目標主機的變數值。`identity_file` 是連線層設定，test-connection 將 identity_file 原樣傳給 SSHScript parent_key_filename，從呼叫 connect 的 parent Session 所在主機讀取 RSA 私鑰：直連讀 localhost，經由跳板時讀前一跳主機（SFTP 原始登入帳號）。不以 YAML 目錄解析相對路徑、不展開 ~，建議 parent 主機上的絕對路徑；不能將它替換成始終在 localhost 讀取的 key_filename。

全部設定載入後，檢查 `via.host` 是否存在、跳板圖是否循環，以及選取的 recipes 是否存在。錯誤指出來源檔案、主機 ID 或欄位與引用鏈；不要為修正錯誤自行編造主機、密碼或 recipe。

## 完成設定維護

For su/sudo result interpretation, read [identity evidence](../../docs/host-diagnostics.md#read-the-identity-evidence). Report each step's expected/actual username and effective UID, matched/status, and the group's parent identity restoration. Keep prerequisite su evidence separate from final sudo evidence. Entry/skipped checks marked not_run and incomplete checks with matched null are not verified success; environment variables do not prove identity. --verbose/--debug explain successful verification on stderr while stdout remains JSON with --json/non-TTY output; TTY summaries use tables.

使用 `tools/opsfeast.py check` 檢查本次修改，若缺少 Python 或 PyYAML 明確回報，不虛構成功結果。檢查涵蓋 YAML 語法、重複鍵、跨檔案引用、路徑邊界與 recipe 選取規則。使用安全的 YAML 載入方式，不執行自訂標籤。若所選 recipes 不存在，明確回報選取尚無法驗證，不把草案稱為可執行環境。

回報修改檔案、主機 ID、解析後的連線拓樸與檢查結果；不要為說明變更而重貼真實密碼。需要示範完整設定時使用合成值。

若使用者也要求執行，先展開確定的 recipe 清單，檢查支援平台、變數、權限與副作用，並確認操作在該次授權範圍內。記錄實際 recipe ID 與版本；觀測與人工資料分開，保留人工筆記。Failed result values are null while process evidence preserves failure; never substitute zero or claim success. 也不得把舊觀測改成新時間。

Host identity_key, label and description are now supported. An explicit identity_key takes precedence and is shared across Feasts as user-assigned identity; change it after OS reinstall/replacement and coordinate its namespace. label/description are captured human text, never identity keys, and are preserved through retention/exchange. See [the canonical host configuration](../../docs/hosts-yaml.md#explicit-host-identity-and-human-readable-metadata) and [identity/metadata rules](../../docs/result-data.md#explicit-identity-and-display-metadata). MAC is not an automatic key.

The bare OpsFeast TUI includes a read-only Hosts view of default-profile configuration with includes/source paths and recursive credential masking. A left docked Tree groups host IDs by scalar/list memberships; multi-group hosts share settings, and ungrouped hosts have a separate branch. Highlight a leaf for masked details. Enter opens the explicit test-connection/run-recipe/cancel menu; execution needs the actual host/recipe scope. Recipe input captures exactly one host and Feast root, while ProgressBar and ModalScreen expose completion/exit/result evidence. See the canonical [host action workflow](../../docs/terminal-ui.md#host-action-menu-progress-and-result-dialog) for prerequisites, cancellation limits and verification. User children show the connection account when locally known plus declared users. Enter offers test-sudo as the selected actor to root, and independent test-su only for a known non-login target; aliases with unknown login hide su. Prerequisite su for a different sudo actor belongs to that explicit diagnostic. Runtime identity/credential/cleanup checks remain authoritative. See [user diagnostic menus](../../docs/terminal-ui.md#user-nodes-and-privilege-diagnostics). Profiles can update the persistent default using the existing use contract, refreshing Hosts; explicit recipe root/profile inputs remain unchanged. Opening and selecting host rows do not authorize connections or diagnostics. See the [Home/Hosts/Profiles guide](../../docs/terminal-ui.md#home-hosts-and-profiles) for availability, masking limits and failure behavior.

For an explicitly requested human terminal display, supported diagnostics accept `--tui`. Read the [display guide](../../docs/terminal-ui.md) for optional Textual installation, terminal checks, shortcuts and limits. The diagnostic starts immediately within its existing authorization scope; the UI does not grant connections or privilege tests. Preserve skipped/failed states and inspect per-step details. Agents and pipelines should use ordinary JSON output.

## Connection selection and progress

Prefer `python -B tools/opsfeast.py test-connection HOST --profile NAME --debug --traceback --json` for authorized connection-only troubleshooting. For authorized batch tests, use `test-connection --group web database --profile NAME` or `test-connection --all --profile NAME`; --all cannot combine with HOST/--group. Unknown selectors fail before connections; disabled group/all members are excluded, and explicit disabled hosts skip without connecting. Tests are sequential and continue after individual failures. TTY stdout shows per-host tables with automatic flushed stderr progress; --verbose forces progress when redirected, --quiet suppresses it, and --debug implies verbose (incompatible with --quiet). Use --json --quiet for machine consumers. Single positional-host JSON is preserved; group/all produces report_version 0.1.0 with status, hosts, excluded_hosts and counts. Only hostname/date run unless --host-init explicitly requests fact refresh; no su/sudo or inventory runs. Read [canonical syntax, schemas and limitations](../../docs/cli.md#select-and-monitor-connection-tests). Native SSH behavior remains unverified by these synthetic changes.

## ESXi identity compatibility

For authorized ESXi access checks, reuse `python -B tools/opsfeast.py check-access --host HOST --profile NAME --json --quiet`. When id is missing, only a verified VMkernel kernel enables the fixed /bin/python or /bin/python3 effective-UID probe; no installation or new configuration is needed. Inspect access.identity_probe/configured_identity_probe and connection_identity. UID 0 skips sudo; a configured root name alone is insufficient. Missing prerequisites, malformed output and unaccepted UID mismatches remain failures, with identity_error.reason_code and a separate failed identity table row after successful connection. This does not add ESXi authenticated su/sudo support or verify every ESXi release. Read the [shared probe, module invocation, failure and verification limits](../../docs/host-diagnostics.md#esxi-login-identity-without-id) before extending diagnostics or explaining results.

## Select explicit SSH authentication sources

Read [the canonical authentication policy and examples](../../docs/hosts-yaml.md#ssh-authentication-sources)
before configuring or executing SSH hosts. connection.allow_agent and
connection.look_for_keys are strict Booleans, both default false on every hop,
including SSH config aliases; they are not allowed on local/reference objects.
Preserve the user's intended sources: explicit login passwords/identity files
remain usable, agent or default-key discovery requires an explicit true.
Do not infer flags from password presence or bypass the shared planner in a recipe.
Inline hops are independent; referenced hops use the referenced host's settings.

Use check for local type validation. Missing all sources after alias/account resolution
fails before that target chain opens any Session, with missing_authentication_source
and a safe hint; check alone cannot confirm usable credentials. For an authorized
connection test use test-connection HOST --json --debug to inspect effective flags
and results without printing secrets. Configuration changes do not authorize probes.
See [migration](../../docs/migration.md#explicit-ssh-authentication-sources) before
resuming configurations that relied on ambient keys. Policy tests are synthetic;
real SSH/agent authentication requires separate authorized evidence.

## Group catalog and bulk host definitions

Read [the canonical group schema and example](../../docs/hosts-yaml.md#host-groups).
Use top-level groups.<id> for optional label (default ID), description (default empty
string), icon.host/user and hosts. Bulk hosts use the ordinary host schema and enter
the same effective host map; the enclosing group is prepended and memberships are
deduplicated. First membership is primary. Keep host IDs globally unique and explicit
group definitions unique across includes; use membership to share hosts across groups.
Labels never substitute for IDs in selectors. Missing group definitions get default
metadata. Defaults/icon resolution happens after all includes, with existing named-user
and explicit host/account precedence. No connection/vars/recipe inheritance is added.

Prefer `profile.hosts.groups()` for a copied runtime catalog, existing hosts.get and
session/recipe methods for bulk hosts, and check / dump groups for local inspection.
Catalog hosts are member ID lists, not nested raw host mappings. Inspect can show a
fresh catalog without changing the execution snapshot; reload explicitly. See [Core
examples](../../docs/core-api.md#host-group-catalog). The TUI shows labels plus IDs and
read-only group descriptions/member IDs, including empty groups. Group rows do not
start host actions. Old default.groups fails with a migration hint; follow [migration](../../docs/migration.md#group-catalog-and-bulk-host-definitions)
without silently rewriting private configuration. Preserve source-relative paths,
notes, authorization and skipped/failure states. Tests are synthetic; no SSH/privilege
behavior follows from group parsing or display.

## Interpret the human check overview

Use check --json for the existing detailed machine report (selected_recipes, skipped,
notes and report_version 0.1.0 remain unchanged). On a human terminal without --json,
check instead shows group/host/users sorted by group ID: labels, descriptions, empty groups,
ungrouped hosts last, (primary) for a multi-group host's first membership and [disabled]
for a host disabled in settings. Repeated membership does not increase the unique-host
total. The known login is first, without a (login) suffix; remaining declared users
keep their declaration order without duplicates. Icons and login names are presentation
only; SSH aliases show login unresolved before declared users rather than resolving or connecting. No password/vars fields
appear in the human table. Recipe validation/errors still apply even though count/skip
columns are omitted. Redirected text and init output are unchanged. Read [the CLI rules](../../docs/cli.md#human-check-overview)
before explaining markers or treating configured account names as verified identities.

## ESXi SSH-exec identity evidence

Read [the shared ESXi diagnosis workflow](../../docs/host-diagnostics.md#diagnose-esxi-identity-failures)
when SSH succeeds but identity fails. The adapter handles exit 127 and the narrowly
recognized exit 2 / empty stdout / shell missing-id stderr form only after verifying
VMkernel; do not broaden it to arbitrary failures. Inspect identity_probe.id_exitcode,
identity_error.reason_code and configured_identity_probe.actual/expected/matched.
access.actual_identity records the observed shell actor even when account comparison
fails; connection_identity is not verified in that case. The ESXi connection-level root-shell model can accept different numeric UIDs with a known successful final-hop SSH login, verified VMkernel and consistently observed UID 0. Keep both identities and the acceptance rule visible; other platform and privilege-target mismatches remain failures. Do not rewrite private bindings to root. Existing authorized
check-access --host HOST --root ROOT --json --quiet is the reusable CLI; Core and runner
use the same probe without new APIs/configuration. No raw command output is retained.
Native two-hop evidence covers a root missing-id exit 2 path and an ordinary login accepted with an effective root shell; other ESXi/privilege scenarios remain outside this evidence. These diagnostics do not
change retained inventory schemas.

## Distinguish SSH login from an ESXi root shell

Read [the canonical identity model and JSON example](../../docs/host-diagnostics.md#ssh-login-and-esxi-root-shell-identity).
Reuse the shared CLI/Core/runner verifier: login_identity comes from the successful
final-hop connection; shell_identity is the observed execution account. Verified
VMkernel and a stable UID 0 shell may accept an ordinary account as esxi_root_shell.
Numeric matched=false is then accepted with status=success and accepted_by explaining
the policy; do not relabel it as failed or silently change hosts.yaml to root.
Account policies, credential selection and extra-user exclusion use the SSH login;
restoration uses the original shell. Explicit privilege targets, other kernels,
non-root mismatches and unknown-principal cases remain strict. No configuration
bypass or new invocation is added. check-access --host HOST --root ROOT --json --quiet
returns the full evidence within an authorized host scope. Human tables explain the
root shell and show sudo already_root. Native evidence covers the two tested two-hop
paths; additional ESXi releases, role assignments and su/sudo remain unverified.

Group recipes can carry private inputs. Core/UI catalog snapshots mask recognized sensitive fields, while explicit dump remains raw. Do not use a masked display snapshot as executable input or assume arbitrary values are safe to publish.

## Proxy environment differences

Read [the process environment contract](../../docs/process-environment.md) when
terminal/agent/cron/CI execution differs. Inspect with tools/check_environment.py
--json; use connection.proxy_environment for per-proxy string/null overrides.
Inherited nonempty NO_COLOR becomes "true" for proxies; empty is removed; explicit
overrides win. Never mutate process-global environment for a temporary fix or
copy an entire environment into hosts.yaml. Explain and authorize concrete config
changes, mask all values, retain failed-attempt/cleanup evidence and do not retry
authentication with alternate settings. Presence/source diagnostics cannot identify
which ancestor originally injected a value. Configuration checking does not connect.

## SSHScript 7.0 connection parameters

Read [the pinned source migration](../../docs/sshscript-7.md). Host YAML identity_file,
proxy_command and proxy_environment stay unchanged; the shared resolver passes
parent_key_filename and proxy_command to SSHScript 7.0. Source/version mismatches
fail before Session creation, including standalone test-connection. Do not install
another same-version artifact or change authentication candidates to work around a
runtime mismatch. Parent-key locality and account/authorization policies remain.
The YAML schema has no independent private-key passphrase field; SSHScript 7 uses
the selected password as its fallback when no explicit passphrase is supplied.


## Configure a recipe account

Use exact-reference `recipes.<reference>.execution` with inherited via/user, supported for python-recipe. Read [the configuration/account guide](../../docs/recipe-results-and-accounts.md) before edits. Preserve host credential policy, validate effective settings locally, and execute only within operational authorization. Configuration validity is not native sudo/su evidence.

## Read last successful inventory IP references

For host IDs and known addresses use `python -B tools/opsfeast.py hosts list --profile
NAME --json` or `hosts show HOST --profile NAME --json`. Core callers use
`profile.hosts.reference_ips(host_id)`. These reads need existing configuration but
no connection/retention scan and create no files. Never scrape inventory raw JSON
for this routine question. Unknown means never successfully saved, not no IP;
known empty lists represent a successful empty enumeration. Addresses are only
references, retain their last successful probe time after failures, and never
select SSH endpoints. Fresh collection requires a separately authorized saved interface
query; missing projections may instead use explicitly authorized saved-data recovery; no-store queries do not update references. Read the
[0.1.0 contract, invocation and platform limits](../../docs/host-reference-ips.md).

## Diagnose local runtime failures

Before retrying a host operation after an interpreter/package change, run the failing interpreter with `-B tools/check_environment.py --json`. For `RuntimeEnvironmentError`, inspect `error.environment` and its reason, versions, interpreter and distinct metadata paths. Follow [runtime diagnosis and repair](../../docs/runtime-troubleshooting.md), including CLI/TUI views and selected-interpreter repair commands. Duplicate metadata is an error even when selected versions match. Reuse existing environment-change authorization; checks never install or connect, and repair does not expand host scope. Do not expose third-party exception messages or edit version labels.

## Host notes

For an external task, [submit one host note](../../web/assets/agent.md#submit-a-host-note)
after confirmed cleanup using the grant token and `POST /api/v1/agent/consoles/{id}/host-note`
with title and content. Check can_submit_note. Review is the default.
Direct creation requires explicit approval on that plan, independent of broad
approval. Report note_state and note_uuid. Never replay work for a missing receipt.

Use [host notes 0.1.0](../../docs/host-notes.md) for private knowledge: `python -B tools/opsfeast.py host-notes --profile NAME --host HOST list`. Read relevant notes before operations; assess age/evidence without treating notes as execution authority. Use the shared CLI/Python/API for create/update/delete/merge, explicit profile/host and current revision. Present exact proposed content and UUID removals for human confirmation before organization. Preserve semantic conflicts, never silently choose a winner; do not edit storage or generated Vault pages directly.



For authorized updates, follow [preserve installation state](../../docs/update-preservation.md). Reuse external `web-server.json` (endpoint 0.2.0), the same administrator/identity/data root and every resolved Profile root; do not run init or replace menu/default/user-recipe files. Use `opsfeast.web_settings.read_port/configure_port/bind_server` with the resolved data root; `migrate_port` / `python -B -m opsfeast.web_settings migrate-port` is the explicit, backed-up old-registry port transfer only. Compare private before/after state, restore the same Web origin and keep service running. Saved categories, assignments, nested meals and field scopes remain unchanged; unsaved browser plates retain their tab/origin/root lifetime limits.

## Host-note document bundles

Use [document bundles 0.1.0](../../docs/host-note-attachments.md) when preserving a reviewed host report and its images/scripts/data. Read `host_notes.inspect` first to select exact Profile/host/note UUID and revision. Reuse checkout `opsfeast.note_bundles.create(..., source=reviewed_directory_or_zip, entry="index.md", title=..., expected_revision=...)`, `inspect/read_file/export/delete`, or `python -B -m opsfeast.note_bundles --installation PRODUCT --profile NAME --host HOST --note UUID add|show|export|delete`. This is not a Core SDK method or a Recipe runner. Add/remove requires human-authorized local note/document scope; upload never executes content or grants host access. Inspect summaries/metadata first, then necessary raw files. Review sensitive content and resource provenance before saving; include relative images and reviewed libraries, not agent temporary-file links.

Markdown preview needs the selected interpreter's `requirements-web.txt` (including markdown-it-py 4.2.0/Pillow); the local storage CLI needs the normal Core environment. Authenticated Web upload/download and the explicit isolated preview are documented in the guide. HTML/three.js uses a transient separate loopback port, opaque iframe/CSP and one-bundle 15-minute capability, never an owner token or main login authority. Self-contained ES modules/WebGL/local JSON are supported; external CDN/API, workers and arbitrary server execution are not. Missing/external resource hints are bounded static analysis, not proof of full behavior. Preserve manifests/file hashes and `.host-note-attachments/` with notes on backup/update. Plain edits preserve bundles, merges union them, and deletions report cleanup failures. Reread after conflicts/uncertain writes instead of retrying or recreating. Preserve original sources and report partial cleanup; do not garbage-collect unreferenced files automatically.

## OS-managed package questions

For weakness/SBOM questions, first read accumulated notes and saved evidence. The [package-security workflow](../../docs/os-package-security.md) provides new full native snapshots and vendor comparison; basic software overview data is insufficient. Route through the [recipes skill](../opsfeast-recipes/SKILL.md#os-package-security-030), obtain actual missing collection scope if needed, and preserve unknown/stale/partial states. Reading host history does not authorize connections, download or remediation.

## Default Profile in human Web operations

The daily Hosts/Recipes/data pages use the persisted default only; change it in Settings → Profiles. [Profile lifecycle](../../docs/profile-management.md) supplies private backups, new-name imports and recoverable deletion. Explicit agent CLI/Core scope remains supported and must still be verified before connection. An old foreign-Profile URL clears host/result selections rather than carrying same-named hosts into default. A default-change 409 requires reload/review, never automatic retry or another Profile fallback.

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

*Last modified: 2026-12-29 09:19:14*
