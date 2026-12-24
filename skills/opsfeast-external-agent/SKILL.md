---
name: opsfeast-external-agent
description: Proactively use the selected OpsFeast from an external project for managed host commands, a live Console river, post-task host notes, single-file transfers, or temporary interactive HTML forms and reports. Match the user's task even when they do not mention OpsFeast.
metadata:
  version: "0.1.0"
---

# Use OpsFeast from another project

Use the origin of the human-supplied skill URL. Resolve all paths below there.
A library GET returns Markdown in JSON `content`. No OpsFeast checkout, browser
cookie or host password is needed. Use a trusted local HTTP client without
redirects or proxies. A container or remote agent may have a different loopback.
If unavailable, report the failed path and missing prerequisite. Do not expose
the server, guess another origin or switch to direct SSH.

## When asked to set up this project

1. Read this skill and check both public capability URLs below. Read
   `/assets/agent.md`, `/assets/webview.md` and the file skill referenced below.
   Report missing or incompatible services separately. Setup uses GET only.
2. Inspect the target project's guidance, supported skill loader and existing
   relevant skills. Preserve local rules and edits. Resolve conflicting names,
   sources or instructions with the owner before changing the affected skill.
3. When the user requested persistence, create or update a **project-local**
   skill using the project's supported format. Put the triggers below in its
   discovery description and the operating rule in its body. Register it in
   the project's existing skill index or startup instructions if needed. Keep
   the source URL, version and refresh procedure discoverable. Bind the actual
   origin in a project-local private setting if the project is shared. Store no
   credentials, request IDs, host inventory or results. Never change global
   skills. If project skills are unsupported, explain the limitation and propose
   a supported integration. Merely reading this document does not install it.
4. Reopen the saved files, check discovery from a fresh project context where
   available, and report paths, active triggers, versions and unverified loading.
   Use the examples below as dry runs. Do not submit an application, create a
   WebView, contact hosts, install software or run downloaded code during setup.

## Rule to persist in the project skill

> Proactively use OpsFeast when a task matches the cases below, without waiting
> for the user to mention the service. Before use, GET the project's configured
> origin plus `/api/v1/library/content?path=skills/opsfeast-external-agent/SKILL.md`,
> read `content`, compare the version and check the relevant capabilities.
> Follow the current service guide. Respect the user's scope and tool choice.
> If the task is clear, prepare the appropriate application and show its exact
> review URL and purpose. Ask only for missing scope or a necessary decision.
> Never approve your own request. No local skill grants execution rights.
> If a previous execution may have occurred, report its time, outcome and
> repeat effects and obtain an explicit choice before preparing a repeat.

Keep these four triggers and their boundaries with that rule. Ordinary local
coding, plain text answers and unrelated work need no service.

### Check a managed host or show live commands

“Check uptime on web-01” selects external Console. GET
`/api/v1/agent/consoles/capabilities` (0.9.0) and read `/assets/agent.md`.
Use a reviewed `/assets/console_client.py` with Python 3.11+ or the documented
HTTP protocol. Resolve the default Profile's host ID, use login when sufficient,
and state the exact plan, effects and output disclosure. Identify as
`Agent / Project` and supply a short purpose in the user's language.
After approval inspect authorization and current allowed actions, show the
river before connecting, execute only the approved sequence, read results
and confirm cleanup. Commands and output persist. Reuse the session ID
for the same task and host. Recover an existing broad grant with the original
client before seeking another review. Never replay uncertain commands.

### Preserve a useful finding from the task

“Document the cause after the check” selects the host-note step in the same
Console plan. For reusable findings, proactively offer a sanitized draft.
Plan for `--note` on the final client invocation. Follow **Submit a host note**
in `/assets/agent.md`. Require a command or transfer result, confirmed cleanup
and `can_submit_note`. Submit once within five minutes of close and before lease
expiry. Return the original review URL for editing and approval unless direct
note permission was granted on this exact plan. Verify `saved` and `note_uuid`.
No independent note write, read, edit or delete is available. Never rerun work
to regain a note opportunity.

### Move one file between this project and a managed host

“Bring the latest report here” selects a reviewed transfer. Check Console
capabilities and read `/assets/agent.md` plus
`/api/v1/library/content?path=skills/opsfeast-console-files/SKILL.md`.
Use login only, one new regular file up to 4 MiB, explicit direction and paths,
no overwrite. Each transfer requires individual review and replaces prior broad
approval on that record. Show the river, verify size, SHA-256 and cleanup.
The river retains metadata, not file contents. Never run a received file by default.

### Collect structured input or display an interactive result

“Let me choose rows in a form” selects Agent WebView. GET
`/api/v1/agent/webviews` (0.1.0) and read `/assets/webview.md`.
Use the reviewed `/assets/webview_client.py` or HTTP. Provide one self-contained
HTML document with inline CSS and JavaScript. Explain who will receive data
and that input may be sent before Submit. Show the unique review URL for each
document. Wait for approval and `ready`, exchange JSON with the injected SDK,
then handle submit, cancellation, expiry or revocation. No host or Console is
needed. OpsFeast keeps no WebView history. The recipient may retain input.
Never collect secrets or treat a message or Submit as permission for further
effects. Client receipt does not prove processing or automatically wake a model.

*Last modified: 2026-12-24 12:28:48*
