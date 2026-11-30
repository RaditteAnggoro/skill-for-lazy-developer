# Native efficiency P0: baseline and findings

Recorded 2026-11-30 at revision `36d3199` (clean working tree before edits). Hosts on this
machine: Claude Code CLI 2.1.322, Codex CLI 0.167.0. The analyzed Codex Desktop rollouts were
written by 0.166.0-alpha.6 and 0.169.0-alpha.11.1; the Claude Code transcript by 2.1.330.

Related: [changes and validation](CHANGES_AND_VALIDATION.md), [before/after results](BEFORE_AFTER_RESULTS.md), [P1 decision](P1_DECISION.md).

All numbers below are aggregates. No prompt, command text, source, or tool output is
reproduced. Raw analysis and the analyzer stayed in a session scratchpad outside Git.

## 1. Independent review, revalidated

| # | Claim | Verdict | Evidence |
| --- | --- | --- | --- |
| 1 | Python AST chunking, line-based Java chunking | **Confirmed** | `scripts/context_intelligence.py:69-83`: AST boundaries only when the name ends in `.py` (72-78); every other file, Java included, gets 26-line windows stepping by 24 (81-83). |
| 2 | Serena documented as optional | **Confirmed** | `.agents/skills/adaptive-workflow/references/tool-selection.md:15` lists Serena as one example with a native fallback; `tests/tool_selection_cases.yaml:3-20` prefers native for small tasks; `docs/SOURCES.md:43`. `.serena/` is gitignored local state. |
| 3 | No Maven/Gradle output hygiene | **Confirmed** | No `mvn`, `gradle`, `surefire`, or `--console` text anywhere under `.agents/` or in the snippets. Only the fixture README (`tests/enhancement/fixtures/enterprise-batch/README.md:6`) and CI (`.github/workflows/financial-fixtures.yml:38`) use `mvn -B -ntp`. |
| 4 | Targeted reads and native reuse already recommended | **Partly** | Present: `tool-selection.md:34-45` (targeted context), router "prefer native tools or existing project automation", snippet "reuse project commands". Missing: grouping independent tool calls (only phase-level parallelism in `phase-orchestration.md` and `delegation-policy.md`), waiting on long commands, and a stepwise Java read procedure. |
| 5 | Usable telemetry and benchmark infrastructure | **Confirmed, with a gap** | `scripts/run_context_intelligence_benchmark.py:77-108` already captures `usage`, tool calls, and seconds from `codex exec --json`; `run_routing_evals.py` and `run_enhancement_benchmark.py` run isolated Codex trials. Nothing parses the hosts' persistent transcripts. |

## 2. Transcript formats and scope

| Host | Format observed | Usable fields |
| --- | --- | --- |
| Codex Desktop | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`; first line `session_meta` with `cwd` | `token_usage_record.usage` per model request (input, cached, output, reasoning); `custom_tool_call` `exec` (code mode); `item_completed` `CommandExecution` with `parsed_cmd`, output, duration, exit code; `FileChange`; `task_complete.duration_ms` |
| Claude Code | `~/.claude/projects/<project-slug>/<session>.jsonl` | `assistant.message.usage` per `requestId` (cache read/creation), `tool_use` / `tool_result` blocks |

Scope was this repository only. Codex files were selected by reading **only the header line**;
4 of 8 local rollouts matched and the other 4 bodies were never parsed. The 4 matching rollouts are one main session and three subagent threads (corrected 2026-11-30 with `scripts/measure_agent_usage.py`, which reproduces these totals). The only Claude Code
transcript for this project is the session that ran the analysis, measured part-way through.
Schemas were checked by counting event types first, not assumed.

## 3. Observed baseline

| Metric | Codex (1 session + 3 subagent threads) | Claude Code (1 session, partial) |
| --- | --- | --- |
| User turns / model requests | 33 / 1,078 | 15 / 103 |
| Tool calls | 1,212 `exec`, 35 other function calls, 57 MCP | 83 Bash, 7 Write, 2 Edit, 2 Read, 13 other |
| Shell commands run | 788 | 83 |
| Input tokens (cached share) | 255.0 M (98.5% cached) | 18.0 M incl. 17.6 M cache read, 0.46 M cache write |
| Output tokens | 0.56 M (0.17 M reasoning) | 0.09 M |
| Turn time / command time | 7.3 h / 4.2 h | not aggregated |
| Command output bytes | 3.03 MB: read 1.32 MB, build/test 0.65 MB, git 0.60 MB, search 0.31 MB | 0.20 MB |
| Command failures (non-zero exit) | 64 of 788; 1 immediate identical retry | 3 |
| Read operations | 258 (73 whole-file, 185 ranged); 121 distinct files | 15 via shell, 2 via Read |

Codex request structure: 1,247 tool calls split into 492 command-only, 320 **poll-only**
(`write_stdin` with no other work), 248 patch, 56 MCP/web, and 131 mixed. 208 `exec`
calls already ran 2–3 commands each.

## 4. Top sources of overhead

1. **Polling long commands (largest, measured).** 320 poll-only requests in 193 runs, up to
   39 in a row. The median wait window was 1,000 ms for both starting and polling. The 274
   requests attributable to polls consumed 69.0 M input tokens (27% of all input; 68.5 M
   cached), 0.57 M uncached input, and 55 k output tokens.
2. **Read output volume.** 1.32 MB of read output. Rereads by path looked large (105), but
   only **10** were the same command on an unchanged file (108 KB); the rest read new ranges.
   One read hit 65,536 bytes, which looks like the host output cap.
3. **Build, test, and evaluation output.** 0.65 MB over 264 runs: evaluation/benchmark scripts
   294 KB (97 runs), `unittest -v` 122 KB (30 runs, max 37 KB), plain `unittest` 95 KB (65).
   Maven (8 runs, 16 KB) and Gradle (5 runs, 6 KB) were small here, and 7 of 8 Maven runs
   already used `-B -ntp`.
4. **Git output.** 188 git commands, 596 KB. Much of this is deliberate diff review required by
   the Git policy, so it is not treated as waste.

Most reread files (Codex, by path): `integrations/codex/memory_runtime.py` 14,
files outside the repository 10, `.agents/skills/adaptive-workflow/SKILL.md` 7,
`scripts/validate_phase_plan.py` 6, `README.md` 6, `scripts/package_skill_pack.py` 6.

## 5. Inferred opportunities (not measured savings)

- **Batching:** of 1,206 consecutive single-call pairs in Codex, only 14 were read-only with
  no observed dependency; 498 involved a poll and 694 a mutation, build, or unclassified call.
  Claude Code: 7 of 68 pairs. Batching headroom is small; both hosts already batch.
- **Polling:** collapsing each poll run into one sized wait would remove about 127 requests
  (about 12% of Codex requests); removing polls entirely is the upper bound (320).
- **Rereads:** at most 10 exact rereads (108 KB) were avoidable.

Dependency detection is a heuristic (an argument that first appeared in the previous output
counts as dependent). Pairs are inferred opportunities, not proven-safe batches.

## 6. Java chunking

Synthetic Spring fixtures (6 classes, 108 methods, 48 queries naming a method), comparing the
shipped line windows with a local method-aware prototype (member boundaries moved up over
annotations and Javadoc, 80-line cap, no new runtime):

| Metric | Line windows k=1 | Method-aware k=1 | Line windows k=3 | Method-aware k=3 |
| --- | --- | --- | --- | --- |
| Complete target method retrieved | 22.9% | 95.8% | 27.1% | 100% |
| Complete method when longer than 26 lines | 0% | 92.3% | 0% | 100% |
| Annotations above the method retrieved | 66.7% | 95.8% | 97.9% | 100% |
| Mean hydrated tokens per query | 459 | 695 | 1,409 | 1,459 |

The prototype also placed boundaries correctly on the three Java files in
`tests/enhancement/fixtures`. Known weak spots: multi-line signatures and multi-line
annotation arguments. Fixtures and queries are synthetic and favour exact method names.

## 7. Serena

| Host | State | Evidence |
| --- | --- | --- |
| Codex | Installed and registered; handshake operational | Serena 2.1.0 binary present; `[mcp_servers.serena]` in the user config; 10 `initial_instructions` calls completed. No symbol tool was ever called. |
| Claude Code (this app) | Installed via plugin; handshake operational | `initial_instructions` returned a session ID. Symbol retrieval not verified. |
| Project config | Configuration gap for Java | `.serena/project.yml` enables only the `python` language server. |

Blocker: verifying symbol retrieval needs `activate_project`, which can register the project
in Serena's user-level configuration, and Java needs a language server that Serena downloads.
Both are outside this P0's authorization. Smallest safe next step: the user activates the
project once and decides whether to add `java` to `language_servers` for a Java repository.

## 8. Measurement limits

- Code-mode `exec` calls that read files through JavaScript, not a shell command, are
  invisible as reads (844 `exec` calls ran no shell command).
- Codex request grouping is reconstructed from event order; Claude Code duration was not
  aggregated.
- The Claude Code sample is one partial session that includes the analysis itself.
- Four Codex sessions from one project are not representative of every workload.
