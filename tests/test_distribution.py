"""Plugin manifests, the installed-pack doctor, and skill description triggers."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from scripts.evaluate_project_search import ROOT, load
from scripts.evaluate_skill_triggers import descriptions, english_cases, evaluate

doctor = load("doctor", ROOT / ".agents/skills/adaptive-workflow/scripts/doctor.py")
SKILLS = ROOT / ".agents/skills"


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


class ManifestTests(unittest.TestCase):
    def test_versions_and_names_agree(self):
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        claude, codex = read(".claude-plugin/plugin.json"), read(".codex-plugin/plugin.json")
        self.assertEqual(codex["version"], version)
        # Claude Code compares versions on update. A fixed number hides new commits, so it uses the commit instead.
        self.assertNotIn("version", claude)
        store = read(".claude-plugin/marketplace.json")
        self.assertEqual([p["name"] for p in store["plugins"]], [claude["name"], "realistic-3d"])
        for entry in store["plugins"]:
            self.assertNotIn("version", entry)
            manifest = read(Path(entry["source"], ".claude-plugin/plugin.json"))
            self.assertEqual((manifest["name"], "version" in manifest), (entry["name"], False))
        market = read(".agents/plugins/marketplace.json")
        self.assertEqual([p["name"] for p in market["plugins"]], [codex["name"], "realistic-3d"])
        for entry in market["plugins"]:
            manifest = read(Path(entry["source"]["path"], ".codex-plugin/plugin.json"))
            self.assertEqual((manifest["name"], manifest["version"]), (entry["name"], version))
        # Existing Codex installs refer to this marketplace by name, and the README quotes it.
        self.assertEqual(market["name"], "skills-lazy-local")
        self.assertIn("{}@{}".format(codex["name"], market["name"]), (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_claude_plugin_ships_every_skill_and_generated_agent(self):
        manifest = read(".claude-plugin/plugin.json")
        core, *more = manifest["skills"]
        self.assertEqual((ROOT / core).resolve(), SKILLS.resolve())
        self.assertEqual(more, ["./adapters/companions/setup"])  # /lazy-developer:setup, started by the user only
        expected = sorted("./" + p.relative_to(ROOT).as_posix() for p in (ROOT / ".claude/agents").glob("ld-*.md"))
        self.assertEqual(manifest["agents"], expected)
        for path in (".claude-plugin", ".codex-plugin", "packs/realistic-3d/.claude-plugin", "packs/realistic-3d/.codex-plugin"):
            self.assertNotIn("hooks", read(Path(path, "plugin.json")), "hooks stay opt-in")


class DoctorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.project = self.home / "project"
        self.project.mkdir()
        self.env = {"HOME": str(self.home)}

    def install(self, folder):
        shutil.copytree(SKILLS, folder, ignore=shutil.ignore_patterns("__pycache__"))

    def agents(self, host):
        target = self.home / ("." + host) / "agents"
        target.mkdir(parents=True, exist_ok=True)
        for path in (ROOT / ("." + host) / "agents").glob("ld-tier-*"):
            shutil.copy2(path, target)

    def rows(self, host):
        return {(r["status"], r["check"]) for r in doctor.diagnose(self.project, (host,), self.env) if r["check"].startswith(host)}

    def test_healthy_install_and_every_problem_names_a_fix(self):
        self.install(self.home / ".claude/skills")
        self.assertIn(("WARN", "claude-tiers"), self.rows("claude"))
        self.agents("claude")
        self.assertEqual(self.rows("claude"), {("OK", "claude-install"), ("OK", "claude-tiers")})
        for row in doctor.diagnose(self.project, env=self.env):
            self.assertEqual(row["status"] == "OK", row["fix"] is None, row)

    def test_detects_old_incomplete_and_duplicate_copies(self):
        self.install(self.home / ".codex/skills")
        self.agents("codex")
        path = self.home / ".codex/skills/adaptive-workflow/SKILL.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nold\n", encoding="utf-8")
        self.assertIn(("WARN", "codex-install"), self.rows("codex"))
        shutil.rmtree(self.home / ".codex/skills/release-readiness")
        self.assertIn(("FAIL", "codex-install"), self.rows("codex"))
        self.install(self.home / ".codex/plugins/cache/m/skill-for-lazy-developer/0.1.0/.agents/skills")
        self.assertNotIn(("WARN", "codex-duplicates"), self.rows("codex"), "a cached but disabled plugin is not loaded")
        config = self.home / ".codex/config.toml"
        config.write_text('[plugins."skill-for-lazy-developer@m"]\nenabled = false\n\n[plugins."other@m"]\nenabled = true\n')
        self.assertNotIn(("WARN", "codex-duplicates"), self.rows("codex"))
        config.write_text('[plugins."skill-for-lazy-developer@m"]\nenabled = true\n')
        self.assertIn(("WARN", "codex-duplicates"), self.rows("codex"))

    def test_claude_plugin_install_is_found_with_its_agents(self):
        root = self.home / "plugin"
        self.install(root / ".agents/skills")
        shutil.copytree(ROOT / ".claude/agents", root / ".claude/agents")
        record = self.home / ".claude/plugins/installed_plugins.json"
        record.parent.mkdir(parents=True)
        record.write_text(json.dumps({"plugins": {"lazy-developer@lazy-developer": [{"installPath": str(root)}]}}))
        self.assertEqual(self.rows("claude"), {("OK", "claude-install"), ("OK", "claude-tiers")})
        agent = root / ".claude/agents/ld-tier-senior.md"
        agent.write_text(agent.read_text(encoding="utf-8").replace("model: opus", "model: haiku"), encoding="utf-8")
        self.assertIn(("WARN", "claude-tiers"), self.rows("claude"))

    def test_doctor_writes_nothing(self):
        self.install(self.home / ".claude/skills")
        before = sorted(str(p) for p in self.home.rglob("*"))
        doctor.diagnose(self.project, env=self.env)
        self.assertEqual(sorted(str(p) for p in self.home.rglob("*")), before)


class TriggerTests(unittest.TestCase):
    def test_descriptions_stay_distinct_and_reachable(self):
        report = evaluate(descriptions(), english_cases())
        self.assertLess(report["closest_pairs"][0][0], 0.45, report["closest_pairs"][:2])
        self.assertGreaterEqual(report["prompts"], 45)
        self.assertGreaterEqual(report["top3"] / report["prompts"], 0.85, report["misses"])
        self.assertGreaterEqual(report["top1"] / report["prompts"], 0.70)

    def test_a_vague_or_copied_description_is_caught(self):
        texts = descriptions()
        texts["release-readiness"] = "release readiness Helps with things."
        self.assertLess(evaluate(texts, english_cases())["top3"], evaluate(descriptions(), english_cases())["top3"])
        texts["ui-implementation"] = texts["ui-design-intelligence"]
        self.assertGreater(evaluate(texts, [])["closest_pairs"][0][0], 0.9)


if __name__ == "__main__":
    unittest.main()
