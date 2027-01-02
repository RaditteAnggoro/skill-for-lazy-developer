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

    def test_safety_workflows_have_architect_floors(self):
        for name in ("transaction-safe-engineering", "skill-security-guard"):
            self.assertEqual(self.policy["workflows"][name]["floor"], "architect")
        self.assertEqual(self.policy["risk_floor"], {"tier": "architect", "effort": "xhigh", "host_efforts": {"codex": "high"}})

    def test_vocabulary_is_english_and_unambiguous(self):
        postures = set(self.policy["postures"])
        self.assertEqual(postures, {"economy", "standard", "quality"})
        self.assertEqual(self.policy["tiers"], ["routine", "visual", "standard", "senior", "architect", "critical"])
        self.assertEqual(set(self.policy["ladder"]) | set(self.policy["side_tiers"]), set(self.policy["tiers"]))
        self.assertEqual(postures & set(self.policy["tiers"]), {"standard"},
                         "only the default posture shares a name with a tier")
        text = DATA.read_text(encoding="utf-8").casefold() + REFERENCE.read_text(encoding="utf-8").casefold()
        for word in ("seimbang", "kualitas", "ringan"):
            self.assertNotIn(word, text)

    def test_never_automatic_levels_are_outside_every_ceiling_and_default(self):
        never = set(self.policy["never_automatic_efforts"])
        self.assertEqual(never, {"max", "ultra"})
        self.assertFalse(never & set(self.policy["default_effort"].values()))
        for host in ("claude", "codex"):
            self.assertFalse(never & set(self.policy["hosts"][host]["efforts"].values()), host)
            self.assertTrue(never & set(self.policy["hosts"][host]["ask_first"]["efforts"]), host)
        for rules in self.policy["postures"].values():
            self.assertNotIn(rules["ceiling"]["effort"], never)

    def test_posture_shifts_move_at_most_one_tier(self):
        shifts = {name: rules["shift"] for name, rules in self.policy["postures"].items()}
        self.assertEqual(shifts, {"economy": -1, "standard": 0, "quality": 1})

    def test_economy_moves_unprotected_architect_work_one_tier_only(self):
        policy = json.loads(DATA.read_text(encoding="utf-8"))
        policy["workflows"]["synthetic-architect"] = {"default": "architect", "kind": "implementation"}
        self.assertEqual(choose("synthetic-architect", "economy", policy=policy)["label"], "senior · high")
        self.assertEqual(choose("synthetic-architect", "economy", risks=["security"], policy=policy)["label"],
                         "architect · xhigh")

    def test_both_hosts_cover_every_tier(self):
        for host in ("claude", "codex"):
            for key in ("families", "efforts"):
                self.assertEqual(set(self.policy["hosts"][host][key]), set(self.policy["tiers"]), (host, key))
        self.assertEqual(set(self.policy["hosts"]["codex"]["pinned_models"]), set(self.policy["tiers"]))
        self.assertEqual(self.policy["hosts"]["codex"]["families"]["visual"], ["terra"])
        for tier, families in self.policy["hosts"]["claude"]["families"].items():
            self.assertNotIn("fable", families, tier)
        self.assertEqual(self.policy["hosts"]["claude"]["ask_first"]["families"],
                         {"architect": ["fable"], "critical": ["fable"]})

    def test_tier_models_and_efforts_follow_the_agreed_references(self):
        codex, claude = self.policy["hosts"]["codex"], self.policy["hosts"]["claude"]
        agreed = {"routine": ("gpt-6-luna", "medium", "haiku", "medium"),
                  "visual": ("gpt-6.1-terra", "medium", "sonnet", "medium"),
                  "standard": ("gpt-6.2-sol", "medium", "sonnet", "medium"),
                  "senior": ("gpt-6.3-astra", "high", "opus", "high"),
                  "architect": ("gpt-6.3-astra", "high", "opus", "xhigh"),
                  "critical": ("gpt-6.3-astra", "xhigh", "opus", "xhigh")}
        for tier, (model, effort, alias, claude_effort) in agreed.items():
            self.assertEqual((codex["pinned_models"][tier], codex["efforts"][tier]), (model, effort), tier)
            self.assertEqual((claude["families"][tier][0], claude["efforts"][tier]), (alias, claude_effort), tier)
        self.assertEqual(self.policy["limits"]["automatic_escalation_steps"], 3)


    def test_the_expensive_families_never_serve_light_or_everyday_work(self):
        for host, cheap in (("codex", {"luna", "terra", "sol"}), ("claude", {"haiku", "sonnet"})):
            for tier in ("routine", "visual", "standard"):
                self.assertLessEqual(set(self.policy["hosts"][host]["families"][tier]), cheap, (host, tier))


class ChooseTests(unittest.TestCase):
    def label(self, *args, **kwargs):
        return choose(*args, **kwargs)["label"]

    def test_routine_work_stays_routine(self):
        self.assertEqual(self.label("adaptive-workflow"), "routine · medium")
        self.assertEqual(self.label("verification-before-completion"), "routine · medium")
        self.assertEqual(self.label("architecture-map"), "routine · medium")

    def test_everyday_work_is_standard_medium_on_both_hosts(self):
        for name in ("lean-senior-engineering", "ui-implementation", "systematic-debugging"):
            for host in (None, "claude", "codex"):
                self.assertEqual(self.label(name, host=host), "standard · medium", (name, host))

    def test_visual_work_uses_the_visual_tier(self):
        for name in ("browser-diagnostics", "browser-journey-testing", "ui-quality-verification"):
            self.assertEqual(self.label(name), "visual · medium", name)

    def test_host_effort_differs_where_the_references_differ(self):
        self.assertEqual(self.label("lean-senior-engineering", multi_module=True, host="codex"), "senior · high")
        self.assertEqual(self.label("lean-senior-engineering", multi_module=True, host="claude"), "senior · high")
        self.assertEqual(self.label("research-plan-implement", phase="plan", host="codex"), "senior · high")
        self.assertEqual(self.label("research-plan-implement", phase="plan", host="claude"), "senior · high")

    def test_flags_raise_only_where_defined(self):
        self.assertEqual(self.label("architecture-map", multi_module=True), "senior · high")
        self.assertEqual(self.label("verification-before-completion", interpret=True), "standard · medium")
        self.assertEqual(self.label("systematic-debugging", interpret=True), "senior · high")
        self.assertEqual(self.label("research-plan-implement", phase="plan"), "senior · high")
        self.assertEqual(self.label("research-plan-implement", phase="implement"), "standard · medium")
        self.assertEqual(self.label("ui-implementation", multi_module=True), "standard · medium")

    def test_risk_floor_cannot_be_lowered_by_posture(self):
        self.assertEqual(self.label("transaction-safe-engineering", posture="economy"), "architect · xhigh")
        for host, effort in ((None, "xhigh"), ("claude", "xhigh"), ("codex", "high")):
            for posture in ("economy", "standard"):
                self.assertEqual(self.label("lean-senior-engineering", posture=posture, risks=["financial"], host=host),
                                 "architect · " + effort, (host, posture))
        self.assertEqual(self.label("transaction-safe-engineering", escalated=1, host="codex"), "critical · xhigh")
        self.assertIn("risk floor architect · high", choose("skill-security-guard", host="codex")["reasons"])

    def test_host_floor_applies_even_when_the_tier_effort_is_lower(self):
        policy = json.loads(DATA.read_text(encoding="utf-8"))
        policy["hosts"]["codex"]["efforts"]["architect"] = "low"
        self.assertEqual(choose("skill-security-guard", host="codex", policy=policy)["label"], "architect · high")
        self.assertEqual(self.label("skill-security-guard", posture="economy"), "architect · xhigh")
        self.assertEqual(self.label("ui-implementation", risks=["unrelated-flag"]), "standard · medium")

    def test_economy_lowers_unprotected_work_but_not_below_routine(self):
        self.assertEqual(self.label("lean-senior-engineering", posture="economy"), "routine · medium")
        self.assertEqual(self.label("adaptive-workflow", posture="economy"), "routine · medium")
        self.assertEqual(self.label("ui-quality-verification", posture="economy"), "routine · medium")

    def test_quality_raises_only_implementation_and_review(self):
        self.assertEqual(self.label("lean-senior-engineering", posture="quality"), "senior · high")
        self.assertEqual(self.label("release-readiness", posture="quality"), "senior · high")
        self.assertEqual(self.label("adaptive-workflow", posture="quality"), "routine · medium")
        self.assertEqual(self.label("systematic-debugging", posture="quality"), "standard · medium")

    def test_escalation_climbs_up_to_three_steps_and_stops_at_critical(self):
        self.assertEqual(self.label("systematic-debugging", escalated=True), "senior · high")
        self.assertEqual(self.label("systematic-debugging", escalated=2), "architect · high")
        self.assertEqual(self.label("systematic-debugging", escalated=3, host="codex"), "critical · xhigh")
        self.assertEqual(self.label("browser-diagnostics", escalated=1), "senior · high")
        top = choose("transaction-safe-engineering", escalated=3)
        self.assertEqual(top["label"], "critical · xhigh")
        self.assertIn("at the top tier: a further step needs the user's approval", top["reasons"])
        self.assertEqual(self.label("lean-senior-engineering", posture="economy", escalated=3), "architect · high")

    def test_economy_ceiling_stops_below_critical(self):
        self.assertEqual(self.label("transaction-safe-engineering", posture="economy", escalated=3), "architect · xhigh")

    def test_no_combination_produces_max_or_ultra(self):
        policy = model_routing.load_policy()
        for name in policy["workflows"]:
            for posture in policy["postures"]:
                for escalated in (0, 1, 3, 9):
                    for risks in ((), ("financial",)):
                        for small in (False, True):
                            for host in (None, "claude", "codex"):
                                result = choose(name, posture, risks=risks, escalated=escalated, multi_module=True,
                                                interpret=True, phase="plan", small=small, host=host)
                                self.assertNotIn(result["effort"], ("max", "ultra"))
                                self.assertIn(result["tier"], policy["tiers"])

    def test_small_changes_drop_to_routine_except_protected_or_diagnostic_work(self):
        self.assertEqual(self.label("lean-senior-engineering", small=True), "routine · medium")
        self.assertEqual(self.label("ui-implementation", small=True), "routine · medium")
        self.assertEqual(self.label("transaction-safe-engineering", small=True), "architect · xhigh")
        self.assertEqual(self.label("lean-senior-engineering", small=True, risks=["migration"]), "architect · xhigh")
        self.assertEqual(self.label("systematic-debugging", small=True), "standard · medium")
        self.assertEqual(self.label("architecture-map", small=True, multi_module=True), "senior · high")

    def test_unknown_inputs_fall_back_safely(self):
        result = choose("not-a-skill", "turbo")
        self.assertEqual(result["label"], "standard · medium")
        self.assertEqual(result["posture"], "standard")
        self.assertEqual(len(result["reasons"]), 2)

    def test_cli_prints_label_and_json(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            model_routing.main(["choose", "--workflow", "systematic-debugging", "--risk", "security"])
        self.assertEqual(stream.getvalue().strip(), "architect · xhigh")
        stream = io.StringIO()
        with redirect_stdout(stream):
            model_routing.main(["choose", "--workflow", "ui-implementation", "--json"])
        self.assertEqual(json.loads(stream.getvalue())["label"], "standard · medium")
        for argv, label in ((["--escalated"], "senior · high"), (["--escalated", "2"], "architect · high"),
                            (["--multi-module", "--host", "codex"], "senior · high")):
            stream = io.StringIO()
            with redirect_stdout(stream):
                model_routing.main(["choose", "--workflow", "lean-senior-engineering", *argv])
            self.assertEqual(stream.getvalue().strip(), label, argv)


class RecommendTests(unittest.TestCase):
    recommend = staticmethod(model_routing.recommend)

    def test_session_models_map_to_tiers_for_both_hosts(self):
        policy = model_routing.load_policy()
        cases = {"claude-opus-5-5": "senior", "claude-opus-5-6": "senior", "claude-sonnet-5-6": "standard", "claude-haiku-5-5": "routine",
                 "claude-fable-5-2": "architect", "gpt-6.2-sol": "standard", "gpt-6.3-astra": "senior",
                 "gpt-6-luna": "routine", "gpt-6.1-terra": "visual", "some-other-model": None, None: None}
        for model, tier in cases.items():
            self.assertEqual(model_routing.session_tier(model, policy), tier, model)
        self.assertEqual(model_routing.session_tiers("claude-opus-5-5", policy), ["senior", "architect", "critical"])
        # Astra starts at the senior tier on Codex; above it, the effort decides.
        self.assertEqual([model_routing.session_tier("gpt-6.3-astra", policy, e) for e in ("low", "medium", "high", "xhigh", "max", None)],
                         ["senior", "senior", "senior", "critical", "critical", "senior"])
        self.assertEqual(model_routing.session_tier("claude-haiku-5-5", policy, "high"), "routine")

    def test_old_astra_and_sol_are_barred_by_policy(self):
        codex = model_routing.load_policy()["hosts"]["codex"]
        self.assertEqual(codex["minimum_generation"], {"astra": "6.3", "sol": "6.2"})
        for slug in codex["pinned_models"].values():
            self.assertIn(slug, ("gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna"))

    def test_recommends_only_on_large_mismatch_or_floor(self):
        self.assertEqual(self.recommend("claude-opus-5-5", "high", "lean-senior-engineering", small=True)["suggest"],
                         "routine · medium")
        self.assertEqual(self.recommend("gpt-6.2-sol", "ultra", "adaptive-workflow")["reason"], "ultra effort for light work")
        floor = self.recommend("claude-sonnet-5-5", "medium", "transaction-safe-engineering")
        self.assertEqual((floor["suggest"], floor["direction"], floor["reason"]),
                         ("architect · xhigh", "higher", "below the risk floor"))
        risky = self.recommend("gpt-6-luna", "low", "lean-senior-engineering", risks=["security"])
        self.assertEqual(risky["reason"], "below the risk floor")
        # The model is strong enough, so only its effort shows that a session is below the floor.
        for effort in ("low", "medium"):
            astra = self.recommend("gpt-6.3-astra", effort, "transaction-safe-engineering", host="codex")
            self.assertEqual((astra["suggest"], astra["reason"]), ("architect · high", "below the risk floor"), effort)
        self.assertIsNone(self.recommend("gpt-6.3-astra", None, "transaction-safe-engineering", host="codex"))
        opus = self.recommend("claude-opus-5-6", "medium", "transaction-safe-engineering", host="claude")
        self.assertEqual((opus["suggest"], opus["reason"]), ("architect · xhigh", "below the risk floor"))
        light = self.recommend("gpt-6.3-astra", "medium", "source-checked-docs", host="codex")
        self.assertEqual((light["suggest"], light["direction"]), ("routine · medium", "lower"))
        weak = self.recommend("claude-haiku-5-5", "low", "systematic-debugging", interpret=True)
        self.assertEqual((weak["reason"], weak["direction"]), ("two tiers away", "higher"))
        for args in (("claude-sonnet-5-5", "medium", "lean-senior-engineering"),
                     ("claude-opus-5-5", "high", "systematic-debugging"),
                     ("claude-sonnet-5-5", "medium", "adaptive-workflow"),
                     ("gpt-6.2-sol", "xhigh", "adaptive-workflow"),
                     ("claude-opus-5-5", "high", "transaction-safe-engineering"),
                     ("gpt-6.3-astra", "high", "transaction-safe-engineering")):
            self.assertIsNone(self.recommend(*args), args)

    def test_cli_recommend_names_host_picker_model_and_effort(self):
        import os, tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            codex = Path(tmp) / "codex"
            codex.mkdir()
            levels = [{"effort": e} for e in ("low", "medium", "high")]
            models = [{"slug": s, "display_name": d, "visibility": "list", "supported_reasoning_levels": levels}
                      for s, d in (("gpt-6.3-astra", "GPT-6.3-Astra"), ("gpt-6.2-sol", "GPT-6.2-Sol"), ("gpt-6-luna", "GPT-6-Luna"))]
            (codex / "models_cache.json").write_text(json.dumps({"models": models}), encoding="utf-8")
            env = {"LAZY_DEV_CACHE_DIR": str(Path(tmp) / "cache"), "CODEX_HOME": str(codex)}
            with mock.patch.dict(os.environ, env):
                for host, expected in (("codex", "suggest GPT-6 Luna · Medium [routine · medium]"),
                                       ("claude", "suggest Haiku 5.5 · Medium [routine · medium]")):
                    stream = io.StringIO()
                    with redirect_stdout(stream):
                        model_routing.main(["recommend", "--session-model", "gpt-6.3-astra", "--session-effort", "high",
                                            "--workflow", "lean-senior-engineering", "--small", "--host", host])
                    self.assertTrue(stream.getvalue().startswith(expected), stream.getvalue())

    def test_readme_tier_table_matches_the_policy(self):
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        hosts = model_routing.load_policy()["hosts"]
        effort = lambda value: "XHigh" if value == "xhigh" else value.capitalize()
        for tier, slug in hosts["codex"]["pinned_models"].items():
            _, generation, family = slug.split("-")
            row = next(line for line in readme.splitlines() if line.startswith("| `{}` |".format(tier)))
            self.assertTrue(row.endswith("| GPT-{} {} · {} | {} · {} |".format(
                generation, family.capitalize(), effort(hosts["codex"]["efforts"][tier]),
                hosts["claude"]["display"][hosts["claude"]["families"][tier][0]], effort(hosts["claude"]["efforts"][tier]))), row)

    def test_cli_recommend_never_claims_a_switch(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            model_routing.main(["recommend", "--session-model", "claude-opus-5-5", "--session-effort", "high",
                                "--workflow", "ui-implementation", "--small"])
        self.assertEqual(stream.getvalue().strip(), "suggest routine · medium (session senior · high; two tiers away)")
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
