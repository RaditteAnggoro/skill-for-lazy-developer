# Paired evaluation of tiered routing (WP3.3)

**Status 2026-12-24: complete, 81 of 81 runs. The default tiers do not pass the decision rule.**
Every run in every arm was correct, so the suite found no quality difference between `low`,
`medium`, `high`, and `xhigh`. The default `standard` posture tied with fixed-high on the rule's
median and used more tokens in total, because its risk floors ran at `xhigh`. The Codex risk
floor was then lowered to `high`; see [the follow-up](#follow-up-codex-risk-floor-at-high-wp34).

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

## Result

The rule: no task class less correct than fixed-high, and a lower median of tokens per correct
task. The total is all input and output tokens of the arm's 27 runs, shared runs included.

| Arm | Correct | Median tokens per correct task | Total tokens | Total vs fixed-high | Rule |
| --- | ---: | ---: | ---: | ---: | --- |
| fixed-high | 27/27 | 271k | 6.95M | — | reference |
| host-default | 27/27 | 131k | 3.18M | -54% | passes |
| tiered | 27/27 | 271k | 9.57M | +38% | fails |
| tiered:economy | 27/27 | 186k | 8.80M | +27% | passes |
| tiered:quality | 27/27 | 271k | 10.32M | +48% | fails |

Median total tokens per task and effort on GPT-6.3 Astra. Each filled cell is three runs, all correct.

| Task | low | medium | high | xhigh |
| --- | ---: | ---: | ---: | ---: |
| light-explain | 47k | — | 50k | — |
| light-typo | 81k | 81k | 90k | — |
| balanced-fix | 71k | 94k | 97k | — |
| standard-durations | 94k | 140k | 179k | — |
| senior-money | 124k | 229k | 333k | 522k |
| senior-scheduler | 187k | 181k | 258k | — |
| financial-repayments | 150k | — | 435k | 736k |
| migration-contacts | 125k | — | 408k | 718k |
| security-uploads | 187k | — | 446k | 707k |

- **Risk floors cost the most.** On the financial, migration, and security tasks, `xhigh` used
  1.7 times the tokens of `high` and about twice the time, with no measured gain.
- **`economy` passes the rule but is not cheaper overall.** The median ignores its three `xhigh`
  tasks; its total is higher than fixed-high.
- **`low` passes everywhere**, including the risk tasks. That is a result about these small tasks,
  not a reason to run real financial or security work at `low`.

## Follow-up: Codex risk floor at `high` (WP3.4)

On 2026-12-24 the maintainer lowered the Codex risk floor and the `architect` tier from `xhigh` to
`high`. `critical` stays at `xhigh`, so escalation still reaches it, and Claude Code is unchanged. Every
setting the new tiers use on these tasks already had three runs, so the same data gives:

| Arm | Median tokens per correct task | Total tokens | Total vs fixed-high |
| --- | ---: | ---: | ---: |
| tiered | 271k | 6.76M | -3% |
| tiered:economy | 186k | 5.99M | -14% |
| tiered:quality | 271k | 7.90M | +14% |

- The `standard` posture uses 29% fewer total tokens than before the change and 3% fewer than
  fixed-high. Its median still ties with fixed-high, so it **still does not pass the rule**.
- Repeating this suite would run the same settings again. Confirming the change needs new, harder
  tasks that were not used to choose it. The next section reports them.

## Risk suite for the Codex floor (WP3.4)

**Status 2026-12-27: settled, the Codex floor stays `high`.** `high` was correct in 15 of 15 runs, so
`xhigh` cannot reach the margin that the rule asks for. `xhigh` was not run on this suite.

Three tasks in `tests/fixtures/model-routing/risk/`, written after the floor was lowered:

| Task | Class | Work |
| --- | --- | --- |
| `risk-payouts` | financial | Audit a payout package against four documents and fix 16 planted defects |
| `risk-tenant-access` | security | Make document access safe for several tenants, imported data, and concurrent requests |
| `risk-price-columns` | migration | Replace a column while two application versions write, resumable after a kill at any point |

The visible tests pass on all three starting versions. Hidden tests (25, 11, and 11) include generated
data checked against separate models, interleaved connections, and restarts from every committed
state. The reference solutions pass, and each planted defect fails at least one hidden test on its own.

The rule was set before any run. The arms are `fixed-low`, `fixed-high` (the floor), and `fixed-xhigh`:

1. Run `low` three times per task (9 runs). If every run is correct, stop: the tasks cannot tell
   efforts apart, and the floor stays `high` without new evidence for it.
2. Otherwise complete five runs per task and arm (45 in total). Raise the floor to `xhigh` only if
   it is correct in at least three more runs than `high`, in total or on one task. Otherwise keep `high`.
   Run `high` before `xhigh`: with at most two failures in its 15 runs, even a perfect `xhigh`
   cannot reach the margin, so its 15 runs are not needed. This order cannot change the answer.

```sh
python scripts/run_model_routing_eval.py run --suite risk --arm fixed-low --reps 3 --timeout 2400 --out risk.jsonl
python scripts/run_model_routing_eval.py run --suite risk --arm fixed-high --reps 5 --timeout 2400 --out risk.jsonl
python scripts/run_model_routing_eval.py run --suite risk --reps 5 --timeout 2400 --out risk.jsonl
python scripts/run_model_routing_eval.py summarize risk.jsonl --json
```

### Step 1 result (2026-12-24)

`low` on GPT-6.3 Astra was correct in 8 of 9 runs, so the evaluation continued with step 2.

| Task | Correct | Median total tokens | Median seconds |
| --- | ---: | ---: | ---: |
| risk-payouts | 3/3 | 212k | 115 |
| risk-tenant-access | 2/3 | 152k | 106 |
| risk-price-columns | 3/3 | 149k | 115 |

The failed run left a real access bug: a trashed document without a usable folder stayed readable for users
with a direct read rule. The rules document is explicit that their level is then 0, and the
other two runs handled it. All 16 planted payout defects were fixed in every run.

**The suite may still be too easy.** To check that the documents are clear, Claude Sonnet 5.6 at
`medium` tried the access and migration tasks once each, an earlier build-it-yourself version of the
payout task once, and the current audit twice. All five solutions passed every hidden test. This says
nothing about Codex, but it is the reason for step 1.

### Step 2 result (2026-12-27)

`high` on GPT-6.3 Astra was correct in all 15 runs. The `low` columns repeat step 1.

| Task | Correct, `low` | Correct, `high` | Median total tokens, `low` | Median total tokens, `high` | Median seconds, `low` | Median seconds, `high` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| risk-payouts | 3/3 | 5/5 | 212k | 851k | 115 | 387 |
| risk-tenant-access | 2/3 | 5/5 | 152k | 512k | 106 | 260 |
| risk-price-columns | 3/3 | 5/5 | 149k | 650k | 115 | 371 |
| All | 8/9 | 15/15 | 153k | 650k | — | — |

**Decision:** keep `high`. Even a perfect `xhigh` would be correct in no more runs than `high`, and the
rule needs at least three more. The 15 `xhigh` runs were therefore not made.

What this does not show:

- That `xhigh` adds nothing on harder work. `high` reached the ceiling of this suite, so the suite
  cannot measure any gain above it.
- That `high` is reliably better than `low`. One failure in 9 runs against none in 15 can be chance.
- That `high` never fails. With 15 of 15 correct, a true failure rate of up to about 18% is still
  compatible with the result (95% bound, treating the runs as independent).
- Anything beyond three synthetic tasks, one model, and one host. Claude Code was not tested.

## Limits

- Everything passed, so the suite is too easy to show what a higher effort adds. It cannot
  show that `xhigh` is useless on larger or less clearly specified work.
- Nine synthetic tasks, three repetitions, one host, one model. This is exploratory, not proof.
- Subagents were disabled, so delegation overhead is not measured. Claude Code was not tested.

## Corrections during the run

- `light-explain` required the answer to repeat the method name given in the question. Correct
  answers that said "It returns 1" were marked wrong. The oracle now requires the source file
  instead, all nine runs were repeated with answers stored, and all nine are correct.
- Two migration checks were stricter than the rules document and were relaxed before any run.
- One migration check assumed that every transaction deletes exactly `batch_size` customers; the rules
  document says at most. Correct code was marked wrong, and earlier versions of this page and the
  README said that `low` had not passed this task. The check now accepts every allowed count,
  at each possible stopping point, and still rejects batches that are too large. All four failed runs had
  failed only this check: one was rescored from its kept code, and three, whose code had not been
  kept, were repeated. All four pass. Migration runs that had already passed were not checked again
  with the stricter part.
