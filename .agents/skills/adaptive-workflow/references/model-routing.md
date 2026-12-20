# Model routing: tier and effort

Load this reference only when delegating work, when the user asks about models, effort, or
postures, or when the session's model looks clearly mismatched with the task. Ordinary work
in the current session does not need it.

## Vocabulary (English only, shared by Claude Code and Codex)

- **Tier** (model · effort, Codex | Claude Code):

  | Tier | Work | Codex | Claude Code |
  | --- | --- | --- | --- |
  | `routine` | parse, format, extract, small edit | astra · low | haiku · low |
  | `visual` | screenshots, browser, docs | terra · medium | sonnet · medium |
  | `standard` | everyday coding, tests | sol · medium | sonnet · medium |
  | `senior` | complex, cross-module, debugging | sol · xhigh | opus · high |
  | `architect` | architecture, security, financial logic | astra · high | opus · xhigh |
  | `critical` | incidents, migrations, unresolved failures | astra · xhigh | opus · xhigh |

- **Effort:** `low`, `medium`, `high`, `xhigh`, `max` (Codex adds `ultra`). Ask the user before
  `max`, `ultra`, or Fable (usage credits); never choose them automatically.
- **Posture:** `economy`, `standard` (default), `quality`. It shifts the starting tier and
  ceiling; it is not an effort level. Map a request in any language ("mode hemat") to the
  canonical name.
- Report a choice as `tier · effort`, for example `standard · medium`. When naming a host model,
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
   security, data-integrity, or migration work. Risk raises to the `architect · xhigh` floor and
   the posture never lowers a floor. Pass `--host` for that host's effort.
4. If evidence for a decision is missing, stay on the current tier or ask once.

## Availability

Resolve the host model just before delegating; the shared catalog checks availability at
most once a day across projects and makes no model request:

```sh
python3 .agents/skills/adaptive-workflow/scripts/model_catalog.py resolve --host claude --tier senior
```

It prints `model · effort`, or `inherit` when the catalog is disabled or ambiguous (pass
`--client` when two fresh Codex catalogs disagree). When a host rejects a model, run
`mark-unavailable --host <host> --model <name>`; for a model not on the user's plan, run
`declare --host <host> --unavailable <name>`. `LAZY_DEV_CODEX_MODEL_MAPPING=off` makes Codex
effort-only. After a refresh, run `drift`; if pinned Codex models changed, re-render wrappers.

## Using the choice

- **Delegating on Claude Code:** use subagent `ld-tier-<tier>` (plugin prefix `lazy-developer:`),
  or pass the tier's model alias and effort. A user's choice always wins.
- **Delegating on Codex:** spawn with `agent_type` `ld-tier-<tier>` (or a specialist role); its
  wrapper sets `model` and `model_reasoning_effort`. A spawn without one inherits the session's
  model and effort, so do not claim a switch.
- **Main session:** never claim to switch it. Run `model_routing.py recommend --host <claude|codex>
  --session-model <model> --session-effort <effort> --workflow <skill>` and say its suggestion in one sentence
  only when it prints one (two tiers away, `max`/`ultra` for light work, or below a risk floor).
- Delegate only self-contained work that repays its task packet and cold start. At most
  2 concurrent (the delegation policy limit) and 6 total delegations per task.
- Keep one model per conversation or subagent; switching discards the prompt cache. Large logs
  need enough context window.

## Shadow mode

Only when the user turned it on (`scripts/routing_shadow.py enable`): after each delegated task,
run `routing_shadow.py record --host <host> --workflow <skill> --ran-model <model> --ran-effort
<effort>` with your `choose` flags. It records and never switches.

## Escalation

| Condition | Action |
| --- | --- |
| Cause unknown after a bounded investigation (two hypotheses refuted) | One tier up |
| The same test fails after two fix attempts | One tier up |
| Financial, security, or data-integrity risk discovered | Add `--risk`; extend verification |
| Contradictory review findings | Independent architect-tier reviewer |
| Missing credential, permission, dependency, service, or usage limit | Report the blocker; never escalate |
| Task verified | Stop |

Decide with `model_routing.py escalate --log <failing output> --refuted <n> --fix-attempts <n>
--escalations-used <n>`; it separates an environment blocker from a reasoning failure and
prints only the action. Up to three automatic escalations per task (`choose --escalated <n>`);
then stop and report the blocker. At `critical`, ask before `max` or Fable. After the cause is
found, implementation returns to `standard`. Never edit Claude Code or Codex configuration to
apply a choice.
