# Paired evaluation of tiered routing (WP3.3)

**Status 2026-12-20: in progress, no decision yet.** 28 of 90 runs are recorded; the Codex
five-hour usage limit stopped the rest. The decision rule needs three repetitions of every task,
so nothing here supports changing a default.

## Setup

- Host: `codex-cli 0.167.0`, `codex exec`, isolated as in the [baseline](BASELINE.md), with
  subagents disabled in every arm so one transcript holds all tokens.
- Arms: **fixed-high** (host default model, `high`), **host-default**, and **tiered** under the
  `standard`, `economy`, and `quality` postures. Tiered arms use the models that the
  `ld-tier-*` agents pin.
- Arms that resolve to the same model and effort for a task share one run, so a repetition takes
  30 runs instead of 50. A comparison between arms that share a run is equal by construction.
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

Before any `architect` run finished, two routing rules changed: Astra generations before 6.3 are
never used, and `routine` runs on `gpt-6.3-astra` at `low` instead of `gpt-6-luna`. That equals the
current host default, so `host-default` shares its runs with `tiered` on routine work and with
`economy` on standard work. Seven finished runs on Luna or Astra 6.2 were set aside. A default
run that records another model or effort is rejected, in case the host default moves again.

Tokens are not prices: a token on a larger model can use more of a plan's limit.

## Observations so far (one repetition; `light-explain` has three)

- GPT-6 Luna at `low`, the former `routine` setting, passed 8 of 11 hidden tests on
  `standard-durations` with 123,391 tokens. GPT-6.3 Astra at `low` passed all 11 with 93,560. This
  is one run each. On the small typo fix, Luna used fewer tokens (45,501 against 80,738).
- The host default (`gpt-6.3-astra` at `low`) passed 9 of 10 on `migration-contacts`.
- All settings passed both senior tasks, so those two do not separate the arms yet.
- No tiered run on financial, migration, or security work has finished.

## Corrections during the run

- `light-explain` required the answer to repeat the method name given in the question. Correct
  answers that said "It returns 1" were marked wrong. The oracle now requires the source file
  instead, all nine runs were repeated with answers stored, and all nine are correct.
- Two migration checks were stricter than the rules document and were relaxed before any run.
