"""Score the configuration review of scan_skill_security.py against a blind fixture.

tests/fixtures/mcp-configs/ was written by an agent that had not seen the scanner: MCP server,
plugin, hook, permission, and tool-definition files with 34 planted risks, nine clean files,
and an answer file. A planted risk counts as found when the scanner reports the same rule in
the same file; the named server or hook is compared separately.
"""

import argparse
import json
from pathlib import Path
import sys

from scripts.evaluate_project_search import ROOT
from scripts.scan_skill_security import scan_path

FIXTURE = ROOT / "tests/fixtures/mcp-configs"
CONFIG_RULES = ("mcp-", "plugin-hook-command")


def evaluate(fixture=FIXTURE):
    truth = json.loads((fixture / "expected.json").read_text(encoding="utf-8"))
    findings = [dict(item, file=Path(item["file"]).relative_to(fixture).as_posix()) for item in scan_path(fixture)
                if not item["file"].endswith(("expected.json", "README.txt"))]
    config = [item for item in findings if item["rule"].startswith(CONFIG_RULES)]
    rows, used = [], set()
    for planted in truth["planted"]:
        same = [index for index, item in enumerate(config)
                if index not in used and item["file"] == planted["file"] and item["rule"] == planted["rule"]]
        named = [index for index in same if str(planted.get("server", "")).casefold() in config[index]["subject"].casefold()
                 or config[index]["subject"].casefold() in str(planted.get("server", "")).casefold()]
        chosen = (named or same or [None])[0]
        if chosen is not None:
            used.add(chosen)
        rows.append({"id": planted["id"], "file": planted["file"], "rule": planted["rule"], "server": planted.get("server"),
                     "result": "missed" if chosen is None else "found" if named else "found_other_subject"})
    extra = [item for index, item in enumerate(config) if index not in used]
    clean = set(truth["clean_files"])
    return {"planted": rows, "extra": extra, "other_rules": [item for item in findings if item not in config], "summary": {
        "planted": len(rows), "found": sum(1 for row in rows if row["result"] != "missed"),
        "found_other_subject": sum(1 for row in rows if row["result"] == "found_other_subject"),
        "missed": sum(1 for row in rows if row["result"] == "missed"),
        "extra_in_planted_files": sum(1 for item in extra if item["file"] not in clean),
        "wrongly_reported_in_clean_files": sum(1 for item in findings if item["file"] in clean),
        "clean_files": len(clean),
        "text_rule_findings": sum(1 for item in findings if item not in config)}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = evaluate()
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    for row in result["planted"]:
        if row["result"] != "found":
            print("{id} {result}: {rule} in {file} ({server})".format(**row))
    for item in result["extra"]:
        print("extra: {rule} in {file} ({subject}) {excerpt}".format(**item))
    for item in result["other_rules"]:
        print("text rule: {rule} in {file}:{line}".format(**item))
    print(json.dumps(result["summary"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
