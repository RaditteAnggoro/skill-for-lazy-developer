from datetime import datetime, timedelta, timezone
import importlib.util
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".agents/skills/adaptive-workflow/scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("routing_shadow", SCRIPTS / "routing_shadow.py")
shadow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shadow)

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


class ShadowLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "cache"
        self.env = {"LAZY_DEV_CACHE_DIR": str(self.dir)}

    def cli(self, *argv):
        stream = io.StringIO()
        with redirect_stdout(stream):
            shadow.main(list(argv), env=self.env)
        return stream.getvalue().strip()

    def test_records_nothing_until_enabled(self):
        self.assertIsNone(shadow.record(self.dir, "codex", "lean-senior-engineering", "gpt-6.2-sol", "medium"))
        self.assertFalse((self.dir / shadow.LEDGER).exists())
        self.assertEqual(self.cli("record", "--host", "codex", "--workflow", "lean-senior-engineering",
                                  "--ran-model", "gpt-6.2-sol"), "not recorded (shadow mode off)")
        self.assertIn("on", self.cli("enable"))
        self.assertEqual(self.cli("record", "--host", "codex", "--workflow", "lean-senior-engineering",
                                  "--ran-model", "gpt-6.2-sol", "--ran-effort", "medium"), "recorded")
        self.assertEqual(self.cli("status"), "shadow mode on; 1 tasks recorded")
        self.assertIn("existing ledger kept", self.cli("disable"))
        self.assertTrue((self.dir / shadow.LEDGER).exists())
        self.assertEqual(self.cli("status"), "shadow mode off; 1 tasks recorded")

    def test_line_holds_recommendation_and_what_ran_without_free_text(self):
        self.cli("enable")
        line = shadow.record(self.dir, "claude", "systematic-debugging", "claude-sonnet-5-5 ; rm -rf /", "high",
                             risks=["financial", "made up words"], now=NOW)
        self.assertEqual(line["recommended"], {"tier": "architect", "effort": "xhigh"})
        codex = shadow.record(self.dir, "codex", "systematic-debugging", "gpt-6.3-astra", "high", risks=["financial"], now=NOW)
        self.assertEqual(codex["recommended"], {"tier": "architect", "effort": "high"})
        self.assertEqual(line["ran"]["tier"], "standard")
        self.assertEqual(line["ran"]["model"], "claude-sonnet-5-5rm-rf")
        self.assertEqual(line["risks"], ["financial"])
        unknown = shadow.record(self.dir, "codex", "please summarise my secret file", "gpt-6-luna", "nonsense", now=NOW)
        self.assertEqual((unknown["workflow"], unknown["ran"]["effort"]), ("unknown", None))
        stored = (self.dir / shadow.LEDGER).read_text(encoding="utf-8")
        self.assertNotIn("secret", stored)
        self.assertNotIn("made up", stored)
        self.assertEqual(set(json.loads(stored.splitlines()[0])),
                         {"ts", "host", "workflow", "risks", "small", "recommended", "ran"})

    def test_ledger_rotates_and_report_reads_both_files(self):
        self.cli("enable")
        (self.dir / shadow.LEDGER).write_text("x" * (shadow.LEDGER_LIMIT + 1), encoding="utf-8")
        shadow.record(self.dir, "codex", "lean-senior-engineering", "gpt-6.2-sol", "medium", now=NOW)
        self.assertTrue((self.dir / shadow.ROTATED).exists())
        self.assertEqual(len(shadow.load(self.dir)), 1)


class ShadowSummaryTests(unittest.TestCase):
    @staticmethod
    def line(workflow, rec, ran, effort_rec, effort_ran, days=0, risks=()):
        return {"ts": (NOW + timedelta(days=days)).isoformat(), "workflow": workflow, "risks": list(risks),
                "recommended": {"tier": rec, "effort": effort_rec}, "ran": {"tier": ran, "effort": effort_ran}}

    def test_counts_agreement_mismatch_and_under_tiering(self):
        lines = [
            self.line("lean-senior-engineering", "standard", "standard", "medium", "medium"),
            self.line("lean-senior-engineering", "standard", "standard", "medium", "high"),
            self.line("systematic-debugging", "architect", "standard", "xhigh", "medium", risks=["financial"]),
            self.line("architecture-map", "standard", "architect", "medium", "high", days=3),
            self.line("lean-senior-engineering", "standard", None, "medium", "medium"),
            self.line("ui-implementation", "standard", "routine", "medium", "low"),
        ]
        summary = shadow.summarize(lines)
        self.assertEqual((summary["tasks"], summary["agree"], summary["tier_agree"]), (6, 1, 2))
        self.assertEqual((summary["under"], summary["over"], summary["unknown_tier"], summary["under_floor"]),
                         (2, 1, 1, 1))
        self.assertEqual(summary["days"], 3)
        self.assertFalse(summary["ready"])
        self.assertEqual(summary["mismatches"]["systematic-debugging: architect · xhigh -> standard · medium"], 1)
        table = shadow.markdown(summary)
        self.assertIn("| Ran below recommendation (suspected under-tiering) | 2 (40%) |", table)
        self.assertIn("| Enough data (50+ tasks or 14+ days) | no |", table)

    def test_ready_after_fifty_tasks_or_two_weeks(self):
        same = [self.line("lean-senior-engineering", "standard", "standard", "medium", "medium")]
        self.assertTrue(shadow.summarize(same * 50)["ready"])
        self.assertFalse(shadow.summarize(same * 49)["ready"])
        spread = same + [self.line("lean-senior-engineering", "standard", "standard", "medium", "medium", days=14)]
        self.assertTrue(shadow.summarize(spread)["ready"])

    def test_empty_report_claims_nothing(self):
        table = shadow.markdown(shadow.summarize([]))
        self.assertIn("| Tasks recorded | 0 |", table)
        self.assertIn("| Tier and effort agree | 0 |", table)
        self.assertNotIn("%", table)


if __name__ == "__main__":
    unittest.main()
