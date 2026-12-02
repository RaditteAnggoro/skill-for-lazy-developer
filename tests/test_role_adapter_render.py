from pathlib import Path
import unittest

import tomli
import yaml

from scripts.render_agent_adapters import rendered, output_path


ROOT = Path(__file__).resolve().parents[1]


class RoleAdapterRenderTests(unittest.TestCase):
    def test_codex_wrappers_parse_and_are_deterministic(self):
        generated = rendered("codex")
        self.assertEqual(len(generated), 10)
        for role_id, text in generated.items():
            path = output_path("codex", role_id)
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            data = tomli.loads(text)
            self.assertEqual(data["name"], role_id)
            self.assertIn("developer_instructions", data)
            self.assertIn(data["model"], {"gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", "gpt-6.2-astra"})
            self.assertNotIn("sandbox_mode", data)

    def test_claude_wrappers_parse_and_are_read_only(self):
        generated = {k: v for k, v in rendered("claude").items() if not k.startswith("ld-tier-")}
        self.assertEqual(len(generated), 4)
        for role_id, text in generated.items():
            path = output_path("claude", role_id)
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            frontmatter = text.split("---", 2)[1]
            data = yaml.safe_load(frontmatter)
            self.assertEqual(data["name"], role_id)
            self.assertEqual(data["tools"], "Read, Grep, Glob")
            self.assertNotIn("Write", data["tools"])
            self.assertNotIn("Bash", data["tools"])

    def test_tier_agents_assign_each_tier_model_and_effort_on_both_hosts(self):
        policy = yaml.safe_load((ROOT / ".agents/skills/adaptive-workflow/references/model-tiers.json").read_text())
        claude, codex = rendered("claude"), rendered("codex")
        for tier in policy["tiers"]:
            agent_id = "ld-tier-" + tier
            front = yaml.safe_load(claude[agent_id].split("---", 2)[1])
            self.assertEqual((front["name"], front["model"], front["effort"]),
                             (agent_id, policy["hosts"]["claude"]["families"][tier][0],
                              policy["hosts"]["claude"]["efforts"][tier]))
            self.assertNotIn("tools", front)  # a tier agent does the work, so it keeps the host's tools
            self.assertNotEqual(front["model"], "fable")
            data = tomli.loads(codex[agent_id])
            self.assertEqual((data["name"], data["model"], data["model_reasoning_effort"]),
                             (agent_id, policy["hosts"]["codex"]["pinned_models"][tier],
                              policy["hosts"]["codex"]["efforts"][tier]))
            for text in (claude[agent_id], codex[agent_id]):
                self.assertIn("Do not spawn further agents", text)
                self.assertIn("push, deploy", text)
                self.assertNotIn("max", (front["effort"], data["model_reasoning_effort"]))

    def test_wrappers_do_not_home_install_or_include_secrets(self):
        for host in ("codex", "claude"):
            for role_id, text in rendered(host).items():
                self.assertNotIn("~/.codex", text)
                self.assertNotIn("~/.claude", text)
                self.assertNotIn("sk-", text)


if __name__ == "__main__":
    unittest.main()
