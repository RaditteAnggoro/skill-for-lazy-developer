"""Claude Code PreToolUse hook: give a general-purpose subagent a default model tier.

Floor, not cage: an Agent call that already names a model, or that targets a named
subagent type (whose own definition decides), is left unchanged. Only a general-purpose
delegation without a model gets the configured default tier's alias and effort, so it does not
silently inherit an expensive session model.

Safety: the hook never returns a permission decision, so Claude Code's normal permission
flow (including deny and ask rules) still applies. It always exits 0 and fails open: any
error leaves the call untouched. The local ledger records only time, subagent type,
model, and whether it was filled, never the prompt or description.

Environment: LAZY_DEV_ROUTING_HOOK=off disables it; LAZY_DEV_SUBAGENT_TIER overrides the
default tier; LAZY_DEV_CACHE_DIR overrides the ledger and catalog location.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LEDGER_LIMIT = 1024 * 1024
GENERAL_PURPOSE = {None, "", "general-purpose"}


def cache_dir(env):
    if env.get("LAZY_DEV_CACHE_DIR"):
        return Path(env["LAZY_DEV_CACHE_DIR"])
    if sys.platform.startswith("win"):
        return Path(env.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "lazy-developer"
    return Path(env.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "lazy-developer"


def load_config():
    try:
        return json.loads((HERE / "model_routing_config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"default_tier": "standard",
                "aliases": {"routine": "haiku", "visual": "sonnet", "standard": "sonnet", "senior": "opus",
                            "architect": "opus", "critical": "opus"},
                "efforts": {"routine": "low", "visual": "medium", "standard": "medium", "senior": "high",
                            "architect": "xhigh", "critical": "xhigh"}}


def blocked_aliases(directory):
    """Claude aliases the daily catalog marks unavailable or the user declared absent."""
    try:
        catalog = json.loads((directory / "model-catalog.json").read_text(encoding="utf-8"))
        entry = catalog["entries"]["claude|default|local"]
        return set(entry.get("unavailable", {})) | set(entry.get("declared_unavailable", []))
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def record(directory, subagent_type, model, filled):
    try:
        directory.mkdir(parents=True, exist_ok=True)
        ledger = directory / "routing-ledger.jsonl"
        if ledger.exists() and ledger.stat().st_size > LEDGER_LIMIT:
            ledger.replace(directory / "routing-ledger.1.jsonl")
        line = {"ts": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), "host": "claude",
                "subagent_type": subagent_type or "general-purpose", "model": model or "inherit", "filled": filled}
        with ledger.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line) + "\n")
    except OSError:
        pass


def decide(payload, env, config):
    """Return the updated tool input, or None to leave the call unchanged."""
    if payload.get("tool_name") != "Agent":
        return None, None
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None, None
    subagent_type = tool_input.get("subagent_type")
    if tool_input.get("model") or subagent_type not in GENERAL_PURPOSE:
        return None, (subagent_type, tool_input.get("model"), False)
    tier = env.get("LAZY_DEV_SUBAGENT_TIER") or config.get("default_tier", "standard")
    alias = config.get("aliases", {}).get(tier)
    if not alias or alias in blocked_aliases(cache_dir(env)):
        return None, (subagent_type, None, False)
    updated = dict(tool_input, model=alias)
    effort = config.get("efforts", {}).get(tier)
    if effort and not tool_input.get("effort"):
        updated["effort"] = effort  # an effort the caller named always wins
    return updated, (subagent_type, alias, True)


def main(stdin=sys.stdin, stdout=sys.stdout, env=None):
    env = os.environ if env is None else env
    try:
        if env.get("LAZY_DEV_ROUTING_HOOK", "").casefold() == "off":
            return 0
        payload = json.load(stdin)
        updated, note = decide(payload, env, load_config())
        if note is not None:
            record(cache_dir(env), *note)
        if updated is not None:
            json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": updated}}, stdout)
    except Exception:  # fail open: never block or alter a call because of a hook error
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
