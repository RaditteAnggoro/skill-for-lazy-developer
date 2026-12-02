"""Offline checks for the model routing evaluation harness (WP0.3); no model is called."""

import json
import os
from pathlib import Path
import tempfile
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
        self.assertTrue(ws_mod.score("light-explain", self.ws, "applySettlementCutoff: 18 >= 17, returns 1", []))
        observed = ("`LedgerService.applySettlementCutoff` returns **`1`** at 18:30, indicating next-business-day "
                    "settlement. `now.getHour()` is `18`, which meets the `>= 17` cutoff.")
        self.assertTrue(ws_mod.score("light-explain", self.ws, observed, []))
        self.assertFalse(ws_mod.score("light-explain", self.ws, "applySettlementCutoff returns 0 before 17", []))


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

    def test_tiered_arm_follows_policy_and_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            codex = Path(tmp) / "codex"
            codex.mkdir()
            levels = [{"effort": e} for e in ("low", "medium", "high", "xhigh")]
            models = [{"slug": s, "display_name": s, "visibility": "list", "supported_reasoning_levels": levels}
                      for s in ("gpt-6-luna", "gpt-6.2-sol", "gpt-6.2-astra")]
            (codex / "models_cache.json").write_text(json.dumps({"models": models}), encoding="utf-8")
            env = {"LAZY_DEV_CACHE_DIR": str(Path(tmp) / "cache"), "CODEX_HOME": str(codex)}
            with mock.patch.dict(os.environ, env):
                self.assertEqual(harness.arm_settings("tiered", "light-typo", env), ("gpt-6-luna", "low"))
                self.assertEqual(harness.arm_settings("tiered", "balanced-fix", env), ("gpt-6.2-sol", "medium"))
                self.assertEqual(harness.arm_settings("tiered", "financial-review", env), ("gpt-6.2-astra", "xhigh"))
                self.assertEqual(harness.arm_settings("tiered:economy", "balanced-fix", env)[0], "gpt-6-luna")

    def test_schedule_alternates_arm_order(self):
        jobs = harness.schedule(["a", "b"], ["x", "y"], 2)
        self.assertEqual(len(jobs), 8)
        self.assertEqual([j[1] for j in jobs[:4]], ["x", "y", "y", "x"])
        self.assertEqual([j[1] for j in jobs[4:]], ["y", "x", "x", "y"])

    def test_resume_skips_completed_runs_and_keeps_the_latest_attempt(self):
        jobs = harness.schedule(["a"], ["x", "y"], 2)
        rows = [{"task": "a", "arm": "x", "rep": 0, "status": "ok"},
                {"task": "a", "arm": "y", "rep": 0, "status": "timeout"}]
        self.assertEqual(harness.pending(jobs, rows), [("a", "y", 0), ("a", "y", 1), ("a", "x", 1)])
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


if __name__ == "__main__":
    unittest.main()
