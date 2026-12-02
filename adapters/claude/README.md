# Claude Code lifecycle adapter

This adapter uses Claude Code's user-level `settings.json` hook schema for the same
Engram memory runtime as Codex. It is the final host increment in Phase 3.

## Project instructions

Claude Code already injects the list of installed skills, so the full routing table in
`AGENTS.snippet.md` is duplicate context there. Paste the shorter
[`CLAUDE.snippet.md`](CLAUDE.snippet.md) into the project's `CLAUDE.md` (or the
user-level `~/.claude/CLAUDE.md`) instead. It keeps routing, host-skill overlap, resume,
handoff shape, and tone rules, and links to the shared voice reference.

## Optional model routing hook

An opt-in `PreToolUse` hook gives a general-purpose subagent the default tier's model
and effort (`standard` → `sonnet` · `medium`) when the Agent call names no model, so it does not silently inherit
an expensive session model. It is a floor, not a cage: an explicit model or a named
subagent type (such as the `ld-*` roles) is left unchanged.

```sh
python scripts/install_claude_adapter.py install-routing --claude-home "$HOME/.claude" --dry-run
python scripts/install_claude_adapter.py install-routing --claude-home "$HOME/.claude"
python scripts/install_claude_adapter.py check-routing --claude-home "$HOME/.claude"
python scripts/install_claude_adapter.py uninstall-routing --claude-home "$HOME/.claude"
```

- It never returns a permission decision, so deny and ask rules and the normal permission
  flow still apply. It always exits 0 and fails open.
- The Agent tool input has no effort field, so the hook sets the model only.
- It skips aliases the daily catalog marks unavailable or that you declared absent.
- The local ledger (`~/.cache/lazy-developer/routing-ledger.jsonl`) stores time, subagent
  type, model, and whether it was filled, never prompts or descriptions.
- `LAZY_DEV_ROUTING_HOOK=off` disables it; `LAZY_DEV_SUBAGENT_TIER=light` changes the default.
- The install prints a `verify` command; run it once to confirm the hook outputs a model.

## Hooks

- `SessionStart`: recalls a bounded Engram context before the first prompt.
- `UserPromptSubmit`: handles explicit remember, show, project opt-out, and
  confirmation-gated forget controls.
- `Stop`: writes a bounded handoff from `last_assistant_message`; it is verified only
  with linked transcript evidence.

The runtime is shared with the Codex adapter and is fail-open.

## Setup

Prerequisites:

- Claude Code with hooks support;
- Engram installed or an absolute binary path;
- Python 3.9+;
- an Engram project in the repository (`.engram/config.json`):

```sh
engram init <project-name>
```

Install:

```sh
python scripts/install_claude_adapter.py check --claude-home "$HOME/.claude"
python scripts/install_claude_adapter.py install \
  --claude-home "$HOME/.claude" \
  --engram-bin "$(command -v engram)"
```

This writes:

- `~/.claude/settings.json` (merged with existing settings and hooks);
- `~/.claude/companion-memory/memory_runtime.py`;
- `~/.claude/companion-memory/config.json`.

Existing settings are backed up. The installer does not edit project settings; it
uses the user scope so it works across projects. Review the added commands before
enabling them; Claude Code runs command hooks from user settings.

Verify:

```sh
python scripts/install_claude_adapter.py check \
  --claude-home "$HOME/.claude" \
  --project /path/to/repository
```

## Controls

```text
Remember this: billing uses PostgreSQL.
Show what you remember.
Do not remember this project.
Forget the billing decision.
```

`Forget` requires a second confirmation before deletion.

## Uninstall and rollback

```sh
python scripts/install_claude_adapter.py uninstall --claude-home "$HOME/.claude"
python scripts/install_claude_adapter.py rollback \
  --claude-home "$HOME/.claude" --backup <backup-directory>
```

Uninstall removes only this adapter's handlers and private runtime/config files.

## Optional specialist roles

Project-scoped role wrappers are generated under `.claude/agents/` from
`.agents/roles/`. They use only `Read, Grep, Glob` and do not install into user home or
global settings.

```sh
python scripts/render_agent_adapters.py --host claude --check
```

Confirm that the installed Claude Code version discovers project subagents and restart
or trust-review as required. Claude authentication is host state; this repository does
not create or store it. The wrappers are read-only by policy, not by a claim of runtime
sandboxing.

## Verification status

The hook configuration and shared runtime are unit-tested with real Claude hook JSON
shapes. **No Claude Code binary or authenticated session is available on this machine**,
so live model delivery is explicitly unverified. Details are in
[`docs/CLAUDE_ADAPTER_EVIDENCE.md`](../../docs/CLAUDE_ADAPTER_EVIDENCE.md).
