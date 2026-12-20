# Adaptive model and reasoning routing plan

Status: **draft for alignment, revision 2**, 2026-11-30, base revision `272d436`. Nothing in
this plan is implemented yet. The work breakdown lives in the
[execution document](ADAPTIVE_MODEL_ROUTING_EXECUTION.md). Plans describe intended
behaviour; the repository, tests, and recorded trials describe what exists.

## Problem

Most users pick either the cheapest or the most powerful model and leave reasoning effort
at one setting for every task. In this project's own Codex sessions, 23 of 39 recorded turn
contexts ran at `high` or above, including 7 at `ultra`, while much of the work was
documentation and skill edits. Lazy Developer already chooses the workflow, tools, and
specialist role from an ordinary request. It does not yet choose how much model capability
and reasoning a task needs.

## Goal

**Lazy Developer automatically matches model capability and reasoning effort to each piece
of work, so that a task is completed correctly with fewer input and output tokens.** The
user describes the task normally and never has to name a model or an effort level.

| # | Goal | Success means |
| --- | --- | --- |
| G1 | Automatic | Tier and effort are chosen from the request, inspected evidence, risk, and progress without the user naming them. |
| G2 | Token-efficient | Fewer tokens per correctly completed task than a fixed high-effort habit on the same tasks. |
| G3 | No quality loss | Correctness is not lower than the baseline. Financial, security, and data-integrity work never drops below a protected floor. |
| G4 | Both main hosts, one vocabulary | Claude Code and Codex use the same tier and effort names. DeepSeek Harness (DSH) stays advisory until verified. |
| G5 | Current availability | Available models and effort levels are checked at most once a day, shared across projects, and respect the user's plan (for example, no Fable access). |
| G6 | Transparent and overridable | One sentence explains the choice when it matters. A model, effort, or posture the user names always wins. |
| G7 | Evidence-based | Defaults change only through evaluated, human-reviewed proposals, after a shadow period. |

### What "budget" means here

Budget means **automatic token efficiency for input and output**, not money or quota:

| Metric | Why it matters |
| --- | --- |
| Output and reasoning tokens per correct task | Responds directly to reasoning effort |
| Uncached input tokens per correct task | Responds to context size, retries, and extra turns |
| Cached input tokens per correct task | Cheap, but lost when the model changes mid-thread |
| Subagent tokens | Live in the subagent's own transcript, not the main one, and must be counted |
| Model requests, wall time, correctness | A cheap wrong answer costs more than a correct one |

A cheaper model does not automatically use fewer tokens: a weaker model can need more turns.
The router optimizes tokens per correct task, not price per token.

## Non-goals

- Currency cost accounting, subscription quota tracking, or billing limits.
- Switching models in the middle of one reasoning step.
- Hard-coding vendor model names in skills.
- Changing Claude Code or Codex configuration automatically.
- Background services or schedulers. Daily checks run on first relevant use.
- Adopting third-party routers without a `skill-security-guard` review.
- A custom runtime client in the first delivery.

## Prior art and lessons

Reviewed on GitHub on 2026-11-30 for design lessons only. No code was imported, installed,
or run.

| Project | What it does | Lesson for this plan |
| --- | --- | --- |
| [ruban-24/switchboard](https://github.com/ruban-24/switchboard) (retired) | Prompt classifier picks model and effort for Claude Code and Codex | The author retired it: coding complexity depends on surrounding code and conversation, not the prompt alone. **Decide after inspection, not from the prompt.** Keep the choice fixed through a conversation. |
| [nobodyohm-web/claude-code-model-router](https://github.com/nobodyohm-web/claude-code-model-router) | Tier ladder, prompt hook hint, pinned tier subagents, dispatch ledger, postures | Instructions alone get forgotten; a **fail-open hint and pinned tier agents** make routing real. Subagent tokens are outside the main transcript. **Postures** move the starting tier. |
| [nedjamez/claude-code-model-router](https://github.com/nedjamez/claude-code-model-router) | `PreToolUse` hook fills a default model on Agent calls | **Floor, not cage**: fill the model only when absent; explicit wins. Fail-open hooks need a verification command. Windows `python3` can be a Store stub. |
| [zjp1997720/codex-model-routing-team](https://github.com/zjp1997720/codex-model-routing-team) | Codex lead agent dispatches background tasks on chosen models | Reports that Codex native subagents expose no per-worker model or effort; observed locally too. Caps: concurrency, total tasks, no `ultra`, special-purpose models excluded. |
| [BottleYo/model-economy](https://github.com/BottleYo/model-economy) | Codex plugin: risk-based model, task, and check assignment | Keep small jobs in the current task; keep review gates for high-risk work; state honestly that rules are not a platform scheduler. |
| [codejunkie99/codex-model-routing](https://github.com/codejunkie99/codex-model-routing) | LLM produces a structured assessment; code applies a registry policy | **Structured assessment, deterministic policy, availability check, abstain** when evidence is missing. |
| [feiyulc/codex-model-routing-auto](https://github.com/feiyulc/codex-model-routing-auto) | Capability profiles, deterministic local selection | **Shadow mode before activation**; a stale configuration snapshot fails closed. |
| [peterjohannmedina/codex-model-routing](https://github.com/peterjohannmedina/codex-model-routing) | Routing across Codex model families | Weigh **context-transfer and coordination cost** of delegation; hard ceilings fail closed. |
| [Dalizi2026/dsh-model-dispatch](https://github.com/Dalizi2026/dsh-model-dispatch) | DSH plugin for main, subagent, and plan-mode models | DSH 0.2.x exposes model-selection APIs; plan-mode auto switching; validate a route before use. Version-pinned and third-party. |
| [lm-sys/RouteLLM](https://github.com/lm-sys/RouteLLM) | Research framework for strong/weak routing | Calibrate one threshold to a target share of strong-model calls and evaluate a cost-quality curve. Its savings were measured on chat benchmarks, not coding agents. |

Gaps these projects exposed in revision 1: prompt-only classification risk, enforcement,
subagent token measurement, postures, shadow mode, context-window fit, delegation caps,
and the Codex per-subagent control conflict.

## Verified host capabilities

Sources: official Claude Code docs (sub-agents, skills, model configuration), official Codex
docs (subagents, config reference, app server), local CLIs (Claude Code 2.1.322, Codex
0.167.0), local Codex model catalogs, and this project's Codex transcripts.

| Capability | Claude Code | Codex | DSH |
| --- | --- | --- | --- |
| Model per specialist role | Agent frontmatter `model`: `haiku`, `sonnet`, `opus`, `fable`, full ID, or `inherit` | Agent TOML `model` (documented) | Plugin-dependent (0.2.x APIs exist); not verified here |
| Effort per specialist role | Agent frontmatter `effort`: `low`–`max` | `model_reasoning_effort`: `low`–`ultra` | Not verified |
| Choice per delegation | `model` alias and effort on the Agent call | Documented resolution order exists, **but the observed `spawn_agent` tool took only `task_name` and `message`; subagents ran at `gpt-6.2-sol` · `xhigh`** | — |
| Skill frontmatter model or effort | Only for `/skill-name` or `context: fork` | Not documented | — |
| Switch the main session automatically | Not available to an agent | Only through an app-server client | Plugin APIs |
| Discover available models | Aliases only; no list API on a subscription login | Codex refreshes a local catalog per account (older snapshot files may remain); app-server `model/list` | — |
| Built-in quality routing | None | None | — |

**Consequence:** automatic switching first applies to **delegated work**. The main session
gets a recommendation. For Codex, per-subagent control must be re-verified before it is
relied on (stage 0).

## Design

```mermaid
flowchart LR
    A[Normal request] --> B[adaptive-workflow: outcome, risk, scope]
    B --> C[Provisional tier]
    C --> D[Short read-only inspection]
    D --> E[Confirmed tier + effort, posture, floors]
    E --> F{Self-contained and worth a cold start?}
    F -->|Yes| G[Delegate to tier agent]
    F -->|No| H[Main session; recommend tier only on a large mismatch]
    G --> I[Verification]
    H --> I
    I -->|Reasoning failure| J[Escalate one step]
    I -->|Environment blocker| K[Pause that step; never escalate]
    I --> L[Ledger, shadow comparison, reviewed proposals]
    M[(Daily availability catalog, shared across projects)] --> E
```

### One vocabulary for Claude Code and Codex

Users see `tier · effort`, for example **`balanced · medium`**. Host model names appear only
in details.

| Tier | Typical work | Default effort | Claude Code family | Codex family |
| --- | --- | --- | --- | --- |
| `light` | Explain code, locate a symbol, summarize, small doc edit, run known checks | `low` | haiku | luna ("fast and affordable … easier tasks") |
| `balanced` | Everyday coding, UI implementation, focused fixes, tests | `medium` | sonnet | sol ("go-to model for coding and everyday work") |
| `deep` | Unexplained failures, architecture, financial, security, or data-integrity review | `high` | opus; fable when available and evaluated | astra ("most capable … complex coding") |

Codex family descriptions are quoted from the local Codex model catalog. Special-purpose
models such as Codex terra stay outside the ladder unless the user maps them.

Effort names are shared: `low`, `medium`, `high`, `xhigh`, `max`. Codex adds `ultra`.
`xhigh` is reached only through escalation; `max` and `ultra` are never chosen automatically.
The same name expresses the same intent, not the same token cost; evaluation is per host.
A level the chosen model does not support falls to the nearest supported level below.

### Postures

A posture is not an effort level. Effort says how hard the model reasons on one task; a
posture is one standing preference that shifts the **starting tier** and the **ceiling** for
every task. Canonical names are English only, and distinct from tier names, so `balanced`
always means a tier:

| Posture | Starting tier | Ceiling |
| --- | --- | --- |
| `economy` | one tier lower where floors allow | `deep · high` |
| `standard` (default) | table defaults | `deep · high` |
| `quality` | one tier higher for implementation and review | `deep · xhigh` |

Floors always apply. The user may ask in any language ("pakai mode hemat"); the router maps
the request to the canonical name and reports it in English.

### Default tier by workflow and phase

| Primary workflow | Default | Floor or escalation |
| --- | --- | --- |
| Clarifying question (`adaptive-workflow`) | light | — |
| `architecture-map` | light for one flow; balanced for multi-module impact | — |
| `lean-senior-engineering`, `ui-implementation`, `ui-design-intelligence` | balanced | — |
| `systematic-debugging`, `browser-diagnostics` | balanced | deep after escalation triggers |
| `research-plan-implement` | deep for the plan phase; later phases use their own tier | — |
| `verification-before-completion` | light for known checks | balanced when results need interpretation |
| `feature-discovery`, `domain-modeling`, `spec-to-code-verification`, `release-readiness` | balanced | deep when money, security, or migrations are involved |
| `transaction-safe-engineering`, `skill-security-guard` | deep | **floor: deep · high** |

The tier is **provisional** until a short read-only inspection confirms scope and risk, so
the decision rests on code evidence rather than prompt wording.

### Daily availability catalog

- **Where:** one cache outside every project, shared by all of them:
  `~/.cache/lazy-developer/model-catalog.json` (`%LOCALAPPDATA%` on Windows). It belongs to
  Lazy Developer, not to Claude Code or Codex, and can be disabled.
- **When:** the scheduled check runs at most once per 24 hours, on the first relevant use.
  An "unavailable model" error is recorded immediately; that is not an extra check and makes
  no model request.
- **Keyed by:** host, client, and a hash of the account identity. No email or token is stored.
- **Sources:** Codex's own local catalog (read-only; an unknown format fails closed to
  `inherit`), optionally app-server `model/list`; for Claude Code, documented aliases, the
  user's one-time declarations ("no Fable"), and recorded unavailability. Active probing
  that spends tokens is off by default.
- **Content:** only the resolved `tier → model + supported efforts` per host, the check
  time, and the client version. It is read only when delegating or recommending.
- **Writes:** atomic, with a lock, so parallel sessions do not corrupt it.

### Escalation and limits

| Condition | Action |
| --- | --- |
| Cause unknown after a bounded investigation (two hypotheses refuted) | Escalate one tier by delegation |
| The same test fails after two fix attempts | Escalate one tier |
| Financial, security, or data-integrity risk discovered | Raise to the floor; extend verification |
| Contradictory review findings | Independent deep-tier reviewer |
| Missing credential, permission, dependency, service, or usage limit | Pause that step, continue independent work; never escalate |
| Required evidence missing for a routing decision | Abstain: ask or stay on the current tier |
| Task verified | Stop |

At most one automatic escalation per task. Delegations per task and concurrent subagents are
capped. Once a deep investigation finds the cause, implementation returns to balanced.

### Token rules for every tier

- Delegate only self-contained phases large enough to repay the task packet and cold start.
- Keep one model per conversation or subagent; switching discards the prompt cache.
- Match context-window size: a large log or file set needs a model with enough window.
- Keep the P0 execution rules: grouped calls, waits instead of polls, stepwise reads.

### Enforcement and measurement (opt-in)

Instructions can be forgotten, so stage 2 adds optional, fail-open host hooks installed by
the existing adapter installers: a default-model filler for delegations ("floor, not cage")
and a local dispatch ledger recording tier, model, and effort, never prompt content. Each
hook ships with a verification command.

## Stages

| Stage | Scope | Exit evidence |
| --- | --- | --- |
| 0 | Verification and baseline | Host capability matrix re-verified (including Codex per-subagent control); measurement covers subagent tokens; baseline of the fixed-high habit recorded |
| 1 | Vocabulary, policy, daily catalog | Routing reference, tier data, catalog script with tests, routing cases with expected tier; validators and tests pass |
| 2 | Delegation wiring and recommendation | Role schema and wrappers carry tier and effort; delegation guidance; snippets; opt-in hooks with verification; tests pass |
| 3 | Shadow mode, escalation, evaluation | Shadow comparison recorded; paired evaluation meets the decision rule; reviewed default proposal |
| 4 | Separate decision | Main-session runtime client and DSH plugin integration, each with its own plan and security review |

## Evaluation

- Arms: fixed high effort (current habit), host default, and tiered routing under each posture.
- Same source revision, prompt, and sandbox; at least three repetitions; alternating order.
  Results are exploratory, not statistical proof.
- Report a cost-quality curve across postures, not a single number.
- **Decision rule:** adopt tiered defaults only if correctness is not lower than the
  fixed-high arm for every task class and median tokens per correct task are lower,
  counting subagent tokens.
- Claude Code runs need configuration isolation so the user-level skill install does not
  leak into both arms.

## Risks

| Risk | Mitigation |
| --- | --- |
| Prompt-based misclassification | Provisional tier confirmed after inspection |
| Under-tiering lowers quality | Floors, escalation, correctness in the decision rule |
| Delegation costs more than it saves | Self-contained, sizable phases only; caps |
| Codex subagent model control unavailable | Stage 0 verification; fall back to recommendation |
| Prompt cache lost on switches | One model per conversation or subagent |
| Catalog format changes or goes stale | Fail closed to `inherit`; daily check; error-driven marks |
| Hooks fail silently | Fail open plus a verification command |
| Third-party plugins | `skill-security-guard` review; no automatic adoption |
| Evaluation quota | Schedule runs; reproducible harness |

## Decisions

Adopted as defaults; change any of them before stage 1 if needed:

1. Automatic ceiling `deep · high` (`deep · xhigh` under the `quality` posture); `max` and
   `ultra` never automatic.
2. One automatic escalation step per task, reported in the final answer.
3. Main-session recommendation only on a large mismatch.
4. Codex: model and effort by default, like Claude Code (user decision, 2026-11-30); wrappers
   use pinned models checked daily for drift; `LAZY_DEV_CODEX_MODEL_MAPPING=off` opts out.
5. DSH: advisory only until stage 4.
6. The availability cache is a Lazy Developer file in the user cache directory; Claude Code
   and Codex configuration is never edited automatically.
7. Unavailability errors are recorded immediately; the scheduled check stays at most daily.
8. Active Claude Code probing is off by default.
9. Default posture `standard`. Posture, tier, and effort names are English only.
