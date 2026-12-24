"""Score project_search.py on business-language queries, with and without documents and a glossary.

tests/fixtures/search-docs/ holds a small project, three requirement documents, a glossary, and
a requirement-to-code map. Its 42 queries were written by an agent that read only the
requirement documents, never the code or the search tool, so they use the business wording.

Four arms: code only, code with the glossary, code with the documents, and both. "code" counts
the expected source file among the code results; "requirement" counts the right requirement
section among the document results; "mixed" counts the expected source file in the first three
results of the combined list, which is what a caller with a small limit would see.
"""

import argparse
import json
import sys
import tempfile

from scripts.evaluate_project_search import ROOT, load

FIXTURE = ROOT / "tests/fixtures/search-docs"
ARMS = (("code only", False, False), ("glossary", True, False), ("documents", False, True), ("documents and glossary", True, True))


def evaluate(fixture=FIXTURE):
    module = load("project_search", ROOT / ".agents/skills/adaptive-workflow/scripts/project_search.py")
    cases = json.loads((fixture / "cases.json").read_text(encoding="utf-8"))["cases"]
    trace = {item["id"]: item for item in json.loads((fixture / "traceability.json").read_text(encoding="utf-8"))["requirements"]}
    root, report = fixture / "project", {}
    with tempfile.TemporaryDirectory(prefix="ld-doc-search-") as tmp:
        for name, glossary, docs in ARMS:
            totals = {"queries": len(cases), "code@1": 0, "code@3": 0, "definition@3": 0, "mixed@3": 0, "expanded": 0, "misses": []}
            if docs:
                totals.update({"requirement@1": 0, "requirement@3": 0})
            for case in cases:
                wanted = trace[case["id"]]
                target = wanted["file"].split("/", 1)[1]
                found = module.search(root, case["query"], limit=8, budget=0, env={"LAZY_DEV_CACHE_DIR": tmp},
                                      docs=[str(fixture / "requirements")] if docs else (),
                                      glossary=str(fixture / "glossary.json") if glossary else None)
                results = found["results"]
                code = [item for item in results if item.get("source") != "document"][:3]
                papers = [item for item in results if item.get("source") == "document"][:3]
                lines = (root / target).read_text(encoding="utf-8").splitlines()
                hits = [item["file"] == target for item in code]
                whole = [hit and any(wanted["symbol"] in line for line in lines[item["start"] - 1:item["end"]])
                         for hit, item in zip(hits, code)]
                totals["code@1"] += bool(hits and hits[0])
                totals["code@3"] += any(hits)
                totals["definition@3"] += any(whole)
                totals["mixed@3"] += any(item["file"] == target for item in results[:3])
                totals["expanded"] += bool(found.get("expanded"))
                if docs:
                    right = [str(item.get("symbol", "")).startswith(case["id"]) for item in papers]
                    totals["requirement@1"] += bool(right and right[0])
                    totals["requirement@3"] += any(right)
                if not any(hits):
                    totals["misses"].append(case["query"])
            report[name] = totals
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--misses", action="store_true", help="list the queries whose source file was not in the first three")
    args = parser.parse_args(argv)
    report = evaluate()
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    for name, totals in report.items():
        print("{:<24} {}".format(name, "  ".join("{} {}".format(key, value) for key, value in totals.items() if key != "misses")))
        if args.misses:
            for query in totals["misses"]:
                print("    missed: " + query)
    return 0


if __name__ == "__main__":
    sys.exit(main())
