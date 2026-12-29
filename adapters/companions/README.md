# Companion tools

The skills are instructions. They reach their full quality only when the agent also has the tools
that supply evidence: a browser, current documentation, a language server, a diagram parser, and
search. This folder installs those tools by default and says what you give up without them.

- **Quality level FULL:** every automatic companion below is ready.
- **Quality level REDUCED:** at least one is missing. The skills still run, fall back to a weaker
  method, and must report what they could not check.

The level counts available tools. This repository has not measured how much each tool improves a
result, so no percentage is given.

## Install

**Plugin users get the four MCP servers with the plugin**, in Claude Code and in Codex. A plugin
cannot install programs, so finish once:

- Claude Code: run `/lazy-developer:setup`
- Codex: start the plugin's setup after installing it
- Either host, from a clone of this repository:

  ```sh
  python3 adapters/companions/companions.py install
  ```

**If you copied the skills** instead of installing the plugin, the same command also adds the
servers to every host it finds, through `claude mcp add` and `codex mcp add`.

The command shows its plan, installs what is missing, then starts each tool once: it asks every
server for its list of tools and runs every program, Mermaid CLI on a small diagram. A tool that
is present but does not work is reported as BLOCKED with a fix, never as READY. The first start
also downloads the servers, so that your first session does not wait.

| Command | Effect |
| --- | --- |
| `companions.py` | Shows the quality level, what is missing, and what that costs you. Looks for each tool without starting it, and changes nothing |
| `companions.py install --dry-run` | Shows the plan. Changes nothing |
| `companions.py install` | Installs what is missing and starts each tool once |
| `companions.py install --skip serena` | Leaves one companion out; repeat for more. The level stays REDUCED and the loss is shown |
| `companions.py install --have context7` | Counts a companion that your session already has from elsewhere, so that it is not installed twice |
| `companions.py remove` | Undoes only what `install` added |

`--host claude` or `--host codex` limits it to one host. `--pack realistic-3d` adds the tools of the
[3D pack](../../packs/realistic-3d/README.md). `--json` prints the same facts for a script.

## What you lose without a companion

### Installed by default

| Companion | Gives | You lose without it | Leaves this machine | License |
| --- | --- | --- | --- | --- |
| **Context7** | Current documentation of libraries and frameworks | Answers about library versions and options rely on what the model remembers, so a renamed or removed option is easier to miss. | Library names and the question text go to context7.com. | MIT |
| **Playwright** | Real user journeys and screenshots in a browser | Pages are not opened or clicked through, so responsive, keyboard, and state checks stay unverified unless the project has its own browser tests. | Only what the opened pages send. The browser profile is temporary. | Apache-2.0 |
| **Chrome DevTools** | Console, network, rendering, and performance evidence | Console errors, failed requests, and performance traces must be collected by hand, so the cause of a browser fault is more often a guess. | Only what the opened pages send. Usage statistics and field-data lookups are switched off, and the browser profile is temporary. | Apache-2.0 |
| **Serena** | Callers, implementations, and overrides from a language server | Callers and implementations come from text search, which misses some of them in large or strongly typed projects. | Nothing by itself. It downloads a language server the first time a project needs one, and adds a `.serena/` folder to a project that an agent activates. | GPL-3.0-or-later |
| **ast-grep** | Search and rewrite by code structure instead of text | Repeated code patterns are searched as text, so a large rename or rewrite needs more checking by hand. | Nothing. | MIT |
| **Mermaid CLI** | Diagrams checked by the real Mermaid parser | Diagrams are checked for common mistakes only; one that passes can still fail to draw. | Nothing. The installation downloads its own headless browser from Google; together they use about 1 GB of disk space. | MIT |
| **pdftotext (Poppler)** | PDF files in the documentation search | PDF files are skipped by the documentation search, so requirements that exist only in a PDF are not found. | Nothing. | GPL-2.0-only OR GPL-3.0-only |
| **Project search** | Retrieval over code and documents, ranked by relevance, on this machine | Agents fall back to plain text search, which returns more files to read and no ranking. | Nothing. | MIT |

### Installed with `--pack realistic-3d`

| Companion | Gives | You lose without it | Leaves this machine | License |
| --- | --- | --- | --- | --- |
| **Blender** | Modelling, path-traced pictures, light baking, and export | No picture, light bake, or model can be produced; only the brief, the scripts, and the file checks remain. | Nothing. | GPL-3.0-or-later |
| **FFmpeg** | Recorded frames joined into a video | Frames can be recorded, but not joined into a video file. | Nothing. | GPL-3.0-or-later |

### Only you can set these up

They need your account, your database, or your decision to store session summaries. The installer
names them and what you lose, but never sets them up.

| Companion | Gives | You lose without it | Leaves this machine | License |
| --- | --- | --- | --- | --- |
| **GitHub access** | Pull requests, issues, and CI results | Pull requests, issues, and CI results cannot be read, so a release check has no CI evidence. | Requests go to GitHub under your account. | MIT |
| **DBHub** | Live schema, indexes, and query plans of a development database | Table maps come from source files only, so differences in the live schema and real query plans stay unseen. | Queries go to the database you name. | MIT |
| **Engram memory** | Decisions and handoffs recalled in later sessions | Decisions from earlier sessions are recalled only when they were written to a file in the project. | Nothing, but it stores summaries of your sessions on this machine. | MIT |

## What the installer will not do

- Use administrator rights, or install a package manager. If none is available, it prints the
  official download page.
- Change or replace a server that you configured. It tells you when your own entry has no pinned
  version or starts a program that no longer exists.
- Approve a tool for you. Your host asks for permission as it does for any other server.
- Ask for, read, or store a password, token, or connection string.

It records what it added in `~/.cache/lazy-developer/companions.json`
(`%LOCALAPPDATA%\lazy-developer` on Windows), so that `remove` can undo it.

## What the servers cost

Each server adds tool definitions to a session. Measured on 28 December 2026 with the pinned versions:

| Server | Tools | Size of the definitions |
| --- | --- | --- |
| Context7 | 2 | 6,048 characters |
| Playwright | 25 | 22,913 characters |
| Chrome DevTools | 37 | 38,233 characters |
| Serena | 24 | 33,358 characters |

Claude Code loads definitions on demand by default. A host that loads all of them at the start
spends about 100,000 characters per session. To switch one server off:

- **Claude Code:** toggle it in `/mcp`. The choice is stored per project.
- **Codex:** add this to `~/.codex/config.toml`:

  ```toml
  [plugins."skill-for-lazy-developer@skills-lazy-local".mcp_servers.serena]
  enabled = false
  ```

`companions.py` then reports the server as OFF, together with what you lose.

## If you already use one of these servers

- `companions.py` reads the configuration files of Claude Code and Codex. Connectors and plugins that
  the Claude desktop app manages are not listed there, so they can be reported as MISSING. Use `--have`
  for those.
- **Claude Code** starts your own entry and the plugin's copy side by side when their commands differ.
  Remove yours, or switch one of them off in `/mcp`.
- **Codex** uses your entry instead of the plugin's when both have the same name.

`companions.py` notes when more than one copy runs.

## If a server does not start

- Node.js and uv must be on the PATH of the application, not only of your terminal. When a version
  manager adds them in your shell profile, start the application from a terminal, or install
  Node.js system-wide.
- Playwright and Chrome DevTools need Google Chrome.
- Run `companions.py install` again. It repeats only what is missing and prints the server's error.

## Pinned versions

[`mcp.json`](mcp.json) holds the only copy of the server versions; both plugin manifests point to
it, and a test keeps the 3D pack identical. [`companions.json`](companions.json) holds the programs
and the texts above. Before raising a version, review it with `skill-security-guard`, choose a
release that is at least two weeks old, and start it once with `companions.py install`. The review
behind the current versions is in the
[adoption register](../../docs/THIRD_PARTY_ADOPTION_REGISTER.md).
