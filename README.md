# Skills for Lazy Developer
<!-- Author: Raditte Anggoro | Provenance: RA.CODEXSKILLS.2026.10 | Metadata: docs/provenance.json -->

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Skills](https://img.shields.io/badge/skills-20-6257d5)](#skills)
[![Maintenance](https://img.shields.io/badge/maintenance-Python%203.9%2B-3776AB?logo=python&logoColor=white)](#development)

**Describe what you need. The agent selects the workflow and works within your scope.**

Skills for Lazy Developer is a portable instruction pack for coding agents. Its adaptive
router coordinates 19 workflows for implementation, debugging, browser and UI work,
architecture, documentation, data and use-case mapping, security, and transaction integrity.

![V4 workflow showing task routing, project source, memory, tools, phased execution, and a dedicated financial workflow](docs/assets/skills-workflow.svg)

[What's new in V4](#whats-new-in-v4) · [Quick start](#quick-start) · [Full quality](#2-finish-the-setup-for-full-quality) · [How routing works](#how-routing-works) · [Skills](#skills) · [Specialist roles](#specialist-roles) · [Repository layout](#repository-layout)

## What's new in V4

### Context intelligence

| Capability | How it works |
| --- | --- |
| **Targeted source retrieval** | Searches explicit paths within a project. Each excerpt carries its source path, line range, and revision fingerprint. The agent can reopen the full current file when a decision depends on omitted context. |
| **Lightweight or reusable indexing** | Uses native reads for simple tasks, an in-memory index for one-off retrieval, or a project-local SQLite index for repeated lookups. Changed files are reindexed, and lookup can fall back to lexical matching. |
| **Focused context packets** | Preserves user constraints, relevant facts, and recovery information. Optional compaction reduces routine noise while retaining access to the original evidence. |
| **Scoped session memory** | The optional Engram integration retrieves relevant project history on resume. It filters stale or expired records when revision or expiry metadata is available. Current source has priority. |
| **Adaptive native and MCP tooling** | Chooses tools by capability. Hosts with on-demand discovery can inspect the schema of the required tool from an existing, authorized connection. Native tools provide a fallback when they can supply the same evidence. |

[Context architecture](docs/context-intelligence-v4/04_PROPOSED_CONTEXT_ARCHITECTURE.md) · [Tool selection](.agents/skills/adaptive-workflow/references/tool-selection.md) · [Security boundaries](docs/context-intelligence-v4/09_SECURITY_LICENSE_REVIEW.md)

### Works in every project

| Addition | What it does |
| --- | --- |
| **Plugins for both hosts** | One install makes the skills available in every project. The Claude Code plugin also carries the specialist and tier agents. |
| **Local project search** | Ranks whole functions, methods, classes, and Markdown sections from a plain description. It needs no setup, network, or embeddings, and respects Git ignore rules. |
| **Doctor** | A read-only check that finds missing, outdated, or duplicate copies and names a fix for each. |

On 12 held-out queries over two public Python libraries, project search placed the right file
in its top three 11 times and the right definition 10 times (fixed 60-line windows: 9 and 6).
It matches words, not meaning, and its effect on agent token use has not been measured.
[Scan of 40 repositories and results](docs/upstream-benchmark/12_TOP_AND_TRENDING_SCAN.md)

### Documentation, data model, and safeguards

| Addition | What it does |
| --- | --- |
| **Source-checked docs** | Writes or updates documentation with each command, path, option, and number traced to source. A checker reports broken links, missing paths, undefined make targets and package scripts, and flags the code no longer has. |
| **Data model map** | Draws an ER diagram from migrations, model mappings, and SQL joins. Every relation carries its evidence, and a relation without a foreign key is drawn differently. |
| **Use-case map** | Lists what a system does from its HTTP routes, jobs, listeners, and commands, with flows and the tables each use case reads or writes. |
| **Diagram check** | Reports Mermaid blocks that will not parse, with file and line, before a diagram is published. |
| **MCP and plugin review** | The security scan also reads MCP server and plugin configuration: unpinned packages, secrets in files, shell launchers, broad folders, tool text that carries instructions, and auto-approval. |
| **Screenshot as design input** | UI implementation states what a picture shows and what it cannot. A comparison tool reports where the built screen differs from the picture. |
| **Destructive-command guard** | An optional Claude Code hook that asks before a recursive delete, forced push, hard reset, or table drop. It is off until installed. |

On blind fixtures, the documentation checker found all 12 checkable stale statements, the data
model extractor found 41 of 42 relations in its first run and 42 after fixes, and the command
guard missed 0 of 80 destructive commands while asking about 2 of 200 harmless ones in its first
run. Document and glossary search (`--docs`, `--glossary`) showed no gain and stays opt-in.
Agent trials were single runs on Claude Code.
[What was measured and what was not](docs/ROADMAP_EVIDENCE.md)

The guard is installed only on request and removed the same way:

```sh
python3 scripts/install_claude_adapter.py install-guard
python3 scripts/install_claude_adapter.py check-guard
python3 scripts/install_claude_adapter.py uninstall-guard
```

### Finishes the work at a lower price

| Change | What it does |
| --- | --- |
| **Fewer early stops** | Failing tests, conflicts, and unknown causes count as work. Only a decision that is yours, missing access, or a risk of harm pauses a step, and the other steps continue. |
| **Fewer repeated questions** | The agent decides reversible and delegated details itself and asks once about the rest. |
| **Lower-priced models first** | Light work runs on GPT-6 Luna or Haiku 5.5 and everyday work on GPT-6.2 Sol or Sonnet 5.6. Astra and Opus start at complex work. Floors for financial and security work are unchanged. |

In nine live Codex runs on one synthetic project, the new rules removed the repeated question. Finishing
a long investigation depended on the model: GPT-6.2 Sol did, GPT-6.1 Terra did not. The effect on total
usage has not been measured.
[Rules](#one-shot-coding) · [Model table](#adaptive-model-routing) · [Trial results](docs/VALIDATION.md#working-past-blockers-2027-01-02)

### Native execution efficiency

Claude Code and Codex get the same guidance for doing less redundant work. Tool approvals
stay unchanged.

| Practice | What the agent does |
| --- | --- |
| **Fewer round-trips** | Sends independent read-only tool calls together. A call that needs an earlier result stays sequential. |
| **Waits instead of polls** | Uses a timeout or background completion (Claude Code) or a wait window sized to the command (Codex) instead of one-second polls. In the measured Codex sessions, polls were 30% of model requests. |
| **Stepwise source reads** | Finds the file or symbol, then reads the line range, then expands as needed. For Java, this includes annotations, the superclass, and proxy wiring. |
| **Readable builds** | Uses project wrappers, `mvn -B -ntp`, and Gradle `--console=plain`. Failures are read from test reports, and errors are never filtered out. |

The live before/after comparison has not run yet, so no saving is claimed.
[Baseline and findings](docs/native-efficiency-p0/BASELINE_AND_FINDINGS.md) · [P1 decision](docs/native-efficiency-p0/P1_DECISION.md)

### Adaptive model routing

Lazy Developer assigns a model and a reasoning effort to each piece of work, so a task finishes
correctly without paying for more capability than it needs. Claude Code and Codex share one
English vocabulary, reported as `tier · effort`:

| Tier | Typical work | Codex | Claude Code |
| --- | --- | --- | --- |
| `routine` | Parse, format, extract, documentation, small edits, simple logs | GPT-6 Luna · Medium | Haiku 5.5 · Medium |
| `visual` | Screenshots, browser checks | GPT-6.1 Terra · Medium | Sonnet 5.6 · Medium |
| `standard` | Everyday coding, tests, feature work | GPT-6.2 Sol · Medium | Sonnet 5.6 · Medium |
| `senior` | Complex or cross-module work, debugging | GPT-6.3 Astra · High | Opus 5.6 · High |
| `architect` | Architecture, security, financial logic | GPT-6.3 Astra · High | Opus 5.6 · XHigh |
| `critical` | Incidents, complex migrations, unresolved failures | GPT-6.3 Astra · XHigh | Opus 5.6 · XHigh |

**How a tier is assigned.** The router picks the tier from the workflow, phase, scope, and
risk, then delegates to an `ld-tier-<tier>` agent whose definition pins the model and effort:

| Host | Assignment | Verified behavior |
| --- | --- | --- |
| **Codex** | Spawn with `agent_type` `ld-tier-<tier>`; the TOML wrapper sets `model` and `model_reasoning_effort` | The child runs with the wrapper's model and effort, from the project or `~/.codex/agents`. A spawn without a tier agent inherits the session; hooks cannot override it. |
| **Claude Code** | Use the `ld-tier-<tier>` subagent, or pass `model` and `effort` on the Agent call; an optional hook fills both for an unnamed general-purpose delegation | The subagent runs with the model and effort in its agent file. |

- **Postures** `economy`, `standard` (default), and `quality` move the starting tier. Ask in
  any language, such as "pakai mode hemat".
- **Risk floors** keep financial, security, data-integrity, and migration work at
  the `architect` tier: `xhigh` on Claude Code and `high` on Codex. Posture never lowers a floor.
  If your main session runs well below the floor, such as Codex at `low`, the router recommends
  a stronger setting.
- **Escalation** climbs one tier per trigger (two refuted hypotheses, or the same test failing
  after two fixes), at most three times per task, then stops and reports. `escalate` tells a
  reasoning failure from an environment blocker (usage limit, credential, permission,
  dependency, service), which never raises the tier.
- **Blockers** pause only the step that needs them; see [one-shot coding](#one-shot-coding). The agent
  never bypasses a permission, credential, sandbox, or failing test.
- **Codex models:** light and everyday work runs on lower-priced models, and Astra starts at `senior`.
  List prices per million input and output tokens: GPT-6 Luna $0.10 and $0.50, GPT-6.2 Sol $2 and $10,
  GPT-6.3 Astra $8 and $40. Astra before 6.3 and Sol before 6.2 are never chosen. If a tier's model is
  unavailable, the tier inherits the session's model.
- **Ask first:** `max`, `ultra`, and Fable 5.2 (Claude usage credits) are used only after you agree.
- **Availability** is checked at most once a day in one cache shared by every project. It
  respects your plan, so you can declare "no Fable". It never edits Claude Code or Codex
  settings, and the main session gets a recommendation, never a switch.
- **Shadow mode (opt-in):** `routing_shadow.py enable` records what the router would choose next
  to what ran, without switching anything; `report --markdown` summarizes agreement.

#### What has been tested

In short: both hosts apply the tiers correctly, and the tiers solved every task in the 81-run
evaluation. An overall token saving has not been shown, so none is claimed.

| Question | Tested on | Result |
| --- | --- | --- |
| Do both hosts apply a tier's model and effort? | Codex and Claude Code | Yes, through the tier agents. [Host checks](docs/adaptive-model-routing/STAGE0_EVIDENCE.md) |
| Does the router pick the expected tier? | One trial per case | In 8 of 10 cases. [Validation](docs/VALIDATION.md#model-routing-tiers-live-wp13) |
| Do simple tasks need `high` effort? | Codex, 42 runs, on an older model | No. `low` was correct as often and used 15% fewer tokens. [Baseline](docs/adaptive-model-routing/BASELINE.md) |
| Do the tiers save tokens on harder tasks? | Codex, 81 runs | Not clearly. Every run was correct at every effort. After the Codex risk floor was lowered to `high`, the same data shows 3% fewer tokens than always using `high`, which misses the adoption rule. [Evaluation](docs/adaptive-model-routing/EVALUATION.md#result) |
| Is `high` enough for financial, security, and migration work on Codex? | Codex, 24 runs on three synthetic tasks | On these tasks, yes. `high` was correct in 15 of 15 runs, so the floor stays there. `low` was correct in 8 of 9, and the ninth left an access bug. `xhigh` was not run. [Risk suite](docs/adaptive-model-routing/EVALUATION.md#risk-suite-for-the-codex-floor-wp34) |
| Do the tiers save tokens on Claude Code or in real projects? | Not tested | [Shadow mode](docs/adaptive-model-routing/SHADOW.md) can collect this from your own work |

The tier table follows published prices and effort guidance and the maintainer's choices. The
evaluations above ran before `routine` and `standard` moved to GPT-6 Luna and GPT-6.2 Sol, so they do
not cover that change. Codex models were last checked against its catalog on 2027-01-02;
`model_catalog.py drift` reports when a newer one appears.

#### Use the tiers in every project

The Claude Code plugin already includes the tier agents. For Codex, or for a Claude Code setup
with copied skills, copy them to the user level. Repeat this after an update, because each file
pins a model:

```sh
cp .codex/agents/ld-tier-*.toml ~/.codex/agents/
cp .claude/agents/ld-tier-*.md ~/.claude/agents/
```

#### Commands

Choose a tier for a task, then see which model it means on your host:

```sh
python3 .agents/skills/adaptive-workflow/scripts/model_routing.py choose --workflow lean-senior-engineering --multi-module --host codex
python3 .agents/skills/adaptive-workflow/scripts/model_catalog.py resolve --host claude --tier senior --display
```

Decide whether a failure calls for a higher tier:

```sh
python3 .agents/skills/adaptive-workflow/scripts/model_routing.py escalate --log failing-output.txt --refuted 2
```

Repeat the evaluation on harder tasks, or use `--suite risk` for the financial, security, and
migration tasks. It uses your Codex plan's limits, and running the same command again continues
where it stopped:

```sh
python scripts/run_model_routing_eval.py run --suite hard --reps 3 --out rows.jsonl
python scripts/run_model_routing_eval.py summarize rows.jsonl
```

[Plan](docs/ADAPTIVE_MODEL_ROUTING_PLAN.md) · [Execution and status](docs/ADAPTIVE_MODEL_ROUTING_EXECUTION.md) · [Routing reference](.agents/skills/adaptive-workflow/references/model-routing.md)

### Enterprise financial engineering

The router loads `transaction-safe-engineering` when a task involves financial or
transaction integrity. The workflow reviews where ownership, idempotency, transaction
boundaries, and ledger invariants must hold across a retry or interruption.

| Area | What the workflow covers |
| --- | --- |
| **Spring Batch and Java** | Chunk boundaries, transaction managers, checkpoints, restartability, and source-anchored review of batch and monetary code. |
| **Staging and posting** | Stable event keys, ownership and lease fencing, safe replay, and keeping posting and completion state consistent. |
| **Ledger and reconciliation** | Duplicate repayments, balanced entries, mismatched payloads, reconciliation, recovery, and audit trails. |
| **PostgreSQL and Oracle** | Dialect-specific SQL guidance for claiming and posting, query-plan review, migration safety, and rollback. |

[Spring Batch guide](.agents/skills/transaction-safe-engineering/references/spring-batch-safety.md) · [Staging and posting](docs/enterprise-financial-engineering/STAGING_POSTING_ARCHITECTURE.md) · [Ledger invariants](docs/enterprise-financial-engineering/LEDGER_AND_IDEMPOTENCY_INVARIANTS.md) · [Database comparison](docs/enterprise-financial-engineering/POSTGRESQL_ORACLE_COMPARISON.md)

## At a glance

- **20 skills** load by task and phase, with focused references when needed.
- **Six model tiers** assign a model and effort to delegated work on Claude Code and Codex.
- **Four optional read-only specialist roles** support bounded exploration and review.
- **Optional project memory** through host-specific Engram adapters.
- **Claude Code and Codex plugins** for use in every project.
- **Companion tools installed by default:** four pinned MCP servers, three programs, and built-in
  search. Without them the skills run below their full quality.
- **One separate pack** for [realistic 3D](packs/realistic-3d/README.md).
- **Portable installation** with a read-only preview, verified manifest, backup, and rollback.

## Quick start

### 1. Install the plugin for every project

**Claude Code** (skills, agents, and MCP servers):

```sh
claude plugin marketplace add RaditteAnggoro/skill-for-lazy-developer
claude plugin install lazy-developer@lazy-developer
```

**Codex** (skills and MCP servers):

```sh
codex plugin marketplace add RaditteAnggoro/skill-for-lazy-developer
codex plugin add skill-for-lazy-developer@skills-lazy-local
```

Codex plugins do not include the tier agents or the rules that must apply in every session. From a
[clone](#get-the-repository), add both, then open a new session:

```sh
mkdir -p ~/.codex/agents
cp .codex/agents/ld-tier-*.toml ~/.codex/agents/
cat adapters/codex/AGENTS.global.md >> ~/.codex/AGENTS.md
```

Append the rules only once. [Backup and undo](adapters/codex/README.md#global-working-rules)

Use either the plugin or copied skills on a host, not both, or every skill loads twice. No hook is installed.

### 2. Finish the setup for full quality

The skills are instructions; these tools give the agent its evidence. The plugin starts the four
MCP servers by itself. A plugin cannot install programs, so run the setup once:

- **Claude Code:** `/lazy-developer:setup`
- **Codex:** start the plugin's setup after the installation
- **From a clone**, for either host:

  ```sh
  python3 adapters/companions/companions.py install
  ```

The setup shows its plan, installs what is missing, and starts each tool once to prove that it
works. It then prints your quality level: FULL when everything below is ready, otherwise REDUCED.

> **Without these tools you do not get the full quality of the skills.** They still run, but they
> use a weaker method and report what they could not check.

| Companion | Type | You lose without it |
| --- | --- | --- |
| **Context7** | MCP server | Answers about library versions and options rely on what the model remembers, so a renamed or removed option is easier to miss. |
| **Playwright** | MCP server | Pages are not opened or clicked through, so responsive, keyboard, and state checks stay unverified unless the project has its own browser tests. |
| **Chrome DevTools** | MCP server | Console errors, failed requests, and performance traces must be collected by hand, so the cause of a browser fault is more often a guess. |
| **Serena** | MCP server | Callers and implementations come from text search, which misses some of them in large or strongly typed projects. |
| **ast-grep** | Program | Repeated code patterns are searched as text, so a large rename or rewrite needs more checking by hand. |
| **Mermaid CLI** | Program | Diagrams are checked for common mistakes only; one that passes can still fail to draw. |
| **pdftotext (Poppler)** | Program | PDF files are skipped by the documentation search, so requirements that exist only in a PDF are not found. |
| **Project search** | Built in | Agents fall back to plain text search, which returns more files to read and no ranking. |

The level counts available tools; the gain per tool has not been measured. GitHub access, a
development database, and session memory also add evidence, but need your own account or decision.
Versions are pinned, tools still ask for permission, and every server can be switched off on its
own. Context7 sends library names and the question text to its service.
[What gets installed, what leaves your machine, and how to undo it](adapters/companions/README.md)

### 3. Update and check

Update the plugin to the current revision:

```sh
# Claude Code
claude plugin marketplace update lazy-developer
claude plugin update lazy-developer@lazy-developer

# Codex
codex plugin marketplace upgrade skills-lazy-local
```

Copy the [tier agents](#use-the-tiers-in-every-project) again after an update, because each one pins a
model. Then open a new session. From a clone, check your quality level and what each host loads, or search
any project:

```sh
python3 adapters/companions/companions.py
python3 .agents/skills/adaptive-workflow/scripts/doctor.py --project /path/to/your-project
python3 .agents/skills/adaptive-workflow/scripts/project_search.py "retry after timeout" --root /path/to/your-project
```

To add the skills to a single project instead, continue below.

### Get the repository

```sh
git clone https://github.com/RaditteAnggoro/skill-for-lazy-developer.git
cd skill-for-lazy-developer
```

You can also use the source ZIP.

### Install preview

Preview what would be imported, conflicts, your quality level, and what each missing companion
tool costs you. Add the flags for specialist roles, project memory, or browser fixtures.

```sh
python scripts/agent_setup_preview.py --target /path/to/your-project
python scripts/agent_setup_preview.py --target /path/to/your-project --with-roles --with-memory --with-ui
```

The preview changes nothing. [Setup preview guide](docs/SETUP_PREVIEW.md)

### Import the skills

```sh
python scripts/package_skill_pack.py export --output dist/skill-pack.zip
python scripts/package_skill_pack.py verify dist/skill-pack.zip
python scripts/package_skill_pack.py import dist/skill-pack.zip --target /path/to/your-project
```

After reviewing the plan, apply the import. The importer backs up files it replaces, then installs
the [companion tools](#2-finish-the-setup-for-full-quality). Add `--without-companions` to leave
them out; the importer then lists what you lose.

```sh
python scripts/package_skill_pack.py import dist/skill-pack.zip --target /path/to/your-project --apply
```

Merge the applicable [consuming instructions](AGENTS.snippet.md) into your project's
instructions. Then describe the task in your own words.

> The checkout page goes blank after refresh. Find the cause and fix it.

> Trace duplicate repayment handling from batch ingestion to ledger reconciliation.

[Example prompts](docs/TRY-IT.md) · [Portable pack and rollback](docs/PORTABLE_PACK.md)

## How routing works

The adaptive router reads the requested outcome and scope. Each phase has one primary
skill and up to two supporting skills. Larger changes can declare phase dependencies
and carry a trace of the skills and evidence used. For example, a UI phase starts once
its backend contract is ready. Phase receipts can preserve the result and relevant
evidence for a later session. Reusable lessons become local proposals for review
before they change an active skill. [Phase receipts](.agents/skills/research-plan-implement/references/phase-receipts.md) · [Learning policy](.agents/skills/adaptive-workflow/references/learning-proposal-policy.md)

```mermaid
flowchart LR
    A["Describe the outcome"] --> B["Select skills and scope"]
    B --> C["Gather current source and relevant context"]
    C --> D["Work through the authorized phases"]
    D --> E["Report the result and supporting evidence"]
```

### One-shot coding

Once the outcome and authorization are clear, the agent plans, implements, verifies,
and reports in one pass. It does not ask for approval between routine steps. It asks
when a missing decision or permission materially changes what can be done safely.

A blocker does not end the task. Only three things count as one: a decision or permission that only you
can give, access the agent does not have, and a risk of harm. Failing tests, conflicts, and unknown
causes are work to do. The agent pauses only the steps that a blocker affects, asks once, and finishes
the rest. It decides reversible or delegated details itself and does not ask you to confirm them again.
A progress report or a handoff file is not a finish while a requested item can still move.
[Blocker rules](.agents/skills/adaptive-workflow/references/blockers.md)

**Codex:** some versions list skills by name only, so Codex may never open these rules. Copy
[`AGENTS.global.md`](adapters/codex/AGENTS.global.md) into `~/.codex/AGENTS.md` to apply them in every
project, then start a new session. For very long work, start a fresh session from the handoff, because a
large context uses more of your limit. The model matters, too: in a
[small trial](docs/VALIDATION.md#working-past-blockers-2027-01-02), GPT-6.2 Sol finished a long
investigation that GPT-6.1 Terra left open under every version of the rules.

### Publishing changes

Before a commit, the agent reviews the staged files and diff. Before a push, it
reviews the outgoing commits. Logs, caches, temporary outputs, junk, and unrelated
files stay out of both. The handoff tells you what was excluded or why a Git action
was held. [Git workflow policy](.agents/skills/adaptive-workflow/SKILL.md#keep-git-changes-focused)

## Skills

| Workflow | Use it for |
| --- | --- |
| [Adaptive workflow](.agents/skills/adaptive-workflow/SKILL.md) | Select and sequence the right skills |
| [Lean senior engineering](.agents/skills/lean-senior-engineering/SKILL.md) | Implement, refactor, or review a focused change |
| [Systematic debugging](.agents/skills/systematic-debugging/SKILL.md) | Diagnose an unexplained failure and identify its cause |
| [Verification before completion](.agents/skills/verification-before-completion/SKILL.md) | Confirm the outcome and report its evidence |
| [Research, plan, and implement](.agents/skills/research-plan-implement/SKILL.md) | Coordinate work across modules or sessions |
| [Feature discovery](.agents/skills/feature-discovery/SKILL.md) | Resolve meaningful product choices and scope |
| [Architecture map](.agents/skills/architecture-map/SKILL.md) | Trace source relationships, data flow, or change impact |
| [Data model map](.agents/skills/data-model-map/SKILL.md) | Draw an ER diagram with evidence for every relation |
| [Use-case map](.agents/skills/use-case-map/SKILL.md) | List use cases, flows, and table usage from entry points |
| [Source-checked docs](.agents/skills/source-checked-docs/SKILL.md) | Write or update documentation traced to source |
| [Release readiness](.agents/skills/release-readiness/SKILL.md) | Assess rollout, compatibility, and rollback |
| [Browser journeys](.agents/skills/browser-journey-testing/SKILL.md) | Exercise real user flows across screens and states |
| [Browser diagnostics](.agents/skills/browser-diagnostics/SKILL.md) | Investigate rendering, console, DOM, and network issues |
| [UI design intelligence](.agents/skills/ui-design-intelligence/SKILL.md) | Define hierarchy, design tokens, and enterprise data UX |
| [UI implementation](.agents/skills/ui-implementation/SKILL.md) | Build responsive states and accessible interactions |
| [UI quality verification](.agents/skills/ui-quality-verification/SKILL.md) | Review visual, responsive, and keyboard behavior |
| [Domain modeling](.agents/skills/domain-modeling/SKILL.md) | Clarify terms, states, events, and invariants |
| [Specification to code](.agents/skills/spec-to-code-verification/SKILL.md) | Trace requirements to implementation evidence |
| [Skill security guard](.agents/skills/skill-security-guard/SKILL.md) | Review third-party skills, plugins, and MCP servers before adoption |
| [Transaction-safe engineering](.agents/skills/transaction-safe-engineering/SKILL.md) | Protect money movement, ledger updates, and batch replay |

**Realistic 3D** is a separate pack with three more skills for lifelike pictures, videos, maquettes,
web scenes, and small games. Its guides name the technique, the values, and the check for each result,
and its scripts build an example house with them. It is not part of the router.
[Install and use it](packs/realistic-3d/README.md)

## Specialist roles

One agent owns the task by default. When the host supports bounded, read-only delegation,
the agent can use one of four provider-neutral role contracts to gather independent
evidence. Otherwise, the main agent performs that work.

| Role | Focus |
| --- | --- |
| [Codebase explorer](.agents/roles/ld-codebase-explorer.yaml) | Call paths, source anchors, and bounded impact |
| [Independent evidence reviewer](.agents/roles/ld-independent-test-reviewer.yaml) | Evidence coverage and supported conclusions |
| [Financial integrity reviewer](.agents/roles/ld-financial-integrity-reviewer.yaml) | Transaction boundaries, invariants, and recovery paths |
| [Workflow and tool evaluator](.agents/roles/ld-workflow-tool-evaluator.yaml) | Whether a workflow or tool improves the task outcome |

The six `ld-tier-<tier>` agents are different: they are general delegates that do the work
at a fixed model and effort (see [adaptive model routing](#adaptive-model-routing)),
so they keep the host's normal tools.

To include role contracts, pass `--with-roles` when exporting and importing the portable
pack. Hosts expose their own permissions and role controls. [Role architecture](docs/AGENT_ROLE_ARCHITECTURE.md)

## Install in another agent

| Host | Skill discovery and project instructions | Optional capabilities |
| --- | --- | --- |
| **Codex** | `.agents/skills/` and `AGENTS.md` | TOML role and `ld-tier-*` wrappers (project or `~/.codex/agents`) and lifecycle hooks |
| **Claude Code** | Host skill or plugin path and `CLAUDE.md` | Markdown role and `ld-tier-*` agents (project or `~/.claude/agents`), lifecycle hooks, and the optional routing hook |
| **DeepSeek Harness** | Project skills and instructions | DSH profile and memory bundle |
| **Plain repository** | Read the relevant `SKILL.md` files | Native tools from the agent you use |

The importer writes `AGENTS.snippet.md` for you to merge into your project instructions.
Memory setup is host-specific. Credentials, browser profiles, and local memory
databases are excluded from import. [Host adapters](docs/ADAPTERS.md)

## Repository layout

| Path | What it contains |
| --- | --- |
| [`.agents/skills/`](.agents/skills/) | Portable workflows and focused references |
| [`.agents/roles/`](.agents/roles/) | Optional read-only contracts and host wrapper definitions |
| [`.claude/agents/`](.claude/agents/) and [`.codex/agents/`](.codex/agents/) | Generated role wrappers and `ld-tier-*` agents |
| [`adapters/`](adapters/) and [`integrations/`](integrations/) | Host setup and optional memory runtimes |
| [`adapters/companions/`](adapters/companions/) | Pinned MCP servers, their catalogue, and the installer for full quality |
| [`packs/`](packs/) | Separate skill packs, installed on their own |
| [`scripts/`](scripts/) | Setup preview, packager, scoped source index, financial source analysis, agent usage measurement, the security scan, and the routing, search, trigger, documentation, data-model, and command-guard evaluations |
| [`docs/`](docs/) | Context architecture, financial guides, source attribution, and host documentation |

## Development

Maintaining this repository requires Python 3.9+ and the development dependencies.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

On Windows, use `.venv\Scripts\python.exe`. See the [contribution guide](CONTRIBUTING.md)
for maintainer commands, the [changelog](CHANGELOG.md) for repository changes, the
[roadmap](docs/ROADMAP.md) for proposed work, and [publishing](docs/PUBLISHING.md) for source
archives and releases.

## Voice

The companion can sound like a sharp friend in a casual Threads conversation. It uses
slang naturally, matches the user's register, and does not pretend to be human. In
casual Indonesian it talks with `gua`/`lo` and never mixes pronoun registers in one
reply. On financial, security, or data-integrity decisions, it communicates precisely.

Final answers list the result, evidence, and what was excluded, with anything waiting on
you as the last line. A phase table appears only when the work ran two or more phases.
A short `lanjut`, `gas`, or `next` resumes the recorded next phase from an active
`handoff.md`. Claude Code users can use the shorter
[`CLAUDE.snippet.md`](adapters/claude/CLAUDE.snippet.md).
[Voice examples](.agents/skills/adaptive-workflow/references/voice-and-humanizer.md)

## License

[MIT](LICENSE), copyright 2026 Raditte Anggoro and contributors.
[Project notice](NOTICE.md) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Sources and credits](docs/SOURCES.md)
