#!/usr/bin/env python3
"""Check the statements in Markdown that a program can check against the project.

Reports, with file and line: relative links and heading links that do not resolve, paths in
code that no longer exist, `make` targets and package scripts that are not defined, modules
given to `python -m` that are missing, and sub-commands or `--flags` of the project's own
commands that the source no longer defines. With --changed REV it also lists where the
documentation mentions a name that the change removed, for a person or agent to review.

It does not check counts, defaults, versions, behaviour, or prose; those need a reader. A
clean result means the checked statements hold, not that the documentation is right.
Standard library only, no network; external links are not fetched.

Usage:
  python3 check_docs.py [PATH ...] [--root DIR] [--changed REV] [--include-history] [--json]
Exit code: 0 no errors, 1 at least one error, 2 usage or read problem.
On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from urllib.parse import unquote

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "bower_components", ".venv", "venv", "__pycache__", "target",
             "build", "dist", "out", ".next", ".nuxt", "coverage", ".gradle", ".idea", ".tox", "vendor", "site-packages"}
DOCS = {".md", ".mdx", ".markdown"}
HISTORY = re.compile(r"(^|/)(changelog|changes|history|release[-_ ]?notes|news)[^/]*$", re.I)
SOURCE = {".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".rb", ".php", ".cs", ".sh", ".bash"}
SHELL = {"", "sh", "bash", "shell", "zsh", "console", "shell-session", "shellsession", "terminal", "cmd", "powershell", "text", "txt"}
MAX_BYTES = 1024 * 1024
MAX_SOURCE = 6 * 1024 * 1024
PLACEHOLDER = re.compile(r"[<>{}*$|]|\.\.\.|(^|/)(path|your|my|some|example|foo|bar|baz|xxx)([-_/.]|$)|^[~/.]/?$|^~|^-", re.I)
FENCE = re.compile(r"^(\s{0,3})(`{3,}|~{3,})\s*([\w+-]*)")
LINK = re.compile(r"!?\[(?:[^\]\[]|\[[^\]]*\])*\]\(\s*(<[^>]*>|[^)\s]+)(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
DEFINITION = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)")
HTML_LINK = re.compile(r"<(?:a|img)\b[^>]*?\b(?:href|src)\s*=\s*[\"']([^\"']+)[\"']", re.I)
HTML_ANCHOR = re.compile(r"<[a-z][^>]*?\b(?:id|name)\s*=\s*[\"']([^\"']+)[\"']", re.I)
INLINE = re.compile(r"(`+)(.+?)\1")
PACKAGE_BUILTINS = set("""install i add remove rm uninstall update up upgrade init create dlx exec x link unlink publish pack why
    list ls info view audit config cache global workspace workspaces run run-script ci outdated login logout version help
    bin dedupe prune rebuild set get store import patch fetch npx node""".split())
OUTPUT_OPTIONS = {"-o", "--out", "--output", "--outfile", "--out-file", "--out-dir", "--outdir", "--dest", "--destination", ">", ">>"}
WRAPPERS = {"time", "exec", "command", "nohup", "npx", "uv", "poetry", "pipenv", "pdm", "hatch", "rye", "run", "env", "bundle"}


def slug(heading):
    text = re.sub(r"\s*\{#[^}]*\}\s*$", "", heading)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text).replace("`", "")
    text = re.sub(r"[^\w\- ]", "", text.strip().casefold(), flags=re.UNICODE)
    return text.replace(" ", "-")


class Document:
    """Headings, links, and code of one Markdown file, with line numbers."""

    def __init__(self, name, text):
        self.name, self.anchors, self.links, self.inline, self.blocks = name, set(), [], [], []
        counts, fence, block, previous = {}, None, None, ""
        for number, line in enumerate(text.splitlines(), 1):
            opened = FENCE.match(line)
            if fence:
                if opened and opened.group(2)[0] == fence[0] and len(opened.group(2)) >= len(fence) and not opened.group(3) \
                        and not line.strip().strip(fence[0]):
                    fence = None
                else:
                    block["lines"].append((number, line))
                continue
            if opened:
                fence = opened.group(2)
                block = {"language": opened.group(3).casefold(), "lines": []}
                self.blocks.append(block)
                continue
            heading = re.match(r"\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$", line)
            if not heading and previous.strip() and re.match(r"\s{0,3}(=+|-{2,})\s*$", line) and not previous.lstrip().startswith(("-", "*", ">", "|")):
                heading = re.match(r"()(.*)", previous.strip())
            if heading:
                custom = re.search(r"\{#([^}]+)\}\s*$", heading.group(2))
                base = slug(heading.group(2))
                seen = counts.get(base, 0)
                counts[base] = seen + 1
                self.anchors.add(base if not seen else "{}-{}".format(base, seen))
                if custom:
                    self.anchors.add(custom.group(1).casefold())
            self.anchors.update(item.casefold() for item in HTML_ANCHOR.findall(line))
            bare = INLINE.sub(lambda match: " " * len(match.group(0)), line)
            for pattern in (LINK, DEFINITION, HTML_LINK):
                self.links.extend((number, match.group(1).strip("<>")) for match in pattern.finditer(bare))
            self.inline.extend((number, match.group(2).strip()) for match in INLINE.finditer(line))
            previous = line

    def commands(self):
        """(line, text, in_block) for every line that reads as a shell command, and inline code."""
        for block in self.blocks:
            if block["language"] not in SHELL:
                continue
            prompts = any(re.match(r"\s*[$>%]\s+\S", line) for number, line in block["lines"])
            pending = None
            for number, line in block["lines"]:
                text = line.strip()
                if pending:
                    text, number = pending[1] + " " + text, pending[0]
                    pending = None
                elif prompts:
                    prompt = re.match(r"\s*[$>%]\s+(.*)", line)
                    if not prompt:
                        continue
                    text = prompt.group(1).strip()
                if text.endswith("\\"):
                    pending = (number, text[:-1].strip())
                    continue
                if text and not text.startswith("#"):
                    yield number, text, True
        for number, text in self.inline:
            yield number, text, False


def words(command):
    try:
        return shlex.split(command, comments=True, posix=True)
    except ValueError:
        return command.split()


def segments(command):
    """Split `a && b | c; d` into single commands, dropping leading assignments and wrappers."""
    for piece in re.split(r"\s*(?:&&|\|\||;|\|)\s*", command):
        parts = words(piece)
        while parts and (re.fullmatch(r"[A-Za-z_]\w*=.*", parts[0]) or parts[0] in WRAPPERS):
            parts = parts[1:]
        if parts:
            yield parts


class Project:
    def __init__(self, root):
        self.root = root
        self.in_git = any((folder / ".git").exists() for folder in (root, *root.parents))
        self.files = self.listing()
        self.names = set(self.files)
        self.folders = {"/".join(name.split("/")[:depth]) for name in self.files for depth in range(1, name.count("/") + 1)}
        self.cache = {}
        self.targets = self.make_targets()
        self.scripts, self.bins = self.package_scripts()
        self.consoles = self.console_scripts()

    def listing(self):
        try:
            if not self.in_git:
                raise OSError("not a git work tree")
            result = subprocess.run(["git", "-C", str(self.root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                                    capture_output=True, timeout=60)
            if result.returncode == 0:
                names = [item for item in result.stdout.decode("utf-8", "replace").split("\0") if item]
                return sorted(item for item in names if (self.root / item).exists())
        except (OSError, subprocess.SubprocessError):
            pass
        names = []
        for folder, dirs, files in os.walk(str(self.root)):
            dirs[:] = sorted(item for item in dirs if item not in SKIP_DIRS and not (Path(folder) / item).is_symlink())
            names.extend((Path(folder) / item).relative_to(self.root).as_posix() for item in files)
        return sorted(names)

    def text(self, name):
        if name not in self.cache:
            path = self.root / name
            try:
                self.cache[name] = path.read_text(encoding="utf-8", errors="replace") if path.stat().st_size <= MAX_BYTES else ""
            except OSError:
                self.cache[name] = ""
        return self.cache[name]

    def exists(self, relative):
        relative = relative.strip("/")
        return relative in self.names or relative in self.folders or (self.root / relative).exists()

    def make_targets(self):
        found = {}
        for name in self.files:
            if Path(name).name in ("Makefile", "makefile", "GNUmakefile"):
                text = self.text(name)
                targets = set()
                for match in re.finditer(r"^([A-Za-z0-9_./%-]+(?:[ \t]+[A-Za-z0-9_./%-]+)*)[ \t]*:(?!=)", text, re.M):
                    targets.update(match.group(1).split())
                for match in re.finditer(r"^\.PHONY[ \t]*:(.*)$", text, re.M):
                    targets.update(match.group(1).split())
                found[str(Path(name).parent.as_posix())] = (targets, bool(re.search(r"^-?include\b|\$\((eval|foreach)\b", text, re.M)))
        return found

    def package_scripts(self):
        scripts, bins = {}, {}
        for name in self.files:
            if Path(name).name != "package.json":
                continue
            try:
                data = json.loads(self.text(name) or "{}")
            except ValueError:
                continue
            if not isinstance(data, dict):
                continue
            if isinstance(data.get("scripts"), dict):
                scripts[Path(name).parent.as_posix()] = set(data["scripts"])
            entry = data.get("bin")
            if isinstance(entry, str) and isinstance(data.get("name"), str):
                entry = {data["name"].split("/")[-1]: entry}
            for command in (entry if isinstance(entry, dict) else {}):
                bins[command] = Path(name).parent.as_posix()
        return scripts, bins

    def console_scripts(self):
        """Command name -> source folder or file that implements it."""
        found = {}
        for name in self.files:
            base = Path(name).name
            if base not in ("pyproject.toml", "setup.cfg", "setup.py"):
                continue
            text = self.text(name)
            section = re.search(r"^\[(?:project\.scripts|tool\.poetry\.scripts|project\.gui-scripts)\][^\n]*\n([\s\S]*?)(?=^\[|\Z)", text, re.M) \
                if base == "pyproject.toml" else re.search(r"console_scripts['\"]?\s*[=:]\s*([\s\S]*?)(?=^\[|\]\s*[,}]|\Z)", text, re.M)
            for match in re.finditer(r"[\"']?([\w.-]+)[\"']?\s*=\s*[\"']?([\w.]+)(?::[\w.]+)?", section.group(1) if section else ""):
                scope = self.module_scope(match.group(2), Path(name).parent.as_posix())
                if scope:
                    found[match.group(1)] = scope
        for command, folder in self.bins.items():
            found.setdefault(command, "" if folder == "." else folder)
        return found

    def module_scope(self, module, base="."):
        top = module.split(".")[0]
        for prefix in ("", "src/", "lib/"):
            folder = (base + "/" if base != "." else "") + prefix + top
            if folder in self.folders or folder + ".py" in self.names:
                return folder if folder in self.folders else folder + ".py"
        return None

    def module_exists(self, module, base="."):
        scope = self.module_scope(module, base)
        if scope is None:
            return None     # not a module of this project
        if scope.endswith(".py"):
            return module.count(".") == 0
        path = scope.rsplit("/", 1)[0] + "/" if "/" in scope else ""
        path += module.replace(".", "/")
        return path + ".py" in self.names or path + "/__main__.py" in self.names or path + "/__init__.py" in self.names

    def source(self, scope):
        """Concatenated source text of a folder, a file, or ('' = whole project)."""
        key = "source:" + scope
        if key not in self.cache:
            parts, size = [], 0
            for name in self.files:
                if scope and not (name == scope or name.startswith(scope.rstrip("/") + "/")):
                    continue
                if Path(name).suffix.casefold() not in SOURCE or any(part in SKIP_DIRS for part in name.split("/")):
                    continue
                text = self.text(name)
                size += len(text)
                if size > MAX_SOURCE:
                    break
                parts.append(text)
            self.cache[key] = "\n".join(parts)
        return self.cache[key]

    def was_tracked(self, relative):
        """Short commit that removed or renamed this path, from one bounded read of the history."""
        if "removed" not in self.cache:
            removed = self.cache["removed"] = {}
            try:
                result = subprocess.run(["git", "-C", str(self.root), "log", "-n", "2000", "-M", "--diff-filter=DR", "--name-status",
                                         "--relative", "--format=%x01%h", "--", "."], capture_output=True, timeout=30) \
                    if self.in_git else None
            except (OSError, subprocess.SubprocessError):
                result = None
            commit = ""
            for line in result.stdout.decode("utf-8", "replace").splitlines() if result and result.returncode == 0 else []:
                if line.startswith("\x01"):
                    commit = line[1:]
                elif line[:1] in "DR" and "\t" in line:
                    removed.setdefault(line.split("\t")[1], commit)
        return self.cache["removed"].get(relative, "")


def defines_flag(source, flag):
    name = flag.lstrip("-")
    if flag in source and re.search(re.escape(flag) + r"(?![\w-])", source):
        return True
    if re.search(r"\badd_argument\(", source) and not re.search(r"\b(click|typer|fire|docopt)\b", source):
        return False
    return bool(re.search(r"(?<![\w-])" + re.escape(name.replace("-", "_")) + r"(?![\w-])", source)
                or re.search(r"[\"'`]" + re.escape(name) + r"[\"'`]", source)
                or re.search(r"(?<![\w-])" + re.escape(re.sub(r"-(\w)", lambda m: m.group(1).upper(), name)) + r"(?![\w-])", source))


def defines_command(source, name):
    return bool(re.search(r"[\"'`]" + re.escape(name) + r"[\"'`]", source)
                or re.search(r"\b(?:def|function|func|fn)\s+" + re.escape(name.replace("-", "_")) + r"\b", source))


class Checker:
    def __init__(self, project):
        self.project, self.findings, self.review = project, [], []
        self.checked = {"links": 0, "anchors": 0, "paths": 0, "make_targets": 0, "package_scripts": 0, "modules": 0,
                        "subcommands": 0, "flags": 0}
        self.documents = {}

    def add(self, document, line, severity, kind, statement, reason):
        item = {"file": document.name, "line": line, "severity": severity, "kind": kind, "statement": statement[:160], "reason": reason}
        if item not in self.findings:
            self.findings.append(item)

    def document(self, name):
        if name not in self.documents:
            self.documents[name] = Document(name, self.project.text(name))
        return self.documents[name]

    def nearest(self, table, folder):
        """The entry of `table` (keyed by folder) closest above `folder`."""
        parts = [] if folder in ("", ".") else folder.split("/")
        while True:
            key = "/".join(parts) or "."
            if key in table:
                return key, table[key]
            if not parts:
                return None, None
            parts.pop()

    def check(self, name):
        document = self.document(name)
        folder = Path(name).parent.as_posix()
        for line, target in document.links:
            self.check_link(document, folder, line, target)
        for line, text, in_block in document.commands():
            if not in_block and " " not in text:
                self.check_path(document, folder, line, text, text)
                continue
            for parts in segments(text):
                self.check_command(document, folder, line, text, parts, in_block)

    def check_link(self, document, folder, line, target):
        if re.match(r"[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("//") or PLACEHOLDER.search(target.split("#")[0].lstrip("./")):
            return
        path, _, anchor = target.partition("#")
        path = unquote(path.split("?")[0])
        relative = document.name
        if path:
            self.checked["links"] += 1
            relative = os.path.normpath(path.lstrip("/") if path.startswith("/") else os.path.join(folder, path)).replace(os.sep, "/")
            if relative.startswith(".."):
                return
            if not self.project.exists(relative):
                self.add(document, line, "error", "link", target, "no file or folder at {}".format(relative))
                return
        if anchor and Path(relative).suffix.casefold() in DOCS and relative in self.project.names:
            self.checked["anchors"] += 1
            if unquote(anchor).casefold() not in self.document(relative).anchors:
                self.add(document, line, "error", "anchor", target, "no heading or anchor `{}` in {}".format(anchor, relative))

    def check_path(self, document, folder, line, statement, token):
        token = re.sub(r"(:\d+(-\d+)?|#L\d+(-L?\d+)?)$", "", token.strip("\"'`,;:()[]")).rstrip(".")
        if "/" not in token.strip("/") or PLACEHOLDER.search(token) or re.match(r"[a-z][a-z0-9+.-]*://|@|[\w.-]+@[\w.-]+:", token, re.I):
            return
        if not re.fullmatch(r"[\w./@+ -]+", token) or re.fullmatch(r"[\d./-]+", token):
            return
        if re.fullmatch(r"v?\d+(\.\d+)+", token.rstrip("/").rsplit("/", 1)[-1]):
            return      # `name/1.2` is a product and version, not a file
        candidates = [os.path.normpath(os.path.join(base, token)).replace(os.sep, "/") for base in dict.fromkeys(("", folder if folder != "." else ""))]
        candidates = [item for item in candidates if not item.startswith("..")]
        if not candidates or any(part in SKIP_DIRS for part in candidates[0].split("/")):
            return
        if any(self.project.exists(item) for item in candidates):
            self.checked["paths"] += 1
            return
        rooted = [item for item in candidates if item.split("/")[0] in self.project.folders]
        commit = self.project.was_tracked((rooted or candidates)[0])
        if commit:
            self.checked["paths"] += 1
            self.add(document, line, "error", "path", statement, "{} was removed or renamed (commit {})".format((rooted or candidates)[0], commit))
        elif rooted:
            self.checked["paths"] += 1
            self.add(document, line, "error", "path", statement, "{} does not exist, although {}/ does".format(rooted[0], rooted[0].split("/")[0]))

    def check_command(self, document, folder, line, statement, parts, in_block):
        project, name, rest = self.project, parts[0], parts[1:]
        skip = set()
        for index, part in enumerate(rest):
            if part in OUTPUT_OPTIONS and index + 1 < len(rest):
                skip.add(index + 1)
        for index, part in enumerate(parts):
            if index - 1 not in skip and "/" in part and not part.startswith("-") and not (index == 0 and not in_block and len(parts) == 1):
                self.check_path(document, folder, line, statement, part.split("=", 1)[-1] if part.startswith("--") else part)
        if name in ("make", "gmake") and not any(item in rest for item in ("-C", "-f", "--directory", "--file")):
            where, entry = self.nearest(project.targets, folder)
            if entry and not entry[1]:
                for target in rest:
                    if target.startswith("-") or "=" in target or not re.fullmatch(r"[A-Za-z0-9_./-]+", target):
                        continue
                    self.checked["make_targets"] += 1
                    if target not in entry[0] and not any("%" in known for known in entry[0]):
                        self.add(document, line, "error", "make_target", statement,
                                 "no target `{}` in {}".format(target, (where + "/" if where != "." else "") + "Makefile"))
        elif name in ("npm", "yarn", "pnpm", "bun") and rest and project.scripts:
            if any(item in rest for item in ("--prefix", "-w", "--workspace", "--filter", "-C", "--cwd", "-F")):
                return
            plain = [item for item in rest if not item.startswith("-")]
            script = None
            if rest[0] in ("run", "run-script") and len(plain) > 1:
                script = plain[1]
            elif name == "npm" and rest[0] in ("test", "start", "stop", "restart"):
                script = rest[0] if rest[0] == "test" else None
            elif name != "npm" and plain and plain[0] not in PACKAGE_BUILTINS and re.fullmatch(r"[\w:.-]+", plain[0]):
                script = plain[0]
            if script:
                self.checked["package_scripts"] += 1
                where, own = self.nearest(project.scripts, folder)
                if not any(script in known for known in project.scripts.values()) and not (name != "npm" and script in project.bins):
                    self.add(document, line, "error", "package_script", statement,
                             "no script `{}` in {}".format(script, ", ".join(sorted((key + "/" if key != "." else "") + "package.json"
                                                                                 for key in project.scripts))))
        scope, arguments = None, rest
        if re.fullmatch(r"python[\d.]*|py", name) and rest:
            if rest[0] == "-m" and len(rest) > 1:
                exists = project.module_exists(rest[1], ".")
                if exists is not None:
                    self.checked["modules"] += 1
                    if not exists:
                        self.add(document, line, "error", "module", statement, "no module `{}` in this project".format(rest[1]))
                        return
                    scope, arguments = project.module_scope(rest[1]), rest[2:]
            elif rest[0].endswith(".py") and project.exists(rest[0]):
                scope, arguments = rest[0], rest[1:]
        elif name in ("node", "bash", "sh", "ruby", "php", "deno", "tsx", "ts-node") and rest and project.exists(rest[0]) and "/" in rest[0]:
            scope, arguments = rest[0], rest[1:]
        elif name.lstrip("./") in project.names and "/" in name:
            scope, arguments = name.lstrip("./"), rest
        elif name in project.consoles:
            scope = project.consoles[name]
        if scope is None:
            return
        source = project.source(scope)
        if not source:
            return
        first = next((item for item in arguments if not item.startswith("-")), None)
        grouped = re.search(r"add_subparsers|add_parser\(|\.group\(|typer\.Typer|\.command\(|\.subcommand\(|subcommands?\b", source)
        if first and arguments[0] == first and grouped and re.fullmatch(r"[a-z][a-z0-9-]*", first):
            self.checked["subcommands"] += 1
            if not defines_command(source, first):
                self.add(document, line, "error", "subcommand", statement, "`{}` is not a sub-command defined in {}".format(first, scope or "the project"))
                return
        for flag in dict.fromkeys(item.split("=")[0] for item in arguments if re.fullmatch(r"--[A-Za-z][\w-]*(=.*)?", item)):
            if flag in ("--help", "--version"):
                continue
            self.checked["flags"] += 1
            if not defines_flag(source, flag):
                self.add(document, line, "error", "flag", statement, "`{}` is not defined in {}".format(flag, scope or "the project"))

    def removed_names(self, revision):
        """Names a change removed from source files, and where the documentation still uses them."""
        root = str(self.project.root)
        try:
            diff = subprocess.run(["git", "-C", root, "diff", "--unified=0", "--no-color", revision, "--", "."],
                                  capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError("git diff failed: {}".format(error))
        if diff.returncode != 0:
            raise ValueError("git diff failed: {}".format(diff.stderr.decode("utf-8", "replace").strip()[:200]))
        removed, current = {}, None
        for line in diff.stdout.decode("utf-8", "replace").splitlines():
            if line.startswith("--- "):
                current = line[6:] if line.startswith("--- a/") else None
                if current and Path(current).suffix.casefold() in DOCS:
                    current = None
            elif current and line.startswith("-") and not line.startswith("---"):
                for token in re.findall(r"--[A-Za-z][\w-]+|[A-Za-z_][A-Za-z0-9_]{3,}", line[1:]):
                    if token.startswith("--") or "_" in token or re.search(r"[a-z][A-Z]", token) or token.isupper():
                        removed.setdefault(token, current)
        gone = {}
        for token, name in removed.items():
            text = self.project.text(name) if name in self.project.names else ""
            if not re.search(r"(?<![\w-])" + re.escape(token) + r"(?![\w-])", text):
                gone[token] = name
        for name in sorted(self.documents):
            document = self.documents[name]
            spans = list(document.inline) + [(number, line) for block in document.blocks for number, line in block["lines"]]
            for number, text in spans:
                for token in sorted(gone):
                    if re.search(r"(?<![\w-])" + re.escape(token) + r"(?![\w-])", text) and len(self.review) < 200:
                        self.review.append({"file": name, "line": number, "name": token, "removed_from": gone[token]})
        self.review.sort(key=lambda item: (item["file"], item["line"], item["name"]))


def documents(project, paths, include_history):
    chosen = []
    for name in project.files:
        if Path(name).suffix.casefold() not in DOCS or any(part in SKIP_DIRS for part in name.split("/")):
            continue
        if paths and not any(name == path or name.startswith(path.rstrip("/") + "/") for path in paths):
            continue
        if not include_history and not paths and HISTORY.search(name.rsplit(".", 1)[0]):
            continue
        chosen.append(name)
    return chosen


def run(root, paths=(), changed=None, include_history=False):
    project = Project(root)
    checker = Checker(project)
    names = documents(project, [item.strip("/") for item in paths], include_history)
    for name in names:
        checker.check(name)
    if changed:
        checker.removed_names(changed)
    checker.findings.sort(key=lambda item: (item["file"], item["line"], item["kind"]))
    return {"root": str(root), "documents": len(names), "checked": checker.checked, "findings": checker.findings,
            "review": checker.review,
            "not_checked": "counts, defaults, versions, behaviour, prose, external links, and commands of other tools"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="*", help="Markdown files or folders, relative to the root (default: all)")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--changed", metavar="REV", help="also list documentation that mentions names removed since REV")
    parser.add_argument("--include-history", action="store_true", help="also check changelogs and release notes")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not root.is_dir():
        print("not a directory: {}".format(args.root), file=sys.stderr)
        return 2
    try:
        report = run(root, args.paths, args.changed, args.include_history)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2
    errors = [item for item in report["findings"] if item["severity"] == "error"]
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        for item in report["findings"]:
            print("{file}:{line} [{severity}] {kind}: `{statement}` - {reason}".format(**item))
        for item in report["review"]:
            print("{file}:{line} [review] mentions `{name}`, which the change removed from {removed_from}".format(**item))
        checked = ", ".join("{} {}".format(count, name.replace("_", " ")) for name, count in report["checked"].items() if count)
        print("{} documents; checked {}; {} errors, {} to review".format(report["documents"], checked or "nothing", len(errors), len(report["review"])))
        print("not checked: " + report["not_checked"])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
