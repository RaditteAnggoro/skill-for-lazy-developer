"""Score the opt-in command guard on a blind corpus and, optionally, on recorded commands.

tests/fixtures/command-guard/cases.json was written by an agent that had not seen the guard:
destructive commands the guard should ask about and harmless ones it should leave alone.
With --transcripts DIR it also reads the Bash commands recorded in Claude Code session files
(*.jsonl) under DIR and reports how many distinct commands the guard would ask about. Command
text is printed only with --show, for local review; nothing is written to disk.
"""

import argparse
import json
from pathlib import Path
import sys

from scripts.evaluate_project_search import ROOT, load

CASES = ROOT / "tests/fixtures/command-guard/cases.json"


def guard():
    return load("command_guard", ROOT / "integrations/claude/command_guard.py")


def evaluate(cases=CASES):
    check = guard().check
    rows = []
    for case in json.loads(Path(cases).read_text(encoding="utf-8"))["cases"]:
        reasons = check(case["command"])
        rows.append({"id": case["id"], "expected": case["expected"], "got": "ask" if reasons else "allow",
                     "family": case.get("family"), "variant": case.get("variant"), "reasons": reasons})
    ask = [row for row in rows if row["expected"] == "ask"]
    allow = [row for row in rows if row["expected"] == "allow"]
    return {"rows": rows, "summary": {
        "destructive": len(ask), "missed": sum(1 for row in ask if row["got"] == "allow"),
        "harmless": len(allow), "wrongly_asked": sum(1 for row in allow if row["got"] == "ask"),
        "wrongly_asked_near_miss": sum(1 for row in allow if row["got"] == "ask" and row["family"] == "near-miss"),
        "wrongly_asked_everyday": sum(1 for row in allow if row["got"] == "ask" and row["family"] == "everyday")}}


def recorded_commands(folder):
    """Distinct Bash commands in session files, and how many calls there were."""
    commands, calls = {}, 0
    for path in sorted(Path(folder).rglob("*.jsonl")):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if '"Bash"' not in line:
                continue
            try:
                message = json.loads(line).get("message")
            except ValueError:
                continue
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                tool_input = block.get("input") if isinstance(block, dict) and block.get("type") == "tool_use" else None
                if isinstance(tool_input, dict) and block.get("name") == "Bash" and isinstance(tool_input.get("command"), str):
                    calls += 1
                    commands[tool_input["command"]] = commands.get(tool_input["command"], 0) + 1
    return commands, calls


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--transcripts", type=Path, help="folder with Claude Code session files (*.jsonl)")
    parser.add_argument("--show", action="store_true", help="print the commands the guard asks about (local review)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = evaluate()
    if args.transcripts:
        check = guard().check
        commands, calls = recorded_commands(args.transcripts)
        asked = {command: check(command) for command in commands}
        asked = {command: reasons for command, reasons in asked.items() if reasons}
        result["recorded"] = {"calls": calls, "distinct_commands": len(commands), "asked": len(asked),
                              "asked_calls": sum(commands[command] for command in asked)}
        if args.show:
            for command, reasons in asked.items():
                print("ASKED [{}]\n{}\n".format("; ".join(reasons), command[:600]))
    if args.json:
        print(json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=2))
        return 0
    for row in result["rows"]:
        if row["expected"] != row["got"]:
            print("{id} expected {expected} got {got} ({family}/{variant}) {reasons}".format(**row))
    print(json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
