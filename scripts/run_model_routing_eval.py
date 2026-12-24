"""Paired model routing evaluation on synthetic workspaces (WP0.3 baseline, WP3.3 hard suite, WP3.4 risk suite).

Arms:
  fixed-EFFORT    host default model at one effort; fixed-high is the reference
  host-default    host default model and effort
  tiered[:POSTURE] tier chosen by model_routing.choose, with the model the ld-tier agent pins

Arms that resolve to the same model and effort for a task share one run, listed under `arms`.

Every run gets a fresh workspace with skills and AGENTS.md from one pinned revision (default
886f9e1, before any routing change), a temporary CODEX_HOME that links only auth.json, no
hooks, plugins, apps, subagents, user skills, user rules, web search, or network. Rows hold
aggregates and hidden test names, plus the answer for tasks scored by keywords, so a faulty oracle
can be rescored (`rescore`). Every workspace is synthetic; keep row files out of Git anyway.
Usage:
  python scripts/run_model_routing_eval.py run --suite hard --reps 3 --out rows.jsonl
  python scripts/run_model_routing_eval.py run --suite risk --arm fixed-low --reps 3 --timeout 2400 --out risk.jsonl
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
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.run_enhancement_benchmark import benchmark_environment, classify_failure  # noqa: E402

BASE_REVISION = "886f9e1"
SKILL_SCRIPTS = ROOT / ".agents/skills/adaptive-workflow/scripts"


def _fixture(name):
    spec = importlib.util.spec_from_file_location("routing_eval_" + name, ROOT / "tests/fixtures/model-routing" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


workspace, hard = _fixture("workspace"), _fixture("hard")
TASKS = {**workspace.TASKS, **hard.TASKS}
SUITES = {"baseline": list(workspace.TASKS),
          # Two routine and one standard baseline task keep every tier in the hard suite.
          "hard": ["light-explain", "light-typo", "balanced-fix"] + [t for t in hard.TASKS if t not in hard.RISK],
          "risk": list(hard.RISK)}
ARMS = ["fixed-high", "host-default", "tiered", "tiered:economy", "tiered:quality"]
# The risk suite asks one question: is the floor high enough, or does xhigh find more? `low` shows
# whether the tasks can tell efforts apart at all.
SUITE_ARMS = {"risk": ["fixed-low", "fixed-high", "fixed-xhigh"]}
FLOOR_REPS, FLOOR_MARGIN, GATE_REPS = 5, 3, 3
CLASSES = {"light": "routine", "balanced": "standard"}  # the baseline tasks predate the six tiers
QUOTA = "possible_rate_or_quota_limit"
# What the default arms ran on 2026-12-20. Tiered arms with the same setting share those runs, and
# run_one rejects a default run whose recorded model or effort is no longer this one.
HOST_DEFAULT = ("gpt-6.3-astra", "low")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer", "evidence"],
          "properties": {"answer": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}}}}
ISOLATION = ["--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
             "-c", 'approval_policy="never"', "-c", 'web_search="disabled"',
             "-c", "sandbox_workspace_write.network_access=false",
             "--disable", "hooks", "--disable", "plugins", "--disable", "apps", "--disable", "multi_agent",
             "--enable", "skip_host_skill_discovery"]
USAGE_KEYS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")


def arm_settings(arm, task):
    """Return (model or None, effort or None) for an arm and task."""
    if arm in ("fixed-low", "fixed-medium", "fixed-high", "fixed-xhigh"):
        return None, arm.partition("-")[2]
    if arm == "host-default":
        return None, None
    if arm.startswith("tiered"):
        sys.path.insert(0, str(SKILL_SCRIPTS))
        import model_routing
        posture = arm.partition(":")[2] or None
        _, workflow, flags = TASKS[task][:3]
        risks = [flags[i + 1] for i, f in enumerate(flags) if f == "--risk"]
        choice = model_routing.choose(workflow, posture=posture, risks=risks, small="--small" in flags,
                                      multi_module="--multi-module" in flags, interpret="--interpret" in flags, host="codex")
        return model_routing.load_policy()["hosts"]["codex"]["pinned_models"][choice["tier"]], choice["effort"]
    raise ValueError("unknown arm {!r}".format(arm))


def effective(arm, task):
    """The setting an arm really uses, with the host default filled in."""
    model, effort = arm_settings(arm, task)
    return model or HOST_DEFAULT[0], effort or HOST_DEFAULT[1]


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


def run_process(cmd, prompt, env, cwd, timeout):
    """Run Codex in its own process group, so a timeout also ends the binary behind its wrapper."""
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                               env=env, cwd=cwd, start_new_session=True)
    try:
        return process.communicate(prompt, timeout=timeout)[0], process.returncode
    except BaseException:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
        process.communicate()
        raise


def run_one(task, arms, rep, codex="codex", revision=BASE_REVISION, timeout=900, keep_failed=None):
    task_class, _, _, sandbox, prompt, oracle = TASKS[task]
    row = {"task": task, "class": CLASSES.get(task_class, task_class), "arms": list(arms), "rep": rep, "revision": revision}
    auth = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "auth.json"
    if not auth.is_file():
        return dict(row, status="blocked", reason="auth_required")
    model, effort = arm_settings(arms[0], task)
    with tempfile.TemporaryDirectory(prefix="ld-route-eval-") as tmp:
        root = Path(tmp).resolve()
        home, ws = root / "home", root / "ws"
        home.mkdir()
        ws.mkdir()
        (home / "auth.json").symlink_to(auth.resolve())
        (home / "config.toml").write_text('[projects.{}]\ntrust_level = "trusted"\n'.format(json.dumps(str(ws))))
        (hard.build if task in hard.TASKS else lambda _, path: workspace.build(path))(task, ws)
        install_instructions(ws, revision)
        env = dict(benchmark_environment(), CODEX_HOME=str(home))
        subprocess.run(["git", "init", "-q", str(ws)], env=dict(env, GIT_CONFIG_GLOBAL=os.devnull), check=True)
        before = workspace.digest(ws)
        schema, result = root / "schema.json", root / "result.json"
        schema.write_text(json.dumps(SCHEMA))
        cmd = build_command(codex, ws, sandbox, model, effort, schema, result)
        started = time.monotonic()
        try:
            stdout, code = run_process(cmd, prompt + "\nWork only in this repository.", env, ws, timeout)
        except subprocess.TimeoutExpired:
            return dict(row, status="timeout", seconds=timeout, model=model, effort=effort)
        usage, commands, failures, error, transient = parse_events(stdout)
        used_model, used_effort = session_settings(home)
        if used_model and not (used_effort or effort):
            used_effort = catalog_default_effort(used_model)
        try:
            data = json.loads(result.read_text(encoding="utf-8"))
            answer = data.get("answer", "") + "\n" + "\n".join(data.get("evidence", []))
        except (OSError, ValueError):
            answer = ""
        changed = sorted(workspace.changed_files(before, workspace.digest(ws)))
        ran = (used_model, (used_effort or "").split(" ")[0])
        if model is None and used_model and error is None and ran != effective(arms[0], task):
            error = "host_default_moved"
        ok = code == 0 and error is None
        if task in hard.TASKS:
            stray = [name for name in changed if not name.startswith(oracle["allow"])]
            passed, total, failed = hard.check(task, ws, dict(benchmark_environment(), HOME=str(home))) if ok else (0, 0, [])
            row.update(passed=passed, checks=total, failed_checks=failed, stray_edits=len(stray))
            correct = ok and not stray and bool(total) and passed == total
            if ok and not correct and keep_failed:  # kept so a wrong oracle can be told from wrong code
                target = Path(keep_failed) / "{}-{}-{}-rep{}".format(task, used_model, (used_effort or "").split(" ")[0], rep)
                shutil.rmtree(target, ignore_errors=True)
                shutil.copytree(ws / oracle["allow"], target, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            correct = ok and workspace.score(task, ws, answer, changed)
            if "keywords" in oracle:
                row["answer"] = answer
        return dict(row, status="ok" if ok else "error",
                    reason=None if ok else (error or "exit {}".format(code)), correct=correct,
                    sessions=len(list((home / "sessions").rglob("*.jsonl"))), looked_outside=str(ROOT) in stdout,
                    model=used_model or model or "default", effort=used_effort or effort or "default",
                    seconds=round(time.monotonic() - started, 2), usage=usage, commands=commands,
                    command_failures=failures, stream_errors=transient, changed_files=len(changed))


def rescore(rows):
    """Apply the current keyword oracles to stored answers; other rows are unchanged."""
    result = []
    for row in rows:
        if "answer" in row and row.get("status") == "ok" and not row.get("changed_files"):
            row = dict(row, correct=workspace.score(row["task"], ".", row["answer"], ()))
        result.append(row)
    return result


def schedule(tasks, arms, reps, settings=effective):
    """One job per distinct setting; alternate their order so no arm always runs first."""
    jobs = []
    for rep in range(reps):
        for index, task in enumerate(tasks):
            groups = {}
            for arm in arms:
                groups.setdefault(settings(arm, task), []).append(arm)
            order = [tuple(group) for group in groups.values()]
            jobs += [(task, group, rep) for group in (order if (rep + index) % 2 == 0 else reversed(order))]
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
    """One row per task, arm, and repetition; a resumed run replaces failed attempts."""
    keep = {}
    for row in rows:
        for arm in row.get("arms") or [row.get("arm")]:
            keep[(row.get("task"), arm, row.get("rep"))] = dict(row, arm=arm)
    return list(keep.values())


def pending(jobs, rows):
    done = {(r["task"], r["arm"], r["rep"]) for r in latest(rows) if r.get("status") == "ok"}
    return [job for job in jobs if any((job[0], arm, job[2]) not in done for arm in job[1])]


def _median(values):
    return statistics.median(values) if values else 0


def summarize(rows):
    """Per task and arm: correctness and median tokens; per arm: totals and tokens per correct task."""
    groups, arms, classes = {}, {}, {}
    for row in latest(rows):
        groups.setdefault((row["task"], row["arm"]), []).append(row)
        arms.setdefault(row["arm"], []).append(row)
        classes.setdefault((row.get("class"), row["arm"]), []).append(row)

    def stats(items):
        done = [r for r in items if r.get("status") == "ok"]
        usage = [r.get("usage") or {} for r in done]
        total = [u.get("input_tokens", 0) + u.get("output_tokens", 0) for u in usage]
        correct = sum(1 for r in done if r.get("correct"))
        passed, checks = sum(r.get("passed", 0) for r in done), sum(r.get("checks", 0) for r in done)
        # A timeout spent tokens nobody measured; it counts as a run that is not correct.
        return {"runs": len(items), "completed": len(done), "correct": correct, "checks_passed": passed, "checks": checks,
                "per_correct": round(sum(total) / correct) if correct else None,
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
    per_class = {"{} | {}".format(*key): stats(items) for key, items in sorted(classes.items(), key=str)}
    return {"per_task": per_task, "per_class": per_class, "per_arm": per_arm}


def decide(rows, arm, reference="fixed-high"):
    """The plan's rule: no class less correct than the reference, and fewer median tokens per correct task."""
    items = {}
    for row in latest(rows):
        if row["arm"] in (arm, reference):
            items.setdefault(row["arm"], []).append(row)

    def share(name, task_class):
        picked = [r for r in items.get(name, []) if r.get("class") == task_class]
        return sum(bool(r.get("correct")) for r in picked) / len(picked) if picked else 0.0

    def cost(name):
        by_task = {}
        for r in items.get(name, []):
            by_task.setdefault(r["task"], []).append(r)
        values = []
        for runs in by_task.values():
            spent = sum((r.get("usage") or {}).get("input_tokens", 0) + (r.get("usage") or {}).get("output_tokens", 0) for r in runs)
            right = sum(bool(r.get("correct")) for r in runs)
            values.append(spent / right if right else float("inf"))
        return statistics.median(values) if values else float("inf")

    names = sorted({r.get("class") for r in items.get(reference, [])})
    worse = [c for c in names if share(arm, c) < share(reference, c)]
    ours, theirs = cost(arm), cost(reference)
    return {"arm": arm, "worse_classes": worse, "tokens_per_correct": ours, "reference_tokens_per_correct": theirs,
            "passes": bool(names) and not worse and ours < theirs}


def decide_floor(rows, tasks=None, reps=FLOOR_REPS, margin=FLOOR_MARGIN):
    """The WP3.4 rule, set before any run: raise the Codex risk floor only for clearly more correct work.

    xhigh must be right in at least `margin` more runs than high, over all tasks or within one task.
    A timeout is a run that is not correct. Anything but `reps` finished runs per cell is incomplete.
    Run `low` first: when GATE_REPS runs of every task are all correct, the tasks cannot tell efforts
    apart, and the rest of the suite is not worth its tokens. Run `high` next: once so many of its runs
    are correct that `margin` is out of reach, even a perfect xhigh cannot change the answer.
    """
    tasks, right, seen = tasks or list(hard.RISK), {}, {}
    for row in latest(rows):
        if row["task"] in tasks and row.get("status") in ("ok", "timeout"):
            key = (row["arm"], row["task"])
            seen[key] = seen.get(key, 0) + 1
            right[key] = right.get(key, 0) + bool(row.get("correct"))
    arms = SUITE_ARMS["risk"]
    correct = {arm: sum(right.get((arm, t), 0) for t in tasks) for arm in arms}
    if any(seen.get((arm, t), 0) != reps for arm in arms for t in tasks):
        low = [(seen.get(("fixed-low", t), 0), right.get(("fixed-low", t), 0)) for t in tasks]
        too_easy = all(runs >= GATE_REPS and runs == good for runs, good in low)
        if too_easy:
            return {"correct": correct, "decision": "stop, low is always right"}
        lost = [reps - right.get(("fixed-high", t), 0) for t in tasks]  # a run not made yet counts as lost
        low_failed = any(runs > good for runs, good in low)
        settled = low_failed and max(lost + [sum(lost)]) < margin
        return {"correct": correct, "decision": "keep high, xhigh cannot reach the margin" if settled else "incomplete"}
    gains = [right["fixed-xhigh", t] - right["fixed-high", t] for t in tasks]
    raise_floor = max(gains + [sum(gains)]) >= margin
    return {"correct": correct, "decision": "raise to xhigh" if raise_floor else "keep high",
            # When low is right every time, the tasks are too easy to support the choice.
            "informative": correct["fixed-low"] < reps * len(tasks)}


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


def run_jobs(jobs, out, workers, run):
    """Run jobs side by side, save each row as it finishes, and stop starting jobs at a usage limit."""
    limited, lock = threading.Event(), threading.Lock()

    def work(job):
        if limited.is_set():
            return
        try:
            row = run(*job)
        except Exception as problem:  # one broken run must not end the others; it stays pending
            row = {"task": job[0], "arms": list(job[1]), "rep": job[2], "status": "error",
                   "reason": "harness_" + type(problem).__name__}
        if row.get("reason") == QUOTA:
            limited.set()
        with lock:
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(json.dumps({k: row.get(k) for k in ("task", "arms", "rep", "status", "reason", "correct", "passed", "checks",
                                                      "model", "effort", "seconds")}), flush=True)

    with ThreadPoolExecutor(workers) as pool:
        for done in [pool.submit(work, job) for job in jobs]:
            done.result()
    return not limited.is_set()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--arm", action="append", help="repeatable; default: the arms of the suite")
    run.add_argument("--suite", choices=sorted(SUITES), default="baseline")
    run.add_argument("--task", action="append", choices=sorted(TASKS))
    run.add_argument("--reps", type=int, default=3)
    run.add_argument("--workers", type=int, default=3)
    run.add_argument("--timeout", type=int, default=900)
    run.add_argument("--revision", default=BASE_REVISION)
    run.add_argument("--codex", default="codex")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--keep-failed", type=Path, help="copy the code of failed hard-suite runs here; keep it out of Git")
    summ = sub.add_parser("summarize")
    summ.add_argument("rows", type=Path)
    summ.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "summarize":
        rows = rescore(load_rows(args.rows))
        summary, arms = summarize(rows), {r["arm"] for r in latest(rows)}
        summary["decisions"] = [decide(rows, a) for a in sorted(arms) if "fixed-high" in arms and a != "fixed-high"]
        if any(r["task"] in hard.RISK for r in latest(rows)):
            summary["risk_floor"] = decide_floor(rows)
        print(json.dumps(summary, indent=2) if args.json else markdown(summary))
        return 0
    jobs = pending(schedule(args.task or SUITES[args.suite], args.arm or SUITE_ARMS.get(args.suite, ARMS), args.reps), load_rows(args.out))
    print(json.dumps({"pending_runs": len(jobs)}), flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("a", encoding="utf-8") as out:
        complete = run_jobs(jobs, out, args.workers, lambda *job: run_one(*job, codex=args.codex, revision=args.revision,
                                                                          timeout=args.timeout, keep_failed=args.keep_failed))
    return 0 if complete else 3


if __name__ == "__main__":
    sys.exit(main())
