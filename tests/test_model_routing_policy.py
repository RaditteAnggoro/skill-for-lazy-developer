import importlib.util
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import unittest

from scripts.context_optimizer import count_tokens
from tests.test_routing import installed_skills

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / ".agents/skills/adaptive-workflow"
DATA = SKILL_DIR / "references/model-tiers.json"
REFERENCE = SKILL_DIR / "references/model-routing.md"
ROUTER = SKILL_DIR / "SKILL.md"
ROUTER_BASE = "886f9e1"  # last revision before model routing touched the router

spec = importlib.util.spec_from_file_location("model_routing", SKILL_DIR / "scripts/model_routing.py")
model_routing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model_routing)
choose = model_routing.choose


class PolicyDataTests(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads(DATA.read_text(encoding="utf-8"))

    def test_every_installed_skill_has_a_valid_default(self):
        workflows = self.policy["workflows"]
        self.assertEqual(set(workflows), installed_skills())
        for name, entry in workflows.items():
            self.assertIn(entry["default"], self.policy["tiers"], name)
            for key in ("multi_module", "interpretation", "floor"):
                if key in entry:
                    self.assertIn(entry[key], self.policy["tiers"], name)
            for tier in entry.get("phases", {}).values():
                self.assertIn(tier, self.policy["tiers"], name)

    def test_safety_workflows_have_deep_floors(self):
        for name in ("transaction-safe-engineering", "skill-security-guard"):
            self.assertEqual(self.policy["workflows"][name]["floor"], "deep")
        self.assertEqual(self.policy["risk_floor"], {"tier": "deep", "effort": "high"})

    def test_vocabulary_is_english_and_unambiguous(self):
        postures = set(self.policy["postures"])
        self.assertEqual(postures, {"economy", "standard", "quality"})
        self.assertFalse(postures & set(self.policy["tiers"]), "posture names must not reuse tier names")
        text = DATA.read_text(encoding="utf-8").casefold() + REFERENCE.read_text(encoding="utf-8").casefold()
        for word in ("seimbang", "kualitas", "ringan"):
            self.assertNotIn(word, text)

    def test_never_automatic_levels_are_outside_every_ceiling_and_default(self):
        never = set(self.policy["never_automatic_efforts"])
        self.assertEqual(never, {"max", "ultra"})
        self.assertFalse(never & set(self.policy["default_effort"].values()))
        for rules in self.policy["postures"].values():
            self.assertNotIn(rules["ceiling"]["effort"], never)

    def test_posture_shifts_move_at_most_one_tier(self):
        shifts = {name: rules["shift"] for name, rules in self.policy["postures"].items()}
        self.assertEqual(shifts, {"economy": -1, "standard": 0, "quality": 1})

    def test_economy_moves_unprotected_deep_work_one_tier_only(self):
        policy = json.loads(DATA.read_text(encoding="utf-8"))
        policy["workflows"]["synthetic-deep"] = {"default": "deep", "kind": "implementation"}
        self.assertEqual(choose("synthetic-deep", "economy", policy=policy)["label"], "balanced · medium")
        self.assertEqual(choose("synthetic-deep", "economy", risks=["security"], policy=policy)["label"], "deep · high")

    def test_both_hosts_cover_every_tier(self):
        for host in ("claude", "codex"):
            self.assertEqual(set(self.policy["hosts"][host]["families"]), set(self.policy["tiers"]))
        self.assertIn("terra", self.policy["hosts"]["codex"]["excluded_families"])
        self.assertNotIn("fable", self.policy["hosts"]["claude"]["families"]["deep"])


class ChooseTests(unittest.TestCase):
    def label(self, *args, **kwargs):
        return choose(*args, **kwargs)["label"]

    def test_light_work_stays_light(self):
        self.assertEqual(self.label("adaptive-workflow"), "light · low")
        self.assertEqual(self.label("verification-before-completion"), "light · low")
        self.assertEqual(self.label("architecture-map"), "light · low")

    def test_everyday_work_is_balanced(self):
        for name in ("lean-senior-engineering", "ui-implementation", "systematic-debugging"):
            self.assertEqual(self.label(name), "balanced · medium", name)

    def test_flags_raise_only_where_defined(self):
        self.assertEqual(self.label("architecture-map", multi_module=True), "balanced · medium")
        self.assertEqual(self.label("verification-before-completion", interpret=True), "balanced · medium")
        self.assertEqual(self.label("research-plan-implement", phase="plan"), "deep · high")
        self.assertEqual(self.label("research-plan-implement", phase="implement"), "balanced · medium")
        self.assertEqual(self.label("lean-senior-engineering", multi_module=True), "balanced · medium")

    def test_risk_floor_cannot_be_lowered_by_posture(self):
        self.assertEqual(self.label("transaction-safe-engineering", posture="economy"), "deep · high")
        self.assertEqual(self.label("lean-senior-engineering", posture="economy", risks=["financial"]), "deep · high")
        self.assertEqual(self.label("skill-security-guard", posture="economy"), "deep · high")
        self.assertEqual(self.label("ui-implementation", risks=["unrelated-flag"]), "balanced · medium")

    def test_economy_lowers_unprotected_work_but_not_below_light(self):
        self.assertEqual(self.label("lean-senior-engineering", posture="economy"), "light · low")
        self.assertEqual(self.label("adaptive-workflow", posture="economy"), "light · low")

    def test_quality_raises_only_implementation_and_review(self):
        self.assertEqual(self.label("lean-senior-engineering", posture="quality"), "deep · high")
        self.assertEqual(self.label("release-readiness", posture="quality"), "deep · high")
        self.assertEqual(self.label("adaptive-workflow", posture="quality"), "light · low")
        self.assertEqual(self.label("systematic-debugging", posture="quality"), "balanced · medium")

    def test_escalation_is_one_step_and_respects_the_ceiling(self):
        self.assertEqual(self.label("systematic-debugging", escalated=True), "deep · high")
        self.assertEqual(self.label("adaptive-workflow", escalated=True), "balanced · medium")
        # At deep, standard caps escalation at high; quality allows xhigh.
        self.assertEqual(self.label("transaction-safe-engineering", escalated=True), "deep · high")
        self.assertEqual(self.label("transaction-safe-engineering", posture="quality", escalated=True), "deep · xhigh")

    def test_no_combination_produces_max_or_ultra(self):
        policy = model_routing.load_policy()
        for name in policy["workflows"]:
            for posture in policy["postures"]:
                for escalated in (False, True):
                    for risks in ((), ("financial",)):
                        for small in (False, True):
                            result = choose(name, posture, risks=risks, escalated=escalated, multi_module=True,
                                            interpret=True, phase="plan", small=small)
                            self.assertNotIn(result["effort"], ("max", "ultra"))
                            self.assertIn(result["tier"], policy["tiers"])

    def test_small_changes_drop_to_light_except_protected_or_diagnostic_work(self):
        self.assertEqual(self.label("lean-senior-engineering", small=True), "light · low")
        self.assertEqual(self.label("ui-implementation", small=True), "light · low")
        self.assertEqual(self.label("transaction-safe-engineering", small=True), "deep · high")
        self.assertEqual(self.label("lean-senior-engineering", small=True, risks=["migration"]), "deep · high")
        self.assertEqual(self.label("systematic-debugging", small=True), "balanced · medium")
        self.assertEqual(self.label("architecture-map", small=True, multi_module=True), "balanced · medium")

    def test_unknown_inputs_fall_back_safely(self):
        result = choose("not-a-skill", "turbo")
        self.assertEqual(result["label"], "balanced · medium")
        self.assertEqual(result["posture"], "standard")
        self.assertEqual(len(result["reasons"]), 2)

    def test_cli_prints_label_and_json(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            model_routing.main(["choose", "--workflow", "systematic-debugging", "--risk", "security"])
        self.assertEqual(stream.getvalue().strip(), "deep · high")
        stream = io.StringIO()
        with redirect_stdout(stream):
            model_routing.main(["choose", "--workflow", "ui-implementation", "--json"])
        self.assertEqual(json.loads(stream.getvalue())["label"], "balanced · medium")


class RecommendTests(unittest.TestCase):
    recommend = staticmethod(model_routing.recommend)

    def test_session_models_map_to_tiers_for_both_hosts(self):
        policy = model_routing.load_policy()
        cases = {"claude-opus-5-5": "deep", "claude-sonnet-5-5": "balanced", "claude-haiku-5-5": "light",
                 "claude-fable-5-2": "deep", "gpt-6.2-sol": "balanced", "gpt-6.2-astra": "deep",
                 "gpt-6-luna": "light", "gpt-6.1-terra": None, "some-other-model": None, None: None}
        for model, tier in cases.items():
            self.assertEqual(model_routing.session_tier(model, policy), tier, model)

    def test_recommends_only_on_large_mismatch_or_floor(self):
        self.assertEqual(self.recommend("claude-opus-5-5", "high", "lean-senior-engineering", small=True)["suggest"],
                         "light · low")
        self.assertEqual(self.recommend("gpt-6.2-sol", "ultra", "adaptive-workflow")["reason"], "ultra effort for light work")
        floor = self.recommend("claude-sonnet-5-5", "medium", "transaction-safe-engineering")
        self.assertEqual((floor["suggest"], floor["direction"]), ("deep · high", "higher"))
        risky = self.recommend("gpt-6-luna", "low", "lean-senior-engineering", risks=["security"])
        self.assertEqual(risky["reason"], "below the risk floor")
        for args in (("claude-sonnet-5-5", "medium", "lean-senior-engineering"),
                     ("claude-opus-5-5", "high", "systematic-debugging"),
                     ("claude-sonnet-5-5", "medium", "adaptive-workflow"),
                     ("gpt-6.2-sol", "xhigh", "adaptive-workflow"),
                     ("gpt-6.1-terra", "ultra", "adaptive-workflow"),
                     ("claude-opus-5-5", "high", "transaction-safe-engineering")):
            self.assertIsNone(self.recommend(*args), args)

    def test_cli_recommend_names_host_picker_model_and_effort(self):
        import os, tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            codex = Path(tmp) / "codex"
            codex.mkdir()
            levels = [{"effort": e} for e in ("low", "medium", "high")]
            models = [{"slug": s, "display_name": d, "visibility": "list", "supported_reasoning_levels": levels}
                      for s, d in (("gpt-6-luna", "GPT-6-Luna"), ("gpt-6.2-sol", "GPT-6.2-Sol"))]
            (codex / "models_cache.json").write_text(json.dumps({"models": models}), encoding="utf-8")
            env = {"LAZY_DEV_CACHE_DIR": str(Path(tmp) / "cache"), "CODEX_HOME": str(codex)}
            with mock.patch.dict(os.environ, env):
                for host, expected in (("codex", "suggest GPT-6 (GPT-6-Luna) · Low [light · low]"),
                                       ("claude", "suggest Haiku 5.5 · Low [light · low]")):
                    stream = io.StringIO()
                    with redirect_stdout(stream):
                        model_routing.main(["recommend", "--session-model", "gpt-6.2-astra", "--session-effort", "high",
                                            "--workflow", "lean-senior-engineering", "--small", "--host", host])
                    self.assertTrue(stream.getvalue().startswith(expected), stream.getvalue())

    def test_cli_recommend_never_claims_a_switch(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            model_routing.main(["recommend", "--session-model", "claude-opus-5-5", "--session-effort", "high",
                                "--workflow", "ui-implementation", "--small"])
        self.assertEqual(stream.getvalue().strip(), "suggest light · low (session deep · high; two tiers away)")
        stream = io.StringIO()
        with redirect_stdout(stream):
            model_routing.main(["recommend", "--session-model", "claude-sonnet-5-5", "--workflow", "ui-implementation"])
        self.assertEqual(stream.getvalue().strip(), "no recommendation")


class TokenBudgetTests(unittest.TestCase):
    def test_router_growth_stays_small_and_reference_loads_on_demand(self):
        before = subprocess.run(["git", "show", ROUTER_BASE + ":.agents/skills/adaptive-workflow/SKILL.md"],
                                cwd=ROOT, capture_output=True, text=True)
        if before.returncode != 0:
            self.skipTest("base revision unavailable in this checkout")
        router = ROUTER.read_text(encoding="utf-8")
        self.assertLessEqual(count_tokens(router)[0] - count_tokens(before.stdout)[0], 80)
        normalized = " ".join(router.split())
        self.assertIn("references/model-routing.md", normalized)
        self.assertIn("otherwise skip it", normalized)
        self.assertNotIn("model-tiers.json", router)

    def test_reference_is_compact_and_states_load_conditions(self):
        text = " ".join(REFERENCE.read_text(encoding="utf-8").split())
        self.assertLessEqual(count_tokens(text)[0], 1300)
        for phrase in ("Load this reference only when delegating", "Ordinary work in the current session does not need it",
                       "never claim to switch it", "Keep one model per conversation", "never escalate",
                       "Never edit Claude Code or Codex configuration"):
            self.assertIn(phrase, text)

    def test_always_loaded_snippets_grow_by_one_short_line_at_most(self):
        for path in ("AGENTS.snippet.md", "adapters/claude/CLAUDE.snippet.md", "adapters/dsh/AGENTS.dsh.md"):
            before = subprocess.run(["git", "show", ROUTER_BASE + ":" + path], cwd=ROOT, capture_output=True, text=True)
            if before.returncode != 0:
                self.skipTest("base revision unavailable in this checkout")
            growth = count_tokens((ROOT / path).read_text(encoding="utf-8"))[0] - count_tokens(before.stdout)[0]
            self.assertLessEqual(growth, 45, path)
            self.assertIn("tier · effort", (ROOT / path).read_text(encoding="utf-8"), path)


if __name__ == "__main__":
    unittest.main()
