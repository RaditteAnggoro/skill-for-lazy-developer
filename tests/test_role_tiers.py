"""Model routing tiers on specialist roles and their Claude Code and Codex wrappers (WP2.1)."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import tomli
import yaml

from scripts import render_agent_adapters as render
from scripts.validate_roles import load_roles, validate_role

ROOT = Path(__file__).resolve().parents[1]
ROLES = ROOT / ".agents/roles"
EXPECTED_TIERS = {
    "ld-codebase-explorer": ("routine", "low", "haiku"),
    "ld-independent-test-reviewer": ("standard", "medium", "sonnet"),
    "ld-workflow-tool-evaluator": ("standard", "medium", "sonnet"),
    "ld-financial-integrity-reviewer": ("architect", "xhigh", "opus"),
}


def role(role_id):
    return next(data for _, data in load_roles(ROLES) if data["id"] == role_id)


def claude_frontmatter(text):
    return yaml.safe_load(text.split("---", 2)[1])


class RoleTierValidationTests(unittest.TestCase):
    def test_every_role_declares_the_expected_tier(self):
        for role_id, (tier, effort, _) in EXPECTED_TIERS.items():
            data = role(role_id)
            self.assertEqual((data["reasoning_tier"], data["effort"]), (tier, effort), role_id)
            self.assertEqual(validate_role(data, role_id), [])

    def test_tier_fields_stay_optional(self):
        data = dict(role("ld-codebase-explorer"))
        del data["reasoning_tier"], data["effort"]
        self.assertEqual(validate_role(data, "no-tier.yaml"), [])
        self.assertNotIn("model:", render.render_claude(data))
        self.assertNotIn("model_reasoning_effort", render.render_codex(data))
        self.assertNotIn("model =", render.render_codex(data))

    def test_invalid_tier_and_never_automatic_effort_are_rejected(self):
        for change, message in (({"reasoning_tier": "turbo"}, "reasoning_tier"),
                                ({"effort": "max"}, "effort must be one of"),
                                ({"effort": "ultra"}, "effort must be one of"),
                                ({"effort": "extreme"}, "effort must be one of")):
            data = dict(role("ld-codebase-explorer"), **change)
            errors = validate_role(data, "x.yaml")
            self.assertTrue(any(message in error for error in errors), (change, errors))

    def test_financial_and_security_roles_cannot_drop_below_the_floor(self):
        for change in ({"reasoning_tier": "standard", "effort": "medium"}, {"effort": "high"},
                       {"reasoning_tier": "routine", "effort": "low"}, {"reasoning_tier": "senior", "effort": "xhigh"}):
            data = dict(role("ld-financial-integrity-reviewer"), **change)
            self.assertTrue(any("architect · xhigh" in error for error in validate_role(data, "x.yaml")), change)
        security = dict(role("ld-codebase-explorer"))
        security["trigger"] = {"when": ["secret-scanning"], "avoid": ["small-edit"]}
        self.assertTrue(validate_role(security, "x.yaml"))
        self.assertEqual(validate_role(dict(role("ld-financial-integrity-reviewer"), effort="xhigh"), "x.yaml"), [])


class WrapperRenderTests(unittest.TestCase):
    def test_claude_wrappers_carry_alias_and_effort(self):
        generated = render.rendered("claude")
        for role_id, (_, effort, alias) in EXPECTED_TIERS.items():
            data = claude_frontmatter(generated[role_id])
            self.assertEqual((data["model"], data["effort"]), (alias, effort), role_id)
            self.assertEqual(data["tools"], "Read, Grep, Glob")
            self.assertNotEqual(data["model"], "fable")

    def test_codex_wrappers_carry_pinned_model_and_effort(self):
        generated = render.rendered("codex")
        pins = {"routine": "gpt-6.3-astra", "standard": "gpt-6.3-astra", "architect": "gpt-6.3-astra"}
        for role_id, (tier, effort, _) in EXPECTED_TIERS.items():
            data = tomli.loads(generated[role_id])
            expected = "high" if tier == "architect" else effort  # the Codex risk floor
            self.assertEqual((data["model"], data["model_reasoning_effort"]), (pins[tier], expected), role_id)

    def test_committed_wrappers_match_unmapped_render(self):
        for host in ("claude", "codex"):
            for role_id, text in render.rendered(host).items():
                self.assertEqual(render.output_path(host, role_id).read_text(encoding="utf-8"), text)

    def test_model_mapping_reads_the_catalog_and_falls_back_to_inherit(self):
        with tempfile.TemporaryDirectory() as tmp:
            codex = Path(tmp) / "codex"
            codex.mkdir()
            models = [{"slug": slug, "description": "Current.", "visibility": "list",
                       "supported_reasoning_levels": [{"effort": e} for e in ("low", "medium", "high", "xhigh")]}
                      for slug in ("gpt-6-luna", "gpt-6.2-sol", "gpt-6.3-astra")]
            (codex / "models_cache.json").write_text(json.dumps({"identity": "x", "models": models}), encoding="utf-8")
            env = {"LAZY_DEV_CACHE_DIR": str(Path(tmp) / "cache"), "CODEX_HOME": str(codex)}
            with mock.patch.dict(os.environ, env):
                mapped = render.rendered("codex", model_mapping=True)
                self.assertEqual(tomli.loads(mapped["ld-codebase-explorer"])["model"], "gpt-6.3-astra")
                self.assertEqual(tomli.loads(mapped["ld-financial-integrity-reviewer"])["model"], "gpt-6.3-astra")
                (codex / "models_cache.json").write_text("{broken", encoding="utf-8")
                with mock.patch.dict(os.environ, {"LAZY_DEV_CACHE_DIR": str(Path(tmp) / "cache2")}):
                    fallback = render.rendered("codex", model_mapping=True)
                self.assertEqual(tomli.loads(fallback["ld-codebase-explorer"])["model"], "gpt-6.3-astra")

    def test_model_mapping_is_codex_write_only(self):
        for argv in (["--host", "codex", "--check", "--with-model-mapping"],
                     ["--host", "claude", "--write", "--with-model-mapping"]):
            with self.assertRaises(SystemExit):
                render.main(argv)


if __name__ == "__main__":
    unittest.main()
