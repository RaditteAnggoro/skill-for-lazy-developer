# Stage 0 evidence: host capabilities (WP0.1)

Recorded 2026-11-30 for the [execution document](../ADAPTIVE_MODEL_ROUTING_EXECUTION.md).
Local hosts: Claude Code CLI 2.1.322 (desktop app transcripts 2.1.330), Codex CLI 0.167.0,
Codex Desktop transcripts 0.166–0.169, Codex Desktop model catalog written by 0.171.0.

Status legend: **observed** (seen working on this machine), **schema** (exposed in a tool or
config schema the model can use), **binary** (name present in the installed host binary, not
exercised), **documented** (official docs only), **pending** (needs a live run).

| Item | Claude Code | Codex |
| --- | --- | --- |
| Per-delegation model | **schema**: the Agent tool in this app exposes `model` with `sonnet`, `opus`, `haiku`, `fable` | **observed absent** in Codex Desktop 0.169: `spawn_agent` calls used only `task_name` and `message` (9 calls); subagents ran `gpt-6.2-sol` · `xhigh` |
| Per-delegation effort | **schema**: Agent tool `effort` with `low`, `medium`, `high`, `xhigh`, `max` | Same as above |
| Default subagent model/effort | **documented**: `CLAUDE_CODE_SUBAGENT_MODEL` | **binary**: `default_subagent_model`, `default_subagent_reasoning_effort` (user-level config; never edited automatically) |
| Agent definition `model` / `effort` | **documented**; live dispatch **pending** | **documented** (`model`, `model_reasoning_effort` in agent TOML); live run **pending** |
| Hook on delegation | **documented**: `PreToolUse` on Agent calls | **binary**: `PreToolUse`, `PostToolUse`, `SubagentStart`, `SubagentStop`; this user's Codex hooks file uses `SessionStart`, `UserPromptSubmit`, `Stop` |
| Model availability source | **documented** aliases only; no list API on a subscription login | **observed**: Codex keeps a per-account catalog with `slug`, `display_name`, `description`, `visibility`, `supported_reasoning_levels`, `default_reasoning_level`, `context_window`, `upgrade` (set on retiring models); the active `models_cache.json` matches the Codex model picker, while `models_cache.codex_work_desktop.json` is an older snapshot (fetched 2026-11-03) |
| Effort ladder | `low`, `medium`, `high`, `xhigh`, `max` | `low`, `medium`, `high`, `xhigh`, `max`, `ultra` (luna models lack `ultra`) |

## Codex decision for stage 2

Per-delegation model and effort **cannot be relied on** in the observed Codex Desktop version:
the spawn tool the model used carried no model or effort. Until a live run proves that an
agent TOML or a newer spawn schema applies them, Codex stage 2 uses:

1. `model_reasoning_effort` in generated role wrappers (harmless if ignored), and
2. a **recommendation** to the user for the session or subagent default.

The `PreToolUse` and `SubagentStart` names in the Codex binary make an opt-in Codex hook
possible; it stays **pending** until a live run shows its payload and whether it can change
the spawned agent's model.

## Pending live checks (need consent and quota)

- Claude Code: one dispatch each through an agent file with `model` and with `effort`,
  confirming the model and effort recorded in the subagent transcript.
- Codex: one scratch custom agent with `model_reasoning_effort`, and one `PreToolUse` hook
  dump, after the usage limit resets (2026-12-01 08:22).

## Correction (2026-11-30)

An earlier version of this page and the plan described the two local Codex catalogs as
"CLI" and "Desktop" catalogs that list different models. That was wrong: the second file is
an older snapshot. The Codex model picker shows GPT-6.2 as current, matching the fresh
catalog, and `model_catalog.py` now ignores catalogs fetched more than a week before the
freshest one. The Claude Code picker on the same day showed Opus 5.5, Sonnet 5.5, Haiku 5.5,
and Fable 5.2 (requires usage credits).

## Correction: Codex picker names (2026-11-30)

The first picker labels (`GPT-6.2 (GPT-6.2-Sol) · Medium`) were derived from a ChatGPT
model picker capture, which groups models by version. The Codex Desktop picker lists each
model on its own line in catalog `priority` order, omits `hide` models, and separates version
and variant with a space: Default, GPT-6.2 Sol, GPT-6.2 Astra, GPT-6.1 Terra, GPT-6.1 Sol,
GPT-6 Astra, GPT-6 Sol, GPT-6 Luna, GPT-5.6 Sol, GPT-5.6 Terra, and more below the fold.
Effort is chosen separately (the composer chip reads `GPT-5.6 Terra Medium`). Labels now use
the catalog `display_name` with that space, for example `GPT-6.2 Sol · Medium`. Which slider
position maps to which effort level was not verified.

## Decision update (2026-11-30)

At the user's request, Codex now gets a model and a thinking effort, like Claude Code. Role
wrappers carry a pinned `model` and `model_reasoning_effort`; `model_catalog.py drift` compares
the pins with the daily catalog. The observed Desktop 0.169 spawn tool still accepts neither,
so a general spawned subagent cannot be switched; the router states the intended
`model · effort` instead of claiming a switch. Live confirmation that Codex applies a wrapper's
model remains pending until the usage limit resets.

