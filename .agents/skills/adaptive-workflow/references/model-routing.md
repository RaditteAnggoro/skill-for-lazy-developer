# Model routing: tier and effort

Load this reference only when delegating work, when the user asks about models, effort, or
postures, or when the session's model looks clearly mismatched with the task. Ordinary work
in the current session does not need it.

## Vocabulary (English only, shared by Claude Code and Codex)

- **Tier:** `light`, `balanced`, `deep`. Families: Claude Code haiku, sonnet, opus; Codex
  luna, sol, astra. Fable and special-purpose models (such as Codex terra) are not chosen
  automatically.
- **Effort:** `low`, `medium`, `high`, `xhigh`, `max` (Codex adds `ultra`). `xhigh` only
  through escalation under the `quality` posture; `max` and `ultra` never automatically.
- **Posture:** `economy`, `standard` (default), `quality`. It shifts the starting tier and
  ceiling; it is not an effort level. Map a request in any language ("mode hemat") to the
  canonical name.
- Report a choice as `tier · effort`, for example `balanced · medium`. When naming a host model,
  use the name its model picker shows (`resolve --display`), for example `Sonnet 5.5 · Medium`
  in Claude Code or `GPT-6.2 Sol · Medium` in Codex.

The data lives in [model-tiers.json](model-tiers.json). The deterministic policy in
`scripts/model_routing.py` computes a choice:

```sh
python3 .agents/skills/adaptive-workflow/scripts/model_routing.py choose --workflow systematic-debugging --risk financial
```

## Deciding

1. Take a provisional tier from the primary workflow and phase.
2. Confirm it after a short read-only inspection; decide on code evidence, not prompt wording.
3. Apply flags: `--small` for a small, well-defined edit, `--multi-module`, `--interpret`,
   `--phase`, and `--risk` for financial,
   security, data-integrity, or migration work. Risk raises to the `deep · high` floor and
   the posture never lowers a floor.
4. If evidence for a decision is missing, stay on the current tier or ask once.

## Availability

Resolve the host model just before delegating; the shared catalog checks availability at
most once a day across projects and makes no model request:

```sh
python3 .agents/skills/adaptive-workflow/scripts/model_catalog.py resolve --host claude --tier deep
```

It prints `model · effort`, or `inherit` when the catalog is disabled, stale in format, or
ambiguous (pass `--client` when two fresh Codex catalogs disagree; snapshots older than a week
are ignored). When a host rejects a model, run
`mark-unavailable --host <host> --model <name>`; when the user says a model is not on their
plan, run `declare --host <host> --unavailable <name>`. Both hosts get a model and an effort;
`LAZY_DEV_CODEX_MODEL_MAPPING=off` makes Codex effort-only. After a refresh, run `drift`; if the
pinned Codex models changed, re-render the role wrappers.

## Using the choice

- **Delegating on Claude Code:** pass the tier's model alias and effort on the Agent call.
  An explicit user choice always wins.
- **Delegating on Codex:** name a role (`agent_type`) whose wrapper sets `model` and
  `model_reasoning_effort`; the child then runs with them. A spawn without a role inherits the
  session's model and effort, and the spawn tool takes no model or effort of its own, so state
  the intended `model · effort` and do not claim a switch.
- **Main session:** never claim to switch it. Run `model_routing.py recommend --host <claude|codex>
  --session-model <model> --session-effort <effort> --workflow <skill>` and say its suggestion in one sentence
  only when it prints one (two tiers away, `max`/`ultra` for light work, or below a risk floor).
- Delegate only self-contained work that repays its task packet and cold start. At most
  2 concurrent (the delegation policy limit) and 6 total delegations per task.
- Keep one model per conversation or subagent; switching discards the prompt cache.
- Large logs or many files need a model with enough context window.

## Shadow mode

Only when the user turned it on (`scripts/routing_shadow.py enable`): after each delegated task,
run `routing_shadow.py record --host <host> --workflow <skill> --ran-model <model> --ran-effort
<effort>` with the `choose` flags you used. It records and never switches; `report --markdown`
summarizes agreement.

## Escalation

| Condition | Action |
| --- | --- |
| Cause unknown after a bounded investigation (two hypotheses refuted) | `--escalated` once |
| The same test fails after two fix attempts | `--escalated` once |
| Financial, security, or data-integrity risk discovered | Add `--risk`; extend verification |
| Contradictory review findings | Independent deep-tier reviewer |
| Missing credential, permission, dependency, service, or usage limit | Report the blocker; never escalate |
| Task verified | Stop |

Decide with `model_routing.py escalate --log <failing output> --refuted <n> --fix-attempts <n>
--escalations-used <n>`; it separates an environment blocker from a reasoning failure and
prints only the action. One automatic escalation per task; ask before any further step.
After the cause is found, implementation returns to `balanced`. Never edit Claude Code or
Codex configuration to apply a choice.
