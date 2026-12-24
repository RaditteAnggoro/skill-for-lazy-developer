"""Tests for the documentation checker of the source-checked-docs skill."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts import evaluate_doc_check
from scripts.evaluate_project_search import ROOT, load

tool = load("check_docs", ROOT / ".agents/skills/source-checked-docs/scripts/check_docs.py")

PROJECT = {
    "Makefile": ".PHONY: test lint\ntest:\n\tpytest\nlint:\n\truff check .\nbuild: test\n\tpython -m build\n",
    "package.json": json.dumps({"name": "site", "scripts": {"dev": "vite", "test": "vitest", "docs:build": "x"}, "bin": {"site-cli": "bin/cli.js"}}),
    "bin/cli.js": "program.option('--port <n>').option('--open');\nprogram.command('serve');\n",
    "pyproject.toml": '[project]\nname = "notes"\n\n[project.scripts]\nnotes = "notes.cli:main"\n',
    "notes/__init__.py": "",
    "notes/__main__.py": "from notes.cli import main\nmain()\n",
    "notes/cli.py": ("import argparse\n\ndef main():\n    parser = argparse.ArgumentParser()\n    sub = parser.add_subparsers()\n"
                     "    add = sub.add_parser('add')\n    add.add_argument('--title')\n    add.add_argument('--dry-run', action='store_true')\n"
                     "    sub.add_parser('list')\n"),
    "notes/store.py": "def save():\n    pass\n",
    "scripts/export.py": "import argparse\nparser = argparse.ArgumentParser()\nparser.add_argument('--format')\n",
    "docs/guide.md": "# Guide\n\n## Install\n\ntext\n\n## Install\n\nagain\n\nSetup steps\n-----------\n\n## Run it {#run}\n\n<a id=\"faq\"></a>\n",
    "docs/img/logo.png": "png",
    "CHANGELOG.md": "# Changelog\n\n- removed [old](docs/gone.md) and `notes/legacy.py`\n",
}


def run(readme, extra=None, **options):
    files = dict(PROJECT, **{"README.md": readme}, **(extra or {}))
    with tempfile.TemporaryDirectory() as folder:
        for name, text in files.items():
            path = Path(folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return tool.run(Path(folder).resolve(), **options)


def found(report):
    return [(item["file"], item["line"], item["kind"]) for item in report["findings"]]


class LinkTests(unittest.TestCase):
    def test_links_and_anchors(self):
        readme = "\n".join([
            "# Notes",                                        # 1
            "[guide](docs/guide.md) [logo](docs/img/logo.png) [folder](docs/)",
            "[gone](docs/setup.md)",                           # 3 error
            "[first](docs/guide.md#install) [second](docs/guide.md#install-1) [setext](docs/guide.md#setup-steps)",
            "[custom](docs/guide.md#run) [html](docs/guide.md#faq) [self](#notes)",
            "[bad](docs/guide.md#usage)",                      # 6 error
            "[bad self](#missing)",                            # 7 error
            "![image](docs/img/missing.png)",                  # 8 error
            "[web](https://example.com/x) [mail](mailto:a@example.com) [abs](//cdn.example.com/x.js)",
            "[ref]: docs/nope.md",                             # 10 error
            "<a href=\"docs/also-nope.md\">x</a>",             # 11 error
            "`[not a link](docs/inline-code.md)`",
            "```md",
            "[in a block](docs/block.md)",
            "```",
            "[placeholder](docs/<name>.md) [query](docs/guide.md?plain=1#install)",
        ])
        report = run(readme)
        self.assertEqual(found(report), [("README.md", 3, "link"), ("README.md", 6, "anchor"), ("README.md", 7, "anchor"),
                                         ("README.md", 8, "link"), ("README.md", 10, "link"), ("README.md", 11, "link")])
        self.assertEqual((report["checked"]["links"], report["checked"]["anchors"]), (14, 9))

    def test_history_files_are_skipped_unless_asked(self):
        self.assertEqual(run("# Notes\n")["documents"], 2)
        report = run("# Notes\n", include_history=True)
        self.assertEqual((report["documents"], found(report)), (3, [("CHANGELOG.md", 3, "link"), ("CHANGELOG.md", 3, "path")]))
        self.assertEqual(found(run("# Notes\n", paths=["CHANGELOG.md"])), [("CHANGELOG.md", 3, "link"), ("CHANGELOG.md", 3, "path")])
        self.assertEqual(run("[x](nope.md)\n", paths=["docs"])["findings"], [])


class PathAndCommandTests(unittest.TestCase):
    def test_paths_in_code(self):
        readme = "\n".join([
            "See `notes/store.py`, `notes/store.py:2`, `docs/`, and `scripts/export.py`.",   # 1 fine
            "Edit `notes/storage.py` and `docs/img/banner.png`.",                               # 2 two errors
            "Use `application/json`, `and/or`, `v1/users/{id}`, `feature/login`, `1/2`, `origin/main`.",
            "Placeholders: `notes/<module>.py`, `path/to/file`, `~/notes/config`, `$HOME/notes`, `notes/*.py`.",
            "Outside: `node_modules/x/index.js`, `https://example.com/notes/a`, `git@example.com:team/notes.git`.",
            "```sh",
            "cp notes/store.py notes/backup.py",                                                # 7 backup.py missing
            "python scripts/export.py --format csv -o out/report.csv",                          # output path skipped
            "```",
            "Version string `notes/2.1` in the user agent.",
        ])
        report = run(readme)
        self.assertEqual(found(report), [("README.md", 2, "path"), ("README.md", 2, "path"), ("README.md", 7, "path")])
        self.assertEqual([item["statement"] for item in report["findings"]],
                         ["notes/storage.py", "docs/img/banner.png", "cp notes/store.py notes/backup.py"])
        self.assertIn("notes/storage.py does not exist, although notes/ does", report["findings"][0]["reason"])

    def test_make_targets_and_package_scripts(self):
        readme = "\n".join([
            "```bash",
            "make test lint",             # 2
            "make build VERBOSE=1 -j4",   # 3
            "make deploy",                # 4 error
            "make -C vendor all",         # other makefile: skipped
            "npm run dev",                # 6
            "npm run build",              # 7 error
            "npm test && npm install && npm ci",
            "yarn docs:build",            # 9
            "pnpm lint",                  # 10 error
            "pnpm add left-pad",
            "yarn site-cli --open",       # a bin, not a script
            "npm run dev --prefix web",   # another package: skipped
            "```",
            "Run `make clean` or `npm run e2e` first.",   # 15 two errors
            "```python",
            "make nothing",
            "```",
        ])
        self.assertEqual(found(run(readme)), [("README.md", 4, "make_target"), ("README.md", 7, "package_script"),
                                              ("README.md", 10, "package_script"), ("README.md", 15, "make_target"),
                                              ("README.md", 15, "package_script")])
        included = run("```sh\nmake deploy\n```\n", {"Makefile": "include rules.mk\ntest:\n\ttrue\n"})
        self.assertEqual(included["findings"], [])
        pattern = run("```sh\nmake out/report.html\n```\n", {"Makefile": "out/%.html: src/%.md\n\ttrue\n"})
        self.assertEqual(pattern["findings"], [])

    def test_modules_subcommands_and_flags(self):
        readme = "\n".join([
            "```console",
            "$ python -m notes add --title x --dry-run",   # 2
            "added",
            "$ python -m notes.store",                     # 4 module exists as a file
            "$ python -m notes.export",                    # 5 error: no such module
            "$ python -m pytest -q --maxfail=1",           # other project's module
            "$ notes list",                                # 7
            "$ notes remove 3",                            # 8 error: no such sub-command
            "$ notes add --tag work",                      # 9 error: no such flag
            "$ python3 scripts/export.py --format csv",    # 10
            "$ python3 scripts/export.py --pretty \\",     # 11 error
            "    --format json",
            "$ site-cli serve --port 8080 --open",         # 13
            "$ site-cli serve --watch",                    # 14 error
            "$ notes add --help",
            "$ ruff check --fix .",
            "```",
        ])
        report = run(readme)
        self.assertEqual(found(report), [("README.md", 5, "module"), ("README.md", 8, "subcommand"), ("README.md", 9, "flag"),
                                         ("README.md", 11, "flag"), ("README.md", 14, "flag")])
        self.assertEqual(report["findings"][3]["reason"], "`--pretty` is not defined in scripts/export.py")
        checked = report["checked"]
        self.assertEqual((checked["modules"], checked["subcommands"], checked["flags"]), (3, 7, 9))


class ChangeAndCliTests(unittest.TestCase):
    def git(self, folder, *arguments):
        subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                        *arguments], check=True, capture_output=True, timeout=60)

    def test_names_removed_by_a_change_are_listed_for_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            (folder / "app").mkdir()
            (folder / "app/cli.py").write_text("def export_notes():\n    pass\n\nMAX_NOTES = 50\nparser.add_argument('--legacy-mode')\n"
                                               "def keep_me():\n    pass\n", encoding="utf-8")
            (folder / "README.md").write_text("Call `export_notes()` or pass `--legacy-mode`.\n\nLimit: `MAX_NOTES`.\n\n"
                                              "`keep_me` stays. Plain export_notes in prose is not code.\n\n[gone](app/old.py)\n",
                                              encoding="utf-8")
            (folder / "app/old.py").write_text("x = 1\n", encoding="utf-8")
            self.git(folder, "init", "-q")
            self.git(folder, "add", "-A")
            self.git(folder, "commit", "-qm", "one")
            (folder / "app/cli.py").write_text("def export_all():\n    pass\n\ndef keep_me():\n    pass\n", encoding="utf-8")
            (folder / "app/old.py").unlink()
            report = tool.run(folder, changed="HEAD")
            self.assertEqual([(item["line"], item["name"]) for item in report["review"]],
                             [(1, "--legacy-mode"), (1, "export_notes"), (3, "MAX_NOTES")])
            self.assertEqual(found(report), [("README.md", 7, "link")])
            self.git(folder, "add", "-A")
            self.git(folder, "commit", "-qm", "two")
            (folder / "README.md").write_text("See `app/old.py`.\n", encoding="utf-8")
            report = tool.run(folder)
            self.assertEqual(found(report), [("README.md", 1, "path")])
            self.assertIn("was removed or renamed", report["findings"][0]["reason"])
            with self.assertRaises(ValueError):
                tool.run(folder, changed="no-such-revision")

    def test_cli_output_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            (folder / "README.md").write_text("[x](missing.md)\n", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(tool.main(["--root", str(folder)]), 1)
            self.assertIn("README.md:1 [error] link: `missing.md` - no file or folder at missing.md", out.getvalue())
            self.assertIn("not checked: counts, defaults, versions", out.getvalue())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(tool.main(["--root", str(folder), "--json"]), 1)
            self.assertEqual(json.loads(out.getvalue())["findings"][0]["kind"], "link")
            (folder / "README.md").write_text("# Fine\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(tool.main(["--root", str(folder)]), 0)
                self.assertEqual(tool.main(["--root", str(folder / "nope")]), 2)
                self.assertEqual(tool.main(["--root", str(folder), "--changed", "HEAD"]), 2)

    def test_odd_markdown_does_not_raise(self):
        for text in ("```\nunclosed", "[a](", "`", "[x](<a b.md>)", "# \n# \n", "~~~sh\nmake\n~~~", "```sh\n$\n$ \n```", "\x00", "[x](%zz)",
                     "```sh\nnpm run\nmake\npython -m\nnotes\n```", "[x]: <>", "<a href=''>", "`a/`", "`/`", "```sh\n'unterminated\n```"):
            with self.subTest(text=text[:12]):
                self.assertIsInstance(run(text)["findings"], list)

    def test_blind_fixture_keeps_the_first_run_result(self):
        summary = evaluate_doc_check.evaluate()["summary"]
        self.assertEqual((summary["planted"], summary["machine_checkable"], summary["needs_reader"]), (16, 12, 4))
        self.assertEqual(summary["missed"], 0)
        self.assertLessEqual(summary["wrongly_reported"], 1)      # the first blind run reported one true statement


if __name__ == "__main__":
    unittest.main()
