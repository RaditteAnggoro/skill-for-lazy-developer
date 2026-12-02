"""Opt-in Claude Code model routing hook and its installer (WP2.4)."""

import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import install_claude_adapter as installer

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "integrations/claude/model_routing_hook.py"
spec = importlib.util.spec_from_file_location("model_routing_hook", HOOK)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

PROMPT = "SECRET-PROMPT investigate the ledger"


def agent(**tool_input):
    return {"hook_event_name": "PreToolUse", "tool_name": "Agent",
            "tool_input": {"description": "SECRET-DESCRIPTION", "prompt": PROMPT, **tool_input}}


class HookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Path(self.tmp.name) / "cache"
        self.env = {"LAZY_DEV_CACHE_DIR": str(self.cache)}

    def run_hook(self, payload, env=None):
        out = io.StringIO()
        stdin = io.StringIO(payload if isinstance(payload, str) else json.dumps(payload))
        code = hook.main(stdin, out, env or self.env)
        self.assertEqual(code, 0)
        return json.loads(out.getvalue()) if out.getvalue() else None

    def ledger(self):
        path = self.cache / "routing-ledger.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_fills_default_model_for_general_purpose_without_permission_decision(self):
        result = self.run_hook(agent())
        output = result["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertNotIn("permissionDecision", output)
        self.assertEqual(output["updatedInput"]["model"], "sonnet")
        self.assertEqual(output["updatedInput"]["effort"], "medium")
        self.assertEqual(output["updatedInput"]["prompt"], PROMPT)
        named = self.run_hook(dict(agent(), tool_input=dict(agent()["tool_input"], effort="high")))
        self.assertEqual(named["hookSpecificOutput"]["updatedInput"]["effort"], "high")
        self.assertEqual(self.run_hook(agent(subagent_type="general-purpose"))["hookSpecificOutput"]["updatedInput"]["model"],
                         "sonnet")

    def test_explicit_model_and_named_subagents_are_untouched(self):
        self.assertIsNone(self.run_hook(agent(model="opus")))
        self.assertIsNone(self.run_hook(agent(subagent_type="ld-financial-integrity-reviewer")))
        self.assertIsNone(self.run_hook(agent(subagent_type="Explore")))
        self.assertEqual([entry["filled"] for entry in self.ledger()], [False, False, False])

    def test_other_tools_and_bad_input_pass_through(self):
        self.assertIsNone(self.run_hook({"tool_name": "Bash", "tool_input": {"command": "ls"}}))
        self.assertIsNone(self.run_hook({"tool_name": "Agent", "tool_input": "not a mapping"}))
        self.assertIsNone(self.run_hook("{not json"))
        self.assertIsNone(self.run_hook(""))
        self.assertEqual(self.ledger(), [])

    def test_tier_override_disable_and_catalog_blocks(self):
        routine = self.run_hook(agent(), dict(self.env, LAZY_DEV_SUBAGENT_TIER="routine"))["hookSpecificOutput"]
        self.assertEqual((routine["updatedInput"]["model"], routine["updatedInput"]["effort"]), ("haiku", "low"))
        senior = self.run_hook(agent(), dict(self.env, LAZY_DEV_SUBAGENT_TIER="senior"))["hookSpecificOutput"]
        self.assertEqual((senior["updatedInput"]["model"], senior["updatedInput"]["effort"]), ("opus", "high"))
        self.assertIsNone(self.run_hook(agent(), dict(self.env, LAZY_DEV_ROUTING_HOOK="off")))
        self.assertIsNone(self.run_hook(agent(), dict(self.env, LAZY_DEV_SUBAGENT_TIER="turbo")))
        self.cache.mkdir(parents=True, exist_ok=True)
        catalog = {"schema_version": 1, "entries": {"claude|default|local": {"declared_unavailable": ["sonnet"]}}}
        (self.cache / "model-catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
        self.assertIsNone(self.run_hook(agent()))

    def test_ledger_never_stores_prompt_or_description_and_rotates(self):
        self.run_hook(agent())
        text = (self.cache / "routing-ledger.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("SECRET", text)
        self.assertEqual(set(self.ledger()[0]), {"ts", "host", "subagent_type", "model", "filled"})
        (self.cache / "routing-ledger.jsonl").write_text("x" * (hook.LEDGER_LIMIT + 1), encoding="utf-8")
        self.run_hook(agent())
        self.assertTrue((self.cache / "routing-ledger.1.jsonl").exists())
        self.assertEqual(len(self.ledger()), 1)

    def test_installed_script_runs_as_a_process_and_fails_open(self):
        for payload, expect_output in ((json.dumps(agent()), True), ("garbage", False)):
            done = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True,
                                  env={"LAZY_DEV_CACHE_DIR": str(self.cache), "PATH": "/usr/bin:/bin"}, timeout=30)
            self.assertEqual(done.returncode, 0)
            self.assertEqual(bool(done.stdout.strip()), expect_output)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "claude"
        self.home.mkdir()
        self.user_hooks = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "user-guard"}]}],
                           "Stop": [{"hooks": [{"type": "command", "command": "python3 companion-memory/memory_runtime.py stop"}]}]}
        (self.home / "settings.json").write_text(json.dumps({"theme": "dark", "hooks": self.user_hooks}), encoding="utf-8")

    def settings(self):
        return json.loads((self.home / "settings.json").read_text(encoding="utf-8"))

    def test_install_preserves_other_hooks_and_is_idempotent(self):
        result = installer.install_routing(self.home)
        self.assertTrue(result["changed"])
        self.assertTrue(Path(result["backup"]).is_dir())
        settings = self.settings()
        self.assertEqual(settings["theme"], "dark")
        self.assertEqual(settings["hooks"]["Stop"], self.user_hooks["Stop"])
        pre = settings["hooks"]["PreToolUse"]
        self.assertEqual(pre[0], self.user_hooks["PreToolUse"][0])
        self.assertEqual(pre[1]["matcher"], "Agent")
        self.assertNotIn("permissionDecision", json.dumps(pre[1]))
        self.assertTrue(installer.check_routing(self.home)["ok"])
        self.assertFalse(installer.install_routing(self.home)["changed"])
        self.assertEqual(len(self.settings()["hooks"]["PreToolUse"]), 2)

    def test_dry_run_writes_nothing(self):
        before = (self.home / "settings.json").read_bytes()
        installer.install_routing(self.home, dry_run=True)
        self.assertEqual((self.home / "settings.json").read_bytes(), before)
        self.assertFalse((self.home / "lazy-developer").exists())

    def test_check_detects_missing_or_stale_install(self):
        self.assertFalse(installer.check_routing(self.home)["ok"])
        installer.install_routing(self.home)
        _, script, _ = installer.routing_paths(self.home)
        script.write_text("# edited\n", encoding="utf-8")
        self.assertIn("routing hook is out of date; run install-routing", installer.check_routing(self.home)["errors"])

    def test_uninstall_removes_only_the_routing_hook(self):
        installer.install_routing(self.home)
        installer.uninstall_routing(self.home)
        self.assertEqual(self.settings()["hooks"], self.user_hooks)
        self.assertFalse((self.home / "lazy-developer").exists())

    def test_memory_uninstall_keeps_routing_hook(self):
        installer.install_routing(self.home)
        cleaned = installer._strip_ours(self.settings()["hooks"])
        self.assertTrue(any(installer._our_routing_handler(h) for g in cleaned["PreToolUse"] for h in g["hooks"]))

    def test_cli_commands(self):
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()):
            self.assertEqual(installer.main(["install-routing", "--claude-home", str(self.home), "--json"]), 0)
            self.assertEqual(installer.main(["check-routing", "--claude-home", str(self.home)]), 0)
            self.assertEqual(installer.main(["uninstall-routing", "--claude-home", str(self.home)]), 0)
            self.assertEqual(installer.main(["check-routing", "--claude-home", str(self.home)]), 1)


if __name__ == "__main__":
    unittest.main()
