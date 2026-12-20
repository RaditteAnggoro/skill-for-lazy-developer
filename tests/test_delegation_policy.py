from pathlib import Path
import unittest

import yaml

import json

from scripts.evaluate_delegation import MAX_CONCURRENT, decide, routing_matches, trace


ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests/delegation_cases.yaml"


class DelegationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))["cases"]

    def test_decision_table(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                decision, role = decide(case)
                self.assertEqual(decision, case["expected"])
                self.assertEqual(role, case.get("role"))

    def test_simple_tasks_do_not_delegate(self):
        simple = [case for case in self.cases if case["expected"] == "single"]
        self.assertGreaterEqual(len(simple), 3)
        for case in simple:
            self.assertFalse(case["independent"] or case["consequence"] == "high")

    def test_unsupported_or_unrestricted_host_falls_back(self):
        fallback = [case for case in self.cases if case["expected"] == "fallback"]
        self.assertGreaterEqual(len(fallback), 2)
        for case in fallback:
            self.assertTrue(not case["host_supported"] or not case["permissions_readonly"])

    def test_trace_distinguishes_simulation_from_live_dispatch(self):
        records = [trace(case) for case in self.cases]
        self.assertTrue(all(item["live_dispatch"] is False for item in records))
        self.assertTrue(all(item["evidence_level"] == "SIMULATED" for item in records))
        delegated = next(item for item in records if item["decision"] == "delegate")
        self.assertEqual(delegated["execution_mode"], "simulated-delegation")
        fallback = next(item for item in records if item["decision"] == "fallback")
        self.assertEqual(fallback["execution_mode"], "single-agent-role-guided")
        self.assertIn(fallback["fallback_reason"], {"host_no_delegation", "permission_restricted"})

    def test_router_policy_mentions_gate_and_fallback(self):
        text = " ".join((ROOT / ".agents/skills/adaptive-workflow/references/delegation-policy.md").read_text(encoding="utf-8").lower().split())
        for phrase in ("one agent", "at most 2", "single-agent fallback", "execution_mode=single-agent-role-guided", "permission_restricted"):
            self.assertIn(phrase, text)

    def test_delegations_carry_the_role_tier_per_host(self):
        expected = [case for case in self.cases if "expected_tier" in case]
        self.assertGreaterEqual(len(expected), 5)
        for case in expected:
            with self.subTest(case=case["id"]):
                self.assertTrue(routing_matches(trace(case).get("routing"), case))
        hosts = {case.get("host", "claude") for case in expected}
        self.assertEqual(hosts, {"claude", "codex"})
        codex = trace(next(case for case in self.cases if case.get("host") == "codex"))
        self.assertEqual(codex["routing"]["model"], "gpt-6.3-astra")

    def test_wrong_routing_expectations_are_rejected(self):
        case = next(case for case in self.cases if case["id"] == "financial-restart")
        actual = trace(case)["routing"]
        for change in ({"expected_tier": "standard · medium"}, {"expected_model": "haiku"},
                       {"expected_concurrency": 2}):
            self.assertFalse(routing_matches(actual, dict(case, **change)), change)
        self.assertFalse(routing_matches(None, case))

    def test_single_agent_and_fallback_traces_claim_no_model(self):
        for case in self.cases:
            record = trace(case)
            if record["decision"] != "delegate":
                self.assertIsNone(record.get("routing"), case["id"])

    def test_concurrency_limit_is_consistent_everywhere(self):
        policy = json.loads((ROOT / ".agents/skills/adaptive-workflow/references/model-tiers.json").read_text(encoding="utf-8"))
        self.assertEqual(policy["limits"]["max_concurrent_delegations"], MAX_CONCURRENT)
        self.assertEqual(MAX_CONCURRENT, 2)
        reference = " ".join((ROOT / ".agents/skills/adaptive-workflow/references/model-routing.md").read_text(encoding="utf-8").split())
        self.assertIn("2 concurrent", reference)
        self.assertNotIn("3 concurrent", reference)
        capped = trace(next(case for case in self.cases if case.get("parallel", 1) > MAX_CONCURRENT))
        self.assertEqual(capped["routing"]["concurrency"], MAX_CONCURRENT)

    def test_policy_states_host_specific_tier_rules(self):
        text = " ".join((ROOT / ".agents/skills/adaptive-workflow/references/delegation-policy.md").read_text(encoding="utf-8").split())
        for phrase in ("pass the tier's model alias and effort on the Agent call", "do not claim a per-subagent model switch",
                       "Never delegate only to reach a cheaper model", "At most 6 delegations per task",
                       "A model or effort the user named always wins"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
