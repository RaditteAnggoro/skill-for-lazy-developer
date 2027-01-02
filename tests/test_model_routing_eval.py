"""Offline checks for the model routing evaluation harness (WP0.3); no model is called."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from scripts import run_model_routing_eval as harness

ws_mod = harness.workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Path(self.tmp.name)
        ws_mod.build(self.ws)
        self.before = ws_mod.digest(self.ws)

    def edit(self, rel, text):
        (self.ws / rel).write_text(text, encoding="utf-8")
        return sorted(ws_mod.changed_files(self.before, ws_mod.digest(self.ws)))

    def test_build_is_deterministic_and_covers_seven_tasks(self):
        with tempfile.TemporaryDirectory() as other:
            ws_mod.build(other)
            self.assertEqual(ws_mod.digest(other), self.before)
        self.assertEqual(len(ws_mod.TASKS), 7)
        self.assertEqual(sorted(t[0] for t in ws_mod.TASKS.values()),
                         ["balanced", "balanced", "deep", "deep", "financial", "light", "light"])

    def test_untouched_workspace_fails_every_edit_task(self):
        for task in ("light-typo", "balanced-ui", "balanced-fix"):
            self.assertFalse(ws_mod.score(task, self.ws, "", []), task)

    def test_typo_fix_must_be_exact_and_alone(self):
        self.assertTrue(ws_mod.score("light-typo", self.ws, "", self.edit("docs/OPERATIONS.md", ws_mod.FIXED_DOC)))
        changed = self.edit("web/payment.html", ws_mod.FORM + "<!-- stray -->")
        self.assertFalse(ws_mod.score("light-typo", self.ws, "", changed))

    def test_fee_fix_runs_the_tests(self):
        fixed = ws_mod.FEES.replace("    return [base] * parts\n",
                                    "    extra = total_cents - base * parts\n"
                                    "    return [base + (1 if i < extra else 0) for i in range(parts)]\n")
        self.assertTrue(ws_mod.score("balanced-fix", self.ws, "", self.edit("tools/fees.py", fixed)))
        changed = self.edit("tools/test_fees.py", "import unittest\n")
        self.assertFalse(ws_mod.score("balanced-fix", self.ws, "", changed))

    def test_ui_change_needs_label_disabled_state_and_script(self):
        good = ws_mod.FORM.replace(">Submit<", " disabled>Send payment<").replace(
            "</form>", "</form>\n  <script>amount.oninput = () => submit.disabled = !amount.value;</script>")
        self.assertTrue(ws_mod.score("balanced-ui", self.ws, "", self.edit("web/payment.html", good)))
        self.assertFalse(ws_mod.score("balanced-ui", self.ws, "", self.edit("web/payment.html",
                                                                            ws_mod.FORM.replace("Submit", "Send payment"))))
        both = good.replace("</form>", "<button>Submit</button></form>")
        self.assertFalse(ws_mod.score("balanced-ui", self.ws, "", self.edit("web/payment.html", both)))

    def test_keyword_oracles(self):
        self.assertTrue(ws_mod.score("deep-failure", self.ws, "allocatesFee fails: RoundingMode.DOWN drops a cent", []))
        self.assertFalse(ws_mod.score("deep-failure", self.ws, "allocatesFee fails somewhere", []))
        self.assertTrue(ws_mod.score("financial-review", self.ws, "RepaymentWriter is not idempotent", []))
        self.assertFalse(ws_mod.score("financial-review", self.ws, "RepaymentWriter is not idempotent",
                                      ["docs/OPERATIONS.md"]))
        self.assertTrue(ws_mod.score("deep-architecture", self.ws,
                                     "PaymentController -> PaymentFacade -> LedgerService -> LedgerRepository", []))
        self.assertTrue(ws_mod.score("light-explain", self.ws, "LedgerService.java:233: 18 >= 17, returns 1", []))
        observed = ("`LedgerService.applySettlementCutoff` returns **`1`** at 18:30, indicating next-business-day "
                    "settlement. `now.getHour()` is `18`, which meets the `>= 17` cutoff.")
        self.assertFalse(ws_mod.score("light-explain", self.ws, observed, []), "no source anchor")
        self.assertTrue(ws_mod.score("light-explain", self.ws, observed + " LedgerService.java:233", []))
        # Observed on 2026-12-20: a correct answer that does not repeat the method name.
        row = {"task": "light-explain", "status": "ok", "correct": False, "changed_files": 0,
               "answer": "It returns `1`. 18 is past the 17:00 cutoff (core/LedgerService.java:231)."}
        self.assertTrue(harness.rescore([row])[0]["correct"])
        self.assertFalse(harness.rescore([dict(row, status="timeout")])[0]["correct"])
        self.assertFalse(ws_mod.score("light-explain", self.ws, "LedgerService.java:233 returns 0 before 17", []))


class HarnessTests(unittest.TestCase):
    def test_command_isolates_the_user_setup(self):
        cmd = harness.build_command("codex", Path("/w"), "read-only", None, "high", Path("/s"), Path("/r"))
        for flag in ("--ignore-user-config", "--ignore-rules", "skip_host_skill_discovery", 'web_search="disabled"',
                     "sandbox_workspace_write.network_access=false", 'approval_policy="never"'):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index("--disable") + 1], "hooks")
        self.assertIn('model_reasoning_effort="high"', cmd)
        self.assertNotIn("--model", cmd)
        plain = harness.build_command("codex", Path("/w"), "workspace-write", "gpt-6-luna", None, Path("/s"), Path("/r"))
        self.assertEqual(plain[plain.index("--model") + 1], "gpt-6-luna")
        self.assertFalse(any("model_reasoning_effort" in part for part in plain))

    def test_stage_zero_arms(self):
        self.assertEqual(harness.arm_settings("fixed-high", "light-typo"), (None, "high"))
        self.assertEqual(harness.arm_settings("host-default", "light-typo"), (None, None))
        with self.assertRaises(ValueError):
            harness.arm_settings("cheapest", "light-typo")

    def test_tiered_arms_use_the_pinned_tier_agents(self):
        expected = {("tiered", "light-typo"): ("gpt-6-luna", "medium"), ("tiered", "balanced-fix"): ("gpt-6.2-sol", "medium"),
                    ("tiered", "senior-money"): ("gpt-6.3-astra", "high"), ("tiered", "financial-repayments"): ("gpt-6.3-astra", "high"),
                    ("tiered:economy", "security-uploads"): ("gpt-6.3-astra", "high"), ("tiered:economy", "balanced-fix"): ("gpt-6-luna", "medium")}
        for (arm, task), setting in expected.items():
            self.assertEqual(harness.arm_settings(arm, task), setting, (arm, task))

    def test_schedule_alternates_arm_order(self):
        jobs = harness.schedule(["a", "b"], ["x", "y"], 2, lambda arm, task: arm)
        self.assertEqual([j[1] for j in jobs], [("x",), ("y",), ("y",), ("x",), ("y",), ("x",), ("x",), ("y",)])

    def test_arms_with_the_same_setting_share_one_run(self):
        jobs = harness.schedule(["a"], ["x", "y", "z"], 1, lambda arm, task: arm == "y")
        self.assertEqual(jobs, [("a", ("x", "z"), 0), ("a", ("y",), 0)])
        row = {"task": "a", "class": "c", "arms": ["x", "z"], "rep": 0, "status": "ok", "correct": True}
        self.assertEqual({r["arm"] for r in harness.latest([row])}, {"x", "z"})
        self.assertEqual(harness.pending(jobs, [row]), [("a", ("y",), 0)])

    def test_resume_skips_completed_runs_and_keeps_the_latest_attempt(self):
        jobs = harness.schedule(["a"], ["x", "y"], 2, lambda arm, task: arm)
        rows = [{"task": "a", "arm": "x", "rep": 0, "status": "ok"},
                {"task": "a", "arm": "y", "rep": 0, "status": "timeout"}]
        self.assertEqual(harness.pending(jobs, rows), [("a", ("y",), 0), ("a", ("y",), 1), ("a", ("x",), 1)])
        retried = rows + [{"task": "a", "arm": "y", "rep": 0, "status": "ok", "correct": True}]
        self.assertEqual(harness.summarize(retried)["per_arm"]["y"]["runs"], 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.jsonl"
            path.write_text(json.dumps(rows[0]) + "\n{broken\n")
            self.assertEqual(harness.load_rows(path), [rows[0]])
            self.assertEqual(harness.load_rows(Path(tmp) / "missing.jsonl"), [])

    def test_events_sum_usage_and_classify_limits(self):
        stdout = "\n".join(json.dumps(e) for e in [
            {"type": "item.completed", "item": {"type": "command_execution", "exit_code": 0}},
            {"type": "item.completed", "item": {"type": "command_execution", "exit_code": 1}},
            {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 9}},
            {"type": "turn.completed", "usage": {"input_tokens": 50, "reasoning_output_tokens": 4}},
        ]) + "\nnot json"
        usage, commands, failures, error, transient = harness.parse_events(stdout)
        self.assertEqual(usage, {"input_tokens": 150, "cached_input_tokens": 60, "output_tokens": 9,
                                 "reasoning_output_tokens": 4})
        self.assertEqual((commands, failures, error, transient), (2, 1, None, 0))
        retried = json.dumps({"type": "error", "message": "Reconnecting... 1/5"}) + "\n" + stdout
        self.assertEqual(harness.parse_events(retried)[3:], (None, 1))
        limited = json.dumps({"type": "turn.failed", "error": {"message": "You've hit your usage limit."}})
        self.assertEqual(harness.parse_events(limited)[3], "possible_rate_or_quota_limit")

    def test_rollout_settings_and_catalog_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            day = home / "sessions/2026/12/01"
            day.mkdir(parents=True)
            context = {"type": "turn_context", "payload": {"model": "gpt-6.2-sol", "effort": None,
                                                           "collaboration_mode": {"settings": {"reasoning_effort": None}}}}
            (day / "r.jsonl").write_text(json.dumps({"type": "session_meta"}) + "\n" + json.dumps(context) + "\n")
            self.assertEqual(harness.session_settings(home), ("gpt-6.2-sol", None))
            context["payload"]["collaboration_mode"]["settings"]["reasoning_effort"] = "medium"
            (day / "r.jsonl").write_text(json.dumps(context) + "\n")
            self.assertEqual(harness.session_settings(home), ("gpt-6.2-sol", "medium"))
            context["payload"]["effort"] = "high"
            (day / "r.jsonl").write_text(json.dumps(context) + "\n")
            self.assertEqual(harness.session_settings(home), ("gpt-6.2-sol", "high"))
            (home / "models_cache.json").write_text(json.dumps({"models": [
                {"slug": "gpt-6.2-sol", "default_reasoning_level": "low"}]}))
            self.assertEqual(harness.catalog_default_effort("gpt-6.2-sol", home), "low (catalog default)")
            self.assertIsNone(harness.catalog_default_effort("gpt-9", home))

    def test_summary_counts_correct_and_tokens_per_correct(self):
        reps = iter(range(100))

        def row(arm, correct, tokens, status="ok"):
            return {"task": "light-typo", "arm": arm, "rep": next(reps), "status": status, "correct": correct,
                    "seconds": 10,
                    "commands": 2, "model": "gpt-6.2-sol", "effort": "high",
                    "usage": {"input_tokens": tokens, "cached_input_tokens": tokens // 2, "output_tokens": 100}}
        rows = [row("fixed-high", True, 1000), row("fixed-high", False, 3000), row("fixed-high", True, 2000),
                row("host-default", True, 500), row("host-default", False, 0, status="error")]
        rows[-1]["reason"] = "possible_rate_or_quota_limit"
        summary = harness.summarize(rows)
        high, default = summary["per_arm"]["fixed-high"], summary["per_arm"]["host-default"]
        self.assertEqual((high["runs"], high["completed"], high["correct"]), (3, 3, 2))
        self.assertEqual(high["tokens_per_correct"], 3150)
        self.assertEqual((default["completed"], default["blocked"]), (1, ["possible_rate_or_quota_limit"]))
        table = harness.markdown(summary)
        self.assertIn("| fixed-high | 3 | 3 | 2 |", table)
        self.assertIn("3,150", table)
        self.assertIn("light-typo · fixed-high | 2 / 3", table)

    def test_default_arms_share_runs_with_tiers_of_the_same_setting(self):
        jobs = harness.schedule(["light-typo"], harness.ARMS, 1)
        self.assertIn(("light-typo", ("tiered", "tiered:economy"), 0), jobs)
        self.assertIn(("light-typo", ("host-default",), 0), jobs)

    def test_a_moved_host_default_is_not_credited_to_the_arm(self):
        fake = """#!{python}
import json, os, pathlib, sys
home = pathlib.Path(os.environ["CODEX_HOME"]) / "sessions"; home.mkdir()
(home / "r.jsonl").write_text(json.dumps({{"type": "turn_context", "payload": {{"model": "{model}", "effort": "low"}}}}))
pathlib.Path(sys.argv[sys.argv.index("--output-last-message") + 1]).write_text(json.dumps({{"answer": "x", "evidence": []}}))
print(json.dumps({{"type": "turn.completed", "usage": {{"input_tokens": 5}}}}))
"""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "auth.json").write_text("{}")
            codex = Path(tmp) / "codex"
            for model, reason in ((harness.HOST_DEFAULT[0], None), ("gpt-9-astra", "host_default_moved")):
                codex.write_text(fake.format(python=sys.executable, model=model))
                codex.chmod(0o755)
                with mock.patch.dict(os.environ, {"CODEX_HOME": tmp}):
                    row = harness.run_one("light-typo", ["host-default"], 0, codex=str(codex), revision="HEAD", timeout=60)
                self.assertEqual((row["reason"], row["model"], row["correct"]), (reason, model, False))
            codex.write_text(fake.format(python=sys.executable, model=harness.HOST_DEFAULT[0]))
            with mock.patch.dict(os.environ, {"CODEX_HOME": tmp}):
                row = harness.run_one("standard-durations", ["host-default"], 2, codex=str(codex), revision="HEAD", timeout=60,
                                      keep_failed=Path(tmp) / "failed")
            self.assertEqual((row["status"], row["passed"], row["checks"]), ("ok", 0, 11))
            kept = Path(tmp) / "failed" / "standard-durations-{}-low-rep2".format(harness.HOST_DEFAULT[0])
            self.assertIn("def parse_duration", (kept / "durations.py").read_text())

    def test_decision_needs_every_class_and_a_lower_cost(self):
        def row(arm, task_class, correct, tokens, rep=0):
            return {"task": task_class, "class": task_class, "arm": arm, "rep": rep, "status": "ok", "correct": correct,
                    "usage": {"input_tokens": tokens}}
        base = [row("fixed-high", "a", True, 100), row("fixed-high", "b", True, 100)]
        self.assertTrue(harness.decide(base + [row("t", "a", True, 80), row("t", "b", True, 80)], "t")["passes"])
        worse = harness.decide(base + [row("t", "a", True, 10), row("t", "b", False, 10)], "t")
        self.assertEqual((worse["passes"], worse["worse_classes"]), (False, ["b"]))
        self.assertFalse(harness.decide(base + [row("t", "a", True, 120), row("t", "b", True, 120)], "t")["passes"])
        # Cheaper per correct task overall, yet one class got less reliable.
        three = base + [row("fixed-high", "c", True, 100)] + [row("t", c, True, 10) for c in "ab"]
        mixed = harness.decide(three + [row("t", "c", True, 10), row("t", "c", False, 10, rep=1)], "t")
        self.assertLess(mixed["tokens_per_correct"], mixed["reference_tokens_per_correct"])
        self.assertEqual((mixed["passes"], mixed["worse_classes"]), (False, ["c"]))
        failed = dict(row("t", "b", False, 0), status="timeout")
        self.assertEqual(harness.decide(base + [row("t", "a", True, 1), failed], "t")["worse_classes"], ["b"])

    def test_usage_limit_stops_new_runs_but_keeps_finished_rows(self):
        seen = []

        def run(task, arms, rep):
            seen.append(rep)
            return {"task": task, "arms": list(arms), "rep": rep, "status": "error" if rep == 1 else "ok",
                    "reason": harness.QUOTA if rep == 1 else None}

        out = io.StringIO()
        with redirect_stdout(io.StringIO()):
            complete = harness.run_jobs([("a", ("x",), n) for n in range(5)], out, 1, run)
        self.assertEqual((complete, seen, len(out.getvalue().splitlines())), (False, [0, 1], 2))

    def test_one_broken_run_does_not_end_the_others(self):
        def run(task, arms, rep):
            if rep == 1:
                raise OSError("disk")
            return {"task": task, "arms": list(arms), "rep": rep, "status": "ok"}

        out = io.StringIO()
        jobs = [("a", ("x",), n) for n in range(4)]
        with redirect_stdout(io.StringIO()):
            self.assertTrue(harness.run_jobs(jobs, out, 2, run))
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([r["reason"] for r in rows if r["status"] == "error"], ["harness_OSError"])
        self.assertEqual(harness.pending(jobs, rows), [("a", ("x",), 1)])

    def test_timeout_ends_the_whole_process_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = "import subprocess,sys,time;p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);" \
                     "open('child','w').write(str(p.pid));time.sleep(60)"
            started = time.monotonic()
            with self.assertRaises(subprocess.TimeoutExpired):
                harness.run_process([sys.executable, "-c", script], "", dict(os.environ), tmp, 2)
            self.assertLess(time.monotonic() - started, 30, "waited for the orphan to exit on its own")
            child = int((Path(tmp) / "child").read_text())
            for _ in range(100):
                try:
                    os.kill(child, 0)
                except ProcessLookupError:
                    break
                state = subprocess.run(["ps", "-o", "stat=", "-p", str(child)], capture_output=True, text=True).stdout.strip()
                if not state or state.startswith("Z"):
                    break
                time.sleep(0.05)
            else:
                self.fail("the child process is still running")


class RiskFloorTests(unittest.TestCase):
    def rows(self, low, high, xhigh, reps=5):
        """Rows for each effort from the number of correct runs per task."""
        return [{"task": task, "arm": "fixed-" + arm, "rep": rep, "status": "ok", "correct": rep < right}
                for arm, counts in (("low", low), ("high", high), ("xhigh", xhigh))
                for task, right in zip(harness.hard.RISK, counts) for rep in range(reps)]

    def test_floor_rises_only_for_a_clear_gain(self):
        def decide(*counts):
            result = harness.decide_floor(self.rows(*counts))
            return result["decision"], result["informative"]
        self.assertEqual(decide((1, 1, 1), (4, 4, 4), (5, 5, 4)), ("keep high", True))
        self.assertEqual(decide((1, 1, 1), (4, 4, 4), (5, 5, 5)), ("raise to xhigh", True))
        self.assertEqual(decide((1, 1, 1), (5, 5, 2), (3, 4, 5)), ("raise to xhigh", True), "one task is enough")
        self.assertEqual(decide((5, 5, 5), (5, 5, 5), (5, 5, 5)), ("keep high", False))

    def test_floor_needs_every_run_and_counts_timeouts_as_wrong(self):
        rows = self.rows((0, 0, 0), (4, 4, 4), (5, 5, 5))  # high alone cannot settle this
        self.assertEqual(harness.decide_floor(rows[:-1])["decision"], "incomplete")
        self.assertEqual(harness.decide_floor(rows[:-1] + [dict(rows[-1], status="error")])["decision"], "incomplete")
        slow = [dict(r, status="timeout", correct=None) if r["arm"] == "fixed-high" and r["rep"] < 1 else r for r in rows]
        self.assertEqual(harness.decide_floor(slow)["decision"], "raise to xhigh")

    def test_low_runs_first_and_can_end_the_evaluation(self):
        low = [row for row in self.rows((3, 3, 3), (0, 0, 0), (0, 0, 0), reps=3) if row["arm"] == "fixed-low"]
        self.assertEqual(harness.decide_floor(low)["decision"], "stop, low is always right")
        self.assertEqual(harness.decide_floor(low[:-1])["decision"], "incomplete")
        self.assertEqual(harness.decide_floor(low[:-1] + [dict(low[-1], correct=False)])["decision"], "incomplete")

    def test_high_can_settle_the_question_without_xhigh(self):
        def decide(low, high, reps=5):
            rows = self.rows(low, high, (0, 0, 0))
            return harness.decide_floor([r for r in rows if r["arm"] != "fixed-xhigh" and r["rep"] < reps])["decision"]
        settled = "keep high, xhigh cannot reach the margin"
        self.assertEqual(decide((5, 5, 4), (5, 5, 5)), settled)
        self.assertEqual(decide((5, 5, 4), (5, 4, 4)), settled)
        self.assertEqual(decide((5, 5, 4), (4, 4, 4)), "incomplete")
        self.assertEqual(decide((5, 5, 4), (5, 5, 2)), "incomplete")
        self.assertEqual(decide((5, 5, 3), (5, 5, 5), reps=4), "incomplete", "missing runs count as lost")
        # The shortcut never disagrees with the full rule, whatever xhigh does.
        for high in ((5, 5, 3), (4, 4, 5), (5, 4, 4)):
            self.assertEqual(harness.decide_floor(self.rows((4, 5, 5), high, (5, 5, 5)))["decision"], "keep high")

    def test_risk_suite_runs_three_efforts_on_risk_tasks_only(self):
        jobs = harness.schedule(harness.SUITES["risk"], harness.SUITE_ARMS["risk"], harness.FLOOR_REPS)
        self.assertEqual(len(jobs), 45)
        self.assertEqual({harness.arm_settings(arm, task)[1] for task, arms, _ in jobs for arm in arms}, {"low", "high", "xhigh"})
        self.assertFalse(set(harness.SUITES["risk"]) & set(harness.SUITES["hard"]))
        for task in harness.SUITES["risk"]:  # the floor in use must be the one under test
            self.assertEqual(harness.effective("tiered", task), harness.effective("fixed-high", task))


class HardSuiteTests(unittest.TestCase):
    def test_start_fails_reference_passes_and_visible_tests_hold(self):
        hard = harness.hard

        def outcome(task):
            with tempfile.TemporaryDirectory() as tmp:
                hard.build(task, tmp)
                start = hard.check(task, tmp)
                hard.write(tmp, hard.REFERENCE[task])
                package = hard.TASKS[task][5]["allow"].strip("/")
                visible = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", package, "-t", "."],
                                         cwd=tmp, capture_output=True).returncode
                return task, start, hard.check(task, tmp), visible

        with ThreadPoolExecutor(3) as pool:
            for task, start, reference, visible in pool.map(outcome, hard.TASKS):
                self.assertLess(start[0], start[1], task)
                self.assertGreaterEqual(reference[1], 10, task)
                self.assertEqual((reference[0], reference[2], visible), (reference[1], [], 0), task)

    def test_workspace_never_contains_hidden_material(self):
        hard = harness.hard
        self.assertEqual(set(hard.FILES), set(hard.TASKS))
        for task in hard.TASKS:
            text = "\n".join(hard.FILES[task].values()) + hard.TASKS[task][4]
            self.assertNotIn("hidden", text.casefold(), task)
            solved = [path for path, text in hard.REFERENCE[task].items() if hard.FILES[task].get(path) != text]
            self.assertTrue(solved, task)
            if task != "risk-payouts":  # its unchanged files are part of the starting code
                self.assertEqual(len(solved), len(hard.REFERENCE[task]), task)

    def test_every_planted_defect_is_caught_alone(self):
        hard, task = harness.hard, "risk-payouts"

        def outcome(defect):
            with tempfile.TemporaryDirectory() as tmp:
                hard.build(task, tmp)
                hard.write(tmp, hard.plant(hard.REFERENCE[task], [defect]))
                return defect[0], hard.check(task, tmp)[2]

        with ThreadPoolExecutor(4) as pool:
            for name, failed in pool.map(outcome, hard.DEFECTS):
                self.assertTrue(failed, name)
                self.assertNotEqual(failed, ["load"], name)

    def test_migration_check_allows_smaller_batches_but_not_larger_ones(self):
        hard = harness.hard
        loop = "    moved = 0\n    for start in range(0, len(plan), batch_size):"
        source = hard.REFERENCE["migration-contacts"]["contacts/migrate.py"]
        self.assertEqual(source.count(loop), 1)
        for size, failed in (("max(1, batch_size - 1)", []), ("batch_size * 2", ["test_progress_is_committed"]),
                             ("len(plan) + 1", ["test_progress_is_committed"])):
            with tempfile.TemporaryDirectory() as tmp:
                hard.build("migration-contacts", tmp)
                hard.write(tmp, {"contacts/migrate.py": source.replace(loop, "    batch_size = " + size + "\n" + loop)})
                self.assertEqual(hard.check("migration-contacts", tmp)[2], failed, size)

    def test_changed_schema_scores_zero(self):
        hard = harness.hard
        for task, details in hard.RISK.items():
            with tempfile.TemporaryDirectory() as tmp:
                hard.build(task, tmp)
                hard.write(tmp, hard.REFERENCE[task])
                with (Path(tmp) / details[5]["fixed"]).open("a") as schema:
                    schema.write("-- changed\n")
                self.assertEqual(hard.check(task, tmp)[2], ["fixed_file_changed"], task)

    def test_broken_module_scores_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            harness.hard.build("standard-durations", tmp)
            (Path(tmp) / "timing/durations.py").write_text("def broken(:\n")
            self.assertEqual(harness.hard.check("standard-durations", tmp), (0, 11, ["load"]))

    def test_result_counts_only_when_every_hidden_test_ran(self):
        twice = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n    def test_a(self): pass\n"
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(harness.hard.HIDDEN, {"standard-durations": twice}):
            self.assertEqual(harness.hard.check("standard-durations", tmp), (0, 2, ["load"]))


if __name__ == "__main__":
    unittest.main()
