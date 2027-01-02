"""Deterministic tier and effort policy for Lazy Developer model routing.

Standard library only, so it runs wherever the skill is installed. It never calls a model.
Usage:
  python3 model_routing.py choose --workflow systematic-debugging [--posture economy]
      [--phase plan] [--risk financial] [--escalated [N]] [--multi-module] [--interpret] [--small]
      [--host claude|codex]
  python3 model_routing.py escalate [--log failing-output.txt] [--refuted 2] [--fix-attempts 2]
      [--escalations-used 0] [--tier senior] [--risk-found] [--contradictory] [--verified]
On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
import json
import re
from pathlib import Path
import sys

DATA = Path(__file__).resolve().parents[1] / "references" / "model-tiers.json"
sys.path.insert(0, str(Path(__file__).resolve().parent))


def load_policy(path=DATA):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _clamp(index, size):
    return max(0, min(size - 1, index))


def rank(tier, policy):
    """Position on the escalation ladder; a side tier (visual) sits at its anchor's rung."""
    return policy["ladder"].index(policy.get("side_tiers", {}).get(tier, tier))


def tier_effort(tier, policy, host=None):
    if host:
        return policy["hosts"][host]["efforts"][tier]
    return policy["default_effort"][tier]


def floor_effort(policy, host=None):
    """The risk floor's effort; a host may set its own."""
    floor = policy["risk_floor"]
    return floor.get("host_efforts", {}).get(host, floor["effort"])


def choose(workflow, posture=None, phase=None, risks=(), escalated=0, multi_module=False,
           interpret=False, small=False, policy=None, host=None):
    """Return the tier, effort, and reasons for one unit of work.

    `escalated` counts automatic escalation steps taken so far (True counts as one). With `host`,
    the effort is that host's effort for the tier; without it, the shared default effort.
    """
    policy = policy or load_policy()
    ladder, efforts = policy["ladder"], policy["efforts"]
    reasons = []

    entry = policy["workflows"].get(workflow)
    if entry is None:
        entry = {"default": "standard", "kind": "unknown"}
        reasons.append("unknown workflow: standard default")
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
        tier = ladder[0]
        reasons.append("small, well-defined change")

    name = posture or policy["default_posture"]
    if name not in policy["postures"]:
        reasons.append("unknown posture {!r}: {}".format(name, policy["default_posture"]))
        name = policy["default_posture"]
    rules = policy["postures"][name]
    allowed_kinds = rules.get("shift_only_for")
    if rules["shift"] and (allowed_kinds is None or entry.get("kind") in allowed_kinds):
        shifted = ladder[_clamp(rank(tier, policy) + rules["shift"], len(ladder))]
        if shifted != tier:
            reasons.append("posture {} moves {} to {}".format(name, tier, shifted))
        tier = shifted

    steps = int(escalated or 0)
    if steps:
        target = _clamp(rank(tier, policy) + steps, len(ladder))
        if ladder[target] != tier:
            reasons.append("escalated {} step(s) to {}".format(steps, ladder[target]))
            tier = ladder[target]
        if rank(tier, policy) + steps > len(ladder) - 1:
            reasons.append("at the top tier: a further step needs the user's approval")
    effort = tier_effort(tier, policy, host)

    floor_needed = "floor" in entry or set(risks) & set(policy["risk_flags"])
    if floor_needed:
        floor, least = policy["risk_floor"], floor_effort(policy, host)
        if rank(tier, policy) < rank(floor["tier"], policy):
            tier = floor["tier"]
            effort = tier_effort(tier, policy, host)
        if efforts.index(effort) < efforts.index(least):
            effort = least
        reasons.append("risk floor {} · {}".format(floor["tier"], least))

    ceiling = rules["ceiling"]
    if rank(tier, policy) > rank(ceiling["tier"], policy):
        tier = ceiling["tier"]
        reasons.append("capped at posture ceiling {}".format(ceiling["tier"]))
    if efforts.index(effort) > efforts.index(ceiling["effort"]):
        effort = ceiling["effort"]
        reasons.append("capped at posture ceiling {} · {}".format(ceiling["tier"], ceiling["effort"]))

    if effort in policy["never_automatic_efforts"]:
        raise AssertionError("policy produced a never-automatic effort")
    return {"tier": tier, "effort": effort, "posture": name,
            "label": "{} · {}".format(tier, effort), "reasons": reasons}


def session_tiers(model, policy, effort=None):
    """Every tier whose families include the session model (opus serves senior, architect, critical).

    When one model serves several tiers, its effort tells them apart: tiers below the session's effort
    are left out. Without a known effort, only the lightest tier is left out.
    """
    words = set(re.split(r"[^a-z0-9]+", (model or "").casefold()))
    found, levels = {}, policy["efforts"] + ["ultra"]
    for host in policy["hosts"].values():
        for families in (host["families"], host.get("ask_first", {}).get("families", {})):
            for tier in policy["tiers"]:
                if words & set(families.get(tier, [])):
                    found.setdefault(tier, levels.index(host["efforts"][tier]))
    if len(found) < 2:
        return list(found)
    if effort not in levels:
        return [tier for tier in found if tier != policy["ladder"][0]]
    needed = min(levels.index(effort), max(found.values()))
    return [tier for tier, level in found.items() if level >= needed]


def session_tier(model, policy, effort=None):
    """The lowest tier a session model serves (for example claude-opus-5-5 -> senior), or None."""
    found = session_tiers(model, policy, effort)
    ladder_tiers = [t for t in found if t in policy["ladder"]]
    if ladder_tiers:
        return min(ladder_tiers, key=lambda t: rank(t, policy))
    return found[0] if found else None


def recommend(session_model, session_effort, workflow, policy=None, **flags):
    """Return a recommendation for the main session, or None when it fits well enough."""
    policy = policy or load_policy()
    task = choose(workflow, policy=policy, **flags)
    served = session_tiers(session_model, policy, session_effort)
    if not served:
        return None  # unknown model: never nag
    current = session_tier(session_model, policy, session_effort)
    levels = policy["efforts"]
    weak = session_effort in levels and levels.index(session_effort) < levels.index(
        tier_effort("senior", policy, flags.get("host")))
    low = min(rank(t, policy) for t in served)
    high = max(rank(t, policy) for t in served)
    wanted = rank(task["tier"], policy)
    protected = "floor" in policy["workflows"].get(workflow, {}) or bool(
        set(flags.get("risks") or ()) & set(policy["risk_flags"]))
    reason, direction = None, None
    # A strong model at low or medium effort is still below the floor.
    if protected and (high < wanted or weak):
        reason, direction = "below the risk floor", "higher"
    elif low - wanted >= 2:
        reason, direction = "two tiers away", "lower"
    elif wanted - high >= 2:
        reason, direction = "two tiers away", "higher"
    elif session_effort in policy["never_automatic_efforts"] and task["tier"] == policy["ladder"][0]:
        reason, direction = "{} effort for light work".format(session_effort), "lower"
    if reason is None:
        return None
    return {"suggest": task["label"], "session": "{} · {}".format(current, session_effort or "default"),
            "direction": direction, "reason": reason}


# Environment blockers: escalating the model never fixes these, so only the affected step pauses.
# HTTP codes count only after "HTTP" or before their reason phrase, so "expected status 403 but was 200"
# stays a test failure.
BLOCKERS = (
    ("usage-limit", r"usage limit|rate limit(?:ed)?|quota (?:exceeded|exhausted|reached)|too many requests"
                    r"|try again (?:at|in|later)|\bhttp\S*\W{0,3}429\b"),
    ("credential", r"authentication (?:required|failed)|invalid api key|not logged in|login required"
                   r"|\bhttp\S*\W{0,3}401\b|\b401\W{0,3}unauthori[sz]ed"),
    ("permission", r"permission denied|operation not permitted|\beacces\b|\beperm\b|access (?:is )?denied"
                   r"|\bhttp\S*\W{0,3}403\b|\b403\W{0,3}forbidden"),
    ("dependency", r"no module named|modulenotfounderror|cannot find module|command not found"
                   r"|could not resolve dependencies|unable to locate package|is not installed"),
    ("service", r"connection refused|econnrefused|could not connect to|name or service not known"
                r"|temporary failure in name resolution|service unavailable|\bhttp\S*\W{0,3}503\b"),
)
REASONING = r"assertionerror|assertion failed|\bfailed\b|\bfailures?\b|expected\b.{0,80}\b(?:got|but was|actual)\b" \
            r"|traceback \(most recent call last\)|\berror:"
LOG_LIMIT = 2 * 1024 * 1024


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _records(text):
    """Split a log into records: one per JSON transcript line, else the whole text."""
    lines = text.splitlines()
    parsed = []
    for line in lines:
        try:
            parsed.append(" ".join(_strings(json.loads(line))))
        except ValueError:
            parsed.append(None)
    if lines and sum(item is not None for item in parsed) * 2 >= len(lines):
        return [item for item in parsed if item]
    return [text]


def classify_failure(text):
    """Classify the latest failing record: environment blocker, reasoning failure, or none."""
    for record in reversed(_records(text or "")):
        lowered = record.casefold()
        for kind, pattern in BLOCKERS:
            if re.search(pattern, lowered):
                return {"class": "environment", "kind": kind}
        if re.search(REASONING, lowered):
            return {"class": "reasoning", "kind": None}
    return {"class": "none", "kind": None}


def escalation_action(failure=None, refuted=0, fix_attempts=0, escalations_used=0, risk_found=False,
                      contradictory=False, verified=False, tier=None, policy=None):
    """Apply the escalation table in model-routing.md: up to the automatic step limit, then ask."""
    policy = policy or load_policy()
    failure = failure or {"class": "unknown", "kind": None}  # no log given: trust the counts
    if verified:
        return {"action": "stop", "reason": "task verified"}
    if failure["class"] == "environment":
        return {"action": "pause-step", "reason": "{} blocker: confirm it, continue independent work, report it; "
                                                  "never escalate".format(failure["kind"])}
    if risk_found:
        return {"action": "add-risk", "reason": "risk discovered: rerun choose with --risk and extend verification"}
    if contradictory:
        return {"action": "independent-review",
                "reason": "contradictory findings: one independent architect-tier reviewer"}
    trigger = None
    if refuted >= 2:
        trigger = "cause unknown after two refuted hypotheses"
    elif fix_attempts >= 2 and failure["class"] in ("reasoning", "unknown"):
        trigger = "the same test still fails after two fix attempts"
    if trigger is None:
        return {"action": "continue", "reason": "no escalation condition met"}
    limit = policy["limits"]["automatic_escalation_steps"]
    if escalations_used >= limit:
        return {"action": "ask", "reason": "{}; {} automatic escalations used, pause this failure, continue independent work, report it".format(
            trigger, limit)}
    if tier and rank(tier, policy) == len(policy["ladder"]) - 1:
        return {"action": "ask", "reason": trigger + "; already at critical, max effort or Fable needs approval"}
    return {"action": "escalate", "reason": "{}; rerun choose with --escalated {}".format(trigger, escalations_used + 1)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lazy Developer model routing policy")
    sub = parser.add_subparsers(dest="command", required=True)
    pick = sub.add_parser("choose", help="choose a tier and effort")
    pick.add_argument("--workflow", required=True)
    pick.add_argument("--posture")
    pick.add_argument("--phase")
    pick.add_argument("--risk", action="append", default=[])
    pick.add_argument("--escalated", type=int, nargs="?", const=1, default=0,
                      help="automatic escalation steps taken so far (bare flag = 1)")
    pick.add_argument("--host", choices=["claude", "codex"], help="use that host's effort for the tier")
    pick.add_argument("--multi-module", action="store_true")
    pick.add_argument("--interpret", action="store_true")
    pick.add_argument("--small", action="store_true")
    pick.add_argument("--json", action="store_true")
    advise = sub.add_parser("recommend", help="advise on the main session model, never switch it")
    advise.add_argument("--session-model", required=True)
    advise.add_argument("--session-effort")
    advise.add_argument("--workflow", required=True)
    advise.add_argument("--posture")
    advise.add_argument("--phase")
    advise.add_argument("--risk", action="append", default=[])
    advise.add_argument("--small", action="store_true")
    advise.add_argument("--host", choices=["claude", "codex"], help="also name the host picker model and effort")
    esc = sub.add_parser("escalate", help="apply the escalation table to the latest failure")
    esc.add_argument("--log", help="failing output or transcript (text or JSONL); only its class is printed")
    esc.add_argument("--refuted", type=int, default=0, help="hypotheses refuted so far")
    esc.add_argument("--fix-attempts", type=int, default=0, help="fix attempts on the same failing test")
    esc.add_argument("--escalations-used", type=int, default=0)
    esc.add_argument("--tier", help="the current tier, so the top tier asks instead of escalating")
    esc.add_argument("--risk-found", action="store_true")
    esc.add_argument("--contradictory", action="store_true")
    esc.add_argument("--verified", action="store_true")
    esc.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "escalate":
        failure = None
        if args.log:
            with open(args.log, "rb") as handle:
                handle.seek(0, 2)
                handle.seek(max(0, handle.tell() - LOG_LIMIT))
                failure = classify_failure(handle.read().decode("utf-8", "replace"))
        result = escalation_action(failure, args.refuted, args.fix_attempts, args.escalations_used,
                                   args.risk_found, args.contradictory, args.verified, args.tier)
        if failure is not None:
            result["failure"] = failure
        print(json.dumps(result) if args.json else "{}: {}".format(result["action"], result["reason"]))
        return 0
    if args.command == "recommend":
        advice = recommend(args.session_model, args.session_effort, args.workflow, posture=args.posture,
                           phase=args.phase, risks=args.risk, small=args.small, host=args.host)
        if advice is None:
            print("no recommendation")
            return 0
        label = advice["suggest"]
        if args.host:
            import model_catalog  # same directory; imported lazily because it imports this module
            tier, effort = advice["suggest"].split(" · ")
            result = model_catalog.resolve(model_catalog.cache_dir(), model_catalog.default_codex_home(),
                                           args.host, tier, effort)
            label = "{} [{}]".format(model_catalog.picker_label(result), advice["suggest"])
        print("suggest {} (session {}; {})".format(label, advice["session"], advice["reason"]))
        return 0
    result = choose(args.workflow, args.posture, args.phase, args.risk, args.escalated,
                    args.multi_module, args.interpret, args.small, host=args.host)
    print(json.dumps(result) if args.json else result["label"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
