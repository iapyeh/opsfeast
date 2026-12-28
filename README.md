# OpsFeast

**Bring your own AI agent. Run OpsFeast locally.**

Manage hosts, run repeatable IT operations and review the evidence in your browser.
Use a local coding agent such as Codex, Antigravity or Claude Code to get started.

> [!TIP]
> **Fewer services to install, expose and patch.** OpsFeast stores observations
> in local SQLite files and listens on `127.0.0.1` by default. You can manage
> hosts over SSH without installing a permanent OpsFeast agent on each one.

## What do I need to install?

Already have **Git, Python 3.11+ with pip and venv, a browser and a local AI agent**?
You can usually start without another desktop app. With your approval, your agent
can install the Python packages in a dedicated project environment and start Web.

| You can skip | What OpsFeast uses |
| --- | --- |
| Docker, Kubernetes and a separate database server | A local Python process and SQLite files |
| Node.js, npm and a separate Web server installation | Bundled browser assets and a Python Web server |
| A dedicated AI plugin, MCP server or local model | Your agent's file and command access plus bundled guides |

**Reduce your attack surface.** Skipping a separate database server removes
one network service, its accounts and its configuration from your setup.
Keep OpsFeast, Python and the libraries you do use patched. Review recipes
before running them, since a virtual environment does not sandbox code.

**[Get started with one prompt](#2-paste-the-single-first-use-prompt)** ·
[Review dependencies, local changes and security controls](docs/installation-requirements.md)

## Working with your agent

Ask your agent “Check the service on web-01 as the login user and let me watch.”
An agent working in this checkout can use [Project Console](docs/console-agent.md#project-console-010)
with the running Web workspace directly. External agents submit plans for review. The administrator can enable
[廣泛授權](docs/console-agent.md#broad-approval-for-one-task) for later commands on the same task and target.

For agent website operations, use the [memory-only owner controller](docs/agent-owner.md): independent highest Web capability, administrator/password setup, API requests and Console workers without token files. Human authorization remains required.

Ask your agent “Show me an interactive form without saving its answers in
OpsFeast.” [Agent WebView 0.1.0](web/assets/webview.md) lets an external project
supply HTML, CSS and JavaScript. Review each page before opening it. Your input
can reach the requesting project even before you select Submit.

Use **Recipes** (`/recipes`) to browse/review recipes and their developing content, and **執行餐盤** (`/recipe-plate`) to compose a run. See [review and execution navigation](docs/web-recipe-menu.md#recipes-review-and-execution-plate).


Recipes can be [drafted during conversation](docs/recipe-definition-authoring.md): the agent saves an initial ordinary definition and updates a stable Web preview as the human reviews it. Missing entrypoints keep execution actions hidden; no placeholder is created.


For incremental human/agent operations, use the shipped [Console worker 0.3.0](docs/console-agent.md): it creates the river before connecting and automatically forwards Console output. No temporary bridge is needed.


For the local Web workspace and saved site identity/images, see [Web](web/README.md)
and [persistent installation data](docs/installation-storage.md).
[Saved-data pages](docs/web-workspace.md) read actual Profile catalogs, services and
evidence, with public local document/Skill readers and explicit empty/error states. Keep that data
root across upgrades; explicitly attach replacement checkouts. Profile data keeps
its existing management roots and must also be preserved.
The isolated [interactive Console 0.1.0](docs/interactive-console.md) now provides
opt-in SSHScript execution with exact plan approval, durable SSE events and an
[agent skill](skills/opsfeast-interactive/SKILL.md). No target is enabled by default;
[Real host configuration](docs/web-hosts.md) is independently available through Web/CLI/API and never starts a Console.
The [first-use Web guide](docs/web-administrator.md#first-use-web-guide) opens directly on the homepage before an administrator exists.


**[Read the OpsFeast textbook](docs/textbook/README.md)** for an organized learning path through concepts, agent collaboration, daily workflows, evidence, recovery and a complete backup-check case. Choose English or Traditional Chinese at that entrypoint and open `docs/textbook/en/` or `docs/textbook/zh-TW/` as the corresponding Markdown reading vault; profile operational Vaults remain separate.

Recipe policy now uses [exact-reference settings with default/group/host inheritance](docs/recipe-sources.md): recipes default disabled, new init enables bundled inventory, and explicit recipe --host execution overrides enabled gates for that target. [Observation runs](docs/observation-runs.md) preserve batch membership and historical Attention evidence. Vault separates [readable current records, complete reports and Mermaid diagrams](docs/host-vault.md); configure thresholds through recipe vars and rebuild locally without recollection.

For system inventory, start with the [collection groups and intervals](recipes/system/inventory/overview/collection-plan.md) and [job/utility/scheduling guide](docs/inventory-jobs.md). The [split recipes and Overview meal](docs/recipe-routines.md) support immediate no-store property queries, optional saved comparison samples, per-host interval overrides and opt-in minute dispatch through current-user cron. It reuses public YANG modules before extensions and preserves each sample's time/source; no AI call is required for routine collection. Scheduling starts only for explicitly enabled hosts.


Recipe paths now follow [domain/subdomains/action/name](docs/recipe-taxonomy.md). The bundle uses system/inventory/overview, system/network/check/port, system/account/check/identity and feast/report/{execution-summary,retention-summary}. IDs and data contracts remain stable; old bundle paths are removed. Review the relocation table before updating existing configuration, saved jobs or exact consumer subscriptions. User recipes belong in the selected profile's recipes/ or an explicitly registered shared source.

Retention handlers/converters now use [consumers 0.1.0](docs/retention-consumers.md). Discover inventory dependencies with `recipes show system/inventory/overview` or `consumers list --recipe system/inventory/overview`; reviewed local consumers declare subscriptions and register in feast.yaml. Shared writes commit durable events, with separate per-consumer outcomes and retry. See the [consumer catalog](consumers/README.md); Vault is the default consumer.

system/inventory/overview 0.3.1 now owns its [retention declaration, structured schema and normalizer](recipes/system/inventory/overview/README.md#recipe-owned-retention-contract). Discovery reports those definitions directly; the platform selects registered contract/version support and preserves separate data/content outcomes.


## Recipe → Retention → Content

Recipe creators define and produce retained data. OpsFeast manages recipe discovery/execution, validates and stores declared retention, and tells user AI agents where to get it. Content authors can combine retained data from multiple recipes into Markdown, graphs or web artifacts. Vault is the currently bundled content application.

Start with [retention discovery, query, data declarations and content authoring](docs/retention.md). `opsfeast.py retention list/show/export` and Core `profile.retention.query/show` read independent `<profile-root>/retention/` data. `vault/` contains Markdown and human notes, with no SQLite. Default automatic content refresh can be disabled through `vault.auto_refresh: false`; retention and content receipts are separate.

Use [offline replay/deletion](docs/retention-replay.md) and [vault publication/ownership](docs/host-vault.md) for recovery. The former SQLite-in-vault layout and template-bearing snapshots are incompatible; preserve old data and follow the documented separate-profile/raw-replay procedure. No automatic relocation is provided.


## Why OpsFeast matters in the AI era

AI makes it easier to generate commands and scripts. Running real infrastructure still requires context: which host and account to use, what permissions are needed, what a command may change, and how to tell whether it worked. That context must survive beyond a single conversation.

OpsFeast gives you a place to organize that context and a common workflow for turning a request into a documented recipe. Your agent can help prepare the work; you define the goal and authorize the operations. Versioned code, explicit inputs and recorded evidence make the result easier to revisit, hand over and improve.

For a system administrator, the value is continuity: fewer repeated explanations, a clearer connection between scripts and the hosts they serve, and useful operational knowledge that can be shared with a colleague or another agent.

## What makes it useful

- **Bring order to your hosts.** Keep connection settings, jump hosts, accounts and recipe selections in your own management environment. [Group catalogs](docs/hosts-yaml.md#host-groups) provide labels, descriptions, icon defaults and bulk host definitions. Use named profiles to work with different groups of systems.
- **Run one inventory across different systems.** Select system/inventory/overview for a mixed Linux, FreeBSD, macOS and ESXi fleet; the runner discovers needed platform facts, chooses each implementation and saves a common result with versions and digests.
- **Check configured access before collection.** Use test-host for login/platform/account diagnostics, or test-su/test-sudo for explicit account tests, including independent su targets and repeated chains. Reports retain skipped and failed states.
- **Build recipes for your needs.** Give your agent a task and use the authoring guides to develop a recipe with documented inputs, outputs, permissions and verification evidence.
- **Describe the goal; let your agent handle the details.** The design aims to let administrators explain what they need and set operational boundaries while their agent learns the relevant skills, prepares the recipe and explains the result. You should not need to learn SSHScript APIs to request a workflow.
- **Spend fewer tokens on repeated work.** Use AI to develop, review and adapt recipes, then run their defined operations as code. Routine recipe execution does not require an LLM to generate each command again. Agent planning, reviews and interpretation can still consume tokens; minimum token usage is a design goal, not a measured guarantee.
- **Build through community collaboration.** Administrators can contribute their expertise as individual recipes or collections, share them in repositories or archives, and help each other improve documentation, compatibility and verification. The documented sharing workflows support this direction; automated distribution tools are still planned.
- **Keep knowledge you can share.** Package one recipe or a collection with its documentation, dependencies and synthetic examples. Others can review the content and adapt it to their environments.
- **Make evidence part of the workflow.** Distinguish observations from interpretations, configuration checks from execution, and successful commands from verified outcomes. Missing information stays unknown.
- **Keep control of your environment.** Real host data and credentials stay in your management environment. Third-party recipes follow a review and authorization workflow before installation; execution has its own scope.

The project is growing toward a recipe ecosystem. Today, it provides management-directory setup, configuration checks, explicit connection tests, and a system inventory recipe with automatic Linux/FreeBSD/macOS/ESXi implementation selection and a shared recipe execution tool. It also includes skills and guides for authoring, sharing and reviewing recipes. Python-session recipes can also run through `opsfeast.py recipes run` with typed invocation inputs; see the [execution contract](docs/recipe-execution.md) and [port check](recipes/system/network/check/port/README.md). A third-party installer remains planned; real Linux/SSH inventory validation is pending.

**[Take the first-use walkthrough](docs/first-use.md)** or **[explore the recipe catalog](recipes/README.md)** to get started.

## Safety and operational control

Managing infrastructure requires more than generating a plausible command. OpsFeast emphasizes reviewable recipes, explicit targets and permissions, and evidence that distinguishes success, failure, partial results and unknowns. Existing tools provide configuration and path checks; the inventory recipe defines its operations and records results with bounded command execution and cleanup handling.

Third-party recipes should be acquired as candidates, checked for integrity and publisher evidence, and reviewed for behavior before you authorize a concrete installation plan. Installation does not authorize execution. A matching checksum establishes consistency with that checksum; protection against source replacement requires trusted publisher evidence. Even a valid signature does not prove safe behavior. See the [acquisition and review guide](docs/recipe-acquisition.md).

These safeguards combine implemented checks with documented agent procedures. The project does not yet provide a general execution sandbox, machine-enforced approval records or a complete supply-chain verification system. Keeping operational files outside the public repository also does not prevent an agent from reading them; agents must avoid exposing secrets in prompts, reports and shared artifacts.

## A lower learning curve, with informed decisions

Our goal is for you to describe the desired result in ordinary language while your agent handles skills, configuration and execution details. You still define the systems in scope, provide authentication through an appropriate private channel, and authorize actions that may affect them. The agent should ask only for missing information that matters, explain consequences clearly and reuse context already supplied.

Today, that approach is supported by setup and connection tools, agent guides and recipe execution through opsfeast.py recipes run. Arbitrary requests may require a new recipe, compatibility work and validation before use. We are building toward this experience; it is not yet a general system that can safely perform every IT task from a single sentence.

Read the [vision and design principles](docs/vision.md) for the shared direction followed by project contributors and recipe authors.

Inventory uses at most two accounts: the login and the first other sudo-enabled users entry in YAML order. An eligible root second candidate gets su priority; otherwise login sudo is first. Login routines run first; only protected root routines request the bounded root phase. If root acquisition is unavailable, protected fields remain unavailable while earlier login observations are preserved. Use check-access for separate account diagnostics. Read [inventory access, six-section results and CSV](docs/inventory-access.md) before execution.

## Getting started with your AI agent

Use an **AI coding tool** that can read your local project files and run commands, such as Codex, Antigravity or Claude Code. This guide uses **project/workspace** for the directory opened in that tool; the exact UI labels vary. An ordinary chat without local file access is not enough for these steps. No particular agent product or skill loader is required.

Already received an existing Feast from a colleague? Use [the existing-instance handover prompt](#take-over-an-existing-opsfeast-instance) instead of the clone/setup prompt below. For an installation you have used for a while, use [the update and skill-refresh prompt](#update-opsfeast-and-refresh-your-agents-skills).

### 1. Create a project/workspace

Choose the local directory where you want OpsFeast to live, then create or open a project/workspace pointing to that directory in your AI coding tool. It can be empty; you do not need to clone OpsFeast yourself. Start a new agent conversation in that project with local file/command access and network access to GitHub. If the agent runs on another machine, choose the directory on that machine.

### 2. Paste the single first-use prompt

Paste this unchanged. “This project's directory” means the active workspace; no path replacement or separate clone/setup prompt is needed.

```text
Help me get started with OpsFeast in this project's directory. I authorize cloning https://github.com/iapyeh/opsfeast.git here; use an opsfeast subdirectory if the current directory is not empty, and preserve existing files. Reuse an existing OpsFeast checkout if present.

Read the checkout's README.md, AGENTS.md and docs/getting-started.md, then follow their first-use guidance. Check prerequisites without making changes, propose a local setup you can perform for me, and ask for my approval. Include the Web requirements, persistent installation data, an available local port, Web startup, HTTP verification, its URL and keeping the service running. Do not install software, create environments, initialize data/profiles or start Web until I agree.
```

The agent clones into an empty workspace, or into a new `opsfeast/` subdirectory when the workspace already contains files. It verifies and reuses an existing OpsFeast checkout rather than cloning again, preserving its changes and configuration. It uses the actual checkout as its working directory; you do not need to reopen the project just because the checkout is a subdirectory. A conflicting destination, missing Git, denied access or failed download is reported with the specific help needed; the agent does not overwrite files or install software to resolve those blockers without approval.

The cloned `AGENTS.md` and getting-started guide provide the reply-language rules and setup approval handoff, so they do not need to be repeated in the prompt. To explicitly request Traditional Chinese, append `Reply to me in Traditional Chinese (Taiwan).` Automatic language detection depends on what your agent can access; an explicit language request takes priority.

The setup proposal should reuse a compatible, working Python when available and install project packages from the relevant requirements files. Extra system packages need actual failure evidence or the chosen Python distribution's official dependency metadata, with their purpose explained; they are not presumed OpsFeast requirements. See [dependency evidence and Python reuse](docs/getting-started.md#dependency-evidence-and-python-reuse).

After cloning and reading the project guidance, expect a setup proposal identifying the checkout, interpreter (or missing Python), dependencies and management directory, rather than an already completed installation. If the agent cannot read the project, correct the project path/access before continuing. The agent should explicitly offer to perform the proposed local setup and ask whether to proceed. Reply `I agree` (or the equivalent in your language) to approve that concrete plan; the agent then carries it out and reports results. Host connections and recipe execution require their own scope. Continue in the same conversation with your agreement; there is no second required prompt. See the [first-use handoff](docs/first-use.md#3-review-the-plan-and-authorize-local-initialization) for details.

**Start with the [skills/ index](skills/README.md).** All bundled OpsFeast and SSHScript skill sources live there. Ask your agent to read the index and task-relevant skills; files being present does not mean its loader has activated them. New skills specific to your Feast belong in that management directory's `skills/`, so they remain portable when you change agents. If existing agent skills or loading rules conflict, the agent should explain the conflict and agree on a solution with you before changing files or choosing between conflicting instructions. See [storage and integration](docs/agent-guidance.md#skill-storage-and-conflict-resolution).

For your first host, follow the [first-host guide](docs/first-host.md): minimal settings, validation, connection testing and practical SSH/su/sudo cases before the full reference.

After authorized setup, the agent should deliver a verified, running Web URL using an available installation-specific port and preserve the service after its reply. It should also tell you where to configure host addresses, login accounts, authentication and recipes, and offer CLI and optional Textual Home next steps. See [the complete Web setup handoff](docs/getting-started.md#include-and-launch-the-web-workspace). For a checkout .venv in Bash/Zsh, it should provide `source tools/activate.sh` and `python -B tools/opsfeast.py` with the actual checkout path. Textual readiness must be checked separately; if missing, the agent can propose installing `requirements-tui.txt`. See [the interface handoff](docs/first-use.md#use-the-cli-or-try-the-interactive-home).

**[First-use walkthrough](docs/first-use.md)** explains the single-prompt setup handoff, optional explicit instructions and skill update checks, expected results, and an optional isolated trial. The [getting-started guide](docs/getting-started.md) contains the detailed setup procedure for agents. The same Markdown workflow applies across agents; automatic skill discovery is optional.

The agent can inspect prerequisites with `python3 -B tools/check_environment.py`, explain the supported tools and propose a concrete setup. After authorization, it can install the dependencies in `requirements.txt` (or `requirements-init.txt` for initialization only), read the included skills, and run `tools/opsfeast.py init` and `check`. It then reports where to configure your hosts, accounts, authentication and recipe selection. Remote connection tests and collection require their own authorized scope.

The full SSHScript skill snapshot is included in Git. [Skill download and update instructions](docs/skill-updates.md) explain how to check the public bundle, stage a complete candidate and review compatibility. A user-authorized schedule may check for changes; checks never automatically replace skills or upgrade packages.

## Optional terminal display

Run `python -B tools/opsfeast.py` without arguments for a version/download Home, masked Hosts, persistent profile switching and bundled Help. Hosts follows the default profile; explicit recipe environments are preserved. Explicit commands remain CLI. Bare `python -B tools/opsfeast.py recipes` opens the recipes workbench; explicit subcommands stay CLI. The workbench starts with checkout-only discovery and provides action forms for catalog, run, results/artifacts, jobs and bundles. Writes/execution require an in-app argument review; opening alone performs no operation. Add `--tui` to supported commands for a Textual table of progress and results, with row details and original output. Install the optional `requirements-tui.txt` in your selected environment. Read the [terminal display guide](docs/terminal-ui.md) for supported commands, setup, exit codes and limits. Ordinary CLI/JSON use remains available without Textual.

## Recipe author defaults

Configure public author name, contacts and intended recipe license in the local `.opsfeast-author.yaml`; Home displays them. New recipe authoring uses these defaults, with Unknown until configured. Built-ins are Bundle/MIT, and external imports cannot claim Bundle. See [attribution and defaults](docs/recipe-attribution.md).

## Take over an existing OpsFeast instance

**Scenario 1: a colleague gives you an existing Feast.** Unpack it into its destination and open that directory as a project/workspace in your AI coding tool. Paste the prompt below in a new conversation. The existing Feast is the starting point; do not use the first-use clone/init prompt to recreate it. An archive may include the tool checkout and profiles, or only the private management directory; the agent must identify which layout it received.

```text
This project's directory contains an existing OpsFeast environment that I am taking over from a colleague. Orient yourself to this instance and explain how I can use it. Reuse what is already here; do not run init, create a replacement Feast, clone another checkout, pull updates or rewrite configuration for this handover.

Inspect this workspace and identify the OpsFeast tool checkout, if present, and the existing Feast management root(s). Distinguish tools/opsfeast.py, README.md, AGENTS.md, skills/ and VERSION from private hosts.yaml, feast.yaml or legacy my-ops.yaml, recipes, skills, observations and records. Read any existing .opsfeast.yaml or legacy .my-ops.yaml registrations without changing them; do not assume the project root is the selected management root. If the package contains only instance data, locate the tool checkout only through supplied references or ask me for its location. If tools, guidance or Git metadata are absent, report exactly what is missing rather than inventing an installation or creating a Git repository.

Read the actual checkout's AGENTS.md, AGENTS.local.md if present, README.md, skills/README.md, docs/agent-capabilities.md and relevant profile, host-configuration, recipe and result-data guides. Read the bundled task-specific SKILL.md files and linked references needed to understand the available workflows. Consult this Feast's own skill index if present and inspect its user recipes/skills as data; do not execute them to discover their behavior. Identify skill-source/loader conflicts and distinguish source files you read from copies actually installed or active in your agent.

Use the existing selected compatible Python environment, if available, for documented read-only environment and configuration checks against the actual existing management root. Use explicit --root where supported so orientation does not require registering a profile or changing the default. A copied virtual environment or old absolute path may be unusable on this computer: report the evidence and propose the specific repair before changing anything. Do not assume the previous owner's operational permissions or machine-specific paths apply to me.

Preserve credentials, human notes, custom recipes/skills, registrations, retained database identity and historical results. Do not install packages, recreate environments, attach/use/detach profiles, migrate paths/data, test connections or sudo, run recipes, or send/export private records under this orientation request. Report unresolved paths or missing dependencies without silently falling back to another Feast. Explain a concrete next step when additional setup or authorization is needed; never use init to repair an existing instance.

Report in my reply language: what this workspace contains; tool version/commit if available; the existing management root(s), hosts.yaml and selected/available profiles; interpreter and readiness results; available recipes, services, local history and skills at a useful summary level; any handover gaps; and practical CLI plus optional TUI next steps. Do not reveal passwords, tokens or private key contents. Clearly separate static configuration checks from untested connectivity, privileges and recipe behavior. Finish ready to help with my next authorized task, without executing host operations now.
```

This prompt authorizes read-only orientation, not initialization or an update. If only instance data was transferred, obtain the required tool checkout/environment through a separate concrete setup plan. Registration with `attach` can be a later explicit choice; [explicit roots](docs/profiles.md) let supported CLI commands use existing data without changing registrations. For an inherited retained database, preserve its source identity as a continuation of that Feast, rather than seeding independent instances from copies. The sender should transfer a consistent complete instance with writers coordinated, following [SQLite backup and identity rules](docs/result-data.md#contracts-and-storage). See [the handover walkthrough](docs/first-use.md#take-over-a-colleagues-existing-feast) for interpretation and next steps.

## Update OpsFeast and refresh your agent's skills

**Scenario 2: you have used OpsFeast for a while and want the latest applicable version and skills.** Paste this prompt into your AI agent's existing OpsFeast project. It authorizes this update run, including a fast-forward pull and refresh of existing official skill copies; no second approval is needed for those steps. It does not create a recurring schedule. The agent reports what it learned in your reply language.

```text
Check this project's existing OpsFeast checkout for updates and apply them for me. I authorize fetching from the official https://github.com/iapyeh/opsfeast.git repository, running git pull --ff-only from this checkout's configured upstream, and refreshing your knowledge and existing unmodified agent-installed copies of this checkout's official skills, including their required references and source records. Complete this authorized workflow without asking again for routine approval.

First distinguish this project's Feast data from its actual OpsFeast tool checkout. If the workspace contains only instance data, use a supplied tool-checkout location or ask me for it; do not run Git commands in the data directory or create a repository there. Read the checkout's current AGENTS.md, AGENTS.local.md if present, README.md, skills/README.md, docs/agent-capabilities.md, docs/skill-updates.md and docs/agent-guidance.md. Verify the actual checkout, official remote, branch and upstream; record its VERSION and commit. Preserve local files, Feast settings, credentials, user-created skills and operational records. If tracked/staged changes, colliding untracked files, a detached HEAD, branch divergence or checkout restrictions prevent a safe fast-forward, report the specific blocker. Do not stash, reset, clean, switch branches, merge local work or overwrite files automatically.

Check the official GitHub Releases for a newer published stable release and review its notes, target commit and compatibility. Compare the configured upstream's fetched commits and relevant code, dependency, guidance and skill changes before applying. If there are no published releases, use new upstream commits as the update signal, comparing VERSION too, and explicitly call this a branch update rather than a formal release. A failed network/release check is not evidence that no update exists. Git pull follows the configured branch; report if it would include commits beyond the release, or if that branch cannot deliver the release. Do not silently change the update channel. If the checkout already contains the release and has no newer applicable upstream commits, skip the pull.

After an applicable fast-forward pull, record the new VERSION and commit, then explicitly reread the updated guidance, every bundled SKILL.md, and the changed task-relevant linked guides/references. On every release update, also reread the current object-schema/data-contract documents listed in docs/skill-updates.md under "Required schema reread after a release update", including docs/hosts-yaml.md, regardless of whether they changed or you read them before. Learn the installed release's current fields, defaults, constraints and compatibility before resuming OpsFeast work. No reading-completion verification or receipt is required. Compare the old and new material, including docs/agent-capabilities.md; learn the actual interfaces, settings, failure states, authorization boundaries, existing reusable tools/modules and verification limits. Use the included version-matched SSHScript snapshot; do not independently replace it with another downloaded bundle.

Inspect known official skill copies or bindings used by your agent. Where the existing integration is supported, unmodified and traceable to this checkout, refresh complete copies/references and source/version records, preserving valid links, then use the platform's supported reload mechanism and verify the active source. For local edits, duplicate/conflicting sources or a required new integration method, preserve the files and ask only for that unresolved choice. If reload is unavailable, read the updated Markdown directly for this conversation and report that limitation; do not claim installed skills or future conversations were refreshed merely because you read files.

Follow docs/update-preservation.md before and after applying the update: preserve the external installation-data, original Web origin/port, administrator credentials, every resolved Profile root, custom categories, saved meals, recipe defaults/code and records. Do not initialize replacement data or reset the administrator. If required by Web endpoint 0.2.0, I authorize only the documented backed-up transfer of the existing registry port to installation-data using opsfeast.web_settings migrate-port, preserving the same value and all other settings.

Use the existing selected Python environment to run the documented read-only environment checks and any locally applicable update validation. Do not install/upgrade packages, recreate environments, perform other private-data migrations, connect to hosts, test sudo, execute operational recipes, commit/push or create schedules under this update authorization. Report any concrete dependency or compatibility work still needed.

Finish with a concise report to me: update/no-update/blocked status; release versus branch evidence; old/new VERSION and commits; important new features and behavior/migration changes; newly learned or changed skills with practical examples of what you can now help me do; skill sources actually read and copies reloaded versus still pending; validation results, limitations and any action I need to take. Distinguish planned features, implemented interfaces and verified behavior. Do not expose secrets.
```

Skill refresh is an agent procedure using the existing integration or direct Markdown reading; OpsFeast has no universal skill installer/reloader. See [complete skill updates](docs/skill-updates.md) and [source/conflict handling](docs/agent-guidance.md#skill-storage-and-conflict-resolution). For repeated checks, separately choose and authorize a schedule on your agent platform.

## Update SSHScript and learn its new skill

When SSHScript releases a new version, paste this into your agent's existing OpsFeast project:

```text
Update this OpsFeast environment to the latest stable SSHScript version supported by its trusted OpsFeast checkout, and learn the matching complete official skill. Follow docs/skill-updates.md under "Update SSHScript with one prompt". I authorize this local package and skill update, its candidate downloads, backups and credential-free local checks. Preserve local changes and private data. Report any newer unsupported release and what support is missing.
```

The agent checks the published package, OpsFeast's exact dependency/runtime requirements and the complete skill together. It uses the selected OpsFeast interpreter and reports what it learned. If a newer release needs an OpsFeast update, it reports that prerequisite; this prompt does not authorize changing runtime guards, pulling OpsFeast, updating unrelated environments or connecting to hosts. See [the complete procedure and 6.0 migration](docs/skill-updates.md#update-sshscript-with-one-prompt).

## For AI agents

Read the [skill index](skills/README.md) first, select the relevant skills and check task-relevant integration conflicts as described in [agent guidance](docs/agent-guidance.md#skill-storage-and-conflict-resolution). Start here when a user asks you to use OpsFeast. Read the linked Markdown directly if your agent does not automatically discover project guidance or skills; no particular agent product or skill loader is required.

For DevOps users and their agents, before writing operational programs, consult the [existing tool and Python module capability map](docs/agent-capabilities.md). OpsFeast already handles configuration, discovery, execution, inputs, results, reports, exchange, bundles and saved reruns; reuse suitable interfaces and develop only the missing task logic. OpsFeast product developers have the complementary mission to reduce that need by providing broad, complete and stable tools/modules. Both roles use reviewed code for routine repetition and reserve AI for new needs, judgment, changes and exceptions; see [the role-specific principles](docs/vision.md#distinguish-product-developers-from-devops-users).

For agents developing OpsFeast, [agent guidance and human-agent operation are core product priorities](docs/vision.md#treat-agent-guidance-and-human-agent-operation-as-core-product-work), especially while TUI coverage is incomplete. Read the [contributor handoff checklist](docs/agent-guidance.md#carry-the-product-priority-across-development-agents) and deliver discoverable agent knowledge plus human-readable operating examples alongside features. TUI remains the independent human-operation interface; its fuller manual workflows follow verified TUI updates.

### Learn Ops and choose the relevant skill

1. Read [AGENTS.md](AGENTS.md) for project instructions, then any user-maintained `AGENTS.local.md` in this checkout. Local guidance is optional, private and not supplied by a clone; see [public and local guidance](docs/agent-guidance.md).
2. Read the [getting-started guide](docs/getting-started.md) for prerequisites and setup, and the [CLI reference](docs/cli.md) before selecting commands. It documents `tools/opsfeast.py` and `tools/opsfeast.py recipes run`, including arguments, defaults, side effects, saved data, results and exit codes. Use the interpreter selected by the user.
3. Select the task-specific skill below and follow its linked guides. Reuse already-read material when it remains applicable. Before designing features or writing recipes or documentation, read the [vision and design principles](docs/vision.md).

| Task | Start with |
| --- | --- |
| Manage profiles, hosts.yaml, platform facts or connection/su/sudo diagnostics | [Ops hosts skill](skills/opsfeast-hosts/SKILL.md), then [host diagnostics](docs/host-diagnostics.md) for tests |
| Discover, execute, author, share or review recipes | [Ops recipes skill](skills/opsfeast-recipes/SKILL.md), then the [recipe catalog](recipes/README.md) and selected recipe guide |
| Design numbered Python-style hybrid Recipe flow plans (design only) | [Flow-plan skill](skills/opsfeast-recipe-flows/SKILL.md), [architecture](docs/recipe-flow-design.md) and [conformance](docs/recipe-flow-conformance.md); no new runner/import support |
| Read, recover, export or combine retained result data | [Result-data skill](skills/opsfeast-result-data/SKILL.md), then [result workflow](docs/result-data.md) |
| Write or adapt SSHScript commands and sessions | [Included SSHScript skill](skills/sshscript/SKILL.md), its [Agent Guide](skills/sshscript/references/agent-guide.md), [version policy](skills/sshscript/references/versioning.md) and relevant [API guide](skills/sshscript/references/api-guide.md) sections |

Ops skills describe the management workflow; the SSHScript skill describes the execution library. The complete public SSHScript snapshot is included at `skills/sshscript/` and can be read offline. Its [SOURCE.json](skills/sshscript/SOURCE.json) records provenance, documentation contract and bundle digest. Verify the actual interpreter and SSHScript import/distribution versions against that contract before use. Bundled files do not imply installation or automatic loading by your agent.

### Obtain and update complete skills

The [official SSHScript AI agent entrypoint](https://iapyeh.github.io/sshscript/v3a/ai-agents/) provides the public guides and [complete skill ZIP](https://iapyeh.github.io/sshscript/v3a/ai-agents/downloads/sshscript-skill.zip). The `/v3a/` URL is not a package version; inspect the candidate's documentation contract.

When the user requests a check or authorizes downloading a candidate, run the applicable command from the Ops checkout with the selected interpreter:

```sh
# Compare the official bundle with the included snapshot; do not replace it.
python -B tools/skill_bundle.py check

# Download and validate a complete candidate into a directory that does not exist.
python -B tools/skill_bundle.py download .skill-downloads/sshscript-candidate
```

`check` downloads into memory and reports `unchanged` or `review_required`; a difference does not necessarily mean a newer version, and a failed check does not mean no update. `download` saves a candidate without activating it. Review compatibility and local changes before authorized application, replacing the complete snapshot including references and SOURCE.json. Downloading only `SKILL.md` is incomplete. Neither command installs or upgrades SSHScript. Follow the [skill download and update guide](docs/skill-updates.md) for result interpretation, review, application and authorized scheduled checks.

The **Ops hosts and recipes skills** ship with the [Ops repository](https://github.com/iapyeh/opsfeast), together with `docs/` and AGENTS.md; they are not part of the SSHScript ZIP. Obtain a trusted full clone or snapshot, preserve relative paths and record the actual commit. For updates, compare an isolated candidate's skills, accompanying guides and tool changes before authorized application. There is currently no separate Ops skill ZIP or automatic Ops skill update command. Direct reading is supported; installing into an agent requires its platform-specific procedure and the accompanying documents, as described in the update guide.

Reading these materials does not authorize installation, connections, privilege tests or recipe execution. Work within the user's requested scope and distinguish documented support, implemented behavior and actual verification evidence.

## Status

This repository is an initial project scaffold. It provides a Python utility for management-directory initialization, configuration inspection and validation, and explicit host connection tests. It also provides inventory-system collectors for Linux, FreeBSD, macOS and ESXi, automatic host initialization and account diagnostics. Linux/FreeBSD/ESXi have synthetic coverage; macOS has local read-only validation. Real SSH and native su/sudo validation remain pending.

See [host diagnostics](docs/host-diagnostics.md) for `host-init`, `test-host`, independent/chained `test-su` and multi-account `test-sudo`. Setup alone does not authorize these connection or privilege tests.

## Host configuration

See the [hosts.yaml user guide](docs/hosts-yaml.md) for the management-directory format, group catalogs, bulk host definitions, includes, jump hosts, host variables, and recipe selection. AI agents can use the repository skill [opsfeast-hosts](skills/opsfeast-hosts/SKILL.md) to help maintain these settings. On a fresh checkout, use `python tools/opsfeast.py init` to create the `main` profile at `feasts/main/`, and `python tools/opsfeast.py check` to validate it (Python 3.11+ and PyYAML required). Use `python tools/opsfeast.py test-connection <host-id>` to connect and run `hostname` and `date` (SSHScript 4.0.1+ also required). New checkouts use the ignored `.opsfeast.yaml` registry and new instances contain `feast.yaml`. Existing `.my-ops.yaml` registries and `my-ops.yaml` definitions remain supported; existing named profiles are reused by init. Use `init inventory` to create `feasts/inventory`, `attach /existing/directory` to register existing settings, `profiles` to list environments, and `use inventory` to switch the default. Adding profiles preserves an existing default. See the [profile guide](docs/profiles.md). Use `--profile NAME` on the selected subcommand for one invocation without changing the default, or pass an explicit directory. Registered relative paths are located from the tool checkout; relative CLI directory paths use the shell directory. Initialization, dumps and configuration checks do not connect. Use `python -B tools/opsfeast.py recipes run system/inventory/overview --host <host-id>` to run system inventory directly from this checkout. No copying into the instance is needed after updating this repository. Recipe and targets are required; put the recipe first or use `--recipe DIRECTORY` elsewhere, and select hosts/groups with `--host`/`--group` or every configured host with `--all`. Use `--root` for an explicit management directory. Register external clones in entry hosts.yaml recipe_sources, select profile content with :system/inventory/overview or named content with community:system/inventory/overview, and attach vars to matching recipe selectors. Source/host enabled flags and --all --exclude support temporary selection controls; see [sources and inputs](docs/recipe-sources.md); see [its guide](recipes/system/inventory/overview/README.md) for runtime requirements and validation limits.

## Explore, run and reuse recipes

```sh
python -B tools/opsfeast.py recipes list --checkout-only
python -B tools/opsfeast.py recipes list --profile main --json
python -B tools/opsfeast.py recipes show system/network/check/port --profile main
python -B tools/opsfeast.py recipes run system/network/check/port --profile main --host rms3 --var port=8888
python -B tools/opsfeast.py recipes run feast/report/execution-summary --profile main --input /path/to/raw-result.json
```

The catalog combines checkout, Feast and registered external sources with explicit references; compatibility is static evidence, not a connection/dependency test. Reports run offline and save declared artifacts. Basic HTML views remain plain and usable; agents can extend them through documented data/report contracts. [Recipe experience](docs/recipe-experience.md) covers results, artifacts, portable bundles and saved jobs for ordinary reruns. A saved job is not an installed schedule or execution authorization.

## Run a recipe with invocation inputs

Use `opsfeast.py recipes run` for inventory and compatible Python-session recipes. Inputs declared in recipe.yaml are supplied with `--var NAME=VALUE` or a JSON `--vars-file`, without editing hosts.yaml. For example, within authorized connection/probe scope:

```sh
python -B tools/opsfeast.py recipes run system/network/check/port --host rms3 --root ~/Download/testops --var port=8888
```

This checks TCP 127.0.0.1:8888 from rms3 itself; read the [recipe's interpretation and prerequisites](recipes/system/network/check/port/README.md). General recipes use execute(session, *, context, timeout), save raw JSON and report skipped inventory retention. See [authoring/execution](docs/recipe-execution.md) and the [CLI reference](docs/cli.md#operational-recipe-execution). Existing inventory platform dispatch and retention remain supported.

## Initialize and diagnose a host

After configuring a host and authorizing its tests, use the selected interpreter from this checkout:

```sh
python -B tools/opsfeast.py test-host host-01
python -B tools/opsfeast.py host-init host-01
python -B tools/opsfeast.py test-su host-01 --chain user2 user3 --chain user3 user2
python -B tools/opsfeast.py test-sudo host-01 user2 user3 --run-as root
python -B tools/opsfeast.py recipes run system/inventory/overview --host host-01 host-02 host-03
```

Test-host checks login, reuses or initializes platform facts, tests the login account's enabled sudo with the selected password or passwordless policy, and independently tests su to other declared accounts. Direct host-init always refreshes facts. For inventory-system, opsfeast.py recipes run automatically initializes facts when needed, dispatches each host to its platform implementation, and records recipe/implementation/schema versions. Read the [diagnostic guide](docs/host-diagnostics.md) for credentials, skipped states, cache limits and management-root arguments, and the [inventory guide](recipes/system/inventory/overview/README.md) before executing custom code. Python-session recipes use the [general execution contract](docs/recipe-execution.md); extension installation remains planned.

## Find, create and share recipes

The [recipe catalog](recipes/README.md) lists available content, supported platforms and actual verification evidence. Use `python -B tools/opsfeast.py inspect-recipe` to discover checkout recipes, or `python -B tools/opsfeast.py inspect-recipe system/inventory/overview --platform freebsd --platform openbsd` to view a focused summary of requested platform support and gaps. Default output is concise; add `--details` for full human-readable content or `--json` for the complete descriptor and agent-readable report. Inspection reads files without running recipes or connecting; see the [CLI reference](docs/cli.md#inspect-recipes-and-platform-gaps) for paths, evidence limits and exit codes. The [recipe user guide](docs/recipes.md) provides copyable prompts for asking your AI agent to create a recipe, share one or several recipes through GitHub or ZIP/tar.gz, and review someone else's recipes before installation.

Agents should read the repository [recipes skill](skills/opsfeast-recipes/SKILL.md) and its task-specific guides. [Skill sources and updates](docs/skill-updates.md) explain where to obtain the complete SSHScript knowledge bundle and Ops guidance. Third-party content is checked for integrity, publisher evidence and behavior before a concrete installation plan is authorized; installation does not authorize execution. These are documented agent workflows. Catalog list/show/run, offline reports, results/artifact views, single-recipe pack/unpack and saved jobs are implemented; see [the recipe experience](docs/recipe-experience.md). An automatic third-party installer, publisher, lockfile and scheduler are not yet implemented. The [Python-session contract](docs/recipe-execution.md) supports other reviewed recipe IDs.

## Planned workflow

1. Register hosts and define connection settings in the user's own environment.
2. Collect inventory and state using versioned recipes.
3. Organize host and service records, retaining the sources and timestamps of observations.
4. Identify changes and investigate problems using operational skills and their linked procedures.
5. Perform authorized maintenance and verify its outcome.
6. Update records while preserving human notes and operational history.

## Repository structure

| Directory | Purpose |
| --- | --- |
| [recipes/](recipes/README.md) | Reusable collection, inspection, maintenance, and repair tools |
| [schemas/](schemas/README.md) | Contracts for host records, observations, and execution results |
| [templates/](templates/README.md) | Example configuration and management document templates |
| [skills/](skills/README.md) | Guidance for AI agents using the management framework |
| [docs/](docs/README.md) | Architecture, getting started, and project decisions |
| [tests/](tests/README.md) | Reproducible verification of recipes and workflows |

## Design direction

- Target Linux, FreeBSD, and macOS initially; each recipe will declare its own supported and tested environments.
- Keep observations separate from AI interpretations. Missing or failed observations must not become zero values or claims of success.
- Describe prerequisites, permissions, side effects, and limitations for each operational tool.
- Keep actual host inventories, credentials, collected data, and operational records in the user's own environment.
- Support documentation integrations such as Obsidian without making a specific editor mandatory.
- Allow future mapping of observations to audit controls and compliance evidence requirements.

## First milestone

Complete one workflow for a small set of hosts: collect basic inventory, create host records, repeat collection, and record changes while preserving human notes.

## Relationship to SSHScript

[SSHScript](https://github.com/iapyeh/sshscript) remains a separate execution library. OpsFeast builds operational content and a management framework on that foundation. Recipes initially live in this repository so their contracts, documentation, and workflows can evolve together.

## Retained observations and sharing

Inventory execution automatically saves operational success/partial observations in each Feast retention/ annual archives after saving raw JSON in namespace-enabled profiles (legacy profiles use records/observations.sqlite3). Check both collection and retention status. Use tools/observation_store.py to recover selected raw results, export filtered JSON, validate exchanges or combine A/B exports. Host identity is best-effort and source-scoped fallback warnings must be preserved. Read the [workflow and contracts](docs/result-data.md), [CLI](docs/cli.md#retained-observations-and-exchange) and [result-data skill](skills/opsfeast-result-data/SKILL.md). Recipient analysis storage is independent; no transport or stage-4 importer is bundled. Routine probes retain their own verified actor; account sudo: false disables that account's sudo, while the ordered second candidate can still provide root. identity_sudo is removed; use account sudo policy. Old raw files are not automatically backfilled.

Host identity_key, label and description are now supported. An explicit identity_key takes precedence and is shared across Feasts as user-assigned identity; change it after OS reinstall/replacement and coordinate its namespace. label/description are captured human text, never identity keys, and are preserved through retention/exchange. See [the canonical host configuration](docs/hosts-yaml.md#explicit-host-identity-and-human-readable-metadata) and [identity/metadata rules](docs/result-data.md#explicit-identity-and-display-metadata). MAC is not an automatic key.


## SSHScript 7.0.1 release contract

This checkout requires the published `sshscript==7.0.1` release and its matching complete skill. Follow [the release identity and migration guide](docs/sshscript-7.md) for hashes, strict runtime checks, installation and verification limits. The 7.0.1 execution files differ from reviewed 7.0.0 only in the package version. The complete skill is generated from the exact release source because the checked website ZIP still documents 7.0.0; provenance records both identities.


## Shared notifications, todos and backup checks

[Notification/todo services](docs/services.md) provide platform-owned objects, revision-checked lifecycle, audit history, default Vault views and configurable SMTP delivery. Multiple [presentation/delivery adapters](docs/service-adapters.md) can coexist; lifecycle stays in the platform. Recipes, Core programs and retention consumers use the same interface. No mail relay, background wakeup or todo execution is enabled by default.

For daily backup presence and directory hygiene, reuse [backup-files-check 0.1.0](docs/backup-file-checks.md) in a profile-local recipe. The opt-in [backup-check consumer](consumers/backup-check/README.md) creates missing/scan-failure notifications and expired/unexpected-file todos from eligible live observations. It never deletes files; historical replay does not create incidents.


## Portable knowledge and data

[Transfer recipes, observations and retention independently](docs/portability.md). Reviewed import plans support merge or replacement, recipe path-conflict handling and rollback. Frozen archive plans verify packages outside the active profile before source removal, database compaction and resumable cleanup. [Recipe-carried data contracts](docs/portable-contracts.md) let users define structured data without modifying the platform registry. Imported history never activates recipes, consumers or notification delivery.

## Read host reference IPs

Use `python -B tools/opsfeast.py hosts list --profile main --json` to read configured
host IDs and last successfully saved IPv4/IPv6 inventory addresses. No connection
or DNS lookup occurs. Successful saved network collection refreshes these
references; failures preserve previous values and time. They never change SSH
settings. See [the reference-IP guide](docs/host-reference-ips.md).

For SSHScript version mismatches or duplicate installation metadata, use [runtime diagnosis and repair](docs/runtime-troubleshooting.md). Run the failing interpreter with `-B tools/check_environment.py --json` before retrying host operations.

## System profiling

Use `python -B tools/opsfeast.py profiling describe --json` for product coverage and
integration gaps; `profiling show --profile NAME --host HOST --json` reads saved
property attempts without connecting. Web **Hosts -> host -> 系統全貌** shows
retained values/source times and missing integrations. Ten providers now expose 104 properties, including Linux account/process and
SSH/sudo/firewall/time/logging recipes; this is not complete platform coverage or automatic
collection planning. See [interfaces and limits](docs/profiling.md) and the
[architecture/delivery sequence](docs/system-profiling.md).

## Choose recipes in the Web menu

Open **Recipes** to discover the Bundle's dishes, purposes, requirements and limits,
choose hosts/recipes and typed parameters, review the exact scope, then confirm.
Suggested combinations and the full static/dynamic profiling blueprint help users
choose without implying complete coverage. Watch runner progress, stop remaining
work and inspect independent raw/retention/consumer outcomes. Read the
[menu and execution guide](docs/web-recipe-menu.md) for authorization and stop limits.

The Web menu also exposes inventory job/field selection and opt-in sensors, plus
saved report artifact previews/downloads. Users can complete these operations in
the browser; see the [scope and report guide](docs/web-recipe-menu.md).

### Start the existing Web workspace manually

After installation/setup, run `./tools/start_web.sh` from this checkout. It reuses
`.venv`, installation-data and the saved port, prints the URL and runs in the
foreground. Ctrl+C stops Web and removes its external PID file. Duplicate or stale
PID markers refuse startup; ask your agent to inspect exceptions. See [manual
startup and agent PID recovery](docs/web-server.md#manual-shell-launcher-and-pid-marker)
for interpreter selection, background/controller mode and precise limits.

*Last modified: 2026-12-28 16:01:26*
