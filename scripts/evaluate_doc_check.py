"""Score check_docs.py against a project whose documentation was made stale in known places.

tests/fixtures/stale-docs/ was written by an agent that had not seen the checker: 16 planted
stale statements of eight kinds and a list of true statements that look suspicious. Counts and
defaults are planted too, although the checker does not read them; they are reported as
"needs a reader" so the gap stays visible.
"""

import argparse
import json
import sys

from scripts.evaluate_project_search import ROOT, load

FIXTURE = ROOT / "tests/fixtures/stale-docs"
NEEDS_READER = {"count", "default_or_version"}


def evaluate(fixture=FIXTURE):
    checker = load("check_docs", ROOT / ".agents/skills/source-checked-docs/scripts/check_docs.py")
    truth = json.loads((fixture / "planted.json").read_text(encoding="utf-8"))
    report = checker.run((fixture / "project").resolve())
    reported = {(item["file"], item["line"]) for item in report["findings"] if item["severity"] == "error"}
    planted = {(item["document"], item["line"]): item for item in truth["planted"]}
    rows = [{"id": item["id"], "kind": item["kind"], "where": "{}:{}".format(*place),
             "result": "found" if place in reported else "needs_reader" if item["kind"] in NEEDS_READER else "missed"}
            for place, item in sorted(planted.items(), key=lambda pair: pair[1]["id"])]
    traps = {(item["document"], item["line"]) for item in truth["true_traps"]}
    wrong = [item for item in report["findings"] if item["severity"] == "error" and (item["file"], item["line"]) not in planted]
    checkable = [row for row in rows if row["kind"] not in NEEDS_READER]
    return {"planted": rows, "wrong": wrong, "summary": {
        "planted": len(rows), "machine_checkable": len(checkable),
        "found": sum(1 for row in checkable if row["result"] == "found"),
        "missed": sum(1 for row in checkable if row["result"] == "missed"),
        "needs_reader": sum(1 for row in rows if row["result"] == "needs_reader"),
        "found_beyond_scope": sum(1 for row in rows if row["kind"] in NEEDS_READER and row["result"] == "found"),
        "wrongly_reported": len(wrong),
        "wrongly_reported_on_traps": sum(1 for item in wrong if (item["file"], item["line"]) in traps),
        "traps": len(traps), "statements_checked": sum(report["checked"].values())}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = evaluate()
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    for row in result["planted"]:
        print("{id} {kind:<19} {where:<28} {result}".format(**row))
    for item in result["wrong"]:
        print("wrongly reported: {file}:{line} {kind} `{statement}`".format(**item))
    print(json.dumps(result["summary"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
