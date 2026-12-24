# Roadmap items 1 to 8: what was built and what was measured

Recorded 2026-12-24 for the [roadmap](ROADMAP.md). This page states what each item's tool or
skill did on fixtures, what it missed, and what was not checked. Nothing here is a claim about
other projects.

## How the numbers were produced

- **Blind fixtures.** The fixture projects and their answer keys were written by agents that
  never saw the tools. Each tool's first run on its fixture is recorded before any fix. Numbers
  after a fix are labelled, because a fix made after seeing a fixture is no longer blind.
- **Agent trials.** One run each, on a copy outside the repository without the answer key, with
  only the skill folder and its scripts. Trials ran on Claude Code at this pack's `standard`
  tier unless stated. Codex had no usage left and was not run.
- **Scoring.** The scripts named in each section score a tool against its answer key and can be
  rerun. Agent trial output was scored against the same keys.
- One run on one fixture shows that something can work. It does not give a rate.

## 1. Source-checked documentation

Skill [`source-checked-docs`](../.agents/skills/source-checked-docs/SKILL.md), checker
`.agents/skills/source-checked-docs/scripts/check_docs.py`, scorer
`scripts/evaluate_doc_check.py`.

The fixture is a small project with 16 planted stale statements and 11 true statements that
look suspicious. Twelve of the 16 can be checked by a program: make targets, package scripts,
command flags, file paths, file links, and heading links. Four need a reader: two counts and
two defaults.

| Run | Checkable found | Missed | Wrongly reported | Statements checked |
| --- | --- | --- | --- | --- |
| First run | 12 of 12 | 0 | 1 | 73 |
| After one fix | 12 of 12 | 0 | 0 | 72 |

The wrong report was a user-agent string with a version, read as a file path.

Agent trial, asked to update the README and the `docs/` folder:

| Result | Count |
| --- | --- |
| Planted statements corrected to the planted truth | 14 of 16 |
| Reported as stale and left unedited | 2 of 16 |
| True statements wrongly edited | 0 of 11 |
| Other lines changed | 0 |

The two unedited statements are in a file outside the folders named in the request. Two of
the 14 corrections are removals, because the source has no replacement.

Limits: the checker reads Markdown only. It does not read counts, defaults, versions,
behaviour, or external links, and it runs no documented command. It checks flags and
sub-commands only for commands the project itself defines.

## 2. MCP server and plugin review

Extends [`skill-security-guard`](../.agents/skills/skill-security-guard/SKILL.md) and
`scripts/scan_skill_security.py`. Scorer `scripts/evaluate_config_review.py`.

The fixture has 22 configuration files: 13 with 34 planted risks, 9 clean.

| Run | Planted risks found | Missed | Reported in clean files |
| --- | --- | --- | --- |
| First run | 31 of 34 | 3 | 0 |
| After fixes | 34 of 34 | 0 | 0 |

All three misses were secrets written into a file. A pattern that skips placeholder values
written as upper-case variable names ignored case and so skipped real values, and a key name
ending in `KEY` was not treated as a secret name.

Limits: the scan reads JSON, JSON with comments, and TOML. It never starts a server and never
prints a secret value. Token scope, telemetry, network destinations at run time, and what a
server's code does remain questions for the reviewer. A clean scan is not a safety verdict.

## 3. Diagram check

Tool `.agents/skills/architecture-map/scripts/check_diagrams.py`, used by
[`architecture-map`](../.agents/skills/architecture-map/SKILL.md).

- The tests cover valid diagrams, one broken line per rule with its `path:line`, and a missing
  renderer, which is reported without running anything.
- On the ER diagrams generated for the four data-model fixtures: 4 diagrams, 0 errors,
  0 warnings.
- During the build the checker was compared with the Mermaid 11.16.0 parser found on the build
  machine. It accepted 39 of 40 valid diagrams of different types; the other type needs a
  parser plug-in. On 436 hand-written probes it raised no error on a diagram the parser accepts.
  Across 15,000 random mutations, 16 disagreements were left uninspected. This comparison is
  not part of the test suite.

Limits: it is a structural lint, not a parser, so a clean result does not prove that a diagram
renders. `--render` was tested with a stand-in program only; `mmdc` was not installed. Newer
diagram types and other Mermaid versions are the least covered.

## 4. Data model map

Skill [`data-model-map`](../.agents/skills/data-model-map/SKILL.md), extractor
`.agents/skills/data-model-map/scripts/extract_data_model.py`, scorer
`scripts/evaluate_model_map.py`.

Four fixture projects on four stacks: Spring with JPA and SQL migrations, Django, Node with
Prisma, and FastAPI with SQLAlchemy. The keys list 42 relations.

| Run | Exact | Missed | Extra | Evidence kinds agree |
| --- | --- | --- | --- | --- |
| First run | 41 of 42 | 1 | 10 | 36 of 41 |
| After fixes | 42 of 42 | 0 | 0 | 40 of 42 |

In the first run, 8 of the extras were the two foreign keys of an association table listed
beside or instead of its many-to-many relation, and 2 were one composite join listed per
column. The missed relation was a many-to-many through a table held in a variable. The two
remaining evidence disagreements are joins through a common table expression, which the
extractor does not attribute to the underlying table.

Agent trial on the Spring project: 11 of 11 relations, 0 invented, and the status of all 11
agreed with the key. The agent also found an extractor bug: a table renamed by a migration lost
its model and was reported as having none. It is fixed and has a test.

Limits: source text only. Dynamic table names, SQL built at run time, conditional DDL, and a
database that differs from its migration files are not seen. The live-database reference was
written from each engine's documented catalog and was not run.

## 5. Use-case map

Skill [`use-case-map`](../.agents/skills/use-case-map/SKILL.md), lister
`.agents/skills/use-case-map/scripts/list_entry_points.py`, scored by
`scripts/evaluate_model_map.py`.

The same four projects have 57 expected entry points.

| Run | Found | Found, route differs | Found under another label | Missed | Extra |
| --- | --- | --- | --- | --- | --- |
| First run | 22 | 22 | not counted | 13 | 17 |
| After fixes | 53 | 0 | 3 | 1 | 1 |

The first run did not join a route to a prefix set in another file and did not resolve Django
views. The "after" run is not blind: the lister was developed with these fixture projects
available, though not their answer keys. The three label differences are a handler named
`Class.method` instead of `method`, a queue worker classed as a job instead of a listener, and
a command named by its class. The miss and the extra are one command declared in `package.json`
that points at built output.

Agent trial on the FastAPI project:

| Result | Count |
| --- | --- |
| Entry points confirmed | 14 of 14, 0 extra |
| Use cases listed | 14 |
| Flow steps written for three use cases | 45 |
| Steps an independent reader found supported by the cited lines | 43 |
| Steps not shown by the source | 2 |
| Steps contradicted by the source | 0 |
| Rows with a wrong reads or writes cell | 0 of 14 |

The two unsupported steps are validation responses produced by the framework, which the
document itself marks as not observed. One use case of 16 steps was also re-read by the
maintainer's session against the source, with the same result.

Limits: the lister matches patterns. Routes built at run time, frameworks it does not know,
and several mount styles are not joined; its output says which. Business intent and actors are
not in code unless an authorization check shows them.

## 6. Destructive-command guard

Hook `integrations/claude/command_guard.py`, off unless installed. Scorer
`scripts/evaluate_command_guard.py`.

Limits written before the guard existed: at most 4 of 80 destructive commands missed, at most
4 of 200 harmless commands asked about, and at most 1 percent of distinct recorded commands
asked about.

| Run | Destructive missed | Harmless asked about |
| --- | --- | --- |
| First run | 0 of 80 | 2 of 200 |
| After fixes | 0 of 80 | 0 of 200 |

On the Bash commands recorded in this project's own local sessions, counted without storing
them: 1,010 calls, 794 distinct, 1 asked about (0.13 percent). That one was a hard reset inside
a throwaway repository, which matches the policy and was an unnecessary prompt.

Limits: the guard only asks; it never allows and never blocks unless set to deny. It reads the
command text, so a script file, an obfuscated command, or another tool passes unseen. It is a
second look, not a sandbox. How a host treats "ask" in a mode that skips prompts is not
documented and was not tested. Codex rejects "ask" from this kind of hook according to its
source; deny mode exists for it and was not run there.

## 7. Document and glossary retrieval

`.agents/skills/adaptive-workflow/scripts/project_search.py` gained `--docs`, `--docs-only`,
and `--glossary`. Scorer `scripts/evaluate_doc_search.py`.

Retrieval on 42 held-out queries over a fixture with code, three requirement documents, and a
glossary:

| Arm | Right code file first | In top three | Right requirement in top three |
| --- | --- | --- | --- |
| Code only | 20 | 24 | not searched |
| With glossary | 19 | 25 | not searched |
| With documents | 21 | 25 | 26 |
| With both | 19 | 24 | 22 |

The glossary gave no measurable gain. Specific terms helped and generic ones hurt. Nothing
was tuned after this run.

Agent trial with and without search: four code-location questions on a 17-file, 5,890-line
Python library, `routine` tier, one run per arm.

| Arm | Correct | Tokens, mean | Tool calls, total |
| --- | --- | --- | --- |
| Ordinary file tools | 4 of 4 | 79,268 | 9 |
| Search first | 4 of 4 | 81,235 | 9 |

Search used about 2,000 more tokens per task and saved no tool call. In two of the four tasks
its first results did not contain the answer and the agent fell back to a text search. About
78,000 of each total is fixed overhead of the host.

Conclusion: no saving is shown, so the new flags are opt-in and the router does not recommend
them. Not tested: a large repository, and questions with no distinctive word to search for.
PDF extraction was tested with a stand-in program; Word files written by Word and Windows were
not tested.

## 8. Screenshot or mockup as UI input

Extends [`ui-implementation`](../.agents/skills/ui-implementation/SKILL.md) and
[`ui-quality-verification`](../.agents/skills/ui-quality-verification/SKILL.md), with
`.agents/skills/ui-quality-verification/scripts/compare_screens.py`.

- Hosts: Claude Code reads an image given in a message or as a file. The Codex command line
  has an image option; it was not exercised here.
- Comparison without opinion: both images are divided into the same grid, and the tool reports
  the share of cells that differ, their regions, and the main colors. The tests use generated
  images and one real snapshot compared with itself.
- No agent trial from a mockup to a built screen was run.

Limits: PNG only, without 1, 2, or 4-bit palettes. A change of one pixel can be missed. The
tool cannot see behaviour, states, or anything outside the frame, and it does not judge
whether a difference matters.

## Routing cost of the three new skills

- **Router:** three rows added and five sentences shortened or removed. Its growth since the
  routing baseline went from 65 to 76 tokens, under the limit of 80.
- **Consuming-project snippet:** two rows added and other rows shortened; 638 words, limit 640.
- **Lexical trigger check** (`scripts/evaluate_skill_triggers.py`): the expected skill ranks
  first for 39 of 55 prompts and in the top three for 49. Before, with 17 skills and 49
  prompts, the figures were 32 and 43. It is a word-overlap proxy and does not predict a
  model's choice.
- **Live routing trial:** 19 requests, 6 for the new skills and 13 for their neighbours (typo
  fixes, architecture questions, domain modeling, release assessment, code review). Primary
  and supporting skills matched the expected route in 19 of 19. One agent answered all 19 in
  one context, so this is not the per-request routing evaluation, which was not rerun.
