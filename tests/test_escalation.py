"""Escalation activation (WP3.2): classify the latest failure over synthetic transcripts."""

import importlib.util
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / ".agents/skills/adaptive-workflow"
spec = importlib.util.spec_from_file_location("model_routing", SKILL_DIR / "scripts/model_routing.py")
model_routing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model_routing)
classify = model_routing.classify_failure
action = model_routing.escalation_action


def claude_line(text):
    return json.dumps({"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": text}]}})


def codex_line(text):
    return json.dumps({"type": "response_item", "payload": {"type": "function_call_output",
                                                             "call_id": "call_1", "output": text}})


def transcript(*texts, line=claude_line):
    return "\n".join(line(text) for text in texts)


PYTEST_FAIL = """tests/test_ledger.py::test_posting_balances FAILED
E       AssertionError: assert Decimal('10.00') == Decimal('10.01')
1 failed, 12 passed in 0.31s"""

ENVIRONMENT = {
    "dependency": "Traceback (most recent call last):\n  File \"app.py\", line 1\nModuleNotFoundError: No module named 'yaml'",
    "usage-limit": "You've hit your usage limit. Upgrade or try again at Dec 1, 2026, 8:22 AM.",
    "permission": "cp: /etc/hosts: Permission denied",
    "service": "psycopg.OperationalError: connection to server at \"localhost\", port 5432 failed: Connection refused",
    "credential": "Error: Authentication required. Run `claude login`.",
}


class ClassifyTests(unittest.TestCase):
    def test_test_failures_are_reasoning_failures(self):
        self.assertEqual(classify(PYTEST_FAIL), {"class": "reasoning", "kind": None})
        self.assertEqual(classify("Expected status 403 but was 200")["class"], "reasoning")
        self.assertEqual(classify("expected: <5> but was: <4>\n[ERROR] Tests run: 3, Failures: 1")["class"], "reasoning")

    def test_environment_blockers_are_named(self):
        for kind, text in ENVIRONMENT.items():
            with self.subTest(kind=kind):
                self.assertEqual(classify(text), {"class": "environment", "kind": kind})
        self.assertEqual(classify("HTTP 429 Too Many Requests")["kind"], "usage-limit")
        self.assertEqual(classify("bash: mvn: command not found")["kind"], "dependency")

    def test_status_codes_need_an_http_word(self):
        self.assertEqual(classify("AssertionError: 401 != 200")["class"], "reasoning")
        self.assertEqual(classify("request failed: HTTP 401")["kind"], "credential")

    def test_latest_record_decides_in_both_transcript_formats(self):
        for line in (claude_line, codex_line):
            with self.subTest(host=line.__name__):
                fixed_then_failing = transcript(ENVIRONMENT["dependency"], "Successfully installed PyYAML-6.0",
                                                PYTEST_FAIL, line=line)
                self.assertEqual(classify(fixed_then_failing)["class"], "reasoning")
                failing_then_limited = transcript(PYTEST_FAIL, ENVIRONMENT["usage-limit"], line=line)
                self.assertEqual(classify(failing_then_limited), {"class": "environment", "kind": "usage-limit"})
                passing_last = transcript(PYTEST_FAIL, "13 passed in 0.29s", line=line)
                self.assertEqual(classify(passing_last)["class"], "reasoning")  # last record with a signal

    def test_no_signal_is_none(self):
        self.assertEqual(classify("13 passed in 0.29s")["class"], "none")
        self.assertEqual(classify("")["class"], "none")


class ActionTests(unittest.TestCase):
    reasoning = {"class": "reasoning", "kind": None}
    blocked = {"class": "environment", "kind": "dependency"}

    def test_two_refuted_hypotheses_escalate_up_to_three_times_then_ask(self):
        self.assertEqual(action(self.reasoning, refuted=1)["action"], "continue")
        for used in (0, 1, 2):
            result = action(self.reasoning, refuted=2, escalations_used=used)
            self.assertEqual(result["action"], "escalate", used)
            self.assertTrue(result["reason"].endswith("--escalated {}".format(used + 1)), result["reason"])
        stop = action(self.reasoning, refuted=2, escalations_used=3)
        self.assertEqual(stop["action"], "ask")
        self.assertIn("3 automatic escalations used", stop["reason"])

    def test_top_tier_asks_before_max_or_fable(self):
        result = action(self.reasoning, refuted=2, escalations_used=1, tier="critical")
        self.assertEqual(result["action"], "ask")
        self.assertIn("max effort or Fable needs approval", result["reason"])
        self.assertEqual(action(self.reasoning, refuted=2, tier="architect")["action"], "escalate")

    def test_same_failure_after_two_fixes_escalates(self):
        self.assertEqual(action(self.reasoning, fix_attempts=1)["action"], "continue")
        self.assertEqual(action(self.reasoning, fix_attempts=2)["action"], "escalate")
        self.assertEqual(action(None, fix_attempts=2)["action"], "escalate")
        self.assertEqual(action({"class": "none", "kind": None}, fix_attempts=2)["action"], "continue")

    def test_environment_blocker_is_reported_never_escalated(self):
        result = action(self.blocked, refuted=3, fix_attempts=3)
        self.assertEqual(result["action"], "pause-step")
        self.assertIn("never escalate", result["reason"])

    def test_table_order(self):
        self.assertEqual(action(self.blocked, verified=True)["action"], "stop")
        self.assertEqual(action(self.reasoning, refuted=2, risk_found=True)["action"], "add-risk")
        self.assertEqual(action(self.reasoning, refuted=2, contradictory=True)["action"], "independent-review")

    def test_escalation_moves_one_tier(self):
        base = model_routing.choose("lean-senior-engineering")
        stepped = model_routing.choose("lean-senior-engineering", escalated=True)
        self.assertEqual((base["tier"], stepped["tier"]), ("standard", "senior"))


class CliTests(unittest.TestCase):
    def run_cli(self, *argv):
        stream = io.StringIO()
        with redirect_stdout(stream):
            model_routing.main(["escalate", *argv])
        return stream.getvalue().strip()

    def test_cli_prints_the_class_never_the_log_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "run.jsonl"
            log.write_text(transcript("token=sk-test-123 " + PYTEST_FAIL), encoding="utf-8")
            out = self.run_cli("--log", str(log), "--fix-attempts", "2")
            self.assertEqual(out, "escalate: the same test still fails after two fix attempts; "
                                  "rerun choose with --escalated 1")
            data = json.loads(self.run_cli("--log", str(log), "--refuted", "2", "--escalations-used", "3", "--json"))
            self.assertEqual((data["action"], data["failure"]["class"]), ("ask", "reasoning"))
            log.write_text(transcript(ENVIRONMENT["usage-limit"]), encoding="utf-8")
            out = self.run_cli("--log", str(log), "--refuted", "2")
            self.assertEqual(out, "pause-step: usage-limit blocker: confirm it, continue independent work, report it; "
                                  "never escalate")
            self.assertNotIn("sk-test", out)


if __name__ == "__main__":
    unittest.main()
