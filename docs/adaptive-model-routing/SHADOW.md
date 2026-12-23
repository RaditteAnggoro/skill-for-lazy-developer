# Shadow mode (WP3.1)

Shadow mode compares the tier and effort the router would choose with the model and effort
that actually ran. It changes nothing. This page holds the report once enough real tasks are
recorded.

## Status

**Collection not started.** No real tasks are recorded yet, so no agreement figures exist.
The exit condition is at least 50 real tasks or two weeks of use, whichever comes first.

## How it works

- `routing_shadow.py enable` creates a marker in the shared Lazy Developer cache directory.
  Without it, `record` writes nothing. `disable` removes the marker and keeps the ledger.
- After each delegated task, the router runs `record` with the host, primary workflow, the
  `choose` flags it used (`--risk`, `--small`, `--phase`), and the model and effort that ran.
- Each ledger line holds the time, host, workflow name, risk flags, the recommended
  `tier · effort`, and the model, tier, and effort that ran. Unknown workflow names are stored as
  `unknown`, unknown risk words are dropped, and model names are reduced to letters, digits,
  `.`, `_`, and `-`. Prompt, file, and output text are never stored.
- The ledger rotates once at 1 MB (`shadow-ledger.1.jsonl`), like the hook ledger.

```sh
python3 .agents/skills/adaptive-workflow/scripts/routing_shadow.py enable
python3 .agents/skills/adaptive-workflow/scripts/routing_shadow.py status
python3 .agents/skills/adaptive-workflow/scripts/routing_shadow.py report --markdown
```

## Report

`report --markdown` prints the table below. Shares are of tasks whose model maps to a tier.

| Measure | Meaning |
| --- | --- |
| Tier and effort agree | What ran matched the recommendation exactly |
| Tier agrees | Same tier, possibly another effort |
| Ran below recommendation | Suspected under-tiering: check these tasks for quality problems |
| Ran above recommendation | Possible saving if quality holds at the recommended tier |
| Risk-flagged task ran below its floor | Financial, security, data-integrity, or migration work that ran below the `architect` floor (`xhigh`, or `high` on Codex) |
| Model outside the tier families | Models the policy does not know |

## Limitations

- The router records only when it follows the reference, so the ledger may miss tasks.
- Agreement is not correctness. Quality is judged in WP3.3, not here.
- Codex Desktop 0.169 spawn calls take no model or effort, so a Codex subagent's
  "ran" values are those of its role wrapper or the session, as stated in the task.
