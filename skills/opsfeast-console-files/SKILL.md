---
name: opsfeast-console-files
description: Upload or download one reviewed binary file via an OpsFeast external Console grant. Use the standalone client or HTTP and keep the existing task river.
---

# External Console files 0.9.0

Read the same installation's `/assets/agent.md` first. Check
`GET /api/v1/agent/consoles/capabilities` for version 0.9.0 and `files`.
No local checkout, administrator cookie or SSH password is needed. Use only
the trusted loopback origin, without proxies or redirects. Reading grants no access.

## Establish scope

Include a one-sentence `purpose` explaining the file's use in the human's
language. Include it with the review link. Omit sensitive content.
Confirm direction, local and remote paths, purpose, host, data sensitivity,
and disclosure to the agent or its provider. Use a trusted local directory.
Never transfer credentials. Treat incoming files as untrusted and never
execute them automatically. The server receives no local filename. Explain
that the river saves the remote path, size, SHA-256 and outcome. File bytes
stay outside the river. Avoid sensitive names and content in all plan fields.

Each plan contains one transfer in place of commands. Use the configured
login (which may itself be root), no sudo, no task token. Each transfer needs
human review. Approval replaces an earlier broad delegation on this record.
For a continuation include the original session_id and client after confirmed
cleanup, on the same default Profile and host. Otherwise omit session_id.

The remote host needs POSIX, python3 with isolated mode, directory descriptor
operations, and hard links for upload. Select an existing trusted directory
and an absolute path of at most 1024 UTF-8 bytes with printable components,
no symlinks, empty segments, dot or dot-dot. Regular files only, 0–4194304
bytes. Use a new destination. No overwrite, directory copy, metadata
preservation, resume or automatic retry. Host prerequisites are checked by
execution. Use a separate reviewed plan for any necessary investigation.

## Prefer the standalone client

Inspect the trusted origin's `/assets/console_client.py`. Use Python 3.11+
on POSIX. Start one process per file. Replace GUIDE_URL with the absolute
guide URL and send just the corresponding JSON line on stdin.

Upload a reviewed local file to a new remote path.

```sh
python3 -B -u console_client.py GUIDE_URL --upload ./report.csv
```

```json
{"client":"Agent / Reports","purpose":"Upload the reviewed report for the monthly archive","host":"web-01","account":"login","transfer":{"direction":"upload","path":"/srv/reports/new.csv"}}
```

The client reads the file once before review and adds size and sha256.
Supply both explicitly to pin an expected file. A mismatch stops submission.

Download a bounded file to a new local path.

```sh
python3 -B -u console_client.py GUIDE_URL --download ./received.csv
```

```json
{"client":"Agent / Reports","purpose":"Download the report to compare monthly totals","host":"web-01","account":"login","transfer":{"direction":"download","path":"/srv/reports/current.csv","max_bytes":1048576}}
```

Immediately give the human review_url and id. Only the human approves.
After approval check authorization.operation and scope. At a decision
prompt send `status` to refresh deadlines and rights. Every additional
file needs another review. Show reader_url in the visible browser before sending
`connect` on stdin. Require verified=true, compare the receipt with any
independent expected digest, and report cleanup separately. Add --note
only for an authorized sanitized summary. Keep bytes and tokens out of chat.

## Direct HTTP alternative

Use the guide's JSON, authentication, status polling and cleanup protocol.
POST /api/v1/agent/consoles with the plan above. For HTTP uploads include
integer size and lowercase SHA-256 in transfer. For example, an empty file has
`"size":0,"sha256":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"`.
Never include file bytes in the plan. Keep the returned token only in memory.
G is /api/v1/agent/consoles/{id}. Use that grant's Bearer token for all G calls.

1. Follow human review, show the river, POST connect once and wait for ready.
   Verify effective_user and the direction in allowed. Do not send run.
2. POST G/transfer once with `{"data":"..."}` (standard unwrapped Base64)
   for upload or `{}` for download. Wait through running for ready. Require
   results[0].state completed and check direction, size and sha256. A server
   receipt covers the remote operation only.
3. For download require receive in allowed. POST G/receive with `{}` once
   before close. Decode data, verify length, maximum and digest, then create
   a new private local file without overwriting. The standalone client uses a
   temporary file and a hard link in the destination directory. The server drops its copy
   on release, close, revocation or expiry. Lost responses cannot be replayed.
4. Close in cleanup and confirm the outcome. Report the river and any gaps.
   403 indicates missing scope, 409 wrong state or consumed access, 413/422
   invalid body or mismatch. On failure, timeout (60 seconds for file work),
   interruption or missing receipt, reconcile status and river with the human.
   A remote file or temporary sibling may remain after an interruption. Revocation cannot undo
   work already running. Never bypass review using shell-encoded file contents.

The fixed remote helper uses SSHScript 7.0.1 Session argv and exact stdin via
Core. Downloads consume managed job stdout incrementally to avoid retained
output truncation. It runs separately from a shell and records metadata only. Local Session
tests cover HTTP and file effects. They do not establish remote compatibility.

*Last modified: 2026-12-23 16:22:35*
