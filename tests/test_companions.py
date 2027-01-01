"""Companion tools: pinned catalogue, bundled servers, and the installer that never touches what is yours."""

import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
import unittest.mock

from scripts.evaluate_project_search import ROOT, load
from scripts.scan_skill_security import scan_path

FOLDER = ROOT / "adapters/companions"
companions = load("companions", FOLDER / "companions.py")
CATALOGUE = json.loads((FOLDER / "companions.json").read_text(encoding="utf-8"))["companions"]
SERVERS = json.loads((FOLDER / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]
AUTOMATIC = [item for item in CATALOGUE if item["setup"] == "automatic"]

# A stand-in for `claude`, `codex`, `npm`, `uv`, `brew`, `npx`, and `uvx`: it records its arguments and imitates the effect.
FAKE = r'''#!{python}
import json, os, sys
from pathlib import Path
name, args, base = Path(sys.argv[0]).name, sys.argv[1:], Path(os.environ["FAKE_BASE"])
with (base / "calls.jsonl").open("a") as log:
    log.write(json.dumps([name] + args) + "\n")
if name in os.environ.get("FAKE_FAIL", "").split(","):
    sys.exit("simulated failure of " + name)
def program(tool):
    target = base / "bin" / tool
    target.write_text("#!/bin/sh\n")
    target.chmod(0o755)
if name == "node":
    print(os.environ.get("FAKE_NODE", "v24.1.0"))
elif name == "claude":
    path = Path(os.environ["CLAUDE_CONFIG_DIR"]) / ".claude.json"
    data = json.loads(path.read_text()) if path.exists() else {{}}
    if args[1] == "add":
        cut = args.index("--")
        data.setdefault("mcpServers", {{}})[args[cut - 1]] = {{"command": args[cut + 1], "args": args[cut + 2:]}}
    else:
        del data["mcpServers"][args[-1]]
    path.write_text(json.dumps(data))
elif name == "codex":
    path = Path(os.environ["CODEX_HOME"]) / "config.toml"
    text = path.read_text() if path.exists() else ""
    if args[1] == "add":
        text += '\n[mcp_servers.{{}}]\ncommand = "{{}}"\nargs = {{}}\n'.format(args[2], args[4], json.dumps(args[5:]))
    else:
        text = text.split("\n[mcp_servers." + args[-1])[0]
    path.write_text(text)
elif name in ("npm", "uv", "brew"):
    tool = {{"@mermaid-js/mermaid-cli": "mmdc", "ast-grep-cli": "ast-grep", "poppler": "pdftotext", "blender": "blender", "ffmpeg": "ffmpeg"}}[
        args[-1].split("==")[0] if "==" in args[-1] else args[-1].rsplit("@", 1)[0] or args[-1]]
    if "uninstall" in args:
        (base / "bin" / tool).unlink()
    else:
        program(tool)
elif name in ("npx", "uvx"):
    for line in sys.stdin:
        message = json.loads(line)
        if message.get("method") == "initialize":
            print("a line that is not JSON", flush=True)
            print(json.dumps({{"jsonrpc": "2.0", "id": message["id"], "result": {{}}}}), flush=True)
        elif message.get("method") == "tools/list":
            print(json.dumps({{"jsonrpc": "2.0", "id": message["id"], "result": {{"tools": [{{"name": "a"}}, {{"name": "b"}}]}}}}), flush=True)
'''


class CatalogueTests(unittest.TestCase):
    def test_every_companion_says_what_it_gives_what_is_lost_and_what_leaves_the_machine(self):
        ids = [item["id"] for item in CATALOGUE]
        self.assertEqual(len(ids), len(set(ids)))
        names = {p.parent.name for p in ROOT.glob(".agents/skills/*/SKILL.md")} | {p.parent.name for p in ROOT.glob("packs/*/.agents/skills/*/SKILL.md")}
        for item in CATALOGUE:
            with self.subTest(item=item["id"]):
                for key in ("title", "gives", "loss", "leaves_machine", "license"):
                    self.assertTrue(item[key].strip())
                self.assertLessEqual(set(item["skills"]), names)
                self.assertIn(item["setup"], ("automatic", "yours"))
                self.assertIn(item["kind"], ("mcp", "program", "built-in"))
                self.assertTrue(item.get("action") if item["setup"] == "yours" else item["kind"] == "mcp" or item["manual"])
        self.assertEqual({item["id"] for item in AUTOMATIC if item["kind"] == "mcp"}, set(SERVERS))

    def test_servers_are_pinned_local_and_never_preapproved(self):
        for name, server in SERVERS.items():
            with self.subTest(server=name):
                self.assertEqual(set(server), {"command", "args", "startup_timeout_sec"})
                self.assertIn(server["command"], ("npx", "uvx"))
                self.assertTrue(any(re.search(r"(@|==)\d+\.\d+\.\d+$", arg) for arg in server["args"]), "exact version")
                self.assertGreaterEqual(server["startup_timeout_sec"], 60, "the first start downloads the server")
        for item in AUTOMATIC:
            for way in item.get("install", []):
                self.assertNotIn("sudo", way["run"] + way["undo"])
                if way["with"] in ("npm", "uv"):
                    self.assertRegex(way["run"][-1], r"(@|==)\d+\.\d+\.\d+$")
        self.assertIn("--isolated", SERVERS["playwright"]["args"])
        self.assertLessEqual({"--isolated", "--no-usage-statistics", "--no-performance-crux"}, set(SERVERS["chrome-devtools"]["args"]))
        # Serena's default interface runs Python code, and a project argument would write files into every repository.
        serena = " ".join(SERVERS["serena"]["args"])
        self.assertIn("--agent-interface tools", serena)
        self.assertNotIn("--project", serena)

    def test_sample_document_is_a_correct_pdf(self):
        data = next(item for item in CATALOGUE if item["id"] == "pdftotext")["sample"].encode("ascii")
        table = int(re.search(rb"startxref\n(\d+)\n%%EOF", data).group(1))
        self.assertTrue(data[table:].startswith(b"xref\n0 6\n"))
        for number, place in enumerate(re.findall(rb"(\d{10}) 00000 n ", data), 1):
            self.assertTrue(data[int(place):].startswith(b"%d 0 obj" % number), number)
        length, stream = re.search(rb"/Length (\d+) >>\nstream\n(.*?)\nendstream", data, re.S).groups()
        self.assertEqual(int(length), len(stream))

    def test_both_plugins_ship_the_same_servers_on_both_hosts(self):
        claude, codex = (json.loads((ROOT / name).read_text(encoding="utf-8")) for name in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"))
        self.assertEqual((claude["mcpServers"], codex["mcpServers"]), ("./adapters/companions/mcp.json",) * 2)
        self.assertIn("./adapters/companions/setup", claude["skills"])
        self.assertEqual(codex["onboardingSkill"], "./adapters/companions/setup/SKILL.md")
        self.assertFalse((ROOT / ".mcp.json").exists(), "it would start servers for everybody who opens this repository")
        pack = json.loads((ROOT / "packs/realistic-3d/.mcp.json").read_text(encoding="utf-8"))["mcpServers"]
        wanted = {item["id"] for item in AUTOMATIC if item["kind"] == "mcp" and "realistic-3d" in item["packs"]}
        self.assertEqual(pack, {name: SERVERS[name] for name in SERVERS if name in wanted})
        self.assertEqual(json.loads((ROOT / "packs/realistic-3d/.codex-plugin/plugin.json").read_text(encoding="utf-8"))["mcpServers"], "./.mcp.json")

    def test_guides_state_the_same_losses_as_the_catalogue(self):
        guide = (FOLDER / "README.md").read_text(encoding="utf-8")
        for item in CATALOGUE:
            self.assertIn("| **{title}** | {gives} | {loss} | {leaves_machine} | {license} |".format(**item), guide)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for item in AUTOMATIC:
            if "core" in item["packs"]:
                self.assertTrue(re.search(r"\| \*\*{}\*\* \| [^|]+ \| {} \|".format(re.escape(item["title"]), re.escape(item["loss"])), readme), item["title"])
        self.assertIn("Without these tools you do not get the full quality of the skills.", readme)

    def test_setup_step_is_started_by_the_user_only(self):
        text = (FOLDER / "setup/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("disable-model-invocation: true", text)
        self.assertEqual(len(list(ROOT.glob(".agents/skills/*/SKILL.md"))), 20, "the setup step is not a workflow")

    def test_own_scanner_accepts_the_bundled_configuration(self):
        for path in (FOLDER, ROOT / "packs/realistic-3d"):
            self.assertEqual(scan_path(path), [], path)


@unittest.skipIf(os.name != "posix", "uses executable stand-ins")
class InstallerTests(unittest.TestCase):
    PROGRAMS = ("claude", "codex", "node", "npx", "uvx", "npm", "uv", "brew", "google-chrome")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        for name in ("bin", "claude", "codex", "project"):
            (self.base / name).mkdir()
        for name in self.PROGRAMS:
            self.program(name)
        self.env = {"HOME": str(self.base), "PATH": str(self.base / "bin"), "CLAUDE_CONFIG_DIR": str(self.base / "claude"),
                    "CODEX_HOME": str(self.base / "codex"), "FAKE_BASE": str(self.base), "XDG_CACHE_HOME": str(self.base / "cache"),
                    "PYTHONDONTWRITEBYTECODE": "1"}
        # Only the stand-ins count, including on machines with Chrome or Blender installed.
        for patch in (unittest.mock.patch.object(
                          companions.Machine, "program",
                          lambda machine, item: machine.which(item["executable"])),
                      unittest.mock.patch.dict(companions.CHROME, {name: [] for name in companions.CHROME}),
                      unittest.mock.patch.object(companions, "STOP_SECONDS", 0.5)):
            patch.start()
            self.addCleanup(patch.stop)

    def program(self, name):
        path = self.base / "bin" / name
        path.write_text(FAKE.format(python=sys.executable), encoding="utf-8")
        path.chmod(0o755)

    def without(self, *names):
        for name in names:
            (self.base / "bin" / name).unlink()

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = companions.main(list(args) + ["--project", str(self.base / "project")], self.env)
        return code, out.getvalue() + err.getvalue()

    def rows(self, *args):
        code, text = self.run_tool("status", "--json", *args)
        self.assertEqual(code, 0)
        return {row["id"]: row for row in json.loads(text)["companions"]}

    def calls(self, *names):
        path = self.base / "calls.jsonl"
        lines = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [line for line in lines if line[0] in names]

    def files(self):
        return {str(p.relative_to(self.base)): p.read_bytes() for p in self.base.rglob("*") if p.is_file() and p.name != "calls.jsonl"}

    def plugin(self, host, servers="./adapters/companions/mcp.json"):
        manifest = json.dumps({"mcpServers": servers})
        if host == "claude":
            root = self.base / "claude/plugins/cache/lazy-developer/lazy-developer/unknown"
            record = {"plugins": {"lazy-developer@lazy-developer": [{"installPath": str(root)}]}}
            (self.base / "claude/plugins").mkdir(parents=True)
            (self.base / "claude/plugins/installed_plugins.json").write_text(json.dumps(record))
        else:
            root = self.base / "codex/plugins/cache/m/skill-for-lazy-developer/0.1.0"
            (self.base / "codex/config.toml").write_text('[plugins."skill-for-lazy-developer@m"]\nenabled = true\n')
        (root / ".{}-plugin".format(host)).mkdir(parents=True)
        (root / ".{}-plugin".format(host) / "plugin.json").write_text(manifest)
        (root / "adapters/companions").mkdir(parents=True)
        (root / "adapters/companions/mcp.json").write_text((FOLDER / "mcp.json").read_text())

    def test_status_names_every_loss_and_changes_nothing(self):
        before = self.files()
        code, text = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("Quality level: REDUCED (1 of 8 companions ready)", text)
        for item in CATALOGUE:
            if "core" in item["packs"] and item["id"] != "project-search":
                self.assertIn("You lose: " + item["loss"], text)
        self.assertIn("It is not a measured score", text)
        self.assertEqual(self.files(), before)
        self.assertNotIn("blender", self.rows())
        self.assertEqual(self.rows("--pack", "realistic-3d")["blender"]["status"], "MISSING")

    def test_dry_run_shows_commands_and_disclosures_without_running_them(self):
        before = self.files()
        code, text = self.run_tool("install", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("claude mcp add --scope user context7 -- npx -y " + SERVERS["context7"]["args"][1], text)
        self.assertIn("codex mcp add serena -- uvx --from", text)
        self.assertIn("Library names and the question text go to context7.com.", text)
        self.assertIn("Nothing was changed.", text)
        self.assertEqual((self.files(), self.calls("claude", "codex", "npm", "uv", "brew", "npx", "uvx")), (before, []))

    def test_install_reaches_full_quality_and_remove_undoes_exactly_that(self):
        (self.base / "claude/.claude.json").write_text(json.dumps({"mcpServers": {"mine": {"command": "own-server"}}}))
        before = self.files()
        code, text = self.run_tool("install", "--pack", "realistic-3d")
        self.assertEqual(code, 0, text)
        self.assertIn("Quality level: FULL (10 of 10 companions ready)", text)
        self.assertEqual(text.count("  WORKS   "), 9, "four servers and five programs")
        self.assertEqual(len(self.calls("claude")), 4)
        self.assertEqual(len(self.calls("codex")), 4)
        self.assertIn(["uv", "tool", "install", "ast-grep-cli==0.51.4"], self.calls("uv"))
        added = json.loads((self.base / "cache/lazy-developer/companions.json").read_text())["added"]
        self.assertEqual(len(added), 13)
        self.assertEqual(self.run_tool("install", "--pack", "realistic-3d")[0], 0)
        self.assertEqual((len(self.calls("claude")), len(self.calls("npm", "uv", "brew"))), (4, 5), "a second run installs nothing")
        code, text = self.run_tool("remove", "--dry-run")
        self.assertIn("Nothing was changed.", text)
        self.assertEqual(self.run_tool("remove")[0], 0)
        after = {name: data for name, data in self.files().items() if not name.startswith("cache/")}
        self.assertEqual(json.loads(after.pop("claude/.claude.json")), {"mcpServers": {"mine": {"command": "own-server"}}})
        before.pop("claude/.claude.json")
        self.assertEqual({k: v for k, v in after.items() if v.strip()}, before)
        self.assertIn("Nothing is recorded", self.run_tool("remove")[1])

    def test_servers_from_the_plugin_are_used_and_not_added_again(self):
        self.plugin("claude")
        self.plugin("codex")
        rows = self.rows()
        for name in SERVERS:
            self.assertEqual((rows[name]["status"], rows[name]["where"]), ("READY", {"claude": "plugin", "codex": "plugin"}))
        code, text = self.run_tool("install", "--skip", "pdftotext")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.calls("claude", "codex"), [])
        self.assertEqual(text.count("  WORKS   "), 6)

    def test_leaving_one_out_is_allowed_and_still_counted_as_a_loss(self):
        code, text = self.run_tool("install", "--skip", "pdftotext", "--skip", "serena")
        self.assertEqual(code, 0, text)
        self.assertIn("Quality level: REDUCED (6 of 8 companions ready)", text)
        for name in ("pdftotext", "serena"):
            self.assertRegex(text, r"SKIPPED  {} .*\n +You lose: ".format(name))
        self.assertEqual([call for call in self.calls("claude", "codex", "brew") if "serena" in call or "poppler" in call], [])
        self.assertEqual(self.rows()["serena"]["status"], "MISSING")

    def test_a_tool_that_only_the_app_can_see_is_counted_and_not_added(self):
        rows = self.rows("--have", "context7")
        self.assertEqual((rows["context7"]["status"], rows["serena"]["status"]), ("READY", "MISSING"))
        self.assertEqual(rows["context7"]["notes"], ["you reported it as available; this command cannot see it"])
        code, text = self.run_tool("install", "--have", "context7")
        self.assertEqual(code, 0, text)
        self.assertIn("Quality level: FULL (8 of 8 companions ready)", text)
        self.assertEqual([call for call in self.calls("claude", "codex") if "context7" in call], [])
        self.assertNotIn("WORKS   context7", text, "a tool that was not started is not called proven")

    def test_a_second_copy_is_named_where_the_host_would_start_one(self):
        self.plugin("claude")
        self.plugin("codex")
        own = {"command": "npx", "args": ["-y", "@upstash/context7-mcp@4.0.0"]}
        (self.base / "claude/.claude.json").write_text(json.dumps({"mcpServers": {"context7": own, "serena": SERVERS["serena"]}}))
        with (self.base / "codex/config.toml").open("a") as config:
            config.write('\n[mcp_servers.context7]\ncommand = "npx"\nargs = ["-y", "@upstash/context7-mcp@4.0.0"]\n')
        rows = self.rows()
        self.assertEqual(rows["context7"]["notes"], ["Claude Code: more than one copy runs (context7 from user, context7 from plugin); keep one"])
        self.assertEqual(rows["serena"]["notes"], [], "the host starts the same command once")

    def test_a_switched_off_server_is_respected_and_reported(self):
        self.plugin("claude")
        self.plugin("codex")
        (self.base / "claude/.claude.json").write_text(json.dumps({"projects": {str(self.base / "project"): {
            "disabledMcpServers": ["plugin:lazy-developer:serena"]}}}))
        with (self.base / "codex/config.toml").open("a") as config:
            config.write('\n[plugins."skill-for-lazy-developer@m".mcp_servers.playwright]\nenabled = false\n')
        rows = self.rows()
        self.assertEqual((rows["serena"]["status"], rows["playwright"]["status"], rows["context7"]["status"]), ("OFF", "OFF", "READY"))
        self.assertIn("switched it off in Claude Code", rows["serena"]["fix"])
        self.assertEqual(self.run_tool("install")[0], 1, "it is still not at full quality")
        self.assertEqual(self.calls("claude", "codex"), [])
        (self.base / "claude/settings.json").write_text(json.dumps({"enabledPlugins": {"lazy-developer@lazy-developer": False}}))
        self.assertEqual(self.rows("--host", "claude")["context7"]["status"], "MISSING", "a disabled plugin starts nothing")

    def test_own_servers_are_kept_and_weak_ones_are_named(self):
        (self.base / "codex/config.toml").write_text(
            '[mcp_servers.docs]\ncommand = "npx"\nargs = ["-y", "@upstash/context7-mcp@latest"]\n\n'
            '[mcp_servers."serena"]\ncommand = "/gone/bin/serena"\nargs = [\n  "start-mcp-server",\n]\n\n'
            '[mcp_servers.playwright]\ncommand = "npx"\nargs = ["-y", "@playwright/mcp@0.0.80"]\n[mcp_servers.playwright.env]\nX = "1"\n\n'
            '[mcp_servers.chrome-devtools]\ncommand = "npx"\nargs = ["-y", "chrome-devtools-mcp@1.0.0"]\nenabled = false # not now\n')
        rows = self.rows("--host", "codex")
        self.assertEqual([rows[name]["status"] for name in ("context7", "serena", "playwright", "chrome-devtools")], ["READY", "BLOCKED", "READY", "OFF"])
        self.assertIn("newest at every start", rows["context7"]["notes"][0])
        self.assertEqual(rows["playwright"]["notes"], [])
        self.assertIn("starts /gone/bin/serena, which no longer exists; remove it with `codex mcp remove serena`", rows["serena"]["fix"])
        before = (self.base / "codex/config.toml").read_bytes()
        self.run_tool("install", "--host", "codex")
        self.assertEqual((self.base / "codex/config.toml").read_bytes(), before)
        self.assertEqual(self.calls("npx", "uvx"), [], "only reviewed commands are started")

    def test_missing_prerequisites_are_blocked_with_a_fix(self):
        self.without("uvx", "google-chrome", "brew", "uv", "npm")
        self.env["FAKE_NODE"] = "v20.11.0"
        rows = self.rows()
        self.assertIn("Node.js 20.18", rows["context7"]["fix"])
        self.assertIn("uv from https://docs.astral.sh/uv/", rows["serena"]["fix"])
        self.assertIn("Google Chrome", rows["playwright"]["fix"])
        code, text = self.run_tool("install")
        self.assertEqual((code, self.calls("claude", "codex")), (1, []))
        self.assertIn("pdftotext: yours: Install the Poppler tools", text)
        self.assertIn("ast-grep: yours: Follow https://ast-grep.github.io", text)

    def test_node_ranges(self):
        item = next(item for item in CATALOGUE if item["id"] == "chrome-devtools")
        for version, fits in (("v18.20.0", False), ("v20.18.1", False), ("v20.19.0", True), ("v21.7.0", False), ("v22.11.0", False),
                              ("v22.12.0", True), ("v23.0.0", True), ("v26.1.0", True), ("nonsense", False)):
            with self.subTest(version=version):
                self.env["FAKE_NODE"] = version
                machine = companions.Machine(self.env, self.base / "project")
                with unittest.mock.patch.object(machine, "chrome", return_value=True):
                    self.assertEqual(machine.lacks(item) is None, fits)

    def test_a_failed_step_is_reported_and_not_recorded(self):
        self.env["FAKE_FAIL"] = "npm,codex"
        code, text = self.run_tool("install")
        self.assertEqual(code, 1)
        self.assertIn("FAILED: simulated failure of npm", text)
        self.assertIn("Quality level: REDUCED", text)
        self.assertIn("Not set up in: Codex", text)
        added = json.loads((self.base / "cache/lazy-developer/companions.json").read_text())["added"]
        self.assertEqual({(entry["id"], entry["host"]) for entry in added if entry["with"] in ("npm", "codex")}, set())
        self.assertIn(("context7", "claude"), {(entry["id"], entry["host"]) for entry in added})

    def test_a_server_that_does_not_start_lowers_the_level(self):
        self.plugin("claude")
        self.env["FAKE_FAIL"] = "uvx"
        code, text = self.run_tool("install", "--host", "claude")
        self.assertEqual(code, 1)
        self.assertIn("FAILED  serena: it stopped before answering simulated failure of uvx", text)
        self.assertIn("BLOCKED  serena", text)
        silent = self.base / "bin/silent"
        silent.write_text("#!{}\nimport time\ntime.sleep(60)\n".format(sys.executable))
        silent.chmod(0o755)
        machine = companions.Machine(self.env)
        self.assertEqual(companions.try_server(["silent"], machine, seconds=1), (False, "no answer after 1 seconds"))
        self.assertEqual(companions.try_server(["absent"], machine), (False, "absent is not installed"))

    def test_a_program_that_is_present_but_broken_is_not_ready(self):
        broken = self.base / "bin/mmdc"
        broken.write_text("#!/bin/sh\necho Generating chart\necho 'Error: Could not find chrome-headless-shell'\necho '  at launch (a.js:1)'\nexit 1\n")
        broken.chmod(0o755)
        self.assertEqual(self.rows()["mermaid-cli"]["status"], "READY", "status only looks for the program")
        code, text = self.run_tool("install")
        self.assertEqual(code, 1)
        self.assertIn("Quality level: REDUCED (7 of 8 companions ready)", text)
        self.assertIn("Fix: it did not start: Error: Could not find chrome-headless-shell. Reinstall it: npm install -g --allow-scripts=puppeteer", text)

    def test_programs_are_proven_on_a_sample(self):
        seen = self.base / "bin/mmdc"
        seen.write_text('#!/bin/sh\ncat "$2" > "$FAKE_BASE/seen.txt"\necho "$4" >> "$FAKE_BASE/seen.txt"\n')
        seen.chmod(0o755)
        self.env["PATH"] += os.pathsep + "/bin" + os.pathsep + "/usr/bin"
        item = next(item for item in companions.catalogue() if item["id"] == "mermaid-cli")
        self.assertEqual(companions.try_program(item, companions.Machine(self.env)), (True, "runs"))
        sample, output = (self.base / "seen.txt").read_text().rsplit("\n", 2)[:2]
        self.assertEqual(sample + "\n", item["sample"])
        self.assertTrue(output.endswith("result.svg"))
        self.assertFalse(Path(output).parent.exists(), "the sample folder is removed")

    def test_remove_ignores_commands_written_into_the_record(self):
        record = self.base / "cache/lazy-developer/companions.json"
        record.parent.mkdir(parents=True)
        record.write_text(json.dumps({"added": [{"id": "context7", "host": "claude", "with": "claude", "undo": ["touch", "owned"]},
                                                {"id": "../evil", "host": None, "with": "npm"}]}))
        (self.base / "claude/.claude.json").write_text(json.dumps({"mcpServers": {"context7": {}}}))
        self.assertEqual(self.run_tool("remove")[0], 0)
        self.assertEqual(self.calls("claude", "npm", "touch"), [["claude", "mcp", "remove", "--scope", "user", "context7"]])

    def test_no_host_and_unknown_names(self):
        self.without("claude", "codex")
        (self.base / "claude").rmdir()
        (self.base / "codex").rmdir()
        self.assertEqual(self.run_tool("install")[0], 2)
        with self.assertRaises(SystemExit):
            self.run_tool("install", "--skip", "nope")


if __name__ == "__main__":
    unittest.main()
