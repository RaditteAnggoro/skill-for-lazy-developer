# Native efficiency P0: changes and validation

Base revision `36d3199`. Every change applies to both Claude Code and Codex.

## Changes

| File | Change | Host coverage |
| --- | --- | --- |
| `.agents/skills/adaptive-workflow/references/tool-selection.md` | New "Execution efficiency" section: group independent calls, read large sources in steps (Java annotations, superclass, proxy wiring; a method excerpt never proves transaction correctness), wait instead of polling, Maven/Gradle output flags and reports, safe build scheduling and shell differences. Approvals are explicitly unchanged. | Shared skill; Claude Code and Codex mechanisms named for batching and waiting |
| `.agents/skills/adaptive-workflow/SKILL.md` | Two-sentence rule (group independent read-only calls; wait instead of short polls); loads `tool-selection.md` for large sources and build or test runs. | Shared skill |
| `AGENTS.snippet.md` | Same short rule, always loaded. | Codex and DSH |
| `adapters/claude/CLAUDE.snippet.md` | Same short rule in Claude Code wording. | Claude Code |
| `tests/test_tool_selection.py` | Checks the new rules, that approvals are not weakened, that snippets stay short, and that both hosts are covered. | Both |
| `tests/test_dsh_adapter.py` | The fixture copy now skips `.agents/artifacts`. 193 local, gitignored artifact files are iCloud placeholders, and copying them hung the suite. | Test hygiene |
| `CHANGELOG.md`, `docs/VALIDATION.md` | Changelog entry and a link to this evidence. | — |

Not changed: Java chunking in `scripts/context_intelligence.py` (P1 candidate), Serena
configuration, user-level Claude or Codex files, and the installed copy in `~/.claude/skills`
(it still holds the previous skill text until the user re-syncs it).

## Validation

| Check | Result |
| --- | --- |
| `python scripts/validate_skills.py` | Passed: 17 skills, UI metadata, GitHub YAML, local links |
| `python -m unittest discover -s tests -v` | Passed: 333 tests after linking these documents. The first full run hung in `test_dsh_adapter` on iCloud placeholder files; after the fixture fix it ran in about 40 s. |
| Focused: `tests.test_tool_selection`, `test_routing`, `test_handoff_shape`, `test_adaptive_voice`, `test_dsh_adapter` | Passed |
| Live routing and paired Codex evaluation | Not run: Codex usage limit until 2026-12-01 08:22 |

Requirement checks:

- Routing: routing, orchestration, and handoff tests pass unchanged.
- Simple tasks stay simple: always-loaded text grew by 34 tokens (Codex snippet) and
  28 tokens (Claude snippet); the detailed rules load only when relevant.
- Financial integrity: the Java rule defers transaction claims to
  `transaction-safe-engineering`, and build output rules forbid filtering transaction errors.
- Sensitive content: the documents hold aggregates only; raw transcript analysis stayed in a
  session scratchpad outside Git.
- Host features: host mechanisms are described as "when the host allows it"; no MCP server,
  hook, or shell-execution server was added.
