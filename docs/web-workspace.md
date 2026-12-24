### Review a temporary external page

Open the exact `/webviews/{id}` link from the requesting project. Sign in,
inspect the purpose and source, then approve once or reject. Use the outer
toolbar to revoke. [Agent WebView](../web/assets/webview.md) is independent of
the default Profile. Its messages never enter the Console river.

### Connect an external agent

Open 教科書與文件 → 連結 AI Agent (`/docs?guide=agent`) for the overview.
Select 在其他 Agent 使用 (`&tab=use`) and copy **複製專案設定提示詞**.
Paste it into the intended project. The prompt uses the actual origin and
`/api/v1/library/content?path=skills/opsfeast-external-agent/SKILL.md`.
The receiving agent reads the [external agent skill](../skills/opsfeast-external-agent/SKILL.md)
from JSON `content`, checks both services, and writes proactive task selection
rules to its own project skill. It should report the saved path, registration,
trigger conditions and any unverified loading. Web does not edit another
project or grant access by copying the prompt. Try a fresh conversation
with “How would you check uptime on web-01? Explain only, do not apply.”
The agent should identify Console approval and the live river without a hint.

For one task, copy a Console, post-task note, transfer or WebView example
instead. A separate read-only prompt tests connectivity without setup.
Console and transfers use the [Console guide](../web/assets/agent.md).
Request a note with the Console task so the client can prepare a draft
after cleanup. Use each WebView's own review link outside the Console list.

By default each new plan requires your review.
For a trusted client you can check [廣泛授權](console-agent.md#broad-approval-for-one-task)
to allow arbitrary follow-up commands in the same task at the same privilege.
Only use this if you accept changes and data access without another prompt.
Review the remaining time or revoke in 審核與連線 even after a shell closes. Replace the sample host with your own
default-Profile host ID before sending the Console example. Compare the
request ID, host, account, impact and exact commands with your conversation.
The first request returns a session_id. Ask the agent to reuse that ID
for later steps on the same host in this task. Check 接續既有 Console 紀錄
and 核對先前紀錄 on follow-up reviews. Every approval opens a new connection
when the agent connects. Previous commands remain in the same history.
The review link opens 審核與連線 directly. You can also select this tab
(`&tab=review`) to list active requests. Sign in and decide within 30 minutes.
Select 30 minutes or 1, 4, 8 (default) or 24 hours starting at approval.
An idle connected Console closes after 30 minutes even with a longer grant. Open the river
to watch. Use the request list to revoke active grants or the host's Console
history to review completed work. See [administration and limits](console-agent.md#external-console-administration).

# Saved-data Web workspace 0.1.0

The `/recipes` entrance is now a simple combined Recipe/meal table. Open names for all per-item actions; create meals through `?meal=new` and manage them through `?meal=ID`. Static labels **可執行 / 不可執行** are distinct from enabled flags. See [meal management and state semantics](web-recipe-menu.md#recipes-review-and-execution-plate).


The local website displays existing data rather than synthetic management records.
Open the launcher's returned URL and sign in. Daily pages use the default Profile.
To switch environments, open **設定 → Profiles** and choose the new default.
The owner identity, administrator login, host editor and Console remain separate
interfaces with their existing authorization rules.

## Human workflows

On desktop, use the button beside the workspace logo to collapse or expand
the sidebar. The collapsed sidebar keeps the navigation icons and gives more
width to the page. The browser remembers the choice across workspace pages.
At 780px or narrower, open **主要導覽** beside the workspace name to
show both navigation groups. This menu opens independently of the desktop
preference. The default Profile appears in the header on narrow screens
and when the desktop sidebar is collapsed.

- `/workspace`: configured host count, active notifications and open/in-progress/
  blocked todos from the default Profile. Counts are configuration and saved
  service evidence, not online status. The newest five of each service are shown;
  use **查看全部通知** or **查看全部待辦工作** to open the corresponding
  filtered list. The **常用功能** rows below the queues describe each destination.
- `/recipes`: the [Recipe discovery/review list](web-recipe-menu.md#recipes-review-and-execution-plate), including incomplete definitions. Search runnable items by text or use the classification and tag filters. Open
  `?recipe=ENCODED_REFERENCE` for the exact review page. Execution actions require a validated entrypoint.
- `/recipe-plate`: target/recipe/meal selection, parameters and confirmed execution.
  `?add=REFERENCE` adds once to the restored plate; `?run=UUID`, `?history=1` and
  `?report=RESULT_ID` open saved execution/report views. Viewing or adding never
  executes. Old execution/report bookmarks under `/recipes` must use this path.
- `/retention` and `/recipes/data`: saved retention index with original observation
  times, host, recipe, kind and status. These are summaries; use Core/CLI for full
  retained data and explicit export. No automatic recollection or rebuild occurs.
- `/work`: saved notifications and todos, including source, state, human fields
  and timestamps. Search or filter by type. Editing remains through the existing
  [Services interfaces](services.md); no issue-tracking service is implied.
- `/logs`: saved Recipe observation runs and Console sessions for hosts currently
  configured in the default Profile. Shared sessions appear once. Console links
  open read-only `/console/{sid}/history`. Timestamp links open the saved run,
  observation summary or Console river in a separate browser tab. Viewing
  these pages does not reconnect or replay commands.
  `?entry=ID` selects a saved entry. For removal, see [delete saved activity](#delete-saved-activity).
- `/skills`: actual bundled Markdown sources and references under `skills/`.
  This does not enumerate agent-loaded copies or private Profile skills, or prove
  that an agent used a skill. `/learn` lists local textbook sources; `/docs` lists
  local guides. Search by source path and open `?doc=ENCODED_PATH` to read the
  original text. Source is displayed as inert text, including Markdown and HTML.
- `/settings`: installed versions, explicit official-source checks and a confirmed
  [Agent update handoff](web-updates.md), with Site/Profiles/Bundle Recipe hierarchy.
  Updates are performed by the Agent after the human sends the instruction.
- `/operations` and `/apps`: real Console/host/history and Vault documentation
  entrypoints. Browser-only command playback and speculative mutation controls
  have been removed. No arbitrary Web application host is provided.

Empty sources show an empty state. Read failures show an error, never a fabricated
zero count. Overview service failures are independent; available sources remain
visible with `status: partial`. Daily data pages use only the persisted default Profile, with
server-side search and **載入更多** pagination. Times are displayed in Asia/Taipei
with seconds; reading a page does not change source observation times.

## HTTP adapters

Reuse the shared domain interfaces directly for recipes and local agent programs:
`recipe_catalog.catalog(profile.root)`, `profile.services.notifications.list()` /
`todos.list()`, `profile.retention.query()` and `profile.retention.runs()`. These
are the checkout-level interfaces documented in the [capability map](agent-capabilities.md),
[recipe catalog](recipe-experience.md), [Services](services.md) and
[Retention](retention.md). The Web adapter adds presentation summaries and pagination,
not another authoritative store or a new recipe execution service.

Authenticated HTTP clients may use these read adapters:

| Route | Output |
| --- | --- |
| `/api/v1/workspace/summary?profile=NAME` | `host_count`; independent `components.notifications/todos` with status and first five objects |
| `/api/v1/workspace/recipes?profile=NAME` | Projected static recipe catalog and source status; no private source directories or runtime bindings |
| `/api/v1/workspace/work?profile=NAME` | Saved notification and todo objects |
| `/api/v1/workspace/retention?profile=NAME` | Retained record metadata, not full payloads |
| `/api/v1/workspace/logs?profile=NAME` | Saved run metadata and deduplicated Console history references |
| `/api/v1/updates` | Installed version/commit/support evidence; [check API](web-updates.md) |
| `/api/v1/library?kind=docs\|learn\|skills` | Public local Markdown index with `items[].path/title` |
| `/api/v1/library/content?path=docs/cli.md` | Public allowlisted Markdown `{path,content}` as JSON |

Workspace routes require an administrator session or the independent launching-agent
capability. The site-edit capability alone is insufficient. Library routes serve
public product guides only: `README.md`, `docs/**/*.md` and `skills/**/*.md`.
Symlinks, traversal, private profile files, repository metadata and arbitrary paths
are rejected. A source document over 2 MiB is rejected with 413. Existing security
headers and `Cache-Control: no-store` apply.

List adapters return `schema_version: 0.1.0`, `profile`, `read_at`, `status`, `items`,
`total` and nullable `next_offset`. `offset` defaults to 0, `limit` to 100 (1–250).
`q` performs a case-insensitive metadata search before pagination (at most 1000
characters). Work supports `kind=notification|todo`. Recipes/logs support exact
`item_id` selection. `scope=bundle` on the Recipe list uses the checkout catalog without opening a
Profile; `scope=user` excludes Bundle recipes from the default Profile catalog.
`profile` omission otherwise uses the current default; unregistered
names fail rather than selecting another Profile. Catalog status and errors are
preserved even when a filter yields no entries. Results are live reads rather than
a frozen cursor snapshot; concurrent changes can change offset boundaries.

Unauthenticated reads return 401. Unknown sections/documents return 404. Invalid
arguments or Profile configuration return 422; storage failures return 503. Overview
component failures and missing recipe history in the log view yield a partial
response, with available evidence preserved. Raw exception strings and private
filesystem paths are not used as storage-error messages.

## Delete saved activity

Open **活動與紀錄** at `/logs`, leave the cutoff date blank, select the rows to
remove and choose **刪除**. Filling the date switches this action to the
cross-page date preview, regardless of the checked rows.
**全選** selects rows on the current page of the filtered list. Review the Profile
and row count in the confirmation. Deletion applies to the whole execution, so
linked tasks, hosts, batches or rivers can be removed even when they are outside
the current page. After a deletion the list discards the selection and keeps the
search. If the last page is emptied, it opens the last available page.

The administrator-authorized endpoint is
`POST /api/v1/workspace/logs/delete?profile=NAME` with `Content-Type: application/json`.
Read `GET /api/v1/workspace/logs?profile=NAME` for each exact `activity_kind` and
`id`. After the human confirms the Profile and whole-execution scope, send a
list of 1–250 distinct kind/UUID pairs. The supported kinds are `plate`,
`observation`, `staged` and `console`.

```json
{"confirmed": true, "items": [{"kind": "observation", "id": "5807f8a4-ad81-4a35-87b4-dde4dfacba88"}]}
```

The server follows saved IDs, task receipts, batch membership and river
associations. It removes linked host results, raw JSON (including recipe meal
wrappers), owned offline report artifacts, linked scheduler error files,
authoritative Retention, owned operation intent/outcome journals and Console history. A scheduled batch can span multiple
staged rows. Attention baseline references, other executions, human notes and
scheduler attempt state are preserved. Older scheduler errors without a saved
batch ID remain in history.

The server validates the entire selection before deleting evidence. HTTP 409
reports an active execution or publication, evidence shared with an unselected
execution, or an out-of-scope or inconsistent selection. Write and unknown
execution modes can be deleted when their membership is established. A Console shared across Profiles is protected from this action.
Managed Console worker processes and pending interactions are checked before
their rivers can be removed. Missing confirmation and malformed selections return 422.

The Web server accepts one activity deletion at a time through receipt and
consumer delivery. During that interval a second deletion or date preview
returns HTTP 409 with `activity_delete_busy`. Read the administrator-authorized
`GET /api/v1/workspace/logs/delete/status` for the installation-wide `busy`
flag. On entry, the activity list checks this flag before loading rows or
offering deletion controls. Closing the page or disconnecting the browser
does not cancel a server-side deletion. A new tab or browser waits for the flag
to clear, reads the current list, and requires a fresh selection or date preview.
Only the initiating request receives the deletion receipt. A rejection for an active execution
ends only the current request and leaves its data intact. The response keeps
`detail: activity_execution_in_progress` and includes `blocker_count` and up to
12 `blockers`. Each blocker has a `reason` and can include the saved activity
kind, ID, start time, recipe reference, stage or owning plate. The page shows
links for identifiable records. A missing completion receipt describes the
saved state and cannot establish whether a worker is still alive. A terminal Web
plate receipt written after worker joins can establish that its owned Python
stages and explicitly linked observation batches have stopped, even when their
completion receipts are missing. Current Web workers, queued publication and
unknown local worker termination still block deletion. Standalone executions
without completion evidence and stages that can still receive human input
remain protected. This check verifies local execution ownership and does not
establish remote cleanup.

A 200 receipt returns `status` and the committed IDs in `records` (Retention),
`runs` (observation batches), `raw_results`, `scheduler_errors`,
`console_sessions`, `staged_executions` and `plates`. A storage failure partway
through returns `partial`. Review the receipt and refresh before confirming a
retry for entries that remain. Retention projection rebuild and consumer delivery
are reported separately in `projection_repair_needed` and `content_update_failed`.
Retention tombstones preserve event identity without the deleted payload. The
operation performs no managed-host connections. The Web backend must be running
the revision that includes the deletion endpoint.

Executions whose raw results were cleared under the previous Web workflow
can be selected for full deletion. Their saved WorkflowRiver identity can
identify the owned operation journal after the raw file is gone.

### Delete activity through a date

Choose **刪除截止日期（含當天）**, set **類型**, and click **刪除** to review the preview. The
default **全部** includes all three types. **餐盤** selects Web plate executions.
**Recipe** selects standalone observation batches and staged Recipe executions,
both shown as **Recipe** in the list. Interrupted records display **已中斷**
next to their type. Standalone staged Recipe activity displays the title and
overall status saved with the execution. Follow the activity link to the
execution history for individual outcomes.

When operational Recipes return an optional `activity_summary`, the logs API
exposes the exact saved text with its host and Recipe reference in
`recipe_summaries`. The list renders it as plain text. Existing runs and
results without this field have no Recipe-authored explanation. This text is
part of the activity receipt and is removed with the activity. See the [Recipe result contract](recipe-execution.md).
**Console** selects standalone rivers. Saved records linked to the same
execution are counted together and are removed with the execution. A plate uses
its saved start time, a standalone Recipe uses the earliest linked batch or
stage start, and a standalone Console uses its saved creation time. The cutoff
includes the entire selected date in Asia/Taipei and covers all pages and
search results in the Profile.

**Recipe** and **全部** also include old host collections whose saved evidence
has no execution or river association. These entries use the saved collection
time, and the preview lists them separately as **舊蒐集資料** (`counts.legacy`).
Confirmation removes the local read-only Retention and raw results matched by
saved IDs, including collections for which only one of those remains. A date
alone cannot establish that a collection has no associated execution. Evidence
claimed by another execution, an operation journal or a retained baseline is
excluded from this cleanup.

The preview shows counts by type and reports groups excluded for unfinished
work, shared evidence, out-of-scope associations or unchecked interrupted
batches. Confirmation revalidates current membership and ownership before removing data.

Read `GET /api/v1/workspace/logs/delete/preview?profile=NAME&through_date=YYYY-MM-DD&kind=all`.
The supported kinds are `all`, `plate`, `recipe` and `console`. The response
contains `count`, `counts` by type, `skipped` by reason and `selection_digest`.
Review the Profile, inclusive date, kind, counts and cascade with the human,
then POST to the deletion endpoint with `confirmed: true`, the same
`through_date` and `kind`, and the returned `selection_digest` in place of
`items`. **含已中斷** is unchecked by default. Set `include_interrupted=true`
on preview and send the JSON Boolean `include_interrupted: true` on
confirmation to include administrator-marked interrupted observation batches
alongside other activity covered by **Recipe** or **全部**. Date
selection is resolved server-side and can exceed 250 activities.
A change in selection or its saved associations returns HTTP 409 with
`activity_date_selection_changed`. The deletion receipt reports the committed
IDs. The logs listing advertises support with `activity_date_delete: true`.

### Mark unfinished observation batches as interrupted

The administrator API can record an interruption for eligible standalone
observation runs. Review the Profile, batch count and start-time range before
confirming. The **活動與紀錄** list displays the resulting state beside
**Recipe**. The server checks saved worker PIDs or checks standard
local Recipe and inventory launcher processes for historical batches that
lack a PID. It excludes batches owned by plates, staged executions, scheduled
dispatch or linked Console rivers. Unavailable process inspection prevents
marking legacy batches. A PID check is local and does not establish remote
cleanup or infer how the original work ended.

Use the administrator-authorized
`GET /api/v1/workspace/logs/interrupt/preview?profile=NAME&through_date=YYYY-MM-DD`
for the exact selection digest, count, first and last start times, and active
worker count (`skipped_active`). Send the same cutoff and digest with
`confirmed: true` to `POST /api/v1/workspace/logs/interrupt?profile=NAME`.
The server revalidates the selection and returns the affected run IDs in
`runs`, the write status and the separate content publication flag.
If an archive update fails partway, the receipt identifies the changes already
committed. Reopen the preview before confirming a retry.

The update writes a human-confirmed `interrupted` status and an
`interrupted_at` timestamp. Raw results, archived Retention and existing
host receipts are preserved. An unreported target becomes failed with
`execution_marked_interrupted`. To include the marked batches in date cleanup,
check **含已中斷**, click **刪除**, and review the preview before confirming the
separate deletion request. Review the full count because it also includes other
eligible activity of the selected type. All deletion protections still apply.

## Compatibility and verification

Synthetic roadmap modules, host drafts and browser-only playback were removed from
the served assets. Old synthetic recipe/log IDs no longer resolve. No saved user
data is deleted or migrated. Recipe execution, service lifecycle mutations,
generic service transfer/archive/import/delete, automatic upgrade and arbitrary Web app hosting
are outside these workspace adapters. Existing Core/CLI capabilities retain their
own scope; use their canonical workflows rather than inventing browser writes.

`tests/test_workspace_web.py` exercises authorization, exact Profile selection,
catalog reads, service objects, saved-history projections, pagination, failures,
document path/symlink rejection and whole-execution deletion with synthetic data.
`tests/test_workspace.mjs` covers escaping, source rendering, unavailable versus
empty state, Profile-aware links, page-scoped selection, confirmation and post-deletion pagination. Native
SSH and remote privilege behavior are not established by these tests.


For incomplete-property causes, Web/CLI inspection and reference-IP recovery, see [result diagnostics](result-diagnostics.md) and [reference addresses](host-reference-ips.md).

## Host system profiling

The host's **系統全貌** tab reads saved inventory values, property-level failed or
uncollected attempts, original sample times and source record IDs. Eight domains
also expose partial and missing integrations. It performs no collection. See
[profiling HTTP/read contract](profiling.md) for authentication, Profile selection,
preview/pagination limits and unsupported contracts. The running Python server
needs the updated routes; browser refresh alone cannot load new backend code.


## Specialized sources in system profiling

The same host 系統全貌 tab now includes saved disk/RAID, configured MySQL replica,
local Linux account/group and visible process snapshots. Instance labels and
source-specific completeness are shown; recipe health is retained as data, not
converted to collection success. The profiling viewer does not run collectors; explicit menu execution is separate.
See [coverage and provider limits](profiling.md).


## Policy/configuration evidence labels

Policy rows now label configured, context-qualified effective, runtime and operator
context evidence. Expand 收集範圍與查詢證據 for the source scope and safe query
argv/timestamps/exit/termination state. Full tool streams and config dumps are not
rendered. Complete means acquired projection, not secure policy or synchronized
time; omitted details/missing providers remain visible. See [policy guide](linux-policy-profiling.md).

## Recipe menu and human-confirmed execution

The [recipe menu 0.1.0](web-recipe-menu.md) now delivers the planned
Web selection workflow: recipe purpose/limits, suggested combinations, the shared
39-capability blueprint, exact targets and inputs, review/confirmation, serial
runner progress/stop and saved receipts. This is separate from read-only saved-data
and profiling views. Opening a viewer or history never collects or retries work.
The original profiling blueprint remains the Bundle target, not a claim that all
current capabilities are complete.

## Recipes and execution plate

Use the [Recipes category guide and plate selection](web-recipe-menu.md#recipe-categories-and-plate-selection).
Recipes shows coverage and custom category management. The execution plate shows
a searchable category-filtered list of Recipes and meals, host choices and a
two-column selection summary. Host choices do not display login accounts.

## Recipe activity names

Activity entries prefer the same human-facing titles used in the Recipes picker.
Web-selected meals appear alongside their executed recipe titles; the original
`recipe_reference` remains secondary text and is still searchable. New confirmed
Web runs snapshot per-task `title` and `meal_titles`, so subsequent recipe/meal
renames or deletion do not relabel those runs. Existing runs resolve currently
available recipe/meal metadata without rewriting saved evidence; unavailable
recipes fall back to the exact reference. Console titles/history links are unchanged.

`GET /api/v1/workspace/logs` returns `title`, `recipe_title`, `meal_titles` and
`recipe_reference` on recipe entries. `opsfeast.recipe_activity.history_labels`
uses the existing Profile and RecipeRuns read interfaces; `meal_labels` follows
nested membership without executing recipes or exposing private variables.
These are checkout-level presentation helpers, not a new retained-data schema.

Activity summaries separate host completion, collection/advisory/report stages and
retention/downstream receipts. Web plate entries expose `web_run_id` from their
saved observation-to-execution association. Observations with the same Web
execution ID appear in one activity row. Its host-results disclosure loads a
full-width W2Grid on first expansion. The toolbar defaults to **樹狀** (Tree).
Expand a host ID to view its saved results in Recipe path order. Choose **平面**
(Flat) to see each result alongside its host ID in one list. Flat view starts
sorted by Recipe path, so results for the same Recipe are adjacent across hosts.
Click a column header to change the sort. Each result shows its path, the saved task title
when available, and collection coverage. A successful result displays **全部** and
other outcomes display **部分**. A meal wrapper is omitted when every child
matches a saved result in the same batch, host and meal, and the wrapper has
no distinct error or storage issue. Other wrappers appear as **餐盤彙總**.
Double-click a result row or select it and choose **開啟結果** on the
toolbar to open its saved result in a new tab. The activity timestamp links directly to
`/recipe-plate?profile=NAME&run=UUID`, with the shared progress and host task
results. Summary titles open the exact Recipe page in a new tab (`target=_blank`,
`rel=noopener`) using `recipe_reference`,
not to the run. The list has Time, Source and Summary columns; it has no separate
Status column. Console/CLI status remains inside its existing detail disclosure.
The plate counts hosts whose execution ended, hosts currently executing and,
when applicable, hosts still waiting to start. Collection coverage is shown
separately in the grid.
The execution page reads the selected-entry API only when an incomplete host task
is expanded, with `item_id=OBSERVATION_ID&host_id=HOST`. Both result links and
summary targets are restricted to that saved host, including before the six-file
read limit. Its stage/receipt summary appears inside that task, beside diagnosis;
no all-host summary is inserted above task cards during loading.
Missing summary reads show an error without hiding the river or task results.
CLI-only observations have no Web run association and retain their diagnosis
entrypoints. Console links are unchanged. The list uses saved run metadata; selecting an entry
reads at most six incomplete-host result files and shows at most 20 incomplete hosts
with explicit omission counts. Missing raw evidence stays unknown. For CLI-only entries, JSON remains in
the closed advanced disclosure. Reuse `recipe_activity.activity_summary` and the
existing workspace logs API; reads never reconnect, retry or rewrite observations.
Web date/time rendering uses the shared `formatDateTime`/`formatTime` helpers with
Asia/Taipei, seconds and the 00–23 hour cycle, including execution and Console views.

## Activity pagination and deferred results

The Web list requests 25 entries per page with Previous/Next links, retaining
search and Profile scope. It replaces the page rather than accumulating rows.
The existing API accepts `offset` and `limit` (1–250; default 100). Initial lists
read observation metadata, Web labels and Console references without scanning raw
operation results. Recipe entries have `results_loaded: false` and empty
`result_links`; this is deferred evidence, not proof that no results exist.
Expanding the closed result-count disclosure reads the exact `item_id` and
shows its result count/links. A failed read stays visible and can be retried by
closing and reopening. Selected recipe reads skip unrelated Console enumeration.
An optional `host_id` requires logs plus `item_id` (otherwise 422) and scopes
the selected recipe’s targets, links and bounded raw summary to that host.
Metadata catalogs are still read dynamically; no persistent cache or weekly
archive is introduced, and pagination is not a stable historical snapshot.

Single-host task cards use a focused explanation rather than the batch summary:
no one-host totals, repeated headings or raw receipt JSON. The explanation
deduplicates stage/gap reasons, names advisory-cache waiting and download timeouts,
and separates incomplete assessment from saved data. Asynchronous detail reads
patch only the card body, preserving the clicked summary and page position.
Original evidence and report artifacts are not rewritten. The unfinished-task
jump list is removed. Card labels give one outcome; the body omits duplicate
overall status and successful receipts while preserving processing problems. Host
links open separately. Package counts describe acquired installed-package input
records, not findings or evidence that all packages were assessed.

*Last modified: 2026-12-24 12:28:48*
