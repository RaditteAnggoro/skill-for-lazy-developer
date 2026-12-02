"""Paired model routing evaluation on a synthetic Java/Spring workspace (WP0.3, reused by WP3.3).

Arms:
  fixed-high      host default model, effort high (the current habit)
  host-default    host default model and effort
  tiered[:POSTURE] model and effort chosen by model_routing.choose and model_catalog.resolve

Every run gets a fresh workspace with skills and AGENTS.md from one pinned revision (default
886f9e1, before any routing change), a temporary CODEX_HOME that links only auth.json, no
hooks, plugins, apps, user skills, user rules, web search, or network. Rows hold aggregates
only: no prompt, answer, or command text.
Usage:
  python scripts/run_model_routing_eval.py run --arm fixed-high --arm host-default --reps 3 --out rows.jsonl
  python scripts/run_model_routing_eval.py summarize rows.jsonl
Rerunning `run` with the same --out resumes: completed runs are skipped and a retried run
replaces the earlier attempt in the summary.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.run_enhancement_benchmark import benchmark_environment, classify_failure  # noqa: E402

BASE_REVISION = "886f9e1"
SKILL_SCRIPTS = ROOT / ".agents/skills/adaptive-workflow/scripts"
_spec = importlib.util.spec_from_file_location("routing_eval_workspace", ROOT / "tests/fixtures/model-routing/workspace.py")
workspace = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(workspace)
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer", "evidence"],
          "properties": {"answer": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}}}}
ISOLATION = ["--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
             "-c", 'approval_policy="never"', "-c", 'web_search="disabled"',
             "-c", "sandbox_workspace_write.network_access=false",
             "--disable", "hooks", "--disable", "plugins", "--disable", "apps",
             "--enable", "skip_host_skill_discovery"]
USAGE_KEYS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")


def arm_settings(arm, task, env=None):
    """Return (model or None, effort or None) for an arm and task."""
    if arm == "fixed-high":
        return None, "high"
    if arm == "host-default":
        return None, None
    if arm.startswith("tiered"):
        sys.path.insert(0, str(SKILL_SCRIPTS))
        import model_catalog
        import model_routing
        posture = arm.partition(":")[2] or None
        _, workflow, flags = workspace.TASKS[task][:3]
        risks = [flags[i + 1] for i, f in enumerate(flags) if f == "--risk"]
        choice = model_routing.choose(workflow, posture=posture, risks=risks, small="--small" in flags,
                                      multi_module="--multi-module" in flags, interpret="--interpret" in flags)
        resolved = model_catalog.resolve(model_catalog.cache_dir(env), model_catalog.default_codex_home(env), "codex",
                                         choice["tier"], choice["effort"], env=dict(env or os.environ,
                                                                                     LAZY_DEV_CODEX_MODEL_MAPPING="on"))
        model = None if resolved["model"] == "inherit" else resolved["model"]
        return model, resolved["effort"]
    raise ValueError("unknown arm {!r}".format(arm))


def build_command(codex, ws, sandbox, model, effort, schema, result):
    cmd = [codex, "exec", "--json", *ISOLATION, "--sandbox", sandbox, "--cd", str(ws),
           "--output-schema", str(schema), "--output-last-message", str(result)]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["-c", 'model_reasoning_effort="{}"'.format(effort)]
    return cmd


def install_instructions(ws, revision):
    archive = subprocess.run(["git", "-C", str(ROOT), "archive", revision, ".agents/skills", "AGENTS.snippet.md"],
                             capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(ws)], input=archive, check=True)
    (ws / "AGENTS.snippet.md").rename(ws / "AGENTS.md")


def parse_events(stdout):
    usage, commands, failures, error, transient = {k: 0 for k in USAGE_KEYS}, 0, 0, None, 0
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "turn.completed":
            for key in USAGE_KEYS:
                usage[key] += int((event.get("usage") or {}).get(key) or 0)
        elif event.get("type") == "item.completed" and (event.get("item") or {}).get("type") == "command_execution":
            commands += 1
            failures += (event["item"].get("exit_code") not in (0, None))
        elif event.get("type") == "turn.failed":
            error = classify_failure((event.get("error") or {}).get("message") or "") or "host_error"
        elif event.get("type") == "error":
            # A stream error the host retries (for example "Reconnecting...") does not fail the turn.
            transient += 1
    return usage, commands, failures, error, transient


def session_settings(home):
    """Model and effort the host actually used, from the rollout's turn context."""
    for path in sorted((home / "sessions").rglob("*.jsonl")) if (home / "sessions").exists() else []:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "turn_context":
                payload = event.get("payload") or {}
                settings = (payload.get("collaboration_mode") or {}).get("settings") or {}
                return payload.get("model"), payload.get("effort") or settings.get("reasoning_effort")
    return None, None


def catalog_default_effort(model, codex_home=None):
    """The catalog's default effort for a model, used when the host records none."""
    home = Path(codex_home or os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        models = json.loads((home / "models_cache.json").read_text(encoding="utf-8")).get("models", [])
    except (OSError, ValueError, AttributeError):
        return None
    for item in models:
        if item.get("slug") == model and item.get("default_reasoning_level"):
            return "{} (catalog default)".format(item["default_reasoning_level"])
    return None


def run_one(task, arm, rep, codex="codex", revision=BASE_REVISION, timeout=420):
    task_class, _, _, sandbox, prompt, _ = workspace.TASKS[task]
    row = {"task": task, "class": task_class, "arm": arm, "rep": rep, "revision": revision}
    auth = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "auth.json"
    if not auth.is_file():
        return dict(row, status="blocked", reason="auth_required")
    model, effort = arm_settings(arm, task)
    with tempfile.TemporaryDirectory(prefix="ld-route-eval-") as tmp:
        root = Path(tmp).resolve()
        home, ws = root / "home", root / "ws"
        home.mkdir()
        ws.mkdir()
        (home / "auth.json").symlink_to(auth.resolve())
        (home / "config.toml").write_text('[projects.{}]\ntrust_level = "trusted"\n'.format(json.dumps(str(ws))))
        workspace.build(ws)
        install_instructions(ws, revision)
        env = dict(benchmark_environment(), CODEX_HOME=str(home))
        subprocess.run(["git", "init", "-q", str(ws)], env=dict(env, GIT_CONFIG_GLOBAL=os.devnull), check=True)
        before = workspace.digest(ws)
        schema, result = root / "schema.json", root / "result.json"
        schema.write_text(json.dumps(SCHEMA))
        cmd = build_command(codex, ws, sandbox, model, effort, schema, result)
        started = time.monotonic()
        try:
            done = subprocess.run(cmd, input=prompt + "\nWork only in this repository.", text=True,
                                  capture_output=True, timeout=timeout, env=env, cwd=ws)
        except subprocess.TimeoutExpired:
            return dict(row, status="timeout", seconds=timeout, model=model, effort=effort)
        usage, commands, failures, error, transient = parse_events(done.stdout)
        used_model, used_effort = session_settings(home)
        if used_model and not (used_effort or effort):
            used_effort = catalog_default_effort(used_model)
        try:
            data = json.loads(result.read_text(encoding="utf-8"))
            answer = data.get("answer", "") + "\n" + "\n".join(data.get("evidence", []))
        except (OSError, ValueError):
            answer = ""
        changed = sorted(workspace.changed_files(before, workspace.digest(ws)))
        ok = done.returncode == 0 and error is None
        return dict(row, status="ok" if ok else "error",
                    reason=None if ok else (error or "exit {}".format(done.returncode)),
                    correct=ok and workspace.score(task, ws, answer, changed),
                    model=used_model or model or "default", effort=used_effort or effort or "default",
                    seconds=round(time.monotonic() - started, 2), usage=usage, commands=commands,
                    command_failures=failures, stream_errors=transient, changed_files=len(changed))


def schedule(tasks, arms, reps):
    """Alternate arm order per task and repetition so no arm always runs first."""
    jobs = []
    for rep in range(reps):
        for index, task in enumerate(tasks):
            order = list(arms) if (rep + index) % 2 == 0 else list(reversed(arms))
            jobs += [(task, arm, rep) for arm in order]
    return jobs


def load_rows(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    rows = []
    for line in text.splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def latest(rows):
    """Keep the last row per task, arm, and repetition, so a resumed run replaces failed attempts."""
    keep = {}
    for row in rows:
        keep[(row.get("task"), row.get("arm"), row.get("rep"))] = row
    return list(keep.values())


def pending(jobs, rows):
    done = {(r.get("task"), r.get("arm"), r.get("rep")) for r in rows if r.get("status") == "ok"}
    return [job for job in jobs if tuple(job) not in done]


def _median(values):
    return statistics.median(values) if values else 0


def summarize(rows):
    """Per task and arm: correctness and median tokens; per arm: totals and tokens per correct task."""
    groups, arms = {}, {}
    for row in latest(rows):
        groups.setdefault((row["task"], row["arm"]), []).append(row)
        arms.setdefault(row["arm"], []).append(row)

    def stats(items):
        done = [r for r in items if r.get("status") == "ok"]
        usage = [r.get("usage") or {} for r in done]
        total = [u.get("input_tokens", 0) + u.get("output_tokens", 0) for u in usage]
        correct = sum(1 for r in done if r.get("correct"))
        return {"runs": len(items), "completed": len(done), "correct": correct,
                "uncached_input": _median([u.get("input_tokens", 0) - u.get("cached_input_tokens", 0) for u in usage]),
                "output": _median([u.get("output_tokens", 0) for u in usage]),
                "reasoning": _median([u.get("reasoning_output_tokens", 0) for u in usage]),
                "total": _median(total), "total_sum": sum(total),
                "seconds": _median([r.get("seconds", 0) for r in done]),
                "commands": _median([r.get("commands", 0) for r in done]),
                "models": sorted({"{} · {}".format(r.get("model"), r.get("effort")) for r in done}),
                "blocked": sorted({r.get("reason") for r in items if r.get("status") != "ok" and r.get("reason")})}

    per_task = {"{} | {}".format(*key): stats(items) for key, items in sorted(groups.items())}
    per_arm = {}
    for arm, items in sorted(arms.items()):
        s = stats(items)
        s["tokens_per_correct"] = round(s["total_sum"] / s["correct"]) if s["correct"] else None
        per_arm[arm] = s
    return {"per_task": per_task, "per_arm": per_arm}


def markdown(summary):
    lines = ["| Arm | Runs | Completed | Correct | Median total tokens | Median uncached input | Median output |"
             " Tokens per correct task | Model · effort |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for arm, s in summary["per_arm"].items():
        lines.append("| {} | {} | {} | {} | {:,.0f} | {:,.0f} | {:,.0f} | {} | {} |".format(
            arm, s["runs"], s["completed"], s["correct"], s["total"], s["uncached_input"], s["output"],
            "{:,}".format(s["tokens_per_correct"]) if s["tokens_per_correct"] else "n/a", ", ".join(s["models"])))
    lines += ["", "| Task · arm | Correct / completed | Median total tokens | Median output | Median seconds |"
              " Median commands |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for key, s in summary["per_task"].items():
        lines.append("| {} | {} / {} | {:,.0f} | {:,.0f} | {:.0f} | {:.0f} |".format(
            key.replace(" | ", " · "), s["correct"], s["completed"], s["total"], s["output"], s["seconds"],
            s["commands"]))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--arm", action="append", required=True)
    run.add_argument("--task", action="append", choices=sorted(workspace.TASKS))
    run.add_argument("--reps", type=int, default=3)
    run.add_argument("--workers", type=int, default=3)
    run.add_argument("--timeout", type=int, default=420)
    run.add_argument("--revision", default=BASE_REVISION)
    run.add_argument("--codex", default="codex")
    run.add_argument("--out", type=Path, required=True)
    summ = sub.add_parser("summarize")
    summ.add_argument("rows", type=Path)
    summ.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "summarize":
        summary = summarize(load_rows(args.rows))
        print(json.dumps(summary, indent=2) if args.json else markdown(summary))
        return 0
    for arm in args.arm:
        arm_settings(arm, next(iter(workspace.TASKS)))  # fail early on an unknown arm
    jobs = pending(schedule(args.task or list(workspace.TASKS), args.arm, args.reps), load_rows(args.out))
    print(json.dumps({"pending_runs": len(jobs)}), flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(args.workers) as pool, args.out.open("a", encoding="utf-8") as out:
        for row in pool.map(lambda job: run_one(*job, codex=args.codex, revision=args.revision,
                                                timeout=args.timeout), jobs):
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(json.dumps({k: row.get(k) for k in ("task", "arm", "rep", "status", "correct", "model", "effort",
                                                      "seconds")}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
