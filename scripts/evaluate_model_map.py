"""Score the data-model and entry-point extractors against projects with a known answer.

The four projects under tests/fixtures/model-map/ and their expected.json files were written
by agents that had not seen either extractor. A relation counts as found when the tables and
the referencing columns agree; the direction may be reported as unknown, which is counted
separately. The two foreign keys of an association table belong to the many-to-many entry that
names it and are not scored on their own. Anything else the extractor reports that the answer file does not list is "extra" and
is printed, because an extra item is either an invented relation or a gap in the answer file,
and only reading the project tells which.
"""

import argparse
import json
from pathlib import Path
import re
import sys

from scripts.evaluate_project_search import ROOT, load

FIXTURES = ROOT / "tests/fixtures/model-map"
SKILLS = ROOT / ".agents/skills"


def fold(items):
    return [str(item).casefold() for item in items or []]


def match_relation(expected, found):
    """'' when they differ, else 'exact', 'direction_unknown', or 'target_column_missing'."""
    if bool(expected.get("many_to_many")) != bool(found["many"]):
        return ""
    ends = {expected["from_table"].casefold(), expected["to_table"].casefold()}
    if {found["from"]["table"], found["to"]["table"]} != ends:
        return ""
    if found["many"]:
        return "exact"
    forward = (found["from"]["table"] == expected["from_table"].casefold()
               and fold(found["from"]["columns"]) == fold(expected["from_columns"]))
    if forward and fold(found["to"]["columns"]) == fold(expected["to_columns"]):
        return "exact"
    if forward and not found["to"]["columns"]:
        return "target_column_missing"
    backward = (found["direction"] == "unknown" and found["to"]["table"] == expected["from_table"].casefold()
                and fold(found["to"]["columns"]) == fold(expected["from_columns"])
                and fold(found["from"]["columns"]) == fold(expected["to_columns"]))
    if backward or (forward and found["direction"] == "unknown"):
        return "direction_unknown"
    return ""


def score_relations(expected, report, describe):
    rows, used = [], set()
    for item in expected["relations"]:
        hit = next(((index, match_relation(item, found)) for index, found in enumerate(report["relations"])
                    if index not in used and match_relation(item, found)), None)
        label = "{}.{} -> {}.{}".format(item["from_table"], ",".join(item["from_columns"]), item["to_table"], ",".join(item["to_columns"]))
        if item.get("many_to_many"):
            label = "{} <-> {} via {}".format(item["from_table"], item["to_table"], item.get("via"))
        if hit is None:
            rows.append({"relation": label, "result": "missed", "expected_evidence": sorted(item["evidence"])})
            continue
        used.add(hit[0])
        found = report["relations"][hit[0]]
        kinds = sorted({evidence["kind"] for evidence in found["evidence"]})
        rows.append({"relation": label, "result": hit[1], "expected_evidence": sorted(item["evidence"]), "evidence": kinds,
                     "evidence_agrees": kinds == sorted(item["evidence"])})
    # the two foreign keys of an association table are part of the many-to-many entry that names it
    carried = {(str(item.get("via") or "").casefold(), end.casefold()) for item in expected["relations"] if item.get("many_to_many")
               for end in (item["from_table"], item["to_table"])}
    extra = [describe(found) + " [" + ", ".join(sorted({e["kind"] for e in found["evidence"]})) + "]"
             for index, found in enumerate(report["relations"])
             if index not in used and (found["from"]["table"], found["to"]["table"]) not in carried]
    return rows, extra


def route_key(route):
    """`/api/orders/{id}`, `/api/orders/:id`, `orders/<int:pk>/` compare equal."""
    if route is None:
        return None
    text = re.sub(r"\{[^}]*\}|<[^>]*>|:[A-Za-z_]\w*|\(\?P<[^>]*>[^)]*\)|\[[^\]]*\]", "*", str(route))
    return "/" + re.sub(r"[\^$]", "", text).strip("/").casefold()


def match_entry(expected, found):
    if expected["kind"] != found["kind"] or expected["file"] != found["file"]:
        return False
    if expected["kind"] == "http":
        method = (found.get("method") or "").upper()
        if expected.get("method") and method not in (expected["method"].upper(), "ANY", "*", ""):
            return False
        return route_key(expected.get("route")) == route_key(found.get("route")) or (
            bool(expected.get("handler")) and expected.get("handler") == found.get("handler"))
    return not expected.get("handler") or not found.get("handler") or expected["handler"] == found["handler"]


def tail(name):
    return (name or "").rsplit(".", 1)[-1]


def score_entries(expected, report):
    rows, used = [], set()
    for item in expected["entry_points"]:
        label = "{} {} {} {} {}".format(item["kind"], item.get("method") or "-", item.get("route") or "-",
                                        item.get("handler") or "-", item["file"])
        hit = next((index for index, found in enumerate(report["entries"]) if index not in used and match_entry(item, found)), None)
        if hit is None:
            # Same file, and either the same kind or the same function: the entry was listed under another label.
            near = next((index for index, found in enumerate(report["entries"]) if index not in used
                         and found["file"] == item["file"] and item["kind"] != "http" and found["kind"] != "http"
                         and (found["kind"] == item["kind"] or tail(found.get("handler")) == tail(item.get("handler")))), None)
            if near is None:
                rows.append({"entry": label, "result": "missed"})
            else:
                used.add(near)
                found = report["entries"][near]
                rows.append({"entry": label, "result": "found_label_differs",
                             "reported": "{} {}".format(found["kind"], found.get("handler") or found.get("name") or "-")})
            continue
        used.add(hit)
        found = report["entries"][hit]
        route_ok = item["kind"] != "http" or route_key(item.get("route")) == route_key(found.get("route"))
        rows.append({"entry": label, "result": "found" if route_ok else "found_route_differs",
                     "reported_route": found.get("route")})
    extra = ["{} {} {} {} {}:{}".format(found["kind"], found.get("method") or "-", found.get("route") or "-",
                                         found.get("handler") or "-", found["file"], found["line"])
             for index, found in enumerate(report["entries"]) if index not in used]
    return rows, extra


def evaluate(fixtures=FIXTURES):
    model = load("extract_data_model", SKILLS / "data-model-map/scripts/extract_data_model.py")
    entries_path = SKILLS / "use-case-map/scripts/list_entry_points.py"
    entries = load("list_entry_points", entries_path) if entries_path.is_file() else None
    projects = {}
    for folder in sorted(item for item in fixtures.iterdir() if (item / "expected.json").is_file()):
        expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
        report = model.build(folder, include_tests=True)
        relations, extra = score_relations(expected, report, model.describe)
        tables = {item["key"] for item in report["tables"]}
        wanted = set(fold(expected["tables"]))
        result = {"relations": relations, "extra_relations": extra, "tables_missed": sorted(wanted - tables),
                  "tables_extra": sorted(tables - wanted)}
        if entries is not None:
            listed = entries.scan(folder, include_tests=True)
            result["entries"], result["extra_entries"] = score_entries(expected, listed)
        projects[folder.name] = result
    return projects


def totals(projects):
    count = lambda rows, key, values: sum(1 for row in rows if row[key] in values)
    relations = [row for project in projects.values() for row in project["relations"]]
    found = [row for row in relations if row["result"] != "missed"]
    summary = {
        "relations_expected": len(relations),
        "relations_exact": count(relations, "result", ("exact",)),
        "relations_direction_unknown": count(relations, "result", ("direction_unknown",)),
        "relations_target_column_missing": count(relations, "result", ("target_column_missing",)),
        "relations_missed": count(relations, "result", ("missed",)),
        "relations_extra": sum(len(project["extra_relations"]) for project in projects.values()),
        "evidence_agrees": sum(1 for row in found if row["evidence_agrees"]),
        "tables_missed": sum(len(project["tables_missed"]) for project in projects.values()),
        "tables_extra": sum(len(project["tables_extra"]) for project in projects.values()),
    }
    if all("entries" in project for project in projects.values()):
        entries = [row for project in projects.values() for row in project["entries"]]
        summary.update({
            "entries_expected": len(entries),
            "entries_found": count(entries, "result", ("found",)),
            "entries_found_route_differs": count(entries, "result", ("found_route_differs",)),
            "entries_found_label_differs": count(entries, "result", ("found_label_differs",)),
            "entries_missed": count(entries, "result", ("missed",)),
            "entries_extra": sum(len(project["extra_entries"]) for project in projects.values()),
        })
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    projects = evaluate()
    summary = totals(projects)
    if args.json:
        print(json.dumps({"summary": summary, "projects": projects}, indent=2))
        return 0
    for name, project in projects.items():
        print("== " + name)
        for row in project["relations"]:
            if row["result"] != "exact" or not row.get("evidence_agrees", True):
                print("  relation {}: {} expected {} got {}".format(row["result"], row["relation"], row["expected_evidence"], row.get("evidence")))
        for item in project["extra_relations"]:
            print("  relation extra: " + item)
        for key in ("tables_missed", "tables_extra"):
            if project[key]:
                print("  {}: {}".format(key.replace("_", " "), ", ".join(project[key])))
        for row in project.get("entries", []):
            if row["result"] != "found":
                print("  entry {}: {} (reported route {})".format(row["result"], row["entry"], row.get("reported_route")))
        for item in project.get("extra_entries", []):
            print("  entry extra: " + item)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
