# Baseline paired evaluation (WP0.3)

Recorded 2026-12-01/02 on Codex only, at the user's request after the usage limit reset.
Claude Code was not run: its user-level skill install cannot yet be isolated from an arm,
as the execution document requires.

## Setup

- Host: `codex-cli 0.167.0`, `codex exec`, default model `gpt-6.2-sol` in both arms.
- Arms: **fixed-high** (`model_reasoning_effort="high"`, the current habit) and
  **host-default** (no effort set; the host ran the catalog default, `low`).
- Skills and `AGENTS.md` from revision `886f9e1`, before any routing change, in both arms.
- Each run: a fresh synthetic Java/Spring workspace (`tests/fixtures/model-routing/workspace.py`),
  a temporary `CODEX_HOME` with only `auth.json`, no user configuration, rules, hooks,
  plugins, apps, user skills, web search, or network. Read tasks use a read-only sandbox;
  edit tasks use a workspace-write sandbox.
- Seven tasks, three repetitions per arm, arm order alternated per task and repetition.
- Oracles: keyword groups for answers; exact text, required markup, or the fixture's own
  unit tests for edits; any edit outside the target file fails the run.

```sh
python scripts/run_model_routing_eval.py run --arm fixed-high --arm host-default --reps 3 --out rows.jsonl
python scripts/run_model_routing_eval.py summarize rows.jsonl
```

## Results

| Arm | Runs | Correct | Total tokens (sum) | Uncached input (sum) | Output (sum) | Reasoning (sum) | Median commands |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed-high | 21 | 21 | 1,866,931 | 525,978 | 17,689 | 1,335 | 8 |
| host-default (`low`) | 21 | 21 | 1,580,935 | 447,235 | 11,140 | 24 | 5 |

Per task, median total tokens and output:

| Task | Class | fixed-high total · output | host-default total · output |
| --- | --- | ---: | ---: |
| light-explain | light | 55,189 · 571 | 50,741 · 273 |
| light-typo | light | 76,494 · 606 | 75,733 · 397 |
| balanced-ui | balanced | 127,041 · 1,139 | 76,417 · 678 |
| balanced-fix | balanced | 125,519 · 775 | 101,857 · 438 |
| deep-failure | deep | 86,291 · 980 | 77,715 · 721 |
| deep-architecture | deep | 59,593 · 896 | 56,109 · 489 |
| financial-review | financial | 87,270 · 974 | 79,913 · 655 |

## Reading

- On this task set, `low` effort matched `high` on correctness (21/21 each) while using
  15% fewer total tokens, 15% less uncached input, and 37% less output. `high` also ran more
  commands per task.
- Every task was solved by both arms, so the set has no headroom: it cannot show where a
  higher tier or effort is needed. WP3.3 needs harder deep and financial tasks to test the
  risk floors.
- Three repetitions per cell; no significance test. The comparison is effort only, on one
  model.

## Incidents and corrections

- **Oracle fix.** The first `light-explain` runs scored 0/6 although the answers were right:
  the oracle wanted plain `returns 1`, and the model wrote ``returns **`1`**`` and
  `next-business-day`. Keyword oracles now ignore Markdown marks and read hyphens as spaces,
  and all six `light-explain` runs were repeated (answer text is not stored, so old runs
  could not be rescored).
- **Stream errors.** Four edit runs were first recorded as errors because the harness treated
  every `error` event as fatal. Codex also emits `error` for retried stream errors. Only
  `turn.failed` or a non-zero exit now fails a run; the four runs were repeated and passed.
- **Sleep.** The machine slept during the run; three `codex exec` processes hung for over
  an hour and were stopped. Completed rows were kept and the harness resumed the rest.
  Wall-clock seconds are therefore not compared.
