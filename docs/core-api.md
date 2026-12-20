# Core Python API 0.1.0

For editable registration descriptions, use
`instance.profiles.set_description(name, description, expected_revision=revision)`.
It validates text, writes only registry metadata under the shared lock, and returns
the updated registration. `profiles.list()` includes `description` (empty when
absent); `profiles.attach(..., description=None)` and
`instance.init_profile(..., description=None)` optionally set it, preserving it
when omitted. Prefer required-revision `opsfeast.profile_settings.update` for UI
adapters. See [limits, concurrency and CLI examples](profiles.md#profile-descriptions).


## Configured headless SSHScript Console

`profile.sessions.console_target(host_id)` returns namespace, configured endpoint/login, hop count and a SHA-256 fingerprint of root/namespace/resolved connection settings. It reads configuration and checks the runtime without connecting. Credential values remain private; the digest is a change detector, not publisher authentication. `with profile.sessions.console(host_id, timeout=30, expected_fingerprint=fingerprint) as console:` yields the SSHScript 7.0.1 Console through the existing connection owner. A changed expected target fails before connecting; host/jump enabled policy and strict cleanup remain shared. Construct/use/close on the same thread. Managed su/sudo is denied by default. Pass `switch_authorizer(request)` to evaluate each runtime switch; only the literal result `True` allows credential resolution. Validate the exact current host, effective actor, method, target and the human's task scope, and consume grants once per intended switch. The worker provides this scoped runtime policy automatically after an explicit sudo/su control. Sudo uses current-actor policy and credentials; su uses target credentials, with private `password_func` input when missing. Root-to-user su has no password. Explicit credential arguments and unverified/program identities are denied; no automatic retry occurs. `console.submit('$.exit()')` returns one managed layer. The former `sudo_root` argument is removed. Optional `stdout=stream, stderr=stream` forward output as it arrives, including synchronous switch output; corresponding ConsoleUpdate fields are empty when redirected. Optional `password_func(prompt)` supplies hidden entered-program input; never log/return its value to a model. The worker provides the [ephemeral human-input channel](console-secrets.md), while custom hosts must supply an equivalent safe reader. This does not change managed SSH/sudo credential policy. Trusted arbitrary Console code is not sandboxed. For incremental chat operations prefer the shipped [Console worker](console-agent.md), not a temporary bridge. For the restricted Web adapter, use [interactive protocol](interactive-console.md).

For automatic derived content, use [retention consumers](retention-consumers.md). Their `execute(context)` receives the shared read-only retention facade. Core retention reading remains unchanged; registration/discovery/dispatch are checkout module and CLI interfaces. Standalone journal batches call `retention_store.refresh_content(root)` after completion; it now dispatches consumers and returns their individual attempts.

## Host vault integration

Core `profile.retention.query(hosts=None, recipe=None, since=None, until=None, status=None, kind=None)` and `.show(record_id)` provide read-only access to declared retention, independent of vault. Profile inspection paths include retention and vault. See [contracts and examples](retention.md); query returns complete validated envelopes, source times and quality states without creating data or connecting.

Use checkout `retention_store.operation_intent/operation_result` for explicit standalone audit and `retention_store.rebuild` for data projections. Runner recipes journal write/unknown operations automatically in namespace-enabled profiles. Direct Core sessions are not automatically audited. Content publication uses `host_vault.rebuild/refresh_groups/publish`; default `vault.auto_refresh` can be disabled. Recipe status, retention and content receipts are separate. [Old-layout incompatibility](retention.md#development-incompatibility) requires preserving old data and explicit raw replay, not automatic relocation. General logging remains unavailable. Notification/todo services are available through the shared platform facade; see [services](services.md).

## Installation, instance and profile

An **instance** is the entire OpsFeast installation/checkout. Its ignored `.opsfeast-instance.json` contains schema_version `0.1.0`, UUID `id`, required nonblank single-line `name`, optional string `description`, and the absolute `installation_path` used for copy detection. A **profile** selects one management root, usually `feasts/NAME/`, possibly an externally attached directory. `feasts/` is a container, not an instance. Existing `feast.yaml` definitions and profile registries retain their current formats.

When a checkout is attached through [installation storage 0.1.0](installation-storage.md),
identity metadata is authoritative in that external data root; `installation_path`
then records the persistent identity location. `Instance.open(product_path).identity`
and metadata updates follow the binding. Replacing/moving product code does not
change identity while the data root stays put. Profile registrations and management
roots retain their existing locations/semantics. An unbound Core installation
retains the identity behavior below, while Web requires initialized external data.

First successful CLI `init` creates the installation UUID; subsequent init and profile changes preserve it. `Instance.initialize()` initializes identity only; `Instance.init_profile(name="main", root=None, namespace=None)` explicitly scaffolds and registers a profile, enables its vault and initializes installation identity. Namespace defaults to its saved Feast value or the first profile name; namespace-unsafe names require a valid override, and a saved namespace cannot be changed through reinit. It creates initial Markdown/group views without connections or collection. Reads never initialize storage. Metadata writes use a POSIX advisory lock, a private temporary file and atomic replacement. Cooperating Core metadata writers serialize; this is not a multi-file transaction or protection from unrelated editors.

| Identity situation | Behavior |
| --- | --- |
| Missing metadata or missing id field | Nil UUID `00000000-0000-0000-0000-000000000000`, `identity_status: placeholder`; operations remain available |
| Explicit nil UUID | Placeholder; caller accepts collisions; initialize replaces it with UUID v4 |
| Assigned identity at recorded location | `identity_status: assigned`; init preserves it |
| Metadata copied to a different path | Reads expose nil/placeholder with `installation_location_changed`; init generates a new UUID v4 |
| A newly cloned checkout | Ignored metadata is absent; init generates a new UUID v4 |
| Original installation moved | Explicit `relocate_identity()` preserves its UUID and records the new path |
| Invalid UUID/schema/metadata | ConfigError; inspection reports a partial result, not silent fallback |

A copy into another directory must obtain a different UUID. Use initialize on the copy; do not use relocate for copies. The default name follows a regenerated UUID; custom name and description survive. Copy detection compares resolved absolute paths, so a symlink alias is the same location. Independent physical copies mounted at the same absolute path cannot be detected: explicitly renew their identity. UUIDs identify records, not authenticated communication peers. Existing retained-observation source IDs and host identities remain separate contracts; this installation UUID does not rewrite historical identity. Names need not be unique. Nil UUID use explicitly accepts duplicate-identity risk.

The UUID ending in `000000000001` is reserved for the original OpsFeast development installation. Normal initialization uses UUID v4; copies must not inherit that reservation. The development assignment is private local metadata, never a tracked default.

### Profile configuration concurrency

`Profiles.use(name, expected_revision=None)` and
`Profiles.attach(root, name=None, expected_revision=None)` optionally check the
registry digest under their existing lock. `Instance.init_profile` additionally
accepts `expected_revision=None` and `create_only=False`; create_only refuses
registered names and occupied directories, while normal init retains its existing
behavior. Use [profile settings](web-administrator.md#profile-state-and-changes)
for read-only state, external-root creation and Web/CLI scope. Late initialization
failure can preserve a candidate directory; do not claim a multi-file transaction.

### Installation Web presentation

[Presentation 0.1.0](site-presentation.md) supplies a separate checkout module and
schema for site-name overrides, slogan and logo/avatar images. It inherits the
existing instance name by default without modifying identity/copy detection,
profile namespace or this Core API. Read/update through `opsfeast.site` with
revision checks. Web editing accepts a per-launch site capability or administrator session. The
capability can bootstrap the first administrator but does not grant profile access.
See [account/profile settings](web-administrator.md). All published presentation fields appear before login.

## Import and package delivery

From the checkout root, `from opsfeast import Instance` works without adding tools/ to sys.path. To use the package from an arbitrary directory, install the trusted checkout into the selected environment under installation authorization:

```sh
python -B -m pip install --no-build-isolation /absolute/trusted/opsfeast-checkout
```

The dependency-free PEP 517 backend builds a wheel/sdist using an explicit public-directory/extension allowlist; it excludes registries, Feast data, private guidance and caches. The package requires PyYAML and tabulate[widechars] (wcwidth supplies Unicode table alignment); use the `execution` extra for SSHScript or `tui` for Textual when authorized. No separate PyPI publication is provided. This is a regular install, not editable mode: reinstall after updating source. Do not install or upgrade an existing environment merely to inspect it.

The wheel includes public recipes, schemas, documentation, skills and referenced public test sources. Run the complete regression suite from the source checkout/sdist. Installed library callers should explicitly supply the installation checkout and management selection. Default resource lookup in an installed wheel points to bundled product resources, not a discovered user's checkout. Continue using the chosen checkout's CLI for profile operations. Existing tools imports remain compatibility surfaces; the package internally bridges trusted bundled tool modules. This is not a plugin loader or a promise that every legacy helper is a stable API.

## Open, inspect and select

```python
from opsfeast import API_VERSION, Instance

instance = Instance.open(installation="/srv/opsfeast")
status = instance.inspect()
profile = instance.profile()                 # Snapshot of the active selection.
other = instance.profile("inventory")        # Does not change active profile.
external = instance.profile(root="/srv/feasts/other")  # Explicit root; name may be None.
settings = profile.hosts.list()              # dict: {host_id: masked_config}
host_ids = list(settings)
for host_id, config in settings.items():
    pass                                    # Work with copied, masked configuration.
exists = "host-01" in settings
host = profile.hosts.get("host-01")
icon = host["icon"]                         # Resolved explicit/global/built-in host symbol.
profile.reload()                             # Explicitly replace configuration snapshot.
```

Instance.open requires an existing directory and writes nothing. Missing identity/profiles do not prevent instance inspection. Profile selection validates the existing management entry/definition; configuration loading uses the same Validator as the CLI, including includes, duplicate/path and connection checks. It does not statically validate every selected recipe or prove connectivity. Invalid/missing configuration raises ConfigError. Failed reload retains the previous valid snapshot.

After [host Secret conversion](web-hosts.md#host-secret-conversion-010),
`profile.hosts.get(host_id, reveal_secrets=True)` returns the stored
`{secret: "BATCH/INDEX"}` mapping for a converted field. A literal password
in an unconverted field is still exposed by this option. Use the normal
session and privilege APIs for execution. They resolve only the credentials
they select. A missing key or changed binding raises `ConfigError` with
`host_secret_unavailable`. Reload after the human administrator repairs
the reference or restores access to the key.

`hosts.get(host_id, reveal_secrets=True)` explicitly returns raw values for a caller that actually needs them. Neither form changes live configuration; returned dictionaries are copies. Masking is key-based, not a guarantee that arbitrary strings contain no secrets. Do not print entire settings or treat masked values as execution credentials. Effective hosts and declared accounts include resolved icon fields. Entry hosts.yaml uses global default.icon.host/user; entry and included YAML use groups.<name>.icon.host/user, with built-ins 🍎/👤. Explicit host/account icons override defaults; default.users.<account>.icon then takes priority for accounts. Each remaining field independently takes the first configured group value in host group order before the global default. An explicit icon must be exactly one Unicode Symbol code point; invalid values fail loading. Defaults do not rewrite source YAML. Optional default.users.<account>.email remains source metadata readable through CLI dump; it is not merged into host-account snapshots. See [host icon semantics](hosts-yaml.md#host-icon). Connection creation privately copies the selected configuration snapshot. Configuration edits take effect after reload/new profile selection, never halfway through a connection scope.

`instance.inspect()` returns API version, UTC inspection time, installation identity, profiles/active selection, configuration validity/host counts, installed dependency versions and safe component error types. Status is success or partial; missing identity is a usable placeholder. Dependency metadata is not proof of import/native runtime readiness. `profile.inspect()` freshly reads local configuration, returns masked hosts, loaded paths/time, standard storage paths and service availability states. Its fresh inspection does not replace the profile's execution snapshot. Invalid profile inspection raises ConfigError; instance inspection captures per-profile failures.

Both inspection methods are read-only: no init, repair, migration, connection, privilege test or provider probe. Report/job/result locations may not exist yet. Report artifacts live under `reports/RUN_ID/artifacts/`; obtain actual verified paths through existing result/artifact tools instead of guessing them. `profile.results(recipe=..., host=..., status=...)` and `profile.jobs()` reuse existing read contracts and preserve partial/error states. They do not execute anything.

## Explicit local writes

```python
instance.initialize(name="Operations", description="Production controller")
instance.update_metadata(name="Primary operations")
profile = instance.init_profile("main")  # namespace main, vault/ initialized
# For a distinct identity: instance.init_profile("Team.Prod", namespace="production")
instance.profiles.attach("/srv/feasts/inventory", name="inventory")
instance.profiles.use("inventory")
instance.profiles.detach("inventory")
```

`profiles.list()` returns roots, available/unavailable states and active flags. Attach validates and preserves existing data; conflicting names/roots fail. Init reuses a registered name rather than creating another directory. Main cannot detach; detaching active switches to valid registered main and preserves files. Local writes do not authorize host operations. Existing Profile objects keep their selected roots when the active profile changes. Registry writes use existing atomic save and Core writers serialize; legacy CLI/external-editor concurrent registry changes are not a transactional guarantee. No public hosts editor, arbitrary file writer, history deletion or migration API is included.

For a complete agent-authored temporary program, host iteration, local/remote
quoting, per-command deadlines and failure handling, follow
[authorized Core operations](core-agent-operations.md). `profile.hosts` is a
non-callable snapshot manager; iterate/test membership on its returned dictionary.

## Standalone session and Recipe scopes

Within already authorized host/command scope:

```python
with profile.recipe("host-01", vars={"purpose": "identity"}, timeout=15) as recipe:
    result = recipe.session.exec_command(["id", "-un"], check=True)
    with recipe.sudo(user="root") as privileged:
        uid = privileged.session.exec_command(["id", "-u"], check=True)
    # Original actor is available again only after verified restoration.
```

`profile.sessions.connect(host_id, timeout=30)` yields the same scoped Recipe capabilities without invocation vars. Recipe is a per-execution object; do not construct it directly or share across threads. It provides host_id, vars, timeout, run_id, instance_id, selected Profile, connection_owner (core or runner), session, root(), sudo(), su() and a copied report. Standalone vars must be plain JSON-compatible mappings; runner vars additionally use descriptor validation/defaults.

The session facade provides exec_command and start. It applies a finite default command/job timeout and quotes argv for privileged consoles; privileged commands require string argv sequences. CommandResult/managed-job interpretation follows SSHScript 7.0.1, including truncation and unknown remote termination. Caller-owned jobs must finish/stop within scope; returned raw job objects are not lifetime-sandboxed. Shell/connect/settings and direct privilege factories are not exposed through this facade. Existing legacy recipes retain their full borrowed SSHScript Session.

Core owns standalone connection cleanup, including jump ancestors. Recipe/session close is rejected with CoreError `session_not_owned`; leaving the outer scope closes the owner strictly. Scope expiry, wrong-thread use, use of a parent while a nested privilege scope is current, or uncertain restoration raises `session_scope_unavailable`. Python introspection/private attribute access is not sandboxed. Disabled hosts/jumps are rejected, with no fallback, implicit host-init or su/sudo on connect. Timeout is per stage/command, not a total recipe deadline.

## Saved host information

`recipe.host_info` returns a fresh, independent dictionary of the latest usable
host-init facts for the Recipe's selected host and configuration. It reads local
saved data only: no connection, command, initialization, inventory or automatic
refresh. It also works from a nested su/sudo Recipe and can be read while a root
console is active or after the execution scope ends; it grants no execution access.

```python
with profile.recipe("host-01") as recipe:
    info = recipe.host_info
    distribution = info["distribution_id"]  # e.g. ubuntu or debian; otherwise None.
    version = info["distribution_version"]  # Linux distribution version.
    python = info["python_version"]         # Login PATH python3, e.g. 3.12.8.
    executable = info["python_executable"]  # e.g. /usr/bin/python3.
```

Every dictionary has these keys:

| Key | Meaning |
| --- | --- |
| host_id | Configured host ID |
| observed_at | Original host-init UTC observation time, or None |
| os_name | OS family: linux, macos, freebsd, esxi, or observed kernel-derived name |
| os_version | macOS/FreeBSD/ESXi version; None for Linux (use distribution_version) |
| distribution_id, distribution_name, distribution_version | Linux distribution identity/name/version |
| kernel_name, kernel_release, architecture | Kernel and architecture facts |
| python_version, python_executable | Login account's PATH python3 version and sys.executable |

All values except host_id are strings or None. Missing initialization or unusable
saved facts yields None values; a missing individual field also yields None.
Failed latest initialization does not substitute previous_success history. Existing
schema/target checks and unsafe-storage rejection remain unchanged; invalid storage
can raise ConfigError or an I/O error when this property is read. Ordinary Recipe
operations do not read host_info unless requested. Returned edits are not saved.

Run `python -B tools/opsfeast.py host-init host-01 --profile main` under the user's
host-operation authorization to collect/refresh these facts. Existing saved results
without Python fields remain readable with None values; rerun host-init to populate
them. Reinstallation, OS/Python upgrades and PATH changes require an explicit rerun;
the user owns the risk of using old observations. Python refers to the login PATH
at initialization, not a sudo/su account, venv or every installed interpreter. Users
must tell their agents about other intended Python environments. See
[host initialization](host-diagnostics.md#initialize-platform-facts) for probing,
storage and failure details. No new inventory dependency or compatibility layer is
introduced; host-init facts/API remain version 0.1.0 with additive optional fields.

## Privilege transitions and evidence

`recipe.sudo(user="root")` changes the current actor through sudo; `recipe.su("app")` changes to a declared hosts users account. Both return a child Recipe with the same run/instance context and a scoped command facade. Nested transitions are supported. Verify the caller's authorized accounts before entry; available methods are not grants of privilege.

Credentials reuse canonical OpsFeast policy: sudo checks the current actor's Boolean policy (false disables; true/omission enables; strings are rejected) and canonical sudo-password presence/null/empty/"false" rules, then legacy credential precedence. Host-level credentials apply only to the actual connection account. Su uses the target's vars.su.password then account password; missing su credentials fail before entry. Explicit empty strings stay empty. No lower-priority credential retry occurs. Sudo policy is not bypassed simply because the actor is already root.

Core probes effective identity before entry, verifies target UID inside the authenticated SSHScript console, and verifies original username/UID after exit. Each attempt records operation, target, password source (never value), status, actual identity and restoration evidence. A rejected entry does not execute the body. Failed exit or uncertain restoration poisons the shared execution; further commands fail and runner cannot save claimed success. Command failures inside a scope still unwind it. When cleanup also fails, preserve the original exception and attach a safe note; otherwise raise CoreError. Connection cleanup and privilege cleanup remain distinct recorded evidence. No remote process-termination guarantee follows from successful channel cleanup.

## Automatic root console

Use the additive Core 0.1.0 `Recipe.root()` API when an authorized operation requires
root and the agent should reuse the host's ordered account policy:

```python
from opsfeast import RootUnavailableError

with profile.recipe("host-01", timeout=15) as recipe:
    try:
        with recipe.root() as root:
            result = root("id -u", check=True, command_timeout=10)
    except RootUnavailableError as error:
        evidence = error.report  # Copied safe selection/restoration evidence.
        raise  # This operation requires root; do not execute its commands as user.
```

Runner-provided recipes use the same API without reconnecting:

```python
VERSION = "0.1.0"

def execute(recipe):
    with recipe.root() as root:
        uid = root("id -u", check=True).stdout.strip()
    return {"status": "success", "reason_code": "root_verified",
            "message": "Root command completed.", "data": {"effective_uid": int(uid)}}
```

`root()` has no arguments and no required/fallback flag. It enters the block only
after verifying effective UID 0. It uses exactly the same
[two-candidate account policy](inventory-access.md#inventory-account-selection) as
inventory: verified root login is used immediately; otherwise login sudo normally
precedes su/sudo through the first other sudo-enabled users account in YAML order.
An eligible second account named root gets `su root` priority. Missing su credentials
skip that route. No third account or alternate credential is tried. The user still
authorizes host/privilege/command scope; calling the method does not grant authority.

The yielded value is a **scoped callable console**, using SSHScript console calling
conventions, not a child Recipe. Use `root(command_string, **kwargs)` or
`root.exec_command(command_string, **kwargs)` for the original CommandResult;
`root.start(command_string, **kwargs)` returns the underlying managed job. Commands
are shell strings, so quote dynamic arguments with shlex.join. stdout/stderr are live
console buffers and exitcode is the latest status; retain CommandResult for completed
commands. `enter`, `expect`, `input` and `send` preserve native interactive conventions
(input appends Enter, send does not). Command calls default command_timeout, start
and expect/input default timeout to recipe.timeout; explicit values take precedence.
Stop/finish jobs and leave interactive scopes before exiting root. The facade covers
these documented operations; it does not expose raw Session ownership, connect/close,
or another Recipe's session/su/sudo API. Existing explicit Recipe.su/sudo still yield
child Recipe objects and keep their signatures/policy.

An already-root exec Session opens a Bash console so the return interface is the same
as an elevated console. Thus `Recipe.root()` requires a usable SSHScript Bash console
as well as supported identity probes even when sudo is unnecessary. Inventory's raw
already-root exec path does not open an extra console and keeps its platform support.
The implementation follows the bundled SSHScript 7.0.1 Agent Guide/API console,
authenticated-entry, job and cleanup contracts; no upstream library change is needed.

Call root() from the active login-level Recipe, not a child returned by su/sudo
(`CoreError.code: root_requires_login_scope`). Within root, parent Recipe command or
privilege entry is unavailable. The returned console and cached command methods reject
use after exit or from another thread. The original Recipe becomes usable after
verified cleanup. No root context is opened merely by connecting.

If both candidates are unavailable **and the original login has been verified usable**,
root() raises public `RootUnavailableError`, a CoreError with code root_unavailable.
Its copied `report` includes candidate order, selection policy, attempts/steps, safe
credential-source names/presence, identity and restoration evidence. It contains no
credential values or third-party exception text. A disabled login with no candidate
also raises: root() never silently runs a root-only body as an ordinary user.

Unknown/wrong entered identity, unverified recovery, console setup/exit or restoration
failure are not RootUnavailableError. They raise their own error, set scope_error and
disable the shared execution. A runner cannot claim success after swallowing them.
Body command errors retain their type/result; when cleanup also fails, the original
body error is preserved with a safe cleanup note and the scope is disabled.

Inventory uses the shared strict root-acquisition helper and catches RootUnavailableError
only while acquiring the actor, then explicitly chooses its documented safe user
fallback. It does not catch collection-body failures as a reason to retry. The strict
API and inventory therefore share selection and restoration behavior while keeping
root-only operations explicit. Raw Core evidence is recorded in recipe.report.privileges
with operation root; retained inventory collection_scope still stores only mode/UID.

## Runner integration and migration

New recipes use descriptor 0.3.0 with this runner declaration:

```yaml
runner:
  contract: python-recipe
  version: 0.1.0
  entrypoint: main.py
```

```python
VERSION = "0.1.0"

def execute(recipe):
    result = recipe.session.exec_command(["id", "-un"], check=True)
    return {
        "status": "success", "reason_code": "identity_observed",
        "message": "Observed the connection account.",
        "data": {"account": result.stdout.strip()},
    }
```

See the complete bundled [system/account/check/identity example](../recipes/system/account/check/identity/README.md). Runner validates static signature/version/inputs without importing recipes during discovery, creates one Recipe per host execution over its existing connection, invalidates the scope on return/error, and closes the connection. Outputs use the same strict result fields/statuses as python-session. Raw files additionally record installation identity, selected profile (or null for an unregistered root), run ID and privilege evidence. Cleanup failure overrides claimed success. Generic results without a retention declaration retain explicit no_retention_adapter; no inventory identity/sudo preflight is added.

Existing python-session 0.1.0 `execute(session, *, context, timeout)`, python-report and inventory contracts remain unchanged. Migrate deliberately by changing the declared contract and entrypoint together; no signature guessing or automatic conversion. New recipes receive Recipe; legacy context does not suddenly acquire root/config/service fields.

## Errors, versions and verification

Catch ConfigError for invalid configuration/inputs and CoreError for Core lifecycle/policy failures (stable `.code`). Transport/authentication, command, filesystem and storage errors may propagate from existing owners; do not log exception text containing arbitrary secrets. Runner stores safe error type/stage only. Notable codes: identity_verification_failed, host_disabled, session_not_owned, session_scope_unavailable, sudo_disabled, missing_su_password, identity_restoration_failed, session_cleanup_failed.

API and identity schema are 0.1.0; recipe runner contract is separately python-recipe 0.1.0, descriptor 0.3.0, and product version remains VERSION. Additive compatibility is preferred; incompatible behavior requires a new declared contract and migration guidance. Core currently supports POSIX controllers; native Windows controller locking is unsupported.

Public tests cover temporary identities/configuration, copies/moves, isolation, concurrency, synthetic local/jump transports, privileged identity/credential/restoration cases, runner/static discovery and wheel/sdist boundaries. Native SSH/su/sudo validation is separate; synthetic identity probes do not establish PAM, sudo policy or every platform's behavior. SSHScript source is the bundled public documentation contract 7.0.1 with provenance/digest in skills/sshscript/SOURCE.json; this feature does not update that upstream snapshot.

Delivery verification (2026-10-15): 456 tests passed on each of Python 3.11.15, 3.13.13 and 3.14.4, including headless Textual checks. Older interpreters reused the selected environment's pure-Python dependencies; these runs do not establish native SSHScript dependency readiness. Matching SSHScript 5.0.0 and credential-free local Core/identity execution were verified on 3.14. Wheel build, pip installation into a temporary target, import/session use outside the checkout, public resource inspection, skill validation and changed-document checks passed. Native SSH/su/sudo remain unverified. An existing TUI regression test now waits for deferred refresh completion instead of fixed short sleeps.

## SSH authentication source policy

Profile sessions and Recipe execution reuse the shared connection planner without a
new import or method. Configure connection.allow_agent/connection.look_for_keys in
hosts.yaml; both default false per hop, including aliases. See [canonical examples
and interpretation](hosts-yaml.md#ssh-authentication-sources). Explicit passwords and
keys remain usable. Missing all sources raises ConfigError during planning before
session creation; diagnostic/runner reports include missing_authentication_source
and a safe hint. Static configuration loading alone does not establish usable credentials.
This intentionally changes ambient-key-dependent configurations; see [migration](migration.md#explicit-ssh-authentication-sources).

## Host group catalog

`profile.hosts.groups()` returns a deep-copied catalog keyed by group ID, including
explicit and implicit groups. Every value has label, description, icon (declared
host/user defaults only), and hosts (a unique ordered list of member IDs). It contains
no nested host credentials. Like hosts.list/get, it reads the profile's current
snapshot; reload updates both atomically and a failed reload preserves both.
`profile.inspect()` freshly returns groups alongside masked hosts without replacing
the execution snapshot. No connections or writes occur.

```python
from opsfeast import Instance

profile = Instance.open("/srv/opsfeast").profile("main")
for group_id, group in profile.hosts.groups().items():
    print(group_id, group["label"], group["description"], group["hosts"])
```

Use the public method instead of reconstructing membership or parsing nested YAML.
Bulk hosts work with existing hosts.get, sessions.connect and profile.recipe by host
ID; no alternate execution API is needed. See [configuration, ordering, validation
and migration](hosts-yaml.md#host-groups). Metadata is user-authored display text,
not identity or authorization evidence.

## Authentication principal and execution shell

Core connection reports record the successful final-hop login_identity, including
aliases. On first privilege validation the shared connection identity model can accept
an ordinary ESXi login with a verified UID 0 shell; report shell_identity and
identity_model explain that relationship. Policy/credential lookup uses the original
login for the unprivileged facade, while nested privileged scopes use their actual
actor. Restoration compares shell identities. Explicit su/sudo targets remain strict,
and recipe.sudo still enforces that actor's sudo policy even when already root.
ESXi authenticated-console support is not added. Existing profile.recipe/session calls
need no new arguments. See [rules, fields and evidence](host-diagnostics.md#ssh-login-and-esxi-root-shell-identity).

Recipe.root delivery verification (2026-10-17): Python 3.11.15, 3.13.13 and
3.14.4 each passed all 604 public tests, including 16 new root-console/Core/runner
cases and the complete preceding inventory/ESXi changes. Older interpreters reused
the shared maintenance environment's Python dependencies without modifying it;
native dependency readiness was checked only on 3.14. Wheel/sdist boundaries,
temporary no-dependency installation, installed Recipe.root/RootUnavailableError and
shared-policy imports, installed runner help, a credential-free local Session,
ordinary-user callable console/managed job and strict cleanup passed. Python 3.11
grammar, Core/recipe Python example syntax, changed skill frontmatter, document dates,
564 local links and diff whitespace checks passed. Operational native su/sudo and
ESXi inventory remain unverified; no private host connection or package/tag release
was performed. Existing data schemas and dependency settings need no update because
the API addition reuses existing contracts and SSHScript 5.0.0. Human/agent docs,
capability routing and public reproducible tests are included in this delivery.

## Read explicit execution batches

`profile.retention.runs()` returns validated saved observation-run objects; `.run(run_id)` reads one full UUID. Both are read-only, record source/digest evidence and work independently of generated Vault pages. Offline report contexts expose the same methods. Query/show continue to address observation/operation records, not batches. See [run contract, storage, examples and failure states](observation-runs.md). Batch producer helpers remain checkout services, not new Core session/authorization methods. Standalone Core connect still refuses a disabled host; the explicit --host override is a recipe/inventory execution rule.

Group catalogs can now contain recipe policy mappings. Core hosts.groups()/profile inspection and UI read models mask recognized sensitive fields in these nested parameters using the same rules as host snapshots. This is name-based masking, not a guarantee that arbitrary custom input values are nonsecret. Explicit CLI dump remains raw and must not be logged or shared inadvertently.

## Local proxy environments

Core session acquisition shares [proxy environment policy 0.1.0](process-environment.md)
with CLI diagnostics and recipe/inventory connections. Configure per-hop
connection.proxy_environment through the existing host schema; keep using
profile.sessions.connect(host_id). Successful acquisition exposes value-free per-hop policy/source/action evidence
through connection.report. Failed acquisition yields no connection; CLI/raw
execution reports retain the attempted policy and failure evidence.
Parent environment and remote shells are unchanged. Normal hosts snapshots mask
all non-null override values. No new Core method, ownership rule or contract version
is introduced; use the canonical policy guide for compatibility and verified limits.


## Notification and todo facade

`profile.services` and scoped `recipe.services` expose the same [service API 0.1.0](services.md): notifications/todos list/show/create/update, condition reconcile, history, deliveries, snapshot, inspect and explicit dispatch. Lifecycle belongs to OpsFeast, with source-owner identity and optimistic revision checks. Consumer contexts expose evidence-restricted services for live effects. Read the canonical [API examples and failure rules](services.md#shared-python-interface) and [adapter configuration](service-adapters.md) before creating objects or dispatching external delivery. Inspection is local/static; dispatch may send configured mail. No todo executor or automatic wakeup is provided.


## Portable profile space

`profile.transfer` exposes [independent data transfer and archival](portability.md#python-api-views-and-verification). It provides query/select/export, import_plan/import_package, archive_plan/archive and receipts; mutations require the reviewed expected_plan digest. `opsfeast.recipe_install` supplies recipe plan/install/rollback APIs. These are local storage/code-installation operations, not host execution. Core retention query/show includes imported saved datasets using source-qualified host and portable record IDs while preserving the original payload separately. Import never normalizes using candidate code or dispatches historical effects. See [recipe-carried definitions](portable-contracts.md) for the structural schema dialect and producer interfaces.


## Recipe-wide execution policy

Use `profile.recipe(host_id, execution={"via": "sudo", "user": "root"})` for an explicitly selected standalone account, or `with recipe.execution(policy) as selected:` from a login scope. The runner resolves exact-reference settings automatically. `recipe.su`/`sudo` now default to pipe consoles; explicit interactive `get_pty=True` remains available. Read [results and accounts](recipe-results-and-accounts.md) before choosing policies or interpreting saved evidence; do not recreate credential retries or privilege loops.

## Host reference IPs

`profile.hosts.reference_ips(host_id)` returns the last successfully saved inventory
addresses (`ipv4_addresses`, `ipv6_addresses`, `observed_at`, `status` and source
provenance). Unknown configured hosts have status unknown and null time; an
unconfigured host ID raises ConfigError. Reads do not connect, resolve DNS or
write, and `hosts.list/get` retain their configuration-only returns. Inside a Core
recipe, use `recipe.profile.hosts.reference_ips(recipe.host_id)`.
Use this API instead of scanning recipe raw data; see the
[reference-only 0.1.0 contract](host-reference-ips.md) for update rules and limits.


## Borrowed routine execution scopes

[Recipe.child](recipe-routines.md#cli-and-checkout-services) creates a guarded child scope with copied variables and an independent report. Its parent is suspended until return; actor/transport ownership stays with the parent and child handles expire. Children cannot acquire privilege or close the shared connection via Core. The routine executor verifies identity and groups login/root phases. This is not an untrusted Python sandbox. Existing profile.recipe/root APIs retain their independent ownership behavior.

*Last modified: 2026-12-20 12:26:50*
