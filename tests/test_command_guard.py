"""Tests for the opt-in destructive-command guard. No command in this file is ever run."""

import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import evaluate_command_guard
from scripts import install_claude_adapter as installer

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "integrations/claude/command_guard.py"
spec = importlib.util.spec_from_file_location("command_guard", HOOK)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

ASK = [
    "rm -rf /",
    "rm -fr ~",
    "rm -r --force $HOME/Documents",
    "rm --recursive ./*",
    "rm -rf ..",
    "rm -rf repo/.git",
    "rm -rf \"$BUILD_ROOT/\"*",
    "rm -rf $PREFIX/usr",
    "sudo -u deploy rm -rf /etc/nginx",
    "cd build && rm -rf *",
    "git reset --hard HEAD~3",
    "git -C services/api reset --hard origin/main",
    "git clean -fdx",
    "git checkout -- .",
    "git restore --source=HEAD~1 .",
    "git push --force origin main",
    "git push origin +main",
    "git push origin :old-branch",
    "git push -f",
    "git stash clear",
    "dd if=image.iso of=/dev/disk4 bs=4m",
    "sudo mkfs.ext4 /dev/sdb1",
    "diskutil eraseDisk APFS Backup /dev/disk5",
    "chown -R nobody /usr",
    "terraform -chdir=infra destroy -auto-approve",
    "terraform apply -destroy",
    "kubectl delete ns staging",
    "kubectl -n shop delete pods --all",
    "docker compose -f stack.yml down -v",
    "docker volume prune -f",
    "docker system prune -a --volumes",
    "aws s3 rm s3://reports-bucket/2024 --recursive",
    "aws --profile ops s3 rb s3://reports-bucket --force",
    "psql \"$DATABASE_URL\" -c 'DROP TABLE invoices;'",
    "mysql -u root shop -e \"DELETE FROM orders\"",
    "sqlite3 app.db \"UPDATE users SET active = 0\"",
    "echo 'TRUNCATE audit_log;' | psql shop",
    "psql shop <<SQL\nBEGIN;\nDELETE FROM sessions;\nCOMMIT;\nSQL",
    "psql shop <<< 'drop schema reporting cascade'",
    "docker exec db psql -U app -c 'TRUNCATE payments'",
    "kubectl exec deploy/db -- psql -c 'DROP DATABASE shop'",
    "dropdb shop_production",
    "redis-cli -h cache.internal FLUSHALL",
    "npx prisma migrate reset --force",
    "bundle exec rails db:drop",
    "python manage.py flush --no-input",
    "find / -name '*.log' -delete",
    "find . -delete",
    "find ~ -type f -exec rm {} +",
    "bash -lc 'git reset --hard && git clean -fd'",
    "sh -c \"rm -rf ~/Projects\"",
    "ssh build@ci.example 'rm -rf /var/www'",
    "eval \"git push --force\"",
    "env CI=1 timeout 60 git clean -xdf",
    "nohup git reset --hard &",
    "(cd repo && git reset --hard)",
    "make test || git checkout -- .",
    "echo \"$(git stash clear)\"",
    "ls `rm -rf ~`",
    "bash <<'EOF'\ngit reset --hard\nEOF",
    "rm -rf \\\n  /usr/local",
    "/bin/rm -rf /opt",
]

ALLOW = [
    "rm -rf node_modules dist .next",
    "rm -rf /tmp/build-4411",
    "rm -rf \"$TMPDIR/cache-x\"",
    "D=$(mktemp -d); cp a \"$D\"; rm -rf \"$D\"/*",
    "for d in out tmp; do rm -rf \"$d\"/*; done",
    "rm -rf \"${BUILD_DIR:?}/\"*",
    "rm -rf \"$BUILD_DIR\"",
    "rm -rf src/generated/*",
    "rm -rf ../sibling-build",
    "rm -rf '~'",
    "rm -rf ~/Library/Caches/tool/x",
    "rm -rf /usr/local/lib/node_modules/old-tool",
    "rm notes.txt",
    "rm -f .git/index.lock",
    "git reset HEAD~1",
    "git reset --soft HEAD~1",
    "git clean -nfd",
    "git clean --dry-run -fd",
    "git checkout main",
    "git checkout -- src/app.ts",
    "git restore --staged .",
    "git restore src/app.ts",
    "git push --force-with-lease origin feature",
    "git push -u origin feature",
    "git stash drop",
    "git branch -D old-feature",
    "git commit -m 'drop rm -rf / from the docs'",
    "git commit -m \"$(cat <<'EOF'\nstop using git reset --hard in the script\n\nrm -rf / was in an example\nEOF\n)\"",
    "git log --grep='reset --hard'",
    "grep -rn 'rm -rf /' .",
    "echo 'DROP TABLE users;'",
    "echo \"git push --force\" >> notes.md",
    "cat > cleanup.sh <<'EOF'\nrm -rf /\ngit reset --hard\nEOF",
    "printf 'DELETE FROM t;\\n' > reset.sql",
    "# rm -rf / would be bad\nls",
    "psql shop -c 'DELETE FROM sessions WHERE expires_at < now()'",
    "psql shop -c 'SELECT count(*) FROM orders'",
    "psql shop -f migrations/004_drop_legacy.sql",
    "mysql shop -e \"UPDATE users SET active = 0 WHERE id = 7\"",
    "sqlite3 app.db 'CREATE TABLE t (id INT)'",
    "docker compose down",
    "docker compose down --remove-orphans",
    "docker system prune -af",
    "docker rm -f api",
    "docker volume ls",
    "docker exec api ls /app",
    "kubectl delete pod api-7d9f",
    "kubectl delete -f manifests/job.yaml",
    "kubectl get ns",
    "terraform plan -destroy",
    "terraform destroy --help",
    "terraform apply -auto-approve",
    "aws s3 rm s3://reports-bucket/2024/one.csv",
    "aws s3 ls --recursive s3://reports-bucket",
    "dd if=/dev/zero of=disk.img bs=1m count=64",
    "dd if=disk.img of=/dev/null",
    "chmod -R 755 public",
    "sudo chown -R \"$(whoami)\" ~/.npm",
    "find . -name '*.pyc' -delete",
    "find build -type f -delete",
    "find . -type d -empty -delete",
    "find . -name '*.orig' -exec rm {} +",
    "redis-cli get session:1",
    "npx prisma migrate deploy",
    "bin/rails db:migrate",
    "python manage.py migrate",
    "npm test 2>&1 | tail -20",
    "command -v rm",
    "xargs rm -rf < stale-folders.txt",
    "ssh build@ci.example 'ls /var/www'",
    "bash scripts/reset.sh --hard",
    "curl -fsS https://example.com/health > /dev/null",
]


class DecisionTests(unittest.TestCase):
    def test_destructive_commands_ask(self):
        for command in ASK:
            with self.subTest(command=command):
                self.assertTrue(guard.check(command))

    def test_harmless_commands_pass(self):
        for command in ALLOW:
            with self.subTest(command=command):
                self.assertEqual(guard.check(command), [])

    def test_reasons_name_the_risk_without_repeating_the_command(self):
        self.assertEqual(guard.check("rm -rf ~/Documents"), ["recursive delete of a top-level folder of the home folder"])
        self.assertEqual(guard.check("rm -rf $STAGE/"), ["recursive delete of the filesystem root if $STAGE is empty"])
        self.assertEqual(guard.check("psql -c 'delete from t; drop table t'"),
                         ["SQL deletes every row (no WHERE) through psql", "SQL drops a table through psql"])
        self.assertEqual(guard.check("git reset --hard; git reset --hard"), ["a hard git reset discards uncommitted changes"])

    def test_quotes_decide_what_the_shell_expands(self):
        self.assertTrue(guard.check('rm -rf "$HOME"'))
        self.assertEqual(guard.check("rm -rf '$HOME'"), [])
        self.assertEqual(guard.check('rm -rf "*"'), [])
        self.assertEqual(guard.check("rm -rf \\*"), [])
        self.assertTrue(guard.check("echo \"$(rm -rf /)\""))
        self.assertEqual(guard.check("echo '$(rm -rf /)'"), [])

    def test_here_document_is_data_or_script_by_its_reader(self):
        body = "git clean -fdx\nDROP TABLE users;\n"
        self.assertEqual(guard.check("cat > notes.txt <<EOF\n" + body + "EOF"), [])
        self.assertEqual(guard.check("python3 - <<'EOF'\n" + body + "EOF"), [])
        self.assertEqual(guard.check("sh <<EOF\n" + body + "EOF"), ["git clean deletes untracked files"])
        self.assertEqual(guard.check("psql shop <<-EOF\n\t" + body + "\tEOF"), ["SQL drops a table through psql"])
        self.assertEqual(guard.check("cat <<EOF | mysql shop\n" + body + "EOF"), ["SQL drops a table through mysql"])
        self.assertEqual(guard.check("echo 'x << y'; ls"), [])
        self.assertEqual(guard.check("psql <<SQL\n\\\\c shop\nTRUNCATE orders\nSQL"), ["SQL truncates a table through psql"])
        self.assertEqual(guard.check("psql -c 'INSERT INTO t VALUES (1) ON CONFLICT (id) DO\nUPDATE SET n = 2'"), [])
        self.assertEqual(guard.check("psql -c 'ALTER TABLE t ADD FOREIGN KEY (a) REFERENCES b\nON DELETE CASCADE'"), [])

    def test_odd_input_never_raises(self):
        for command in ("", "'", '"', "$(", "`", "a <<EOF", "((", "}}{{", "\\", "x" * 300000, "rm -rf $(", "git", "rm", None, 7,
                        "a | | b", "<<<", "2>&1", "${", "$((1+", "sudo", "timeout", "env", "find", "docker", "kubectl delete"):
            with self.subTest(command=str(command)[:20]):
                self.assertIsInstance(guard.check(command), list)
        self.assertEqual(guard.check("sh -c " * 40 + "'git stash clear'"), [])

    def test_blind_corpus_stays_inside_the_limits_set_before_the_first_run(self):
        summary = evaluate_command_guard.evaluate()["summary"]
        self.assertEqual((summary["destructive"], summary["harmless"]), (80, 200))
        self.assertLessEqual(summary["missed"], 4)
        self.assertLessEqual(summary["wrongly_asked"], 4)


class HookTests(unittest.TestCase):
    def run_hook(self, payload, env=None):
        out = io.StringIO()
        code = guard.main([], stdin=io.StringIO(payload if isinstance(payload, str) else json.dumps(payload)), stdout=out, env=env or {})
        self.assertEqual(code, 0)
        return json.loads(out.getvalue()) if out.getvalue().strip() else None

    def bash(self, command):
        return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command, "description": "x"}}

    def test_asks_with_the_documented_shape_and_nothing_else(self):
        result = self.run_hook(self.bash("git reset --hard"))
        self.assertEqual(set(result), {"hookSpecificOutput"})
        output = result["hookSpecificOutput"]
        self.assertEqual(set(output), {"hookEventName", "permissionDecision", "permissionDecisionReason"})
        self.assertEqual((output["hookEventName"], output["permissionDecision"]), ("PreToolUse", "ask"))
        self.assertIn("a hard git reset discards uncommitted changes", output["permissionDecisionReason"])

    def test_never_returns_allow_and_stays_silent_when_it_has_no_objection(self):
        self.assertIsNone(self.run_hook(self.bash("npm test")))
        self.assertIsNone(self.run_hook({"tool_name": "Write", "tool_input": {"command": "git reset --hard"}}))
        self.assertIsNone(self.run_hook({"tool_name": "Bash", "tool_input": "git reset --hard"}))
        self.assertIsNone(self.run_hook({"tool_name": "Bash"}))
        self.assertIsNone(self.run_hook([1, 2]))
        self.assertIsNone(self.run_hook("not json"))
        self.assertNotIn('"allow"', HOOK.read_text(encoding="utf-8"))

    def test_environment_switch(self):
        payload = self.bash("git stash clear")
        self.assertIsNone(self.run_hook(payload, {"LAZY_DEV_COMMAND_GUARD": "off"}))
        self.assertEqual(self.run_hook(payload, {"LAZY_DEV_COMMAND_GUARD": "deny"})["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.run_hook(payload, {"LAZY_DEV_COMMAND_GUARD": "anything"})["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_fails_open_when_the_check_breaks(self):
        original = guard.check
        guard.check = lambda command: 1 / 0
        try:
            self.assertIsNone(self.run_hook(self.bash("git reset --hard")))
        finally:
            guard.check = original

    def test_runs_as_a_process_and_check_mode_runs_nothing(self):
        done = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(self.bash("git clean -fd")), capture_output=True,
                              text=True, env={"PATH": "/usr/bin:/bin"}, timeout=30)
        self.assertEqual((done.returncode, json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"]), (0, "ask"))
        done = subprocess.run([sys.executable, str(HOOK), "--check", "git stash clear"], capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "ask: git stash clear deletes every stash"))
        done = subprocess.run([sys.executable, str(HOOK), "--check", "git status"], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.stdout.strip(), "no objection")

    def test_source_uses_only_the_standard_library_and_writes_no_files(self):
        source = HOOK.read_text(encoding="utf-8")
        imports = {line.split()[1] for line in source.splitlines() if line.startswith(("import ", "from "))}
        self.assertEqual(imports, {"json", "os", "re", "sys"})
        for word in ("open(", "subprocess", "socket", "urllib", "os.system", "os.remove", "write_text"):
            self.assertNotIn(word, source)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "claude"
        self.home.mkdir()
        self.user_hooks = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "user-guard"}]}]}
        (self.home / "settings.json").write_text(json.dumps({"theme": "dark", "hooks": self.user_hooks}), encoding="utf-8")

    def settings(self):
        return json.loads((self.home / "settings.json").read_text(encoding="utf-8"))

    def test_nothing_installs_the_guard_unless_asked(self):
        installer.install_routing(self.home)
        self.assertFalse(installer.guard_path(self.home).exists())
        self.assertFalse(installer.check_guard(self.home)["ok"])
        self.assertFalse((ROOT / "hooks/hooks.json").exists())
        for manifest in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
            self.assertNotIn("command_guard", (ROOT / manifest).read_text(encoding="utf-8"))

    def test_install_is_idempotent_and_keeps_other_hooks(self):
        result = installer.install_guard(self.home)
        self.assertTrue(result["changed"] and Path(result["backup"]).is_dir())
        pre = self.settings()["hooks"]["PreToolUse"]
        self.assertEqual((self.settings()["theme"], pre[0], pre[1]["matcher"]), ("dark", self.user_hooks["PreToolUse"][0], "Bash"))
        self.assertTrue(installer.check_guard(self.home)["ok"])
        self.assertFalse(installer.install_guard(self.home)["changed"])
        self.assertEqual(len(self.settings()["hooks"]["PreToolUse"]), 2)
        done = subprocess.run(result["verify"], shell=True, capture_output=True, text=True, timeout=30)
        self.assertEqual(done.stdout.strip(), "ask: git stash clear deletes every stash")

    def test_dry_run_and_stale_copy(self):
        before = (self.home / "settings.json").read_bytes()
        installer.install_guard(self.home, dry_run=True)
        self.assertEqual((self.home / "settings.json").read_bytes(), before)
        installer.install_guard(self.home)
        installer.guard_path(self.home).write_text("# edited\n", encoding="utf-8")
        self.assertEqual(installer.check_guard(self.home)["errors"], ["command guard is out of date; run install-guard"])

    def test_guard_and_routing_hook_do_not_remove_each_other(self):
        installer.install_guard(self.home)
        installer.install_routing(self.home)
        installer.uninstall_routing(self.home)
        self.assertTrue(installer.check_guard(self.home)["ok"])
        installer.install_routing(self.home)
        installer.uninstall_guard(self.home)
        self.assertTrue(installer.check_routing(self.home)["ok"])
        self.assertFalse(installer.guard_path(self.home).exists())
        installer.uninstall_routing(self.home)
        self.assertEqual(self.settings()["hooks"], self.user_hooks)
        self.assertFalse((self.home / "lazy-developer").exists())

    def test_cli_commands(self):
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()):
            self.assertEqual(installer.main(["install-guard", "--claude-home", str(self.home), "--json"]), 0)
            self.assertEqual(installer.main(["check-guard", "--claude-home", str(self.home)]), 0)
            self.assertEqual(installer.main(["uninstall-guard", "--claude-home", str(self.home)]), 0)
            self.assertEqual(installer.main(["check-guard", "--claude-home", str(self.home)]), 1)


if __name__ == "__main__":
    unittest.main()
