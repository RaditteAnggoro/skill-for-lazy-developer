"""Shadow mode for Lazy Developer model routing: record, never change.

Next to each delegated or main-session task, the router records the tier and effort it
would choose and the model and effort that actually ran. Nothing is switched. The ledger
lives in the shared Lazy Developer cache directory and holds only workflow names, flags,
tiers, efforts, and model names, never prompt, file, or output text.

Recording is opt-in: `enable` creates a marker in the cache directory, `disable` removes it,
and `record` writes nothing while the marker is absent.
Usage:
  python3 routing_shadow.py enable|disable|status
  python3 routing_shadow.py record --host codex --workflow systematic-debugging
      --ran-model gpt-6.2-sol --ran-effort medium [--risk financial] [--small] [--phase plan]
  python3 routing_shadow.py report [--markdown]
On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model_catalog  # noqa: E402  (same directory)
import model_routing  # noqa: E402

LEDGER = "shadow-ledger.jsonl"
ROTATED = "shadow-ledger.1.jsonl"
MARKER = "shadow-enabled"
LEDGER_LIMIT = 1024 * 1024
MIN_TASKS = 50
MIN_DAYS = 14
SAFE = re.compile(r"[^A-Za-z0-9._-]")


def _clean(value, limit=64):
    return SAFE.sub("", str(value or ""))[:limit]


def enabled(directory):
    return (directory / MARKER).exists()


def record(directory, host, workflow, ran_model, ran_effort, risks=(), small=False, phase=None,
           now=None, policy=None):
    """Append one comparison line; return it, or None when shadow mode is off."""
    if not enabled(directory):
        return None
    policy = policy or model_routing.load_policy()
    workflow = workflow if workflow in policy["workflows"] else "unknown"
    risks = sorted(r for r in set(risks) if r in policy["risk_flags"])
    recommended = model_routing.choose(workflow, phase=phase, risks=risks, small=small, policy=policy, host=host)
    effort = ran_effort if ran_effort in policy["efforts"] + ["ultra"] else None
    line = {
        "ts": (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat(),
        "host": host, "workflow": workflow, "risks": risks, "small": bool(small),
        "recommended": {"tier": recommended["tier"], "effort": recommended["effort"]},
        "ran": {"model": _clean(ran_model) or "unknown", "tier": model_routing.session_tier(ran_model, policy, effort),
                "effort": effort},
    }
    directory.mkdir(parents=True, exist_ok=True)
    ledger = directory / LEDGER
    if ledger.exists() and ledger.stat().st_size > LEDGER_LIMIT:
        ledger.replace(directory / ROTATED)
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line) + "\n")
    return line


def load(directory):
    lines = []
    for name in (ROTATED, LEDGER):
        try:
            text = (directory / name).read_text(encoding="utf-8")
        except OSError:
            continue
        for raw in text.splitlines():
            try:
                item = json.loads(raw)
            except ValueError:
                continue
            if isinstance(item, dict) and isinstance(item.get("recommended"), dict) and isinstance(item.get("ran"), dict):
                lines.append(item)
    return lines


def summarize(lines, policy=None):
    """Agreement, mismatches, and suspected under-tiering over recorded tasks."""
    policy = policy or model_routing.load_policy()
    tiers, efforts = policy["tiers"], policy["efforts"] + ["ultra"]
    result = {"tasks": len(lines), "days": 0, "agree": 0, "tier_agree": 0, "under": 0, "over": 0,
              "unknown_tier": 0, "under_floor": 0, "mismatches": {}, "ready": False}
    stamps = []
    for item in lines:
        try:
            stamps.append(datetime.fromisoformat(str(item.get("ts"))))
        except ValueError:
            pass
        rec, ran = item["recommended"], item["ran"]
        if ran.get("tier") not in tiers or rec.get("tier") not in tiers:
            result["unknown_tier"] += 1
            continue
        gap = model_routing.rank(ran["tier"], policy) - model_routing.rank(rec["tier"], policy)
        if ran["tier"] == rec["tier"]:
            result["tier_agree"] += 1
            if ran.get("effort") == rec.get("effort"):
                result["agree"] += 1
        elif gap < 0:
            result["under"] += 1
        else:
            result["over"] += 1
        below_effort = ran.get("effort") in efforts and rec.get("effort") in efforts and \
            efforts.index(ran["effort"]) < efforts.index(rec["effort"])
        if item.get("risks") and (gap < 0 or below_effort):
            result["under_floor"] += 1
        if ran["tier"] != rec["tier"] or ran.get("effort") != rec.get("effort"):
            key = "{}: {} · {} -> {} · {}".format(item.get("workflow"), rec["tier"], rec.get("effort"),
                                                   ran["tier"], ran.get("effort"))
            result["mismatches"][key] = result["mismatches"].get(key, 0) + 1
    if len(stamps) >= 2:
        result["days"] = (max(stamps) - min(stamps)).days
    result["ready"] = result["tasks"] >= MIN_TASKS or result["days"] >= MIN_DAYS
    return result


def markdown(summary):
    known = summary["tasks"] - summary["unknown_tier"]

    def share(count):
        return "{} ({:.0%})".format(count, count / known) if known else str(count)

    rows = [
        "| Measure | Value |", "| --- | --- |",
        "| Tasks recorded | {} |".format(summary["tasks"]),
        "| Days covered | {} |".format(summary["days"]),
        "| Tier and effort agree | {} |".format(share(summary["agree"])),
        "| Tier agrees | {} |".format(share(summary["tier_agree"])),
        "| Ran below recommendation (suspected under-tiering) | {} |".format(share(summary["under"])),
        "| Ran above recommendation | {} |".format(share(summary["over"])),
        "| Risk-flagged task ran below its floor | {} |".format(summary["under_floor"]),
        "| Model outside the tier families | {} |".format(summary["unknown_tier"]),
        "| Enough data ({}+ tasks or {}+ days) | {} |".format(MIN_TASKS, MIN_DAYS, "yes" if summary["ready"] else "no"),
    ]
    if summary["mismatches"]:
        rows += ["", "| Mismatch (recommended -> ran) | Count |", "| --- | --- |"]
        for key, count in sorted(summary["mismatches"].items(), key=lambda kv: (-kv[1], kv[0])):
            rows.append("| {} | {} |".format(key, count))
    return "\n".join(rows)


def main(argv=None, env=None):
    parser = argparse.ArgumentParser(description="Lazy Developer routing shadow mode")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("enable", "disable", "status"):
        sub.add_parser(name)
    rec = sub.add_parser("record")
    rec.add_argument("--host", choices=["claude", "codex"], required=True)
    rec.add_argument("--workflow", required=True)
    rec.add_argument("--ran-model", required=True)
    rec.add_argument("--ran-effort")
    rec.add_argument("--risk", action="append", default=[])
    rec.add_argument("--small", action="store_true")
    rec.add_argument("--phase")
    rep = sub.add_parser("report")
    rep.add_argument("--markdown", action="store_true")
    args = parser.parse_args(argv)
    directory = model_catalog.cache_dir(env)
    if args.command == "enable":
        directory.mkdir(parents=True, exist_ok=True)
        (directory / MARKER).touch()
        print("shadow mode on; ledger {}".format(directory / LEDGER))
    elif args.command == "disable":
        (directory / MARKER).unlink(missing_ok=True)
        print("shadow mode off; existing ledger kept")
    elif args.command == "status":
        print("shadow mode {}; {} tasks recorded".format("on" if enabled(directory) else "off", len(load(directory))))
    elif args.command == "record":
        line = record(directory, args.host, args.workflow, args.ran_model, args.ran_effort,
                      args.risk, args.small, args.phase)
        print("not recorded (shadow mode off)" if line is None else "recorded")
    else:
        summary = summarize(load(directory))
        print(markdown(summary) if args.markdown else json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
