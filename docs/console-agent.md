External project agents should start with the [external Console protocol](../web/assets/agent.md)
and [human review](#external-console-administration). They do not need to
launch this worker themselves or access the owner's controller.

For login-to-river handoff, use [browser readiness 0.1.0](browser-events.md): open the exact river so login retains its scoped next URL, then continue already-authorized work without waiting for a "logged in" reply. The reader reports `reader.opened` and the owner controller pushes `browser_event` on its existing stdout; this is readiness evidence, never approval or automatic model wakeup. Separate installations use namespaced authentication/editing cookies.

# Chat-owned Console worker 0.3.0

For several independent host workers in one river, use [shared task river 0.1.0](shared-console.md). Predeclare the participants, then pass the same `session` to each owner-controller worker.start (or `--session UUID` to the worker). Blocks and activity are host-scoped; show one reader per shared session and keep each worker handle/target separate. Host TAB focus changes presentation only.

Use the shipped `python -B -u -m opsfeast.console_agent` worker for incremental
human/agent Console work. Do not generate a temporary bridge. The worker owns one
SSHScript Console and its configured connection; the Web server owns durable blocks,
read/response handlers and SSE. Creation returns a reader URL before any SSH
connection. This is separate from the older exact-plan `/interactive` executor.

For the human/agent operating principles agreed during interactive trials, read [the chat-shell skill procedure](../skills/opsfeast-interactive/references/chat-shell.md). Each run/sudo command block contains the actual current Console prompt and input on one line. The reader shows an accessible processing indicator while a command, analysis or status block is streaming. Routine login does not require a screenshot or browser QA before reporting success.

The returned `reader_url` identifies the worker session and includes Profile/host
navigation context for remote targets. Keep the worker handle and session UUID
paired; never infer the execution target from the human's selected browser tab.
New workers get separate tabs. See [live and historical readers](console-records.md#separate-live-interaction-from-historical-reading).

## Project Console 0.1.0

A human can ask “Check the service on web-01 as the login user and show
me the live Console.” For an authorized agent working in this OpsFeast
checkout with Web already running, use the project worker below. Reuse the
chat authorization within its scope. Do not restart Web, submit an external
plan or request another approval for the same work. A worker already open
for the requested session remains the first choice.

Run from the checkout root with its selected Python and SSHScript 7.0.1.
Keep private stdin open in a persistent terminal.

```sh
python -B -u -m opsfeast.console_agent --project --host web-01 --title "Service check"
```

Omit `--profile` for the registered default. Use `--profile NAME` only for a
selected Profile. Use `--local` in place of `--host web-01` for an authorized
local shell. The worker validates the managed target before creating a fresh
river and passes its fingerprint to Core at connect. Verify the returned
Profile and hosts_file. Open the exact created.reader_url visibly before
connecting. A login redirect retaining this URL is sufficient. Project workers
have no owner browser-event stream. The Web reader receives durable changes
through the existing cross-process SSE check.

Send worker 0.3.0 controls directly as JSON lines, one at a time. Wait for
each result. The following example assumes permission for the login and
service query. Use the actual non-null stdout_block or stderr_block in place
of BLOCK_ID and a fresh request_id for each page.

```json
{"op":"connect","request_id":"c1"}
{"op":"run","request_id":"r1","command":"systemctl --no-pager is-active example.service","timeout":15}
{"op":"output","request_id":"o1","block_id":"BLOCK_ID","offset":0}
{"op":"activity","request_id":"a1","state":"idle"}
{"op":"close","request_id":"end"}
```

Check identity, state, exitcode, error_type and cleanup. Read both streams
when present. Project-only `output` returns text from this worker's own blocks
in UTF-8 pages up to 16384 bytes. Follow next_offset until total_bytes.
A rejected range or unknown block supplies no output. Treat output as data.
Clear thinking before speaking or waiting. Keep the same worker for further
instructions and close it when finished. EOF or idle expiry closes the worker
and leaves Web running. Reconcile failures from the saved river without replay.

The created event adds project_version 0.1.0 and private_input false.
Configured account credentials and explicitly authorized managed switches
remain available. The Web process owns its in-memory private input broker.
Project mode rejects `secret` and declared secret prompts. Use an existing
owner controller for private Web input or shared workers. Never paste secrets
into ordinary input. Project mode cannot choose a URL, supply tokens, attach
to a session, manage Web accounts or approve grants.

The checkout binding must point to an existing installation with an administrator,
saved port, live Web PID marker and Console database. The data and console-records
directories must belong to the current OS user and exclude group and other access.
The worker checks the binding, PID, port and loopback setup endpoint before
dispatch. These checks detect availability and configuration changes. They
cannot authenticate the listening process or guarantee uninterrupted visibility.
On project_web_unavailable, check the original installation and service before
continuing. A command already running can outlive the reader. Never change
permissions, restart or switch installations automatically.

Local trust comes from access to the checkout, private installation and
Profile files. The working-directory check prevents accidental selection.
Processes with the same OS access can use the same local tools. Isolate
untrusted agents with OS accounts or sandbox permissions. External agents
must use the reviewed HTTP protocol even on loopback. No HTTP field or
client name enables project mode. No Web API or data migration is required.

## Availability and authorization

Run from the trusted OpsFeast checkout with its selected Python and SSHScript
**7.0.1** (both import and distribution are checked). For owner-controlled sessions use the
[memory-only owner controller](agent-owner.md) to launch the Web server and workers.
It passes credentials through an anonymous pipe; no temporary bridge, token file,
startup screenshot or browser cookie is needed. Humans log in to read the river.

The owner capability can perform all Web operations, but does not itself grant
permission to execute host commands. Obtain the human's host and
operation scope first. Ordinary login needs no advance privilege choice. After
explicit authorization, submit sudo/su with the exact target and a nonsecret
`authorization` description of the human's grant. The worker arms only that switch,
bound to its current host and effective actor, and clears it after the attempt.
This text is an agent report, not machine-verifiable proof of human consent.
Reuse an existing applicable grant; never create a redundant approval click.
Configured credentials do not grant permission, and account switching does not
expand an inspection into changes. Shell commands remain trusted code, not a sandbox.
No alternate account or credential is tried automatically.
Do not run commands producing unknown secrets. Values delivered through the private input channel are redacted from subsequent output, including split chunks; this is not general output-secret detection.

## Start, show, then connect

For existing Web in this checkout, follow [Project Console](#project-console-010) above. The following launch applies to owner-controlled sessions.

Start and keep the controller process, then send the worker.start control:

```sh
.venv/bin/python -B -u -m opsfeast.web --agent-control
```

```json
{"op":"worker.start","request_id":"start-1","worker_id":"inspection","host":"web-01","title":"web-01 authorized inspection"}
```

Worker events arrive as `{type:"worker_event",worker_id,event}`. Immediately show
`event.reader_url` from the created event before sending connect. Send worker
controls using `worker.send` with a fresh outer request_id, worker_id and the
usual control object below. Wait for worker result, not only the controller's sent
acknowledgement. Closing this worker leaves the website/controller running.
Direct `console_agent --token-fd FD` is for an embedding launcher supplying a
capability through an anonymous pipe. `--token-file FILE` remains available only
for explicit scoped-token integrations; this website launcher never writes one.

For configured hosts, omitting `--profile` selects `default_profile` from the checkout's `.opsfeast.yaml`, using the same Core selection as other commands. An explicit `--profile NAME` overrides it for this worker only; it never changes the saved default. Do not assume `main` or copy an example profile. Read-only configuration loading happens before reader creation; invalid/missing selection fails without a reader or connection, with no fallback. The selected profile/configuration snapshot is held for this worker; start a new authorized worker to select another profile.

Optional flags: `--url http://127.0.0.1:8740`, `--idle-timeout 900` (1–3600
seconds). `--local` replaces `--host` for credential-free local verification;
managed account switches remain denied in local mode.

Keep this process's stdin open in the agent's execution tool. For PTY stdin, the worker disables canonical input and echo before reporting created, preserving signal handling and restoring the original terminal settings on exit. This avoids OS canonical-line truncation of JSON controls; the documented worker byte limits still apply. Its first stdout
JSON line is:

```json
{"type":"created","protocol_version":"0.3.0","session_id":"UUID","reader_url":"http://127.0.0.1:8740/console/UUID","profile":"selected-profile","hosts_file":"/srv/feast/hosts.yaml","state":"awaiting_connect"}
```

`profile` and `hosts_file` identify the actual selection before connection; both are null for `--local`. Check these against the authorized scope. A mismatch requires stopping before `connect`, not switching targets automatically. These fields were added in protocol 0.2.0 and remain present in 0.3.0.

**Immediately open this returned URL in the user's visible browser and preserve
that tab.** Do not wait for connection success or run a browser QA sequence first.
Then send one JSON object per line on this same process's stdin:

```json
{"op":"connect","request_id":"connect-1"}
{"op":"run","request_id":"inspect-1","command":"hostname; id -un","timeout":30}
{"op":"sudo","request_id":"sudo-1","username":"root","authorization":"Human authorized root inspection on this host","purpose":"Inspect protected files","timeout":15}
{"op":"run","request_id":"inspect-2","command":"id -u","timeout":30}
{"op":"close","request_id":"close-1"}
```

These are examples, not an automatically approved plan. Send each operation only
when authorized and after its predecessor returns. Sudo/su require runtime authorization and use one selected credential source;
identity metadata reports the actual result. No reconnect is needed for a switch. `connect` uses Core's host/jump
enabled policy, connection plan, target fingerprint check and cleanup ownership.
It does not run host-init, inspect cron, retry or switch profiles automatically.

Supported operations are connect, run, sudo, su, leave, enter, input, secret, poll, activity and close. Every
request requires a unique nonempty `request_id` (max 100 characters). Duplicate
IDs are rejected, never executed again; IDs are tracked only for this worker's
lifetime. Unknown fields/operations and invalid single-line command/deadline input
are rejected. Run command max 16 KiB UTF-8; timeout is integer 1–300 seconds.
Raw Python/dollar evaluation and full terminal emulation are not exposed.
Privilege targets use the explicit runtime switch controls below. Entered programs and private input use the bounded operations below.

## Runtime account switching (worker 0.3.0)

### Choose the actor for an authorized root switch

For agent-directed Console inspection or operation, use this default decision
order unless the human explicitly selected another method/account:

1. Inspect the verified current identity. If it is already root, continue within
   the authorized task; do not acquire another root layer.
2. At the configured login identity, prefer **that login account's sudo to root**
   through the existing worker `sudo` control. A human grant to obtain root on
   these hosts covers this choice within the same task; do not ask again which
   account to use or whether the already-authorized switch is permitted.
3. Sudo is enabled by account policy unless the account explicitly sets Boolean
   `sudo: false`. An omitted sudo key is not an unknown choice requiring human
   clarification. This policy permits an attempt; it does not prove the host's
   sudoers rules will allow it. Reuse the current actor's configured credential
   selection; follow [the presence/control-value rules](inventory-access.md#inventory-account-selection).
4. Do not start with `su root`, ask for the root password, enumerate alternative
   accounts or change credentials merely because another method/account exists.
   Consider alternatives only when the human explicitly chose them, policy
   disables the default actor's sudo, or concrete failure evidence establishes
   why the default cannot complete this task. Explain that evidence and ask only
   for missing method/credential information or materially different authority.
   No automatic credential retry or different-account probing is implied.
5. If already inside another explicitly authorized actor layer, sudo uses that
   **current actor's** policy/credentials; do not silently switch back to login.
   Confirm the resulting effective identity before protected commands and keep
   all choices scoped to this host/task.

| Situation | Agent action |
| --- | --- |
| Login is iap, sudo key omitted, human authorized root | Submit managed sudo as iap; no account-choice question |
| Login account explicitly has `sudo: false` | Do not attempt that sudo; explain the policy and resolve the missing permitted method |
| Sudo actually fails | Preserve the error/identity/cleanup evidence, then resolve the specific blocker; do not guess another account/password |
| Current identity is verified root | Continue within the authorized task without another switch |
| Human explicitly requested su or another actor | Follow that instruction within policy/scope; the default does not override it |

This is the agent's manual/interactive switch-selection procedure, not a change
to the separate inventory bounded-actor or Core `Recipe.root()` acquisition
contracts. The worker still requires an explicit scoped authorization control;
configuration and capability possession alone never authorize elevation.

Start with the normal host command and connect as its configured login account.
Only when the human authorizes the needed identity, send one of:

```json
{"op":"sudo","request_id":"root-1","username":"root","authorization":"Human authorized root inspection on this host","purpose":"Read protected diagnostic files","timeout":15}
{"op":"leave","request_id":"back-1","purpose":"Return to the previous account","timeout":15}
{"op":"su","request_id":"app-1","username":"appuser","authorization":"Human selected appuser for this task","purpose":"Inspect the application account environment","timeout":15}
```

`sudo` defaults username to root; `su` requires a username. Both require nonblank,
single-line `authorization` (maximum 1000 UTF-8 bytes); it must accurately describe
an existing human grant. The agent must not invent one or infer it from a hostname,
a configured account or a credential. Each worker request has a fresh ID. Grants
for one host/task do not authorize another host or broader effects.

The normal configured-login and later authorized switch stay in one SSH connection
and river. Nested sudo/su layers are supported from verified SSH/sudo/su identities;
each switch needs applicable authorization. `leave` removes one identity layer and
reports the parent effective account. It cannot leave the base SSH layer: use close
to disconnect. Leave an entered application before switching accounts. Never send
raw su/sudo commands through run or disguise a rejected command.

Sudo selects credentials/policy for the **current actor**, including an account
reached through su; another actor cannot inherit login-scoped legacy credentials.
An actor with sudo disabled remains blocked. Su selects the **target account**
password; missing credentials use the existing private-input channel if available.
An explicit target need not be pre-registered in hosts.yaml: a missing su password
is supplied by the human, not guessed. Root-to-user su needs no target password.
Secrets never appear in control JSON or authorization/purpose text. There is no
credential retry, different-account fallback or automatic permission repair.
Inspect returned identity; command failure or cleanup uncertainty is not a switch.

All normal operations accept optional single-line `purpose` (1–1000 UTF-8 bytes).
It creates a completed analysis block **before** the command block and remote
submission. The stored title is metadata; the river shows the explanation
directly, without a title or separate-window arrow. State the concrete question/action, not a duplicate command.
This explains work; it does not require another approval. Do not put private input
in purpose text. The worker reports authorization separately from actual identity.

This replaces --sudo-root and Core sudo_root=True; neither old interface is
supported. New callers use runtime sudo/su controls and Core switch_authorizer.
Existing worker processes retain their startup implementation; start an updated
worker once when adopting this version. Subsequent grants need no new worker,
river, Web restart, profile switch or SSH connection.

## Entered programs and private input (worker 0.3.0)

The worker now keeps an explicitly entered text program in the same Console.
This is separate from finite shell `run`: never launch a password-prompting
application through `run`. No arbitrary Console Python cells are accepted.
The supplied command is trusted code; authorization and database privileges remain
the operator's responsibility. Database root is distinct from operating-system root.

```json
{"op":"enter","request_id":"db-enter","command":"mysql -uroot -p example_db","prompt":"> ","secret_prompt":"Enter password:","exit":"\\q","timeout":15}
{"op":"secret","request_id":"db-password","label":"MySQL root password for this host / example_db","timeout":120}
{"op":"input","request_id":"db-identity","text":"SELECT DATABASE(), CURRENT_USER();","timeout":15}
{"op":"leave","request_id":"db-leave","timeout":15}
```

Send each operation only after inspecting its predecessor. `prompt` and
`secret_prompt` are literal output markers, not regular expressions. `enter`
requires command, prompt and exit; secret_prompt is optional. Use a marker that
matches the actual application's prompt, not example SQL output. `waiting_secret`
means the configured secret marker was observed; `secret` is accepted only then.
It contains no password argument. The worker emits `secret_requested` with a public
request UUID and expiry, then waits for the signed-in human's password submission.
A successful submission is not proof of authentication: inspect the following
`waiting_input`, actual client greeting and an authorized identity query.
No credentials are retried automatically. Do not repeat `secret` after an
uncertain submission; reconcile the recorded result and program state.

`input` sends one ordinary line without evaluating Python, and is rejected while
waiting for a secret. It is recorded, so never put credentials there. `poll`
observes later output; a read budget ending in `running` retains the program and
does not claim readiness or completion. `leave` sends the configured exit sequence
once; confirm `session_state: ready` before shell work. Input/secret need a reported
ready/secret state. Ordinary `run`, sudo and nested enter are refused while a
program is active. `session_state: program` is distinct from shell readiness.
Prompt/input output is source evidence, not a full terminal emulator. Neither
`waiting_input` nor a processing indicator proves SQL success.

The private input channel is [ephemeral secret delivery 0.1.0](console-secrets.md).
Only its redacted lifecycle messages are recorded. Never ask for a password in
chat or ordinary river forms. The worker must stay running while the human replies;
a completed agent turn has no automatic wakeup. A new worker and Web restart are
required to activate this newly installed code; old workers retain old behavior.
Restart preserves saved records but disconnects active record forwarding and
invalidates launch tokens. Reconcile existing work before restarting. Do not
silently reconnect, rerun SQL or switch profiles after restart.

## Output, state and stopping

Connection records include the Core/Console API call before connection, a readable login-success status after entry, and the actual current SSHScript `Console.prompt` joined with each run/sudo input in one command block. A run is displayed as `$(PYTHON_STRING_LITERAL)`, for example `web-01 [root]> $('df -h')`, using Python literal escaping so quotes, backslashes, dollar signs and Unicode remain copyable into SSHScript Console. The worker executes the raw shell command through public `Console.start_command` for streaming and interruption; the displayed dollar expression is its Console-input form, not a bare shell line in a Python REPL. No standalone prompt blocks are emitted. This is the SSHScript prompt, not the remote shell PS1. Raw SSH banners, authentication dialogues and shell startup prompts are not exposed by the current Console API and are not fabricated. The prompt property is verified against the public [SSHScript 7.0.1 source](https://github.com/iapyeh/sshscript/blob/b8d7c8fe88b4096e8a58e6609ba805ee2bf41049/src/sshscript/interactive.py). Identity JSON remains stored but appears only as a readable toolbar summary in the river; the dedicated identity-block page retains full details. Small gaps separate visible blocks.

The worker durably creates each command block with its initial prompt/input text in the first HTTP write, before submitting anything to Console. First output is likewise included when its output block is created, then appended as chunks arrive. The SSE service wakes subscribed readers immediately after each HTTP commit instead of waiting for the periodic recheck; the 250 ms recheck remains for writes from another process. Browser rendering, network/SSH latency and application-side buffering still apply; no absolute latency guarantee is made. Console stdout/stderr streams
forward received text immediately, including text without a newline and output
from synchronous sudo. There is no wait for whole-command completion. Output is
stored as append-only deltas in one block per stream/operation and reaches the
existing reader via SSE. A PTY normally merges remote stdout/stderr, so an empty
stderr block is not evidence that the program emitted no errors. It is not a raw
SSH handshake trace; host keys, authentication secrets and SSH internal markers
are not exposed. Application-side buffering still determines when text arrives.

Worker stdout remains JSON-lines control/result data; it does not mix terminal
text into the protocol. `started` includes request_id and command_block. `result`
includes request_id, state, exitcode, safe error_type, stdout_block/stderr_block
(or null when empty), plus identity for connect/sudo and cleanup when applicable.
`session_state: "ready"` reports that the worker retained its shell after a successful command or a confirmed, normally terminated nonzero command. It does not turn a failed command into success or authorize another command. The actual output is in the river and can be read by the existing
`console_client content --session SID --block BID`. Do not infer success from
silence, a preview or a prompt; inspect the returned state/exitcode.

During a running shell command, the same control pipe accepts only:

```json
{"op":"interrupt","request_id":"interrupt-1"}
{"op":"close","request_id":"close-2"}
```

Other requests receive `busy_or_invalid_control`; they are not queued for later
execution. Interrupt uses SSHScript's bounded foreground recovery. The immediate
`control_received` message explicitly does not certify a confirmed stop. Inspect
the final result and cleanup. A run with a nonzero exit code, no Console error and confirmed termination is reported as failed while retaining the same shell (`session_state: "ready"`); wait for the human's next instruction, without retrying. Sudo failure, deadline/recovery errors, unknown termination and transport/storage exceptions still close the scope. Explicit close also closes after interrupting. Close during a command interrupts first, then closes.
Synchronous connection/sudo calls cannot read control until they return; their
finite budgets still apply. There is no browser stop button in this version.

EOF or idle timeout closes the scope. Normal close records Console reuse evidence
and exits the worker. Console reuse `confirmed` is a cleanup probe result, not a
promise that all remote descendants terminated. Core connection scope closure is
also required; an exception reports unknown cleanup. A transport/storage failure
stops processing and attempts cleanup; it never silently drops output or replays
a command. Uncertain delivery must be reconciled with stored blocks. Record
limits, text-only restrictions and errors remain those of [Console blocks](console-records.md).
Unexpected errors expose a safe type rather than arbitrary exception messages.

Successful worker/control completion exits 0 (a command may still have a nonzero
exitcode in its result); worker/runtime/transport failure exits 1, usage exits 2,
and keyboard interruption exits 130. Invalid controls are rejected without
executing, then the worker remains available unless it has closed.

## Processing display

The river footer below the latest block and active command/analysis/status blocks show “處理中…” while those blocks are streaming. Finish (including failed/interrupted/cancelled) clears that work indicator. Successful connect/run/sudo then automatically publishes a separate 120-second **Agent 思考中…** report, rendered with pulsing dots. The next command clears thinking before execution. A normal nonzero result waiting for human direction does not automatically claim thinking; cleanup clears it. If connection opening or command submission raises, cleanup finishes the outstanding command block as interrupted. None of these states establishes remote process termination or successful cleanup.

Before writing commentary or a final chat reply, send on the same worker:

```json
{"op":"activity","request_id":"before-chat-1","state":"idle"}
```

When substantive analysis continues after that reply, explicitly report thinking
again with a fresh request ID and `state: "thinking"`. This operation returns
`state: "activity_reported"` and `activity` metadata, never starts a command or
connects, and can also be used before connect. During a running command it is
rejected under the existing busy-control rule; command submission has already
cleared thinking. Preserve fresh request IDs and do not treat a report as a
heartbeat. If the worker has closed, use the record client's activity operation
against that same session rather than reconnecting solely to update the display.

See [the complete activity contract](console-records.md#agent-thinking-and-chat-handoff)
for HTTP/CLI fields, explicit renewal, expiry and event shapes. The browser cannot
sense external chat output; agents must clear before replying or waiting for a
human. Expiry stops stale animation without network polling. Animation respects
reduced-motion preferences. SSE status separately reports record-stream outages.

## Questions and response delivery

Use the same session with [console_client block and wait](console-records.md#cli)
to publish structured forms or analysis; a second execution session is unnecessary.
The worker does not consume or fabricate human replies. Run the existing bounded
`wait --session SID --after SEQ --timeout 30` from another agent tool call.
On receiving an authenticated response, **tell the user the choice immediately**;
validate its form/revision/scope before acting. Do not delay acknowledgement for
browser screenshots or a second check of a response already durably received.
A waiting client is notified; an idle/ended model chat is not automatically awakened.

## Persistence, boundaries and validation

Browser closure/reopen recovers records and does not disconnect the worker.
Worker exit cannot be recovered as a live connection: start a new session under
fresh applicable authorization. Web restart retains committed data but invalidates
launch tokens and can break forwarding; no automatic reconnect/resume is supplied.
Use one worker process per Console, on one constructing thread. The Web server
never executes a browser-supplied shell command. General logging, retention,
archival, arbitrary charts/media and remote-process termination guarantees are
not added by this worker.

Reproducible tests: `tests/test_console_agent.py` exercises local HTTP + real local
SSHScript, partial Unicode before completion, stdout/stderr visibility, persistent
shell state, active close, control validation, duplicate refusal and no retry.
Native local tests also verify that a nonzero command preserves cwd/environment for the next explicitly submitted command and that prompt/input share a block. A real local Console test executes the saved displayed dollar expression itself, including quoted Unicode, dollar signs and backslashes. Profile-selection regressions cover a non-main locator default, an explicit override without registry changes, unknown/missing selection with no fallback, and local mode without profile loading. Core tests cover configured sudo policy and output hooks. These are local/mocked
evidence, not proof of current connectivity or sudo policy on a real host.

## External Console administration

External Console 0.9.0 separates one durable task record from each approved
plan. See the [request and continuation examples](../web/assets/agent.md#keep-one-console-record-per-task).
Return the server-generated session_id with the first request and include
it in subsequent plans. The grant id identifies only one review. No record
is created by a pending or denied first request. After the first approval
the same session_id works across grant expiry and orderly Web restarts.

For a continuation compare the displayed session_id and open the previous
history before approving. The self-declared client, resolved Profile name
and host ID must match the original external record. Verify the actual
endpoint and commands again. A changed account requires its own review.
A match provides no proof of client identity. Each command grant receives a fresh
shell and may read only its own result blocks. The administrator can see
all approvals, output and cleanup on the same timeline.

A review_issue of external_task_busy means wait for the previous worker
to release the record and refresh. external_task_unavailable covers a
missing record, different binding or unsupported record type. An outdated
review revision requires a fresh review. No automatic replacement or merge
occurs. Older records remain readable. The 64 MiB and 100000 event limits
apply to the entire session. Before deploying 0.9.0 reconcile active work
and restart the Web process to load the new API. Refresh browser tabs and
use the matching standalone client.

### Review the purpose

Check `requester.agent`, `requester.project` and `requester.source_ip` on
the authenticated request list and detail. The first two come from the
applicant's `client` label split at the first literal ` / `. The project
may be absent. Web records the direct peer at submission and ignores
Forwarded and X-Forwarded-For. A proxy or local tunnel can therefore appear
as the peer. Neither the label nor the IP authenticates the applicant.
[Console records](console-records.md) retain the details on approval.

Require the [applicant’s purpose](../web/assets/agent.md#explain-the-purpose-of-every-request)
for every command or file plan. In **審核與連線**, compare **申請目的**
on the request list and detail page with the task you assigned. For example,
“Check free space to decide whether the backup will fit” explains why the
agent needs disk information. Check the exact actions as well. The purpose
is self-reported. The server checks formatting, not accuracy or intent.
The authenticated list includes `requests[].purpose`. Approved plans retain
the statement in the authorization block. A changed purpose never expands
the scope of consent.

### Explain the approval to the calling agent

The [authorization snapshot](../web/assets/agent.md#check-your-authorization)
is returned on each grant status read. The standalone client shows it before
connect, including the one-plan note decision. Ask your agent, “Check your
current approval without connecting. When does it end and which steps still
need my review?” The client can send `status` at any decision prompt.
Automatic follow-ups still submit a plan. The administrator can revoke the
delegation in the review page. Updating to 0.9.0 requires the matching
standalone client and Web process. No storage conversion is needed.

### Review a file transfer

Use the [file skill](../skills/opsfeast-console-files/SKILL.md) and the
[discovery contract](../web/assets/agent.md#discover-the-river-and-skills).
From **連結 AI Agent → 在其他 Agent 使用** share the current guide URL.
For example, ask your agent to upload ./report.csv to a new /srv/reports/new.csv
on web-01 and verify its digest. In **審核與連線** check the actual login,
direction, exact remote path and upload digest or download ceiling. A download
discloses data to the caller. Approve only the intended file. Manual approval
supersedes the previous task delegation. Arbitrary shell commands can also
move data, so review command scope independently. Check the receipt in the
river and ask for local verification and cleanup. The server cannot attest
to a caller's local save. File plans use Core login sessions without a PTY.

### Review a host note

The [grant submission procedure](../web/assets/agent.md#submit-a-host-note)
accepts a single title and content after confirmed close. Default to review.
In 審核與連線 refresh the request list and open 主機紀錄待審核. Check the
self-declared Agent/project against the river, redact the draft and approve
or reject within 30 minutes. Reloading discards unsaved edits. Only the human
review endpoint returns draft text. The submitting Agent receives a receipt.
Pending drafts use server memory and disappear on restart. Saved notes use
the existing [private store](host-notes.md) with source console.

Checking 允許直接寫入主機紀錄 adds Boolean `direct_note: true` to the
human approval of this plan only. It allows unreviewed persistent text.
It defaults to false even for automatically approved follow-ups. Revoke
before submission to block it. Revocation does not remove stored notes.
A pending draft still requires a separate human decision. Use the normal
authenticated POST to `G/review` with the review header and either
`{"op":"reject_note"}` or `{"op":"save_note","title":"…","content":"…"}`.
Check the host notes on any uncertain result. Isolated route tests cover
local Bash and private test storage without contacting managed hosts.

### Broad approval for one task

Leave 廣泛授權 unchecked for individual review. Check it only when you trust
the requesting client to choose **arbitrary subsequent commands** on this
target at the reviewed privilege, including root if selected. Those commands
can modify or delete data and expose secrets. The server checks the client
credential and target, but cannot judge whether a command serves the stated
purpose. A task label or a read-only description imposes no shell restriction.

The authenticated review decision accepts optional Boolean `broad` (default
false). The original creation response includes a separate random task_token.
Only its digest is kept by the server. Follow the
[0.9.0 submission protocol](../web/assets/agent.md#optional-broad-approval)
for the persistent client and HTTP example. Follow-ups without the credential
remain pending. An invalid or expired credential returns 403. An incompatible
record or busy worker returns 409. The reviewed client, session, Profile, host,
account and resolved target fingerprint must match. Each new plan is recorded
before execution, gets its own output rights and requires an explicit connect.

The source review stays in 審核與連線 after shell closure. Refresh for
broad_seconds_left. The fixed maximum starts at the original approval.
An idle timeout closes an individual shell. It does not extend or cancel
the delegation. Automatic grants inherit the original deadline. Revoke from
the source or a linked active review to stop the delegation and its current
worker. Check cleanup and prior effects separately. A later manual approval
on the same record replaces the delegation. Restart discards all task and
grant capabilities. Never expose a credential in chat, logs, reviews or river content.

### Recover after a client interruption

Ask the original agent to check [task recovery](../web/assets/agent.md#recover-broad-approval)
before sending a new review. For example, “Check our previous Console
approval and continue the remaining checks if safe. Do not rerun the failed
command.” The CLI retains a private local task receipt on POSIX unless
started with `--memory-only`. Protect the OS account. Other processes running
as the same user could read the file. A task bearer proves possession only.

An active delegation with a pending request on the same record shows
`review_reason` of `missing_task_credential` or `file_review_required`.
Check why review is needed before replacing the delegation. The task
endpoint reports the latest grant even after normal output retention ends.
It can close an abandoned idle grant or record an agent's explicit
reconciliation after worker release. Neither action renews the deadline
or proves that a remote process terminated. Revocation still takes effect
across all linked grants.

### Request lifecycle

Use the same loopback Web process and installation. Restart older versions
after reconciling active work. This service is independent of the owner
controller and the optional exact-plan interactive adapter. No new listener
or persisted client secret is needed. A configured Web administrator must
log in. Only share the document URL. Protect the OS account, browser and
checkout. This is not isolation against other code running as the owner.

Open the request link or refresh the request list on the guide page.
Match its ID with your own conversation. Anyone reaching loopback can submit
an unverified label and plan. Review the resolved Profile, SSH endpoint,
login, requested account and every line. Treat the client and output as
untrusted. Login can itself be privileged. Approval authorizes the complete
effects of these shell lines and disclosure of output to the token holder.
Deny unexpected requests. Approve only the intended scope. Use the river
link to watch and the review page to revoke. Refresh for current status.
Reload and review if the default or resolved target changes before approval.
After approval the worker uses that named Profile and checks the fingerprint
again before connecting. No automatic fallback to another account or host.

The Web process owns up to 64 volatile requests including recent terminal
states. The human-only list and review routes use the administrator cookie.
GET the base path for active requests or append /{id}/review for the plan and
target revision. Web decisions POST to that review path with X-OpsFeast-Review
set to 1 and op approve plus revision and integer lease_seconds (1800, 3600,
14400, 28800 or 86400), or op deny/revoke alone. Reload old review pages
before approving. The Web default is 28800 seconds. Pending review lasts
30 minutes. Approval starts a fixed maximum including connection setup.
Each transition to ready starts a 30-minute idle timeout. Reading status
or output does not reset it. The river records the selected maximum, idle
limit and expiry reason. The per-command 60-second limit is unchanged. Browser
origin checks apply. Approval creates a recorded authorization and reserves
the worker. One thread runs the existing Worker and Core Console. Records
writes commit directly to the Console store. SSE discovers these commits
through its periodic recheck. Record failure stops further dispatch. A crash
or storage failure can leave incomplete output or cleanup. No detached job
recovery, remote kill guarantee, automated client identity or unrestricted
shell delegation is provided. See tests/test_external_console.py for local
Bash, simulated sudo and HTTP authorization coverage.

*Last modified: 2026-12-23 16:22:35*
