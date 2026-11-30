"""Deterministic tier and effort policy for Lazy Developer model routing.

Standard library only, so it runs wherever the skill is installed. It never calls a model.
Usage:
  python3 model_routing.py choose --workflow systematic-debugging [--posture economy]
      [--phase plan] [--risk financial] [--escalated] [--multi-module] [--interpret] [--small]
  python3 model_routing.py escalate [--log failing-output.txt] [--refuted 2] [--fix-attempts 2]
      [--escalations-used 0] [--risk-found] [--contradictory] [--verified]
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


def session_tier(model, policy):
    """Map a session model name (for example claude-opus-5-5 or gpt-6.2-sol) to a tier."""
    words = set(re.split(r"[^a-z0-9]+", (model or "").casefold()))
    for host in policy["hosts"].values():
        for groups in (host["families"], host.get("pending_evaluation", {})):
            for tier, families in groups.items():
                if words & set(families):
                    return tier
    return None


def recommend(session_model, session_effort, workflow, policy=None, **flags):
    """Return a recommendation for the main session, or None when it fits well enough."""
    policy = policy or load_policy()
    task = choose(workflow, policy=policy, **flags)
    current = session_tier(session_model, policy)
    if current is None:
        return None  # unknown or special-purpose model: never nag
    tiers = policy["tiers"]
    gap = tiers.index(current) - tiers.index(task["tier"])
    protected = "floor" in policy["workflows"].get(workflow, {}) or bool(
        set(flags.get("risks") or ()) & set(policy["risk_flags"]))
    reason = None
    if protected and gap < 0:
        reason = "below the risk floor"
    elif abs(gap) >= 2:
        reason = "two tiers away"
    elif session_effort in policy["never_automatic_efforts"] and task["tier"] == tiers[0]:
        reason = "{} effort for light work".format(session_effort)
    if reason is None:
        return None
    return {"suggest": task["label"], "session": "{} · {}".format(current, session_effort or "default"),
            "direction": "higher" if gap < 0 else "lower", "reason": reason}


# Environment blockers: escalating the model never fixes these, so they are reported instead.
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
                      contradictory=False, verified=False, policy=None):
    """Apply the escalation table in model-routing.md; never more than one automatic step."""
    policy = policy or load_policy()
    failure = failure or {"class": "unknown", "kind": None}  # no log given: trust the counts
    if verified:
        return {"action": "stop", "reason": "task verified"}
    if failure["class"] == "environment":
        return {"action": "report-blocker", "reason": "{} blocker; never escalate".format(failure["kind"])}
    if risk_found:
        return {"action": "add-risk", "reason": "risk discovered: rerun choose with --risk and extend verification"}
    if contradictory:
        return {"action": "independent-review", "reason": "contradictory findings: one independent deep-tier reviewer"}
    trigger = None
    if refuted >= 2:
        trigger = "cause unknown after two refuted hypotheses"
    elif fix_attempts >= 2 and failure["class"] in ("reasoning", "unknown"):
        trigger = "the same test still fails after two fix attempts"
    if trigger is None:
        return {"action": "continue", "reason": "no escalation condition met"}
    if escalations_used >= policy["limits"]["automatic_escalation_steps"]:
        return {"action": "ask", "reason": trigger + "; automatic escalation already used, ask the user"}
    return {"action": "escalate", "reason": trigger + "; rerun choose with --escalated once"}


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
                                   args.risk_found, args.contradictory, args.verified)
        if failure is not None:
            result["failure"] = failure
        print(json.dumps(result) if args.json else "{}: {}".format(result["action"], result["reason"]))
        return 0
    if args.command == "recommend":
        advice = recommend(args.session_model, args.session_effort, args.workflow, posture=args.posture,
                           phase=args.phase, risks=args.risk, small=args.small)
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
                    args.multi_module, args.interpret, args.small)
    print(json.dumps(result) if args.json else result["label"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
