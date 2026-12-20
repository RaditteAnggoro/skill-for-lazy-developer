# Paired evaluation of tiered routing (WP3.3)

**Status 2026-12-20: in progress, no decision yet.** 41 of 81 runs are recorded; the Codex
five-hour usage limit stopped the rest. The decision rule needs three repetitions of every task,
so nothing here supports changing a default.

## Setup

- Host: `codex-cli 0.167.0`, `codex exec`, isolated as in the [baseline](BASELINE.md), with
  subagents disabled in every arm so one transcript holds all tokens.
- Arms: **fixed-high** (host default model, `high`), **host-default**, and **tiered** under the
  `standard`, `economy`, and `quality` postures. Tiered arms use the models that the
  `ld-tier-*` agents pin.
- Arms that resolve to the same model and effort for a task share one run, so a repetition takes
  27 runs instead of 50. A comparison between arms that share a run is equal by construction.
- Nine tasks: three from the baseline (two routine, one standard) and six new ones in
  `tests/fixtures/model-routing/hard.py`, for standard, senior (two), financial, migration, and
  security work. Each new task has a rules document, starting code whose visible tests pass, and
  10 to 12 hidden tests. A run is correct only when every hidden test passes and no file outside
  the allowed folder changed. Reference solutions pass every hidden test.

```sh
python scripts/run_model_routing_eval.py run --suite hard --reps 3 --workers 3 --out rows.jsonl
python scripts/run_model_routing_eval.py summarize rows.jsonl --json
```

## The reference arm moved

Codex now starts new sessions on `gpt-6.3-astra`; the WP0.3 baseline ran on `gpt-6.2-sol`. The
fixed-high and host-default arms therefore use a newer and stronger model than in the
first baseline, and the two documents cannot be compared directly.

The routing rules changed twice while the evaluation ran, both at the maintainer's request. Astra and
Sol generations before 6.3 are never used, `routine` left GPT-6 Luna, and the Codex tiers became
one effort ladder on GPT-6.3 Astra: `low`, `medium`, `high`, `xhigh`. Finished runs were regrouped
by the model and effort they really used; runs on Luna, Astra 6.2, and Sol 6.2 were set aside. A
default run that records another model or effort is rejected, in case the host default moves again.

The second change was made after seeing partial results on these same tasks. The final result
therefore describes this task set and is not independent confirmation of the new tiers.

Tokens are not prices: a token on a larger model can use more of a plan's limit.

## Observations so far

Correct runs of recorded runs, and median total tokens. GPT-6.2 Sol is no longer used and is
shown for comparison.

| Task | Astra 6.3 low | Astra 6.3 high | Astra 6.3 xhigh | Sol 6.2 medium | Sol 6.2 xhigh |
| --- | --- | --- | --- | --- | --- |
| light-explain | 3/3 · 47k | 3/3 · 50k | — | — | — |
| light-typo | 2/2 · 65k | 2/2 · 96k | — | 2/2 · 73k | — |
| balanced-fix | 2/2 · 79k | 2/2 · 98k | — | 2/2 · 117k | 2/2 · 126k |
| standard-durations | 2/2 · 94k | 2/2 · 180k | — | 2/2 · 260k | 2/2 · 173k |
| senior-money | 2/2 · 147k | 2/2 · 328k | — | 2/2 · 301k | 2/2 · 357k |
| senior-scheduler | 2/2 · 166k | 2/2 · 257k | — | 2/2 · 325k | 2/2 · 433k |
| financial-repayments | 2/2 · 149k | 2/2 · 444k | 2/2 · 752k | — | — |
| migration-contacts | 0/2 · 109k | 1/2 · 379k | 1/1 · 632k | — | — |
| security-uploads | 2/2 · 164k | 1/1 · 497k | 1/1 · 896k | — | — |

- On the three coding tasks with hidden tests, Astra at `low` was as correct as Sol and used fewer
  tokens at the median.
- `migration-contacts` is the only task that separates the efforts: `low` has not passed it yet.
- Astra at `medium`, the new `standard` setting, has not run yet.

## Corrections during the run

- `light-explain` required the answer to repeat the method name given in the question. Correct
  answers that said "It returns 1" were marked wrong. The oracle now requires the source file
  instead, all nine runs were repeated with answers stored, and all nine are correct.
- Two migration checks were stricter than the rules document and were relaxed before any run.
