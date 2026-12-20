"""Score project_search.py on fixed queries over this repository and the Java/Spring fixture.

Reports whether the expected file, and the expected definition inside the returned range, is
first or in the top three. The comparison arm is the same ranking over fixed 60-line windows,
which isolates the value of declaration-sized ranges. Timing covers a cold and a warm search.
"""

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests/project_search_cases.json"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot(target):
    """Copy committed and staged files, without the case file that contains the queries."""
    names = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True).stdout.decode().split("\0")
    for name in names:
        source = ROOT / name
        if name and source.is_file() and not name.startswith(("tests/project_search", "tests/test_project_search", "dist/")):
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.read_bytes())


def score(module, root, cases, env):
    totals = {"cases": len(cases), "file@1": 0, "file@3": 0, "definition@1": 0, "definition@3": 0, "misses": []}
    for case in cases:
        results = module.search(root, case["query"], limit=3, budget=0, env=env)["results"]
        lines = (root / case["file"]).read_text(encoding="utf-8").splitlines()
        files = [r["file"] == case["file"] for r in results]
        whole = [ok and any(case["symbol"] in line for line in lines[r["start"] - 1:r["end"]])
                 for ok, r in zip(files, results)]
        for key, hits in (("file", files), ("definition", whole)):
            totals[key + "@1"] += bool(hits and hits[0])
            totals[key + "@3"] += any(hits)
        if not any(whole):
            totals["misses"].append(case["query"])
    return totals


def evaluate():
    module = load("project_search", ROOT / ".agents/skills/adaptive-workflow/scripts/project_search.py")
    workspace = load("routing_workspace", ROOT / "tests/fixtures/model-routing/workspace.py")
    data = json.loads(CASES.read_text(encoding="utf-8"))
    report = {}
    with tempfile.TemporaryDirectory(prefix="ld-search-eval-") as tmp:
        base = Path(tmp).resolve()
        repo, java = base / "repo", base / "java"
        repo.mkdir()
        java.mkdir()
        snapshot(repo)
        workspace.build(java)
        original = module.starts_for
        for arm in ("declarations", "windows"):
            module.starts_for = original if arm == "declarations" else (
                lambda name, text: range(1, len(text.splitlines()) + 1, module.WINDOW))
            env = {"LAZY_DEV_CACHE_DIR": str(base / ("cache-" + arm))}
            started = time.perf_counter()
            first = module.search(repo, data["cases"][0]["query"], env=env)
            cold = time.perf_counter() - started
            started = time.perf_counter()
            module.search(repo, data["cases"][0]["query"], env=env)
            warm = time.perf_counter() - started
            report[arm] = {"repository": score(module, repo, data["cases"], env), "java": score(module, java, data["java_cases"], env),
                           "files": first["files"], "cold_seconds": round(cold, 2), "warm_seconds": round(warm, 3)}
        module.starts_for = original
    return report


def main(argv=None):
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    print(json.dumps(evaluate(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
