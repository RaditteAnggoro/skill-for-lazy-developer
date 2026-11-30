# Native efficiency P0: before/after results

**Status: the live paired comparison is blocked, so no efficiency gain is claimed.**

## Live paired runs (blocked)

A paired harness was prepared: one synthetic multi-module Spring/Maven workspace (a 926-line
`LedgerService`, a controller → facade → service → repository chain, a Spring Batch writer,
JDBC SQL, and a captured failing `mvn test` log with a Surefire report). It defines six tasks:
small navigation, large-class investigation, multi-module tracing, Maven failure diagnosis,
batch transaction review, and SQL tracing. Each task has keyword oracles for correctness.
Arm A used the skills and snippet from `HEAD` (`36d3199`); arm B used the working tree. Both
arms used the same fixture and prompt, with alternating start order, three repetitions, and
`codex exec --ephemeral --ignore-user-config --sandbox read-only --json`.

The smoke run (one task, both arms) failed before any model work: Codex reported that the
account's usage limit was reached until 2026-12-01 08:22. No result, token count, or
correctness score exists for either arm. A Claude Code headless arm was not substituted:
the user-level skill install would expose the `HEAD` skills to both arms, and the run would
spend the user's Claude quota without a request to do so.

The harness lives outside Git and can be rerun after the limit resets. Planned analysis:
per-task paired differences in input tokens, uncached input, commands, output bytes, and
wall time, plus correctness. With three repetitions this is exploratory evidence only.

## Deterministic before/after

Instruction size, measured with the repository's token counter:

| File | Loaded | Before | After |
| --- | --- | --- | --- |
| `AGENTS.snippet.md` (Codex, DSH) | every task | 859 | 893 (+34) |
| `adapters/claude/CLAUDE.snippet.md` (Claude Code) | every task | 267 | 295 (+28) |
| `adaptive-workflow/SKILL.md` | unnamed tasks | 2,538 | 2,595 (+57) |
| `adaptive-workflow/references/tool-selection.md` | only when relevant | 1,129 | 1,834 (+705) |

A simple task pays roughly 34 (Codex) or 28 (Claude Code) extra tokens, plus 57 when the
router loads. The detailed rules cost 705 tokens and load only for large sources, builds,
tests, or provider work.

Java retrieval (offline, synthetic, prototype not shipped): complete-method retrieval at
k=1 rose from 22.9% to 95.8%, at a cost of 459 → 695 hydrated tokens per query. See
`BASELINE_AND_FINDINGS.md` §6.

## Theoretical estimates (not verified)

Derived from the baseline transcripts, assuming the new guidance is followed:

| Change | Estimated effect on the observed Codex workload |
| --- | --- |
| Wait sized to runtime instead of 1-second polls | 127 to 320 fewer model requests (12–30%) |
| Grouping independent read-only calls | at most 14 Codex and 7 Claude Code requests |
| Avoiding exact rereads | at most 10 reads, 108 KB of output |
| Maven/Gradle output flags | small here (13 runs, 22 KB total); relevant for Java projects |

These rest on heuristics and on model adherence that has not been observed. Rerun comparable
workloads before claiming any saving.

## Inconclusive or failed

- Live paired runs: blocked by the Codex usage limit (above).
- Routing regressions for the changed router text were checked by the unit tests only; the
  live routing evaluation needs the same Codex quota.
