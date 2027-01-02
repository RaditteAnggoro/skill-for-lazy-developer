# Adaptive model routing: execution document

Executes the [adaptive model routing plan](ADAPTIVE_MODEL_ROUTING_PLAN.md). Base revision
`272d436`. Each work package (WP) lists the files it touches, what done means, and the
checks that must pass. Stages run in order; a stage starts only after the previous stage's
exit evidence exists.

## Working rules

- **Delivery:** one commit per completed work package, pushed directly to `main`, with
  CHANGELOG and documentation updated in the same commit when behaviour changes.
- **Checks for every WP:** `python scripts/validate_skills.py` and
  `python -m unittest discover -s tests -v`. Add `python scripts/build_release.py` plus an
  archive inspection when files under `.agents/skills/` or `adapters/` change.
- **Hosts:** every behaviour change covers Claude Code and Codex. DSH receives advisory text
  only until stage 4.
- **Never automatic:** editing Claude Code or Codex configuration, installing hooks, adopting
  third-party code, or spending live-evaluation quota. These run only when the user asks.
- **Privacy:** transcripts are read locally with project-scoped selection; only aggregates
  enter the repository.
- **Progress record:** `.agents/artifacts/adaptive-model-routing/handoff.md` (gitignored),
  updated at every WP boundary with WP ID, status, and evidence.

## Stage 0: verification and baseline

No behaviour change. Goal: replace assumptions with observed host behaviour and a baseline.

### WP0.1 Host capability verification

| Item | Method | Already observed |
| --- | --- | --- |
| Claude Code per-delegation model and effort | Agent tool schema in a current session; official sub-agents docs | The Agent tool in this app exposes `model` (`sonnet`, `opus`, `haiku`, `fable`) and `effort` |
| Claude Code agent frontmatter `model` and `effort` | One dispatch to a test agent per field, with consent, in a scratch project | Documented only |
| Codex per-subagent control | The `additional_tools` schema recorded in local Codex transcripts (no model call); then one scratch custom agent with `model_reasoning_effort` | Codex Desktop 0.169 `spawn_agent` took only `task_name` and `message`; subagents ran `gpt-6.2-sol` · `xhigh` |
| Codex custom agent selection by the model | Same scratch run; check whether the spawn tool can name an agent type | Unknown |
| Codex hooks for delegation | Codex hook event list for the installed version | Unknown |
| Codex catalog format | Field names and value ranges in the local catalog files | `slug`, `display_name`, `description`, `visibility`, `supported_reasoning_levels`, `default_reasoning_level`, `context_window`, per client |

Deliverable: `docs/adaptive-model-routing/STAGE0_EVIDENCE.md` with a verified / documented
only / unavailable status per item, host versions, and sources.

Done when every row has a status, and the Codex row decides between **delegation control**
and **recommendation only** for stage 2.

### WP0.2 Usage measurement tool

- Promote the P0 transcript analyzer into `scripts/measure_agent_usage.py`. It selects files
  by project scope, parses with bounded streaming, and emits aggregates only.
- Add per-turn model and effort, subagent transcripts (counted separately), tokens per
  request, and poll and tool statistics.
- Tests: `tests/test_measure_agent_usage.py` with synthetic Claude Code and Codex transcript
  fixtures. Assert that the scope filter reads headers only, that no prompt or output text
  reaches the report, and that subagent tokens are separated.

Done when the tool reproduces the P0 aggregates on the local transcripts and the fixture tests
pass.

### WP0.3 Baseline paired evaluation

- Promote the P0 harness into `scripts/run_model_routing_eval.py`, with the synthetic
  Java/Spring workspace generator under `tests/fixtures/model-routing/`.
- Task set: two light tasks (explain a method, fix a doc typo), two balanced tasks (UI change,
  focused fix), two deep tasks (unexplained failure, architecture question), and one
  financial review task. Each task has a keyword oracle.
- Arms in stage 0: fixed high effort (current habit) and host default.
- Claude Code: design configuration isolation so the user-level skill install cannot leak
  into either arm. If isolation is impossible, record the limitation and run Codex only.

Done when at least three repetitions per arm and task are recorded per available host in
`docs/adaptive-model-routing/BASELINE.md`, or the blocker (for example, a usage limit) is
recorded with the rerun command.

**Stage 0 exit:** WP0.1–WP0.3 done; the Codex decision is recorded.

Recorded deviation: stage 1 started before WP0.3 because the Codex usage limit blocked
live runs. The baseline arm stays pinned to revision `886f9e1`, which predates every
routing behaviour change, so the comparison remains valid.

## Stage 1: vocabulary, policy, and daily catalog

### WP1.1 Routing reference and tier data

- `.agents/skills/adaptive-workflow/references/model-routing.md`: tiers, shared effort names,
  postures, floors, the provisional-then-confirmed rule, delegation economics, the
  one-model-per-conversation rule, context-window fit, escalation, abstain, caps, and the
  user-facing line format (`balanced · medium`).
- `.agents/skills/adaptive-workflow/references/model-tiers.json` (JSON, so the standard
  library can read it):
  - per host, the tier-to-family mapping and the effort ladder;
  - excluded models and levels;
  - default tier per workflow and phase, floors, and posture shifts;
  - ceilings and caps.
- Router `SKILL.md`: at most three sentences, plus a load condition for the reference.
- `phase-orchestration.md`: one line saying each phase carries its own tier.

Done when the reference and data agree (tested) and the router's always-loaded growth is at
most 80 tokens.

### WP1.2 Daily availability catalog

`.agents/skills/adaptive-workflow/scripts/model_catalog.py` uses the standard library only
and lives inside the skill, so the portable pack carries it to every project. Commands:

| Command | Behaviour |
| --- | --- |
| `status` | Shows the cached resolution and its age; never refreshes |
| `refresh` | Refreshes only if older than 24 hours, unless `--force` |
| `resolve --host <claude\|codex> --tier <t> [--effort <e>]` | Prints one compact `model + effort` line, falling back to `inherit` |
| `mark-unavailable --host --model` | Records an error-driven unavailability; makes no model request |
| `declare --host --unavailable <alias>` | Records a user declaration such as "no fable" |
| `disable` / `enable` | Turns the catalog off or on (the environment variable `LAZY_DEV_MODEL_CATALOG=off` also works) |

Requirements:

- **Location:** the cache file is `~/.cache/lazy-developer/model-catalog.json`;
  `%LOCALAPPDATA%\lazy-developer\` on Windows.
- **Keys:** host, client, and a hash of the account identity. No email, token, or raw
  identity is stored.
- **Codex source:** read-only parsing of the local catalog. An unknown schema or a stale
  snapshot fails closed to `inherit`. Optional app-server `model/list` sits behind a flag.
- **Claude Code source:** documented aliases, plus declarations and unavailability records.
  Active probing is behind an explicit flag and off by default.
- **Resolution:** the newest non-legacy, listed model in the tier's family. A requested
  effort the model does not support falls to the nearest supported level below.
- **Writes:** a lock file and an atomic replace. Two concurrent refreshes leave one valid
  file.
- **Launch:** documented for `python3` and Windows `py -3`. When no interpreter is found, the
  skill uses `inherit` and says so.

Tests: `tests/test_model_catalog.py`. All cases run against temporary home directories and
synthetic Codex catalog fixtures, never the real home directory. They cover:

- the 24-hour gate and `--force`;
- error marks and declarations;
- schema drift to `inherit`;
- effort fallback;
- concurrency;
- privacy (no raw identity in the file);
- Windows path selection;
- `disable`.

Done when tests pass and `package_skill_pack.py export` includes the script.

### WP1.3 Routing corpus with tiers

- `tests/routing_result.schema.json`: optional `tier` and `effort`.
- `scripts/run_routing_evals.py`: score `tier` and `effort` when a case declares them, with
  `accepted_tiers` alternatives like `accepted_supporting`.
- `tests/routing_cases.yaml`: add expected tiers to existing cases. Add cases for:
  - a light explanation;
  - a balanced UI change;
  - deep debugging after two failed attempts;
  - the financial floor;
  - a casual Indonesian request that maps to the `economy` posture;
  - a "no fable" declaration.
- Unit tests for the scorer and corpus consistency.

Done when unit tests pass. The live routing evaluation is run when quota allows; its outcome
is recorded in `docs/VALIDATION.md`.

### WP1.4 Documentation

README section "Adaptive model routing". Add a CHANGELOG entry, plus a `docs/ADAPTERS.md`
row for model and effort support per host.

**Stage 1 exit:** WP1.1–WP1.4 committed; all checks pass.

## Stage 2: delegation wiring and recommendation

### WP2.1 Role tiers

- `.agents/roles/schema.yaml`: optional `reasoning_tier` (`light`, `balanced`, `deep`) and
  `effort`. Update `scripts/validate_roles.py` to enforce the vocabulary and floors.
- Initial values:

  | Role | Tier · effort |
  | --- | --- |
  | `ld-codebase-explorer` | light · low |
  | `ld-independent-test-reviewer` | balanced · medium |
  | `ld-workflow-tool-evaluator` | balanced · medium |
  | `ld-financial-integrity-reviewer` | deep · high |

- `scripts/render_agent_adapters.py`:
  - Claude Code wrappers get `model: <alias>` and `effort:`.
  - Codex wrappers get `model_reasoning_effort`, plus `model` only with
    `--with-model-mapping`, which reads the catalog at render time.
  - `--check` stays deterministic without the catalog.
- Tests: extend `tests/test_role_adapter_render.py` and `tests/test_agent_roles.py`.

### WP2.2 Delegation policy

- `references/delegation-policy.md`:
  - choose the tier when delegating;
  - Claude Code passes `model` and `effort` on the Agent call;
  - Codex uses the stage 0 decision (custom agent or recommendation only);
  - caps: at most 2 concurrent (the existing delegation limit) and 6 total delegations per
    task; no `max` or `ultra`;
  - delegate only when the task packet is small relative to the expected work.
- Tests: extend `tests/test_delegation_policy.py` and `tests/delegation_cases.yaml` with tier
  cases.

### WP2.3 Recommendation and snippets

- Main-session recommendation rule in `model-routing.md`: one sentence, only when the
  session's tier is two rungs away from the task's tier or uses `max`/`ultra` for light work.
- One line each in `AGENTS.snippet.md`, `adapters/claude/CLAUDE.snippet.md`, and
  `adapters/dsh/AGENTS.dsh.md` (advisory). Snippet budgets stay within current tests.

### WP2.4 Opt-in enforcement hooks

- Claude Code: a `PreToolUse` hook for Agent calls fills `model` and `effort` from the posture
  default only when they are absent ("floor, not cage"). It fails open, and appends tier,
  model, and effort (never prompt text) to a local ledger under the Lazy Developer cache
  directory.
- Codex: add an equivalent only if WP0.1 found a suitable hook event; otherwise document the
  gap.
- Installed only through `scripts/install_claude_adapter.py --with-routing-hooks` (and the
  Codex installer if supported), with backup, `check`, and `uninstall`. Never installed as a
  side effect.
- Each hook has a documented verification command.
- Tests: hook scripts as JSON-in, JSON-out units:
  - explicit model untouched;
  - absent model filled;
  - malformed input passes through;
  - ledger contains no prompt text.

**Stage 2 exit:** WP2.1–WP2.4 committed; checks pass; wrappers re-render with `--check`.

## Stage 3: shadow mode, escalation, evaluation

### WP3.1 Shadow mode

The router records its recommended `tier · effort` next to what actually ran in the ledger,
without changing anything, for at least 50 real tasks or two weeks. Report agreement,
mismatches, and suspected under-tiering in `docs/adaptive-model-routing/SHADOW.md`.

### WP3.2 Escalation activation

Enable the escalation table in `model-routing.md`. Add unit tests over synthetic transcripts
that classify a reasoning failure versus an environment blocker (missing dependency,
permission, service, or usage limit).

### WP3.3 Paired evaluation

Run `scripts/run_model_routing_eval.py` with three arms (fixed high, host default, tiered under
each posture), at least three repetitions, alternating order, and subagent tokens counted.
Report per task class and as a cost-quality curve in
`docs/adaptive-model-routing/EVALUATION.md`.

Done when the plan's decision rule is evaluated and the result, positive or negative, is
recorded.

### WP3.4 Reviewed defaults

If the decision rule passes, submit default changes through the
[learning proposal policy](../.agents/skills/adaptive-workflow/references/learning-proposal-policy.md)
and apply them after human review. Otherwise revise `model-tiers.json` and rerun WP3.3.

**Stage 3 exit:** evaluation recorded; defaults adopted or revised with reasons.

## Stage 4: separate decisions

- **Main-session switching:** a runtime client on Codex app server or the Claude Agent SDK,
  only if stage 3 shows the main session as the remaining bottleneck.
- **DSH:** review a model-dispatch plugin with `skill-security-guard`, pin a DSH version,
  then add a verified adapter.

Each gets its own plan and security review.

## Decision update (2026-12-02): six tiers

At the user's request, the three tiers became six, following the user's GPT and Claude model
references: `routine`, `visual`, `standard`, `senior`, `architect`, `critical`, each with a model
and effort per host in `model-tiers.json`. The user chose: `standard` at medium effort (the
WP0.3 baseline found low and high equally correct on that task set), `max` and `ultra` only after
asking, and up to three automatic escalations per task. Fable 5.2 also waits for approval, since
it uses Claude usage credits. `ld-tier-<tier>` agents for both hosts assign the model and effort
by agent type. Only the `standard` effort is backed by local evidence; the other tiers follow
the references and still need WP3.3.

## Decision update (2026-12-20): Astra 6.3 only

At the user's request, Codex never uses an Astra generation before 6.3 (`minimum_generation` in
`model-tiers.json`), and `routine` moves from GPT-6 Luna to GPT-6.3 Astra at `low`, the lightest
effort. Luna stays as the fallback for `routine` only when Astra 6.3 is unavailable. `economy`
also uses this setting for standard work. Astra tokens can weigh more on a plan's limit than Luna
tokens; that effect has not been measured.

## Decision update (2026-12-20): no Sol before 6.3, and blockers pause one step

- Sol generations before 6.3 are barred as well. The live Codex model list has no GPT-6.3 Sol, so
  `standard` prefers Sol and falls back to GPT-6.3 Astra at `medium`; `drift` reports the day Sol
  6.3 appears. `senior` is Astra `high` and `architect` Astra `xhigh`.
- A blocker pauses only the steps that need it ([blockers.md](../.agents/skills/adaptive-workflow/references/blockers.md)).
  `escalate` returns `pause-step` instead of `report-blocker`, and a failed evaluation run no longer
  ends the others.

## Decision update (2026-12-24): Codex risk floor at `high`

- After WP3.3 the maintainer lowered the Codex floor and `architect` from `xhigh` to `high`
  (`risk_floor.host_efforts` in `model-tiers.json`). Claude Code keeps `xhigh`; it was not evaluated.
- `recommend` now warns when a session's effort is far below a risk floor. Before, a Codex session on
  Astra `low` got no warning for financial work, because Astra serves every tier.

## Decision update (2027-01-02): lower-priced models for light and everyday work

The maintainer reported high usage with the December mapping, which ran `routine` and `standard` on
GPT-6.3 Astra in Codex. Official list prices were read on this date
([Claude](https://platform.claude.com/docs/en/about-claude/pricing),
[OpenAI](https://developers.openai.com/api/docs/pricing)), in USD per million input and output tokens:

| Codex | Price | Claude Code | Price |
| --- | --- | --- | --- |
| GPT-6 Luna | 0.10 / 0.50 | Haiku 5.5 (prompts up to 100,000 tokens) | 0.10 / 0.50 |
| GPT-6.1 Terra | 1 / 5 | Sonnet 5.6 | 2 / 10 |
| GPT-6.2 Sol | 2 / 10 | Opus 5.6 | 4 / 20 |
| GPT-6.3 Astra | 8 / 40 | Fable 5.2 | 8 / 40 |

- `routine` uses GPT-6 Luna and Haiku at `medium`, the
  [documented starting effort](https://platform.claude.com/docs/en/build-with-claude/effort) for Haiku 5.5.
  `standard` uses GPT-6.2 Sol at `medium`. Neither falls back to Astra; without its model, a tier inherits
  the session's model. This replaces the two decisions of 2026-12-20 for Luna and Sol.
- Astra before 6.3 stays barred: 6.2 has the same price.
- Documentation starts at `routine`. Requirements, domain terms, UI direction, and specification checks
  start at `standard`; cross-module specification checks at `senior`. Plans start at `senior` instead of
  `architect`.
- Risk floors do not change. Fable is offered for `architect` and `critical` work, only after the user agrees.
- `recommend` warns when protected work runs below `high` effort, and suggests a lighter model when a
  session on Astra does `routine` work.
- **Not measured:** correctness and total usage with the new mapping. A cheaper model can need more turns.

## Tracking

| WP | Title | Status | Evidence |
| --- | --- | --- | --- |
| 0.1 | Host capability verification | Done (live checks 2026-12-01) | [STAGE0_EVIDENCE.md](adaptive-model-routing/STAGE0_EVIDENCE.md): Claude agent `model`/`effort` observed; Codex role wrapper model/effort observed (CLI 0.167), per-spawn override absent; hook payloads recorded |
| 0.2 | Usage measurement tool | Done | `scripts/measure_agent_usage.py`; reproduces P0 Codex totals (1,078 requests, 255.0 M input, 557 k output, 320 polls) and splits subagents |
| 0.3 | Baseline paired evaluation | Done (Codex; Claude Code not isolable yet) | [BASELINE.md](adaptive-model-routing/BASELINE.md): 21/21 correct in both arms; host default (`low`) used 15% fewer total tokens and 37% less output than fixed `high`; `scripts/run_model_routing_eval.py` with resume; 14 harness tests |
| 1.1 | Routing reference and tier data | Done | `model-routing.md`, `model-tiers.json`, `scripts/model_routing.py`; 20 policy tests; router +41 tokens; data mutations caught by tests |
| 1.2 | Daily availability catalog | Done | `scripts/model_catalog.py`; 20 tests incl. 8-process concurrency; 8 code mutations caught; later: stale snapshots ignored, retiring models treated as legacy, picker names via `--display` |
| 1.3 | Routing corpus with tiers | Done; live eval 8/10 (see VALIDATION.md) | Schema requires `tier`/`effort`; scorer and 11 tier cases; corpus checked against the policy; added the `--small` flag; 5 mutations caught |
| 1.4 | Documentation | Done | README section, `docs/ADAPTERS.md` rows, CHANGELOG |
| 2.1 | Role tiers | Done | Roles carry tier and effort; Claude wrappers alias + effort, Codex pinned model + effort (changed 2026-11-30); floor enforced; 5 mutations caught |
| 2.2 | Delegation policy | Done | Tier rules per host in `delegation-policy.md`; simulator traces tier, model, concurrency; concurrency aligned to the existing limit of 2; 4 mutations caught |
| 2.3 | Recommendation and snippets | Done | Deterministic `model_routing.py recommend`; one line in the Codex, Claude Code, and DSH snippets (snippets at budget: 638/640 words, 12/12 lines); 5 mutations caught |
| 2.4 | Opt-in enforcement hooks | Done (Claude Code hook; Codex gap documented) | `integrations/claude/model_routing_hook.py` with `install-routing`/`check-routing`/`uninstall-routing`; no permission decision; fail-open; ledger without prompt text; 7 mutations caught. Codex: no hook ships, because a `PreToolUse` rewrite cannot set a spawn's model or effort (observed 2026-12-01) |
| 3.1 | Shadow mode | Tooling done; collection pending (50 tasks or two weeks) | `routing_shadow.py` enable/record/report; opt-in marker; ledger without free text; 6 tests; 6 mutations caught; [SHADOW.md](adaptive-model-routing/SHADOW.md) |
| 3.2 | Escalation activation | Done | `model_routing.py escalate`, `classify_failure`, `escalation_action`; 11 tests over synthetic Claude Code and Codex transcripts; 7 of 8 mutations caught (1 equivalent: a redundant dependency pattern) |
| 3.3 | Paired evaluation | Done 2026-12-24: 81 of 81 runs, all correct; `standard` posture fails the decision rule | [EVALUATION.md](adaptive-model-routing/EVALUATION.md); hard suite of six tasks with hidden tests; shared runs, resume, and the decision rule in `run_model_routing_eval.py` |
| 3.4 | Reviewed defaults | Codex risk floor lowered to `high` (2026-12-24) and kept there by the `risk` suite (2026-12-27): `low` 8 of 9 correct, `high` 15 of 15, `xhigh` not needed | [Result](adaptive-model-routing/EVALUATION.md#result), [risk suite](adaptive-model-routing/EVALUATION.md#risk-suite-for-the-codex-floor-wp34) |

## Definition of done

The plan's goals G1–G7 are met with recorded evidence:

- tiers are chosen automatically for delegated work on both hosts;
- tokens per correct task are lower without a correctness loss on the evaluated set;
- availability is current within a day;
- users see one vocabulary;
- every default change went through review.

A negative evaluation result is a valid outcome and is recorded rather than hidden.
