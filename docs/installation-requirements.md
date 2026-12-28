# What does OpsFeast install?

**Already have Git, Python 3.11+ with pip and venv, a browser and a local AI agent?**
You can usually start without installing another desktop app. Your agent can
check what you have and show you the proposed changes before setup.

[Start with the first-use prompt](../README.md#2-paste-the-single-first-use-prompt) ·
[Review the setup procedure](getting-started.md#dependency-evidence-and-python-reuse)

## What you need on your computer

| Component | When you need it |
| --- | --- |
| One local AI coding tool | For guided setup, choose a tool that can read project files, run commands and keep the Web process running. Examples include Codex, Antigravity and Claude Code. The repository includes agent guides and skills. No dedicated plugin, MCP server or local model is required. |
| Git | The standard GitHub download and update workflow uses Git. |
| Python 3.11+ with pip and venv | Run OpsFeast, create the project environment and install packages. Reuse a working interpreter. Some operating systems package pip or venv separately. |
| A browser | Open the local Web workspace in your existing browser. |
| Textual or Obsidian | Optional. Textual adds an interactive terminal interface. Obsidian is a separate app for reading the [Vault](host-vault.md). Other Markdown readers can open the files. |

You can use supported Web and command-line workflows without an active AI
conversation. The standard installation needs no Docker, Kubernetes, Node.js,
npm, Java, separate database server, reverse proxy or background monitoring agent.

## Why fewer services matter for security

A separate database server would bring its own accounts, listener, configuration
and patch schedule. OpsFeast uses local SQLite files for retained observations.
Its Web service binds to **127.0.0.1** by default, so another computer cannot
connect directly to that listener. Standard SSH management also leaves no
permanent OpsFeast service to maintain on each managed host.

These choices reduce the number of services and credentials you need to protect.
For example, if a database server needs an urgent patch, you have no additional
server instance to patch just for OpsFeast. Existing software on your computer
still needs maintenance, including the SQLite library used by Python.

| Control | What you still need to do |
| --- | --- |
| Project-specific Python environment | A default [virtual environment](https://docs.python.org/3/library/venv.html) separates installed Python packages across projects. Code still runs with the permissions of the account that starts it. Review third-party recipes before installation and execution. |
| Local Web access | Protect the administrator account, installation data and Profile directories. A proxy, tunnel or port forward can expose the interface beyond your computer. |
| Local records | Review what you share with your AI provider or export to others. GitHub downloads, package installation, vendor advisory retrieval and remote operations can involve network traffic. |
| Explicit setup scope | Approving local setup does not authorize a host connection, privilege change or recipe run. Review the target, permissions and effects before those operations. |

**Keep the components you use up to date.** OpsFeast, Python, bundled Web
assets and both direct and indirect dependencies can have vulnerabilities.
Review security advisories and apply compatible fixes through a reviewed
[update plan](../README.md#update-opsfeast-and-refresh-your-agents-skills).
Version pins and a successful dependency check do not establish that software
is vulnerability-free. See OWASP guidance on [unnecessary services](https://top10.owasp.org/2021/A05_2021-Security_Misconfiguration/)
and [vulnerable dependencies](https://top10.owasp.org/2021/A06_2021-Vulnerable_and_Outdated_Components/).

## Python packages by feature

The standard GitHub setup uses **Core + Web**. The requirements files below
are authoritative for this checkout. pip resolves their dependencies automatically.

| Feature | Direct requirements | Purpose |
| --- | --- | --- |
| [Initialization](../requirements-init.txt) | `PyYAML==6.0.3`, `tabulate[widechars]==0.10.0` | YAML configuration and terminal tables |
| [Core and CLI](../requirements.txt) | Initialization plus `sshscript==7.0.1` | Local and remote sessions and recipe execution |
| [Web](../requirements-web.txt) | `fastapi==0.162.0`, `uvicorn==0.54.0` | Local API and HTTP service |
| Web content and settings | `Pillow==13.0.0`, `packaging==26.3`, `markdown-it-py==4.2.0`, `cryptography>=46` | Images, version comparison, Markdown and credential encryption |
| [Host settings](../requirements-host-settings.txt), included with Web | `ruamel.yaml==0.19.1` | Edit YAML while preserving comments |
| [Optional terminal interface](../requirements-tui.txt) | `textual==8.2.8` | Interactive terminal Home and recipe interface |

### Example installation size and indirect packages

The following counts come from a macOS environment running Python 3.14.4.
They include direct and indirect packages, count shared packages once and
exclude pip. Different platforms and dependency resolutions can change the list.

| Cumulative setup | Python packages |
| --- | ---: |
| Initialization only | 3 |
| Core and CLI | 12 |
| Core, CLI and Web | 30 |
| Core, CLI, Web and terminal interface | 36 |

The standard Core + Web example included 20 indirect packages.

- Terminal display and SSH dependencies included `wcwidth`, `paramiko`, `bcrypt`,
  `cffi`, `invoke`, `pycparser` and `PyNaCl`.
- Web dependencies included `annotated-doc`, `annotated-types`, `anyio`,
  `click`, `h11`, `idna`, `mdurl`, `opentelemetry-api`, `pydantic`,
  `pydantic-core`, `starlette`, `typing-extensions` and `typing-inspection`.

Adding the optional terminal interface brought in Textual plus
`linkify-it-py`, `mdit-py-plugins`, `platformdirs`, `Pygments` and `rich`.

In this example, the tracked files, local Git history and full virtual
environment together accounted for approximately **140 MiB**. Allow extra
space for the interpreter, downloads, temporary files and future operational
data. Git history, reports, logs and Vault size vary by installation and usage.

## What changes after approval

The usual setup creates a project `.venv`, installs packages there, initializes
[installation data](installation-storage.md) and a Profile management directory,
and starts a local [Web process](web-server.md) on an available loopback port.
You set the administrator credentials in Web. Closing a browser tab leaves the
server running. Standard setup does not register a system startup service,
change the firewall or install packages into global Python.

To inspect your installation, ask your agent “List the interpreter, installed
packages, local Web address and data directories. Make no changes and contact
no managed hosts.” Use the selected interpreter in the checkout for these
read-only checks.

```sh
python -B tools/check_environment.py --json
python -B -m pip list --disable-pip-version-check
python -B -m pip check
```

The environment checker covers Core and the bundled SSHScript skill. Verify
Web startup separately. pip checks dependency consistency. It does not scan for known vulnerabilities.

## What managed hosts need

Remote SSH operations require an accessible SSH service and a permitted login.
Individual [recipes](../recipes/README.md) may require Python, system utilities,
database clients, particular privileges or network access. A custom proxy
command may require a local executable. Check the selected recipe and connection
settings before proposing additional software. Local setup installs nothing on
managed hosts.

*Last modified: 2026-12-28 16:01:26*
