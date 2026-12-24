# Roadmap

Status, 2026-12-24: items 1 to 8 have a first version in the repository, and
[what was measured](ROADMAP_EVIDENCE.md) is recorded for each. Item 9 is not started. This page
lists additions that would serve many projects and stacks, in the order they are worth doing.
The repository, its tests, and recorded trials describe what exists; this page describes intent
and what is still open.

The items come from the maintainer's proposals (items 4 and 5), the
[scan of 40 repositories](upstream-benchmark/12_TOP_AND_TRENDING_SCAN.md), and gaps seen while
maintaining the pack. The selection is a judgment, not the result of a user survey.

## How items are chosen

- **Many projects, many stacks.** An item must help outside one team or one language.
- **Extend before adding.** A new skill costs routing words and context in every session, so an
  existing skill is extended whenever the goal fits it.
- **Portable.** It works on Claude Code and Codex without a paid service or an always-on server.
- **Checkable.** Each item names how its result is checked. No benefit is claimed before it is
  measured.

## Overview

| # | Item | Category | Form | Stage |
| --- | --- | --- | --- | --- |
| 1 | [Source-checked documentation](#1-source-checked-documentation) | Markdown | New skill | First version built |
| 2 | [MCP server and plugin review](#2-mcp-server-and-plugin-review) | MCP | Extends `skill-security-guard` | First version built |
| 3 | [Diagram render check](#3-diagram-render-check) | Diagrams | Shared tool | Built as a lint; renderer run not verified |
| 4 | [Data model map](#4-data-model-map) | Diagrams | New skill | First version built |
| 5 | [Use-case map](#5-use-case-map) | Diagrams | New skill | First version built |
| 6 | [Destructive-command guard](#6-destructive-command-guard) | Plugin | Opt-in hook | Built for Claude Code, off by default |
| 7 | [Document and glossary retrieval](#7-document-and-glossary-retrieval) | Retrieval | Extends `project_search.py` | Built as opt-in flags; no gain shown |
| 8 | [Screenshot or mockup as UI input](#8-screenshot-or-mockup-as-ui-input) | Images | Extends `ui-implementation` | Guidance and comparison tool built; no trial |
| 9 | [More hosts](#9-more-hosts) | Reach | Adapters | Investigate |


## Order

1. **Items 1 and 2.** Broad need, small, and low risk.
2. **Items 3, 4, and 5, in that order.** Each uses the one before it.
3. **Items 6 and 7.** Their measurements can run alongside the work above. Neither ships before
   its numbers exist.
4. **Items 8 and 9.** These start with reading, not building.

## Items

### 1. Source-checked documentation

- **Need:** documentation goes stale. A README names a command, flag, path, or count that the
  code no longer has, and nobody notices until a reader follows it.
- **Scope:** write or update a README, onboarding guide, decision record, or changelog so that
  each checkable statement is traced to source. After a code change, find the statements the
  change made untrue and correct those. A small script covers what needs no model: local links,
  referenced paths, and commands named in the project's manifest files.
- **Out of scope:** reference generators a project already has, and marketing copy.
- **Done when:** on fixture projects with planted stale statements (a renamed command, a removed
  flag, a moved file, a wrong count), the numbers found, missed, and wrongly edited are recorded.
- **Result:** recorded. The checker found all 12 checkable planted statements; in one agent
  trial 14 of 16 were corrected and no true statement was edited.
  [Evidence](ROADMAP_EVIDENCE.md#1-source-checked-documentation)
- **Open:** more than one fixture, more than one run, and a trial on Codex.

### 2. MCP server and plugin review

- **Need:** `skill-security-guard` reviews third-party skills and instruction bundles. MCP
  servers and plugins carry the same risks and add their own: they run code and hold tokens.
- **Scope:** before adoption, review the configuration of a server or plugin: version pinning,
  what it can execute, token scope, telemetry and how to turn it off, network destinations, and
  tool descriptions that carry instructions. The result is a findings report. The review never
  installs or enables anything.
- **Done when:** the security scan reports planted risks in fixture configurations (an unpinned
  version, a broad token, an instruction inside a tool description) and passes clean ones.
- **Result:** recorded. First run 31 of 34 planted risks, 34 after fixes, and nothing reported
  in 9 clean files. [Evidence](ROADMAP_EVIDENCE.md#2-mcp-server-and-plugin-review)
- **Open:** YAML configuration files, and real third-party configurations.

### 3. Diagram render check

- **Need:** a generated diagram can fail to parse, and that shows only after it is published.
- **Scope:** a tool that finds Mermaid blocks in Markdown and reports those that do not parse,
  with file and line. `architecture-map` and items 4 and 5 use it.
- **Check first:** whether parsing can be checked without a new dependency. If it needs a
  renderer, the tool stays optional and says so when it cannot run.
- **Done when:** it reports planted syntax errors in fixtures, passes valid diagrams, and states
  plainly when no checker is available.
- **Result:** built without a new dependency, as a structural lint with an optional renderer
  pass. [Evidence](ROADMAP_EVIDENCE.md#3-diagram-check)
- **Open:** a run with a real `mmdc`, which was not installed.

### 4. Data model map

- **Need:** understanding a schema means reading migrations, models, and queries together.
  A relation that exists only in code, without a foreign key, does not appear in a diagram
  drawn from the database alone.
- **Scope:** build an entity-relationship diagram from three kinds of evidence: database
  constraints, model mappings in code, and joins in SQL. Each relation carries its evidence. An
  inferred relation is drawn differently, and a cardinality without evidence is marked unknown.
  The report lists the differences: a relation in code without a constraint, a table without a
  model, a relation column without an index.
- **Stacks:** start with SQL migrations and DDL, which are stack-neutral, then add common mappers
  such as Prisma, Django, SQLAlchemy, and JPA. An extraction script summarizes tables and
  relations so the model does not read every file.
- **Live database:** optional. It reads catalog metadata only, never row data, through a
  read-only development account that the user supplies. Credentials are never stored.
- **Done when:** on fixtures in at least two stacks with known relations, including relations
  without a foreign key, the share found and the number invented are recorded.
- **Result:** recorded on four stacks. First run 41 of 42 relations with 10 extra; 42 of 42 and
  none extra after fixes. [Evidence](ROADMAP_EVIDENCE.md#4-data-model-map)
- **Open:** the live-database reference has not been run against a database.

### 5. Use-case map

- **Need:** new team members and analysts ask what a system does and for whom. The code answers
  only after someone traces every entry point.
- **Scope:** list use cases from entry points: HTTP handlers, jobs, schedulers, message
  listeners, and commands. Each use case has a main flow, alternative and error flows, and the
  tables it reads or writes, with file and line. Flow diagrams come from `architecture-map`,
  which this skill reuses. What the code shows is kept apart from inferred business intent.
  Together with item 4 it produces a matrix of use cases against tables.
- **Done when:** on fixtures with known entry points and flows, the entry points found and the
  wrong steps are recorded.
- **Result:** recorded. The lister found 53 of 57 entry points after fixes (22 in its first
  run); in one agent trial 43 of 45 flow steps were supported by the cited lines and none was
  contradicted. [Evidence](ROADMAP_EVIDENCE.md#5-use-case-map)
- **Open:** frameworks and mount styles the lister does not join, and a blind rerun on new
  fixtures.

### 6. Destructive-command guard

- **Need:** a mistaken `rm -rf`, force push, or `DROP TABLE` costs more than most other mistakes
  an agent can make.
- **Scope:** an opt-in hook, for hosts that can run one before a shell command, that stops a
  short list of destructive patterns and asks. It is a second line of protection and does not
  replace the host's permission settings.
- **Evaluate first:** this is an open candidate from the
  [scan](upstream-benchmark/12_TOP_AND_TRENDING_SCAN.md#next-candidates). A guard that blocks
  ordinary commands gets switched off, so the false-block rate on real, harmless commands is
  measured against a limit set before the run.
- **Done when:** the rates for harmful and harmless commands are recorded, and the hook ships
  disabled by default.
- **Result:** recorded against limits set before the first run: 0 of 80 destructive commands
  missed and 2 of 200 harmless ones asked about, then 0 after fixes; 1 of 794 recorded commands
  asked about. It installs only on request.
  [Evidence](ROADMAP_EVIDENCE.md#6-destructive-command-guard)
- **Open:** Codex, where this kind of hook can only deny, and hosts in a mode that skips
  prompts.

### 7. Document and glossary retrieval

- **Need:** requirements often live in documents outside the code, in business terms or in
  another language than the identifiers. Matching words cannot connect the two.
- **Scope:** let `project_search.py` index text from documents the user points to, with section
  or page references, and expand a query through a project glossary that maps business terms to
  identifiers. `domain-modeling` and item 4 can supply glossary entries.
- **Measure first:** the scan left open whether the current search helps an agent: tokens and
  correctness with and without it on matched tasks. That measurement comes before any extension.
- **Done when:** held-out queries, as in the scan, show whether documents and the glossary raise
  the rate of finding the right file.
- **Result:** recorded, and it is a negative one. On 42 held-out queries the glossary gave no
  gain. In a small agent trial, search used more tokens than ordinary file tools and saved no
  tool call. The flags stay opt-in and are not recommended by the router.
  [Evidence](ROADMAP_EVIDENCE.md#7-document-and-glossary-retrieval)
- **Open:** the same measurement on a large repository, where search has the best chance to
  help. Embeddings stay [not planned](#not-planned) until that is known.

### 8. Screenshot or mockup as UI input

- **Need:** much interface work starts from a picture, not a written design.
- **Scope:** extend `ui-implementation` to start from a screenshot or mockup. It states what was
  read from the image, such as layout, spacing, colors, and text, and what an image cannot show,
  such as behavior, states, and exact tokens. `ui-quality-verification` compares the result with
  the picture.
- **Investigate:** which hosts and modes pass images to the agent, and how the comparison can be
  checked without relying on opinion.
- **Result:** both skills carry the guidance, and a comparison tool reports where two pictures
  differ without judging them. [Evidence](ROADMAP_EVIDENCE.md#8-screenshot-or-mockup-as-ui-input)
- **Open:** a trial from a mockup to a built screen, and image input on Codex.

### 9. More hosts

- **Need:** the pack reaches only people on the hosts it supports: Codex, Claude Code, DeepSeek
  Harness, and plain repository use.
- **Scope:** one adapter at a time for other coding agents, such as Cursor, Gemini CLI, and
  GitHub Copilot.
- **Investigate:** each host's current instruction and skill format, from its official
  documentation. Nothing is promised for a host until that has been read.
- **Done when:** the setup preview and import handle the host, and a session on it lists the
  skills.

## Not planned

| Idea | Reason |
| --- | --- |
| A bundled MCP server for the pack's scripts | The scripts already run from a shell on both hosts. A server would add tool definitions to every session and a process to maintain. |
| Embeddings or a vector store by default | They need a model download or a running service, and the scan rejected them as a default. They are reconsidered only if item 7 shows that matching words is not enough. |
| A skill that generates images with AI | It depends on tools that differ by host, so it is not portable. |

## What every new skill costs

Items 1, 4, and 5 are new skills; the others extend what exists. Each new skill needs the
following, and the [evidence page](ROADMAP_EVIDENCE.md#routing-cost-of-the-three-new-skills)
records what the three cost:

- A row in the router's table and in `AGENTS.snippet.md`. The snippet is at its 640-word limit,
  so other text has to shrink.
- Updated counts in the README, a pass of the trigger and collision check, and a pass of the
  security scan.
- A representative trial with its observed result and limits, as the
  [maintenance guide](../AGENTS.md) requires.

An item changes stage or order only with a recorded reason.
