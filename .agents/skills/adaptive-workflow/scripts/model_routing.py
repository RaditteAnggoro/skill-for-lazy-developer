"""Deterministic tier and effort policy for Lazy Developer model routing.

Standard library only, so it runs wherever the skill is installed. It never calls a model.
Usage:
  python3 model_routing.py choose --workflow systematic-debugging [--posture economy]
      [--phase plan] [--risk financial] [--escalated] [--multi-module] [--interpret] [--small]
On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
import json
from pathlib import Path
import sys

DATA = Path(__file__).resolve().parents[1] / "references" / "model-tiers.json"


def load_policy(path=DATA):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _clamp(index, size):
    return max(0, min(size - 1, index))


def choose(workflow, posture=None, phase=None, risks=(), escalated=False, multi_module=False,
           interpret=False, small=False, policy=None):
    """Return the tier, effort, and reasons for one unit of work."""
    policy = policy or load_policy()
    tiers, efforts = policy["tiers"], policy["efforts"]
    reasons = []

    entry = policy["workflows"].get(workflow)
    if entry is None:
        entry = {"default": "balanced", "kind": "unknown"}
        reasons.append("unknown workflow: balanced default")
    tier = entry["default"]
    if phase and phase in entry.get("phases", {}):
        tier = entry["phases"][phase]
        reasons.append("phase {} uses {}".format(phase, tier))
    if multi_module and "multi_module" in entry:
        tier = entry["multi_module"]
        reasons.append("multi-module scope")
    if interpret and "interpretation" in entry:
        tier = entry["interpretation"]
        reasons.append("results need interpretation")
    if small and entry.get("kind") in policy["small_change_kinds"]:
        tier = tiers[0]
        reasons.append("small, well-defined change")

    name = posture or policy["default_posture"]
    if name not in policy["postures"]:
        reasons.append("unknown posture {!r}: {}".format(name, policy["default_posture"]))
        name = policy["default_posture"]
    rules = policy["postures"][name]
    allowed_kinds = rules.get("shift_only_for")
    if rules["shift"] and (allowed_kinds is None or entry.get("kind") in allowed_kinds):
        shifted = tiers[_clamp(tiers.index(tier) + rules["shift"], len(tiers))]
        if shifted != tier:
            reasons.append("posture {} moves {} to {}".format(name, tier, shifted))
        tier = shifted
    effort = policy["default_effort"][tier]

    if escalated:
        if tier != tiers[-1]:
            tier = tiers[tiers.index(tier) + 1]
            effort = policy["default_effort"][tier]
            reasons.append("escalated one tier")
        else:
            effort = efforts[_clamp(efforts.index(effort) + 1, len(efforts))]
            reasons.append("escalated effort")

    floor_needed = "floor" in entry or set(risks) & set(policy["risk_flags"])
    if floor_needed:
        floor = policy["risk_floor"]
        if tiers.index(tier) < tiers.index(floor["tier"]):
            tier = floor["tier"]
        if efforts.index(effort) < efforts.index(floor["effort"]):
            effort = floor["effort"]
        reasons.append("risk floor {} · {}".format(floor["tier"], floor["effort"]))

    ceiling = rules["ceiling"]
    if tiers.index(tier) > tiers.index(ceiling["tier"]):
        tier = ceiling["tier"]
    if efforts.index(effort) > efforts.index(ceiling["effort"]):
        effort = ceiling["effort"]
        reasons.append("capped at posture ceiling {} · {}".format(ceiling["tier"], ceiling["effort"]))

    if effort in policy["never_automatic_efforts"]:
        raise AssertionError("policy produced a never-automatic effort")
    return {"tier": tier, "effort": effort, "posture": name,
            "label": "{} · {}".format(tier, effort), "reasons": reasons}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lazy Developer model routing policy")
    sub = parser.add_subparsers(dest="command", required=True)
    pick = sub.add_parser("choose", help="choose a tier and effort")
    pick.add_argument("--workflow", required=True)
    pick.add_argument("--posture")
    pick.add_argument("--phase")
    pick.add_argument("--risk", action="append", default=[])
    pick.add_argument("--escalated", action="store_true")
    pick.add_argument("--multi-module", action="store_true")
    pick.add_argument("--interpret", action="store_true")
    pick.add_argument("--small", action="store_true")
    pick.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = choose(args.workflow, args.posture, args.phase, args.risk, args.escalated,
                    args.multi_module, args.interpret, args.small)
    print(json.dumps(result) if args.json else result["label"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
