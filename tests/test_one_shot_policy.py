from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class OneShotPolicyTests(unittest.TestCase):
    def test_snippet_has_one_shot_rule_and_budget(self):
        text = " ".join((ROOT / "AGENTS.snippet.md").read_text(encoding="utf-8").lower().split())
        self.assertIn("finish the authorized task in one pass", text)
        self.assertIn("ask only when a missing decision or permission", text)
        self.assertLessEqual(len(text.split()), 640)

    def test_adaptive_skill_has_execution_boundary(self):
        text = " ".join((ROOT / ".agents/skills/adaptive-workflow/SKILL.md").read_text(encoding="utf-8").lower().split())
        self.assertIn("one-shot execution", text)
        self.assertIn("finish the whole task in one pass", text)
        self.assertIn("does not mean ignoring a real blocker", text)
        self.assertIn("a blocker pauses only the steps that need it", text)
        self.assertIn("references/blockers.md", text)

    def test_blocker_rules_continue_without_weakening_safety(self):
        text = " ".join((ROOT / ".agents/skills/adaptive-workflow/references/blockers.md").read_text(encoding="utf-8").split())
        for phrase in ("is a lead, not evidence", "Finish every authorized step that does not depend on it",
                       "Never bypass a permission, credential, sandbox, approval, or failing test",
                       "never invent the missing value or result", "Never describe a paused step as done",
                       "recheck whatever relied on it", "a decision or permission that only the user can give"):
            self.assertIn(phrase, text)

    def test_every_always_loaded_file_says_what_ends_the_work_and_what_to_ask(self):
        for path in ("AGENTS.snippet.md", "adapters/claude/CLAUDE.snippet.md", "adapters/codex/AGENTS.global.md",
                     ".agents/skills/adaptive-workflow/SKILL.md", ".agents/skills/adaptive-workflow/references/blockers.md"):
            text = " ".join((ROOT / path).read_text(encoding="utf-8").lower().split())
            with self.subTest(path=path):
                self.assertIn("a final answer ends", text)
                self.assertIn("next check", text)
                self.assertRegex(text, r"still\s+move")
                self.assertRegex(text, r"decide reversible|decide yourself")
                self.assertRegex(text, r"\bonce\b")

    def test_handoffs_are_not_a_place_to_stop(self):
        for path in ("research-plan-implement/SKILL.md", "adaptive-workflow/references/blockers.md"):
            text = " ".join((ROOT / ".agents/skills" / path).read_text(encoding="utf-8").split())
            self.assertRegex(text, "it is not a place to stop|handoff file that lists steps you could do now")
            self.assertNotIn("before stopping", text)

    def test_readme_has_one_shot_info(self):
        text = " ".join((ROOT / "README.md").read_text(encoding="utf-8").lower().split())
        self.assertIn("one-shot coding", text)
        self.assertIn("does not ask for approval between routine steps", text)


if __name__ == "__main__":
    unittest.main()
