# Host configuration service 0.3.0

`/hosts` reads the persisted default Profile's real host inventory.
The page supports creation, basic connection/metadata/group changes, and confirmed
host-definition deletion. The CLI and HTTP adapters use `opsfeast.host_settings`;
there is no separate Web configuration store. These operations do not connect,
run proxy commands, test credentials, collect inventory, execute recipes or stop
running work. Search matches Host ID, display name, login account, group IDs, saved IPv4/IPv6
addresses and notes case-insensitively; group selection uses exact catalog IDs. Group input completes declared and implicit group IDs and permits
new implicit groups, preserving ordered membership. The enclosing group of a
bulk host remains its first membership under the canonical loader rules.

## Connection and privilege checks

Open **主機管理 → 連線與權限檢查** at `/hosts?view=access`. The initial view reads
the default Profile and its latest in-memory check without contacting targets.
Select all enabled hosts, a group, or individual checkboxes. Review the exact
host IDs and declared accounts. Disabled hosts are always excluded. Selection
is independent of filters on the host management list.

For example, ask your agent “Show me where I can check the staging group's
login and sudo access before collecting inventory. Do not connect yet.”
Review the scope and choose **開始檢查** only when ready. Confirming starts real
connections, possibly through configured proxies and jumps. Authentication
can generate audit records or trigger lockouts. Up to four hosts run concurrently
with a 30-second operation timeout. No Recipe, inventory, or host initialization
runs. No password, raw command output or transport exception text is displayed.

The Web worker shares [check-access](inventory-access.md#check-access-without-collection)
and its per-account summary. It verifies the connection and login identity,
tests enabled login sudo, then independently checks su and enabled sudo for
other declared accounts. Open **查看明細** for reasons and any identity restoration
or cleanup failures. A disabled test is distinct from a failed or skipped test.
A completed batch may contain failed hosts. An interrupted check leaves
unfinished hosts unknown. Resolve uncertain effects before a new attempt.

**採集 root** shows a verified UID 0 path among the
[eligible collection candidates](inventory-access.md#inventory-account-selection).
Another declared account may fail while a usable path exists. Conversely,
a later account's successful sudo cannot establish collection readiness.
Unverified means insufficient evidence. The diagnostic does not prove a
particular command, shell transport or future Recipe will succeed.

Leaving the page does not cancel work. Reopen it to check progress before
retrying. Only the latest check per Profile and management root lives in the
server process. Starting another check replaces it. Restarting Web clears it.
Refresh the page after host edits. Results from an earlier revision are historical.

### Test a saved host or account

Open **Hosts → host → 設定** at `/hosts?host=web-01&view=settings` for the
default Profile. Save changes first and enable the host. Saving alone never
starts a diagnostic. For example, after changing a proxy, choose **測試連線**
under **連線設定** to verify only the saved route and login identity.
A confirmed test opens a local session or uses SSH, including configured
jumps and local proxy commands. Attempts can generate audit records or lockouts.

Under **已宣告帳號**, choose an action on one saved account.

- **測試 su** switches from the login to that account and verifies its identity.
  The action is omitted for the known login. An SSH alias can defer identity
  discovery until login. A self-switch is rejected.
- **測試 sudo** checks that account's sudo to root. **測試 su → sudo** shows
  the prerequisite switch for a known non-login actor. When the login is
  resolved at runtime, the same rule applies. Disabled sudo has no button.

Privilege tests use the [diagnostic credential rules](host-diagnostics.md),
a login preflight and a fresh session for the selected test. Review the inline
steps, return to the original identity and cleanup. A missing su credential
skips the switch. Failed su prevents sudo. No other account is tested.
A single check does not assess collection root readiness. It shares the latest
result and exclusion lock with the full check. If interrupted, inspect
`/hosts?view=access` before considering another attempt.

### Web access API 0.1.0

Both routes require a signed-in human administrator and same-origin checks.
A bearer credential cannot start or read a check. Agents with separate operational
authorization should use `python -B tools/opsfeast.py check-access --group staging --profile main --json --quiet`.

- `GET /api/v1/hosts/access?profile=main` returns `{"run":null}` or the current run.
- `POST /api/v1/hosts/access` expects a JSON object such as
  `{"profile":"main","hosts":["web-01"],"expected_revision":"REVISION","previous_id":null,"confirm":true}`.
  Use the revision from `GET /api/v1/hosts?profile=main` and the last run ID if present.
  The service checks the explicit host list and uses the reviewed configuration snapshot.
  A stale revision, overlapping run or superseded ID returns 409. Invalid or disabled
  targets return 422. Never retry a lost response automatically.
- To narrow a POST to one enabled host, include exactly one `scope` object,
  for example `{"test":"connection","user":null}`, `{"test":"su","user":"deploy"}`
  or `{"test":"sudo","user":"deploy"}`. Privilege targets must be declared.
  Invalid scopes return 422. Omitting `scope` selects the full check. Narrow
  runs echo `scope` and leave `root` null.
- HTTP 202 returns a run with id, profile, revision, started_at, status and hosts
  keyed by ID. Poll GET while running. Terminal states are complete and error,
  with finished_at. Host states are pending, running, success, failed, skipped
  or unknown. Completed rows contain login, reason, tests and a nullable root
  path with user and via. Test rows contain test, user, status and reason_code.

The [API tests](../tests/test_host_access_web.py) use synthetic sessions.
For an isolated browser check, launch
`PYTHONPATH=.:tests .venv/bin/python -B tests/browser/host_access_fixture.py /tmp/access-test.json`
with a new metadata filename and run
`node tests/browser/host_access_smoke.mjs /path/to/chrome /tmp/access-test.json`.
Stop the fixture afterward. These checks do not establish native SSH or PAM behavior.

## Single-file host transfer 0.1.0

Open **主機與群組 → 匯入／匯出** on the running Web origin. Confirm the
default Profile. The scope includes disabled hosts and all loaded sources,
regardless of list filters. Only a signed-in human administrator can use the
dialog. Enter the administrator password there for each download and import.
Do not send passwords or YAML through chat. This is a configuration operation.
It never tests credentials or connects to a host.

### Export

- **匯出 hosts.yaml（不含密碼）** removes supported nonempty login, sudo
  and su password values and their Secret references. Empty strings, null
  and the sudo control string "false" retain their configuration meaning.
  Review free-form variables, commands and other private data before sharing.
  This option cannot identify arbitrary secrets embedded in text.
- **匯出 hosts.yaml（含明文密碼）** resolves those references in memory.
  An unavailable record or key stops the download. Store the file privately,
  outside synced folders and source control. Remove the plaintext copy after
  verifying the move. The server does not stage a plaintext export on disk.

Both downloads contain one UTF-8 YAML document with grouped and ordinary
hosts, defaults and Recipe source declarations. External files, keys, local
Recipes and operational history are separate. Use [Profile management](profile-management.md)
for a wider backup. Check paths on the destination computer.

### Import

Choose **匯入 hosts.yaml**, select a trusted file and preview changes. The
limit is 2 MiB. Uploaded includes, anchors, aliases, duplicate keys, invalid
references and imported Secret IDs are rejected. Export from the source
installation first. A relative Recipe selector in an included subdirectory
can change meaning when flattened and blocks transfer.

- **合併，保留既有同名設定** adds new hosts and keeps conflicting hosts.
- **合併，採用檔案中的同名設定** replaces each conflicting host as a whole.
  Both strategies retain unlisted hosts. Group settings are selected per
  group and membership follows each host. The same conflict rule applies
  to the entire default and recipe_sources sections individually.
- **取代全部** removes unlisted definitions. Review removals, account changes,
  shared settings, addresses, proxy commands and Recipe sources before
  confirming. Only import files whose later execution effects you trust.

Omitted password keys on matching accounts retain existing values. Keep
the enclosing account or legacy su/sudo mapping. Explicit empty values or
removed accounts can remove credentials. Changes to the connection or jump
chain block implicit reuse. The default checkbox converts plaintext for
applied hosts to locally protected Secrets, including retained plaintext.
Unselected hosts in a merge keep their original storage. Clearing the checkbox
allows plaintext to be written. Reopen Secrets to check the resulting references.

The server validates the candidate and checks the Profile and all source
revisions under the normal writer locks. It replaces only hosts.yaml atomically.
Formatting and comments are lost. Old includes remain on disk, disconnected
from the new entry file, and may contain secrets. Keep them for recovery.
When conversion creates a batch, the encrypted original is stored under
.opsfeast-secrets/BACKUP_ID with the normal provider key. Otherwise the
original is in .host-settings-backups/BACKUP_ID/original.yaml and may contain
plaintext. Keep the backup ID. If verification fails, the entry remains intact.
A failed preparation can leave an unused backup or encrypted batch. After a
lost response check the current inventory before attempting another import.

### Web contract

Human-session JSON POST routes under /api/v1/hosts/transfer/ reject bearer
credentials. All use profile and expected_revision from the host list.
Export takes plaintext (Boolean) and admin_password and returns a no-store
hosts.yaml attachment. Preview takes text, mode (keep, overwrite or replace)
and convert (Boolean). It returns host ID lists, counts, a shared settings
indicator and preview_id. Import takes those same inputs, preview_id and
admin_password. Its receipt includes backup_id, converted, secret_cleanup and remote_effects.
A stale preview returns 409. Reopen the page and review again. A failed
administrator check returns 403 and repeated failures can return 429.
The host secret audit records actions and outcomes without file contents.
An audit_warning on a receipt means the import succeeded but its final audit
event failed. Never retry solely to generate that event.

## Manage host secrets 0.1.0

Open **Hosts → Secrets 密碼管理** (`/hosts?view=secrets`) as the human
administrator. Confirm the default Profile. The list shows configured secret
references grouped by host. Each host heading appears once above its accounts
and actions. Search hides groups without matches. If an account has
multiple entries, a short description distinguishes them. Search by host,
account, source file or a known reference. Only sources other than `hosts.yaml` appear
below the account. Shared references carry a warning and block direct Secret changes.

Opening the page does not decrypt records. In **檢查完整性**, choose
**檢查全部密碼** to check all referenced credentials in the current Profile,
including those outside the search results. Review the summary in that
section. A failed check clears the filter and flags affected accounts.
A successful reveal clears a prior read warning for that
credential. These checks do not test remote login. Follow [conversion](#host-secret-conversion-010)
for passwords still stored as literals. Unreferenced files, custom variables and
remote password management are outside this page.

Before revealing, changing or checking credentials, enter the current **OpsFeast administrator** password
in the dialog. Never send credentials through an agent, chat, command line or
screenshot. Five failed verifications in a rolling minute temporarily block
further verifications on this server. A separate browser session is still
required. Treat the operator's computer, browser extensions, local service
account and installation owner as trusted. This is a Web authorization boundary,
not isolation from a privileged local process.

| Action | Scope and outcome |
| --- | --- |
| 顯示 | Decrypt one selected record. The dialog clears after 30 seconds, on close, when the document becomes hidden or on page exit. |
| 複製 | Inside the reveal dialog, copy the displayed value on demand. This local action makes no additional request, creates no separate server copy event and does not extend the 30-second timer. If blocked, check clipboard permissions. Clear clipboard history after use. OS sync and clipboard managers may retain copies. |
| 新增密碼 | Select a missing password or sudo-password field on a declared account or known login. Declare other accounts on the host first. Existing literal and control fields are excluded. |
| 修改 | Enter the new host password twice. The updated reference keeps its host, user and field, including converted su/sudo overrides. |
| 檢查全部密碼 | Read and authenticate each referenced record without returning values. An unavailable key, altered binding or corrupted record can all cause an unavailable result. This does not test remote access, backups or orphaned files. |

To stop saving an account password, use [account editing](#account-declarations-030).
The Secrets list offers no delete button. The authenticated single-field
`delete` API remains available with its existing verification and audit rules.

Only the local Profile changes. Each write checks the reviewed revision, uses
the Profile and host-settings locks, verifies a newly encrypted batch and
original YAML backup, then atomically replaces the defining file. Update and
delete reject multiple known credential bindings to the same record. They
remove the previous encrypted record after the YAML write. A cleanup warning
means the YAML change succeeded but removal is unconfirmed. Refresh before
reconciling. An encrypted backup of the old YAML may refer to a removed record.
It is **not** a recoverable copy of the previous password. Prior backups, keys,
synced copies and already loaded snapshots are not erased. Reload long-running
consumers and review scheduled key access after changes.

### Browser contract

The same-origin human administrator session uses JSON POST requests under
`/api/v1/secrets/` with a 64 KiB body limit. Authorization headers are rejected.
All responses use `Cache-Control: no-store`. The browser keeps credentials out of
URLs and Web storage. Do not trace sensitive bodies in proxies or developer tools.

- `list` takes `profile` and returns `schema_version`, `profile`, `provider`,
  `revision`, `rows` and `available`. Rows include `host`, `user` (null for host
  scope), `field`, `source`, `reference` and `uses`. Available slots omit the last two.
- All other actions take `profile`, `expected_revision` and `admin_password`.
  `check` returns `checks` with binding, source and `verified` or `unavailable`.
  Other actions require a listed `host`, `user` and `field`. The server selects
  the record. It never accepts a caller-supplied secret ID or path.
- `add` and `update` also take a nonempty `password`. The reserved sudo value
  `"false"` is excluded. These writes and `delete` return `backup_id`,
  `previous_record` and `remote_effects: false`. Only `reveal` and `copy` return
  one `password` after verification. A completed copy request records server
  delivery, not proof of a clipboard write.
- Reauthenticate on 401/403, refresh on 409, check storage, dependencies,
  permissions and bindings on 422, and wait on 429. Reconcile ambiguous results
  by reading the list again before attempting another change.

The installation-data file `host-secret-audit.jsonl` (0600) records UTC time,
administrator, Profile, action and outcome. Authorized requests include the
selected binding when applicable. Failed reauthentication logs a denial without
unverified target data. Values are never recorded. The audit is local and
append-only by convention, not tamper-proof. An unsafe or unwritable audit file
blocks access before disclosure or modification. A final logging failure after
a change can leave its result uncertain. Protect the file as private metadata.

Synthetic coverage in `tests/test_host_conversion.py`, `tests/test_web_preview.py`
and `tests/test_secrets.mjs` exercises reference binding, CRUD, permissions,
integrity, audit, masking and expiry. Native Keychain availability and clipboard
policy depend on the actual login and browser.

## Host secret conversion 0.1.0

In **Hosts** (`/hosts`), expand **將明文密碼轉為 Secret** and select
**預覽轉換**. Verify the default Profile, each relative path, host, account
and field. Select **轉換並覆寫** for one file and confirm the count. Preview
again after each save. A clean preview means there are no more supported
nonempty literal credentials. It cannot rule out secrets in comments, custom
variables, proxy settings, old backups, version history or other files.
Do not paste a YAML dump into chat. A useful request is “Show me where to
preview the passwords for this Profile without retrieving any values.”

Before confirming, verify that all consumers can use the same key provider.
Avoid concurrent edits. Save the returned batch ID and source path privately.
Reload long-lived configuration snapshots. Existing plaintext input remains
readable for conversion. Older readers cannot use converted credentials.
Upgrading only Web leaves older CLI, workers or scheduled installations unable
to use these references. Conversion performs no connection or authentication test.

Supported fields are `users.<name>.password`, `users.<name>.sudo-password`
and `vars.{su,sudo}.password` at host and account level, including grouped
hosts and loaded include files. Empty strings, nulls, sudo's string `"false"`
control and existing references are unchanged. A login password of `"false"`
is a literal and is converted. YAML may be reformatted. Anchors and aliases
in the selected file block conversion. Review custom consumers of su/sudo vars
before conversion because raw configuration now contains a mapping, for example:

```yaml
users:
  operator:
    password: {secret: "0123456789abcdef0123456789abcdef/0"}
```

The opaque ID consists of a generated 32-character lowercase hexadecimal batch
ID and a decimal record index. Never invent an ID or reuse it for another host,
account or field. Core resolves selected credentials for SSH hops, su and sudo.
The authenticated context binds the record to its location by host ID,
account (or host scope) and field. Changing those identifiers requires new
credentials. Keep configuration writes trusted, including changes to destination
addresses. This feature does not isolate hostile code running as the same user.

Each conversion creates `<profile>/.opsfeast-secrets/<batch>/` with independent
AES-256-GCM records and an encrypted `original` bound to the relative source path.
Back up this directory with the Profile. Preserve keys **separately**:

- macOS uses the Web user's default Keychain, generic password service
  `org.opsfeast.host-secrets.v1`, account equal to the batch ID, value a
  64-character hex key. Protect the Keychain backup. Access may prompt or fail
  when locked or when using a different interpreter or login session.
- Other POSIX systems use the Web user's `~/.opsfeast-host-keys/<batch>`
  (raw 32-byte key, directory 0700, file 0600). Keep this directory out of
  Profile sync and protect it with independent encrypted backups. There is no
  automatic fallback or cross-provider transfer.

Key loss prevents recovery of both the credentials and encrypted original.
Restore the same keys and Profile data together. No one-click rollback, key
export, rotation or automatic cleanup is included. If a key is lost, arrange
credential replacement through the administrator. Never delete prior backups
without separate authorization. Restrict access and review historic exposures.

The same-origin, human administrator JSON endpoints are
`POST /api/v1/hosts/secrets/preview` with `{"profile":"main"}` and
`POST /api/v1/hosts/secrets/convert` with `profile`, one returned `source`
and the preview `revision` as `expected_revision`. Preview returns `provider`
and `sources[].rows[]` with host, user and field. Save returns `converted`,
`backup_id`, source and Profile. Neither returns passwords. Both use
`schema_version: "0.1.0"`. Both endpoints require the current default Profile and reject
Authorization headers even with a valid session cookie. Conversion checks the
default again under the registry lock. Only confirm in Web. On a 409, reload
and review the current Profile and source again.
Check login, dependencies (`requirements-web.txt`), YAML and key permissions
on failure. Encrypted storage is read back and checked before atomic source
replacement. Failed preparations may leave unused encrypted batches or keys.
After a lost response, preview before considering another write. A missing,
inaccessible or altered record fails resolution with `host_secret_unavailable`.
Static validation does not unlock the store. Synthetic tests cover local file
keys, API permissions, runtime selection and write failures. They do not prove
native Keychain policy, scheduled access, or remote authentication.

## Host workspace presentation

The list provides Profile-wide counts of configured hosts, enabled definitions
and hosts with known saved reference IPs. These counts do not change with list
filters. Enablement is configuration, not connectivity or health; known IPs are
historical evidence, not a live availability check.

Combine the search field, exact group selection and enabled/disabled filter.
The single status message reports matching versus total hosts. **清除篩選** resets
all three filters and returns keyboard focus to search. A Profile with no hosts,
no matching search results and a failed configuration read remain distinct states.
Search runs locally over the inspected snapshot; refresh the page to read updates.

Host rows show display names, login accounts, notes, group labels, complete saved
addresses and explicit configuration badges. On narrow screens the same semantic
table becomes labelled records; long IDs and addresses wrap instead of disappearing.
Opening a host retains its Profile and offers **總覽**, **設定**, **主機筆記**,
**Console 紀錄** and **Recipes**. The overview separates saved IP/source/time
from the latest inventory outcome. Valid source times display in Asia/Taipei with
seconds; missing times stay unknown and unparseable source strings stay visible.
Partial or failed results remain explicit and link to the existing result view.
No search, filter, summary or navigation action collects data or executes commands.

The [Recipes tab](web-recipe-menu.md#restricted-host-selection) lists operations
whose descriptor names this host, separately from configured references.
Use **執行** for a one-time review on this host or **複製 Agent Prompt** for
Agent-only workflows. Changes to invocation inputs do not edit host settings.

See [Web design and review](web-design.md) for the implementation, design source
and repeatable review procedure. Host service schemas, mutation authorization,
revision checks and storage are unchanged by this presentation update.

## Selection and supported writes

Every service call requires an explicit registered `profile`. Daily UI uses only the default Profile and has no alternate Profile selector. Settings manages other owners. Existing links naming the default retain host selection; foreign-Profile links clear their target selection as described in [Profile management](profile-management.md). Missing/invalid profiles do not fall back to another root.
Host IDs are immutable in this editor (1–200 Unicode code points, no edge
whitespace/control characters); renaming is not provided.

New hosts go into top-level `hosts` in the entry `hosts.yaml`. Existing hosts are
updated/deleted in their actual defining source, including included documents and
`groups.NAME.hosts`. The source is displayed before deletion. Supported changes:

| Field | Behavior |
| --- | --- |
| `group` | Canonical string/list membership; input order preserved, duplicates removed |
| `enabled` | Explicit Boolean; new Web hosts start disabled until checked |
| `label`, `description` | Plain text metadata (up to 4,000 code points), no NUL |
| `connection` | Local, direct SSH or SSH-config alias on creation; patches supported fields on update |
| `users` | Narrow account-name patches: explicit sudo Boolean to add/update, optional forget_password on edit, null to remove |

Connection fields accepted by the service are `hostname`, `port`, `user`,
`identity_file`, `proxy_command`, `allow_agent`, `look_for_keys`, `ssh_config_alias`, `local` and
`via: {host: ID}`. Existing connection modes cannot be converted to/from local
through update. Optional `user`, `identity_file` and `via` can be explicitly removed
with JSON null on update; absence preserves their old value. Canonical connection
validation remains authoritative, including alias conflicts, port range, jump
references and cycles. Empty username uses the existing runtime's documented
fallback; it is not evidence of a remote identity.

The Web form exposes common connection fields and [SSH proxy commands](#ssh-proxy-commands). Proxy environments,
inline jumps, passwords and arbitrary variables are not returned or accepted by
this service. Existing values remain in the original document. Declared accounts
support creation, sudo-policy updates and removal as described below. The Web
editor uses separate verified Secrets requests for password actions. Account
renaming and recipe-parameter editing remain outside this interface. The actual host tabs never substitute synthetic run logs
or inventories. Saved reference IPs come from `profile.hosts.reference_ips`, retain
observation time and unknown/empty states, and never select a connection endpoint.
Full inventory rendering remains unimplemented. The Console tab reads saved
history through the existing record service without reconnecting or replaying work.

## SSH proxy commands

On **Hosts → select the host → Settings (設定) → Connection (連線設定)**, edit
**代理命令 (proxy_command)** on the host that runs the proxy. For example, if
`app` uses `via.host: jump` and the tunnel belongs to `jump`, edit `jump`.
This affects future connections through that host. The command runs locally
with the Web or CLI process's privileges when connecting. Review its executable,
arguments and destination. Saving does not run it or prove connectivity.

- For a new explicit SSH connection, enter the complete command. Use concrete
  values as described in [hosts.yaml](hosts-yaml.md). Do not paste YAML keys.
- Opening the host settings page automatically loads the saved command into
  the visible **代理命令** textarea. Avoid screen sharing. Edit the command or
  clear it to remove it. The **儲存主機設定** button below the changed command
  saves all pending host form edits, just like the button at the bottom.
  An unchanged or unreadable command is omitted from the update.
  If loading fails, the command and jump selector stay disabled. For an
  expired session, choose **重新登入（新分頁）**, sign in and return to the
  original tab. Choose **重新讀取代理命令** to retry a failed read or submit
  the preserved draft again after a failed save. A stale revision requires
  reloading and reviewing the settings.
- Select no jump before entering a proxy, or clear the command before choosing
  a jump. Local connections, SSH config aliases and inline jumps do not offer
  this editor. If `proxy_environment` is present, maintain that field in the
  defining file before removing its command. Review conflicts and reload stale
  drafts before saving again.

The host settings 0.3.0 snapshot exposes only flags `has_proxy_command`,
`has_proxy_environment` and `has_inline_via` for these advanced fields.
Only an authenticated human administrator can reveal the command through
same-origin `POST /api/v1/hosts/proxy-command` with `profile`, `host_id` and
`expected_revision` (8 KiB JSON). The no-store response contains only
`proxy_command` (string or null). Stale reads return 409. Keep values out
of chat, logs and screenshots. Commands and backups may contain plaintext.

For create/update use the normal changes object, for example
`{"connection":{"proxy_command":"ssh -W app.example:22 jump.example"}}`.
Omission preserves the command. JSON null removes it on update. To switch
from a named jump in one update, also set `via` to null. Invalid combinations
fail whole-profile validation before writing. Verify the returned revision
and presence flag. Request a connection test separately if needed.

Example request: “Show me where to edit the tunnel for jump. Leave app's
jump reference intact and do not connect.”

## Account declarations (0.3.0)

On a host's **設定** page, **已宣告帳號** provides **新增帳號宣告**, **編輯**
and **移除宣告**. Enter a new account name and choose its sudo policy; new Web
account forms default sudo off. Editing an existing declaration keeps its name
read-only and updates its sudo Boolean. If the account has a password field,
the default **儲存帳號密碼** option exposes the password actions. Select
**不儲存密碼（改用 SSH 金鑰）** only after verifying key login independently.
Switching back before saving cancels removal. Save
removes the local account password field, including a literal or empty string.
This is a one-time removal, not a permanent storage restriction. It does not
set up a key or change a remote credential. Privilege operations relying on
the account password may fail. Separate privilege credentials remain intact.
Removal opens a dialog showing the account
and host before submission. Focus returns to the account section after success;
validation/conflict errors retain the draft and do not change the displayed list.
The connection account is displayed separately. Removing a declaration does not
change `connection.user` or remove the OS account from the managed host.

In **編輯 → 帳號密碼**, choose **顯示** to reveal an existing Secret for up to
30 seconds and optionally copy it. Choose **修改** to replace it. If the account
password field is absent, choose **新增密碼**. Existing separate privilege
credentials appear with their own labels. Shared records cannot be edited here.
Convert literal passwords through the Hosts page first. Opening the editor
loads metadata only. Each credential operation uses the same administrator
verification and [Secrets rules](#manage-host-secrets-010) as the full list.

Confirming a password change saves it immediately, separately from the account
draft. The password section reports **密碼已儲存**. Closing or cancelling the
editor does not undo that write. The editor shows only **關閉** until the sudo
policy differs or **不儲存密碼** is selected. Choose **儲存變更** to apply those
pending changes or **取消** to discard them. Restoring the original choices
returns the footer to **關閉**. If a password was saved but the settings
refresh failed, reload before saving other changes. Check any cleanup warning
separately. If a write cannot be confirmed, reload and check the current
settings before trying again.

The shared `inspect` snapshot and success receipts now use `schema_version: 0.3.0`.
`hosts[].users` contains only explicitly declared host `users` entries; an inferred
connection identity is no longer inserted into this list. Each user includes
`has_password`, a Boolean indicating presence of the account password field
without revealing its value or verifying usability. `login_user` remains
separate. Clients expecting a previous exact version must read the updated schema;
no stored host data migration is required. Old snapshots are not rewritten.

`changes.users` is a nonempty mapping of account name to exactly `{"sudo": BOOLEAN}`
for add/update, or JSON null to remove an existing declaration. Names use the same
bounded nonempty, no-edge-whitespace/control-character text check as host IDs.
For an existing account with a password, the explicit update
`{"users":{"auditor":{"sudo":false,"forget_password":true}}}` removes
only its password and sets the requested sudo policy. Preserve the current
sudo value unless a policy change was requested. The flag only accepts
Boolean true, is never persisted, and cannot accompany creation. Missing
account or password returns `account_password_not_found` (422).
No implicit rename exists. New declarations receive only the supplied sudo policy;
ordinary edits merge just that field, retaining passwords, sudo-password, vars and
icons without reading or returning them. Other account fields, empty account
patches, non-Boolean sudo and removing nonexistent declarations fail with
`invalid_host_accounts` or `host_account_not_found` (422). Whole-profile validation,
source selection, revision checks and private pre-change backups apply as before.
An invalid multi-account patch has no persistent partial write.

Examples use the existing authorized Profile and a freshly inspected revision:

```python
from opsfeast.host_settings import inspect, mutate
snapshot = inspect(installation, profile="lab")
receipt = mutate(installation, profile="lab", action="update", host_id="web-01",
    expected_revision=snapshot["revision"],
    changes={"users": {"auditor": {"sudo": False}}})
# Removal is a separate explicit user-authorized operation with a fresh revision:
# changes={"users": {"auditor": None}}
```

```sh
python -B -m opsfeast.host_settings --profile lab update web-01 --expected-revision REV <<'JSON'
{"users":{"auditor":{"sudo":false}}}
JSON
```

The same `changes` object is accepted by administrator/agent-owner-authorized
`PATCH /api/v1/hosts`. This is local configuration editing, not account provisioning,
permission verification, credential recovery or authorization to run a recipe.
Removing an entry removes all of its private fields from the active configuration;
the original source remains in the private pre-change backup. Do not share backups.

### Automatic Secret cleanup

Account password removal, account or host deletion, Secret replacement and
YAML imports use the same local cleanup after successful atomic commit.
While holding both writer locks, reload the active Profile including all
loaded YAML sources. Only credential records referenced before the change
and no longer referenced anywhere in those documents are eligible. No
historical orphan scan occurs. Keys remain because each also protects its
batch's encrypted original. Old backups and detached include files are not
active references. Their IDs alone cannot restore a removed encrypted record.
Plaintext in original source backups remains sensitive.

Host mutation and import receipts report `secret_cleanup` as `not_needed`,
`removed` or `unconfirmed`. Secret edits report `previous_record` instead.
If a fresh read fails, cleanup skips deletion. If a record cannot be removed,
cleanup may be partial. On `unconfirmed`, the configuration is saved. Check
the active settings and storage permissions before any further work. Do not
repeat the write or delete batch directories or keys manually.

## Revision, validation, comments and backup

`inspect(installation, profile=NAME)` uses Core/Validator and a sanitized, allowlisted
projection. Its revision hashes the resolved profile root plus every loaded YAML
source's relative path and bytes. Every mutation requires that revision. Cooperating
profile/host writers serialize through locks; other editors can still race, so all
source bytes are checked again immediately before commit. This is not filesystem
isolation from programs running under the same OS account.

The writer uses pinned `ruamel.yaml==0.19.1` in round-trip mode for comments, quoted
scalars and mapping order, with YAML 1.1 interpretation aligned to the existing
loader. Whitespace/directives can be normalized; byte-identical formatting is not
promised. Candidate canonical data must equal the intended narrow edit, then the
entire profile passes the existing `Validator.check()` before replacement. No
candidate recipe/provider code is imported or executed. A private in-memory
`Validator.read_document` override validates the staged source; it does not relax
include boundaries or schema rules. Files containing YAML anchors/aliases currently
fail with `yaml_alias_edit_unsupported` rather than risking changes to shared nodes.
Unknown fields, malformed configuration and semantic drift fail closed.

Before replacing the one changed file, the writer saves original bytes as
`<profile-root>/.host-settings-backups/<backup-id>/original.yaml` (0600 under private
0700 directories), with a `receipt.json` describing the intended change, source and
before/after revisions. These backups contain credentials from the original file:
do not share, serve or package them as recipe artifacts. A backup can exist even
if the later write fails; its `backup_kind: pre-change` is not proof of successful
application. A successful returned receipt has `configuration_changed: true`.
Atomic replacement writes the updated source as 0600. Automatic backup cleanup,
restore/rollback commands and a general audit/log service are not provided.

Deletion requires `confirmation` exactly equal to the host ID, in addition to
profile/revision selection. The Web shows a modal explaining scope, then asks the
operator to type the ID; cancel or Escape sends no deletion. A host used as a jump
by another host is rejected. Deletion removes the host definition and cleans unused credential records. Observations,
retention, records, human notes, recipe code and remote machines remain untouched.
It does not stop already running work. The original source is backed up first.

## Python and CLI

Install optional writer dependencies in the approved environment using
`requirements-host-settings.txt` (also included by `requirements-web.txt`). Reads
need only the existing Core dependencies. Imports are checkout-level:

```python
from opsfeast import host_settings
snapshot = host_settings.inspect('/srv/opsfeast', profile='lab')
receipt = host_settings.mutate('/srv/opsfeast', profile='lab', action='update',
    host_id='web-01', expected_revision=snapshot['revision'],
    changes={'group': ['production', 'linux']})
```

CLI output is always JSON; it does not accept passwords on argv or stdin. Run from
the checkout or supply `--installation /srv/opsfeast` before the action. Create and
update read one changes object from stdin (max 64 KiB); delete requires typed scope:

```sh
python -B -m opsfeast.host_settings --profile lab list
# Replace REV with the revision just inspected; all values here are synthetic.
python -B -m opsfeast.host_settings --profile lab create web-01 --expected-revision REV <<'JSON'
{"connection":{"hostname":"web.example.invalid","user":"operator"},"group":["production"],"enabled":false}
JSON
python -B -m opsfeast.host_settings --profile lab update web-01 --expected-revision REV <<'JSON'
{"group":["production","linux"]}
JSON
python -B -m opsfeast.host_settings --profile lab delete web-01 --expected-revision REV --confirm-host web-01
```

CLI authority is the local OS account; it neither logs into Web nor proves fresh
human approval. User agents must reuse the user's exact authorized host/profile
scope and obtain deletion confirmation before invoking delete. Never use this
service or a different profile to bypass authorization, credential failures or a
pending operation checkpoint. Configuration changes do not authorize connection.

## HTTP and errors

The four host CRUD endpoints below require an authenticated administrator session or the launching
agent owner capability and enforce same-origin access. Site-edit/interactive-agent/operator tokens and the local
site-edit cookie are not host-management credentials. No delegated host API token
has been introduced; local agents can use the shared CLI/Python service within
OS authority and user authorization.

| Request | Input / result |
| --- | --- |
| `GET /api/v1/hosts?profile=NAME` | Snapshot: `schema_version`, `profile`, `revision`, groups, sanitized hosts, `connectivity_verified: false` |
| `POST /api/v1/hosts` | `{profile, host_id, expected_revision, changes}`; create receipt |
| `PATCH /api/v1/hosts` | Same envelope; selected-field update receipt |
| `DELETE /api/v1/hosts` | `{profile, host_id, expected_revision, confirmation}`; delete receipt |

Bodies are bounded to 64 KiB. Unknown body keys are rejected. Authentication/origin
failures return 401/403, stale revision/duplicate/dependent jump conflicts 409,
unknown host 404, validation/unsupported edit or storage failures 422, and missing
optional writer dependencies 503. Errors are sanitized codes, not raw YAML,
passwords or exception snippets. Do not retry ambiguous writes automatically:
reload and reconcile the selected profile before proposing the next action.

Public tests: `tests/test_host_settings.py`, real host API tests in
`tests/test_web_preview.py`, `tests/test_host_manager.mjs` and
`tests/test_host_accounts.mjs`. They use isolated
synthetic local profiles and preserve source/backup evidence. No real host has to
be added/deleted, connected or initialized to validate this feature.

## Saved Console history

Open a host's **Console 紀錄** tab to browse saved human-directed and agent-led
worker sessions for that exact Profile/host. It shows titles, creation/latest
record times, block counts and recorded failure/unfinished states, with links to
a separate read-only `/console/{session_id}/history` page in a new tab. Refresh and older-page loading are read-only and never
connect or replay commands. Unfinished blocks do not prove a live connection.
See [Console history discovery](console-records.md#discover-saved-console-history-by-host)
for matching, administrator access, pagination and producer conventions.

Example: ask your agent, “Show the saved Console records for web-01 in lab without
connecting.” In the Web UI, select that Profile and host, open Console 紀錄, then
choose a saved title or 檢視紀錄. Empty history and read errors are distinct; retry
a failed read with 重新整理. Keep a direct river URL if the host definition is
later removed. Viewing history does not verify the host's present health.

## Host notes

The host detail now includes a **主機筆記** tab with real shared profile-local notes, search, add/edit and confirmed delete. See [host notes 0.1.0](host-notes.md) for UUID/source/timestamp, CLI/API, concurrency and merge semantics. These notes are independent of configuration backups and preserved Vault README files.

*Last modified: 2026-12-29 09:19:14*
