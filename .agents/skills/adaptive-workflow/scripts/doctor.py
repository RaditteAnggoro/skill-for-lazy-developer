"""Read-only health check for an installed Lazy Developer pack, in any project.

Each line is `OK`, `WARN`, or `FAIL` with a check id; every WARN and FAIL names its cause and a
fix. Nothing is written, installed, or sent. Exit status is 1 only when a check fails.
Usage:
  python3 doctor.py [--project DIR] [--host claude|codex] [--json]
On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PACK = HERE.parents[1]  # the skills folder this copy runs from
ANCHOR = "adaptive-workflow"
SOURCE_SUFFIXES = {".md", ".json", ".py", ".yaml", ".sql"}


def digest(folder):
    """Content hash of one skill folder, ignoring caches and line endings."""
    total = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix in SOURCE_SUFFIXES):
        if "__pycache__" not in path.parts:
            total.update(path.relative_to(folder).as_posix().encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return total.hexdigest()


def homes(env):
    home = Path(env.get("HOME") or env.get("USERPROFILE") or Path.home())
    return {"home": home, "claude": Path(env.get("CLAUDE_CONFIG_DIR") or home / ".claude"),
            "codex": Path(env.get("CODEX_HOME") or home / ".codex")}


def copies(host, project, env):
    """Installed skill folders a host can load, as (scope, folder holding the skills)."""
    base = homes(env)
    places = [("project", project / ".claude/skills"), ("user", base["claude"] / "skills")] if host == "claude" else [
        ("project", project / ".agents/skills"), ("user", base["codex"] / "skills"), ("user", base["home"] / ".agents/skills")]
    found = [(scope, folder) for scope, folder in places if (folder / ANCHOR / "SKILL.md").is_file()]
    for folder in plugin_copies(base[host], host):
        found.append(("plugin", folder))
    unique, seen = [], set()
    for scope, folder in found:
        if folder.resolve() not in seen:
            seen.add(folder.resolve())
            unique.append((scope, folder))
    return unique


def plugin_copies(home, host):
    """Plugin installs a host loads: Claude Code's install record, or Codex's enabled plugins."""
    if host == "claude":
        try:
            data = json.loads((home / "plugins/installed_plugins.json").read_text(encoding="utf-8"))
            paths = [Path(item["installPath"]) for items in data["plugins"].values() for item in items]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            paths = []
    else:
        try:
            config = (home / "config.toml").read_text(encoding="utf-8")
        except OSError:
            config = ""
        enabled = re.findall(r'(?m)^\[plugins\."skill-for-lazy-developer@([^"]+)"\]\s*\n(?:(?!\[).*\n)*?enabled\s*=\s*true', config)
        paths = [p for market in enabled for p in (home / "plugins/cache" / market / "skill-for-lazy-developer").glob("*")]
    return [p / ".agents/skills" for p in paths if (p / ".agents/skills" / ANCHOR / "SKILL.md").is_file()]


def check_runtime(add):
    version = "{}.{}".format(*sys.version_info[:2])
    if sys.version_info >= (3, 9):
        add("OK", "python", "Python " + version)
    else:
        add("FAIL", "python", "Python {} is older than 3.9".format(version), "run the scripts with Python 3.9 or newer")
    try:
        db = sqlite3.connect(":memory:")
        db.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        db.close()
        add("OK", "search-engine", "SQLite FTS5 available for project_search.py")
    except sqlite3.Error:
        add("WARN", "search-engine", "this Python's SQLite lacks FTS5", "use text search, or a Python build with FTS5")
    if not shutil.which("git"):
        add("WARN", "git", "git is not on PATH", "install Git so search can honor ignore rules")


def check_install(add, host, project, env, reference):
    found = copies(host, project, env)
    if not found:
        if homes(env)[host].is_dir():
            add("WARN", host + "-install", "no Lazy Developer skills found for this host",
                "install the plugin or copy the skills; see the repository README")
        return
    for scope, folder in found:
        missing = [name for name in reference if not (folder / name / "SKILL.md").is_file()]
        changed = [name for name in reference if name not in missing and digest(folder / name) != reference[name]]
        where = "{} copy {}".format(scope, folder)
        if missing:
            add("FAIL", host + "-install", "{} lacks {}".format(where, ", ".join(missing)), "reinstall the full pack")
        if changed:
            add("WARN", host + "-install", "{} differs from {} in {}".format(where, PACK, ", ".join(changed)),
                "update the older copy from the repository")
        if not missing and not changed:
            add("OK", host + "-install", where)
    user_level = [scope for scope, _ in found if scope != "project"]
    if len(user_level) > 1:
        add("WARN", host + "-duplicates", "{} user-wide copies load every skill more than once".format(len(user_level)),
            "keep either the plugin or the copied skills, not both")


def check_tiers(add, host, project, env):
    """Tier agents must exist at project, user, or plugin level and match the policy."""
    try:
        policy = json.loads((HERE.parent / "references/model-tiers.json").read_text(encoding="utf-8"))
        data = policy["hosts"][host]
    except (OSError, ValueError, KeyError):
        add("FAIL", host + "-tiers", "model-tiers.json is missing or unreadable", "reinstall the full pack")
        return
    suffix = ".md" if host == "claude" else ".toml"
    folders = [project / ("." + host) / "agents", homes(env)[host] / "agents"]
    if host == "claude":
        folders += [folder.parents[1] / ".claude/agents" for folder in plugin_copies(homes(env)[host], host)]
    missing, wrong = [], []
    for tier in policy["tiers"]:
        path = next((f / ("ld-tier-" + tier + suffix) for f in folders if (f / ("ld-tier-" + tier + suffix)).is_file()), None)
        if path is None:
            missing.append(tier)
            continue
        text = path.read_text(encoding="utf-8")
        pattern = r"(?m)^model: *(\S+)[\s\S]*?^effort: *(\S+)" if host == "claude" else \
            r'(?m)^model = "([^"]+)"[\s\S]*?^model_reasoning_effort = "([^"]+)"'
        pinned = re.search(pattern, text)
        model = data["families"][tier][0] if host == "claude" else data["pinned_models"][tier]
        if not pinned or pinned.groups() != (model, data["efforts"][tier]):
            wrong.append(tier)
    if missing:
        add("WARN", host + "-tiers", "no ld-tier agent for " + ", ".join(missing) + "; delegations inherit the session model",
            "copy .{0}/agents/ld-tier-*{1} from the repository to {2}".format(host, suffix, folders[1]))
    if wrong:
        add("WARN", host + "-tiers", "agent model or effort differs from the policy for " + ", ".join(wrong),
            "copy the current ld-tier agents from the repository")
    if not missing and not wrong:
        add("OK", host + "-tiers", "{} tier agents match the policy".format(len(policy["tiers"])))


def check_project(add, project):
    instructions = [name for name in ("AGENTS.md", "CLAUDE.md") if (project / name).is_file()]
    add("OK", "project", "{}; instructions: {}".format(project, ", ".join(instructions) or "none (optional)"))
    try:
        tracked = subprocess.run(["git", "-C", str(project), "ls-files", "--", ".agents/artifacts"],
                                 capture_output=True, text=True, timeout=15, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return
    if tracked:
        add("WARN", "artifacts", "local handoff files under .agents/artifacts are tracked by Git",
            "add .agents/artifacts/ to .gitignore and untrack them after review")


def diagnose(project, hosts=("claude", "codex"), env=None):
    env = os.environ if env is None else env
    project = Path(project).resolve()
    rows = []

    def add(status, check, detail, fix=None):
        rows.append({"status": status, "check": check, "detail": detail, "fix": fix})

    check_runtime(add)
    check_project(add, project)
    reference = {p.parent.name: digest(p.parent) for p in sorted(PACK.glob("*/SKILL.md"))
                 if p.parent.name == ANCHOR or (p.parent / "agents/openai.yaml").is_file()}
    for host in hosts:
        check_install(add, host, project, env, reference)
        if copies(host, project, env):
            check_tiers(add, host, project, env)
    return rows


def main(argv=None, env=None):
    parser = argparse.ArgumentParser(description="Check an installed Lazy Developer pack without changing anything")
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--host", choices=["claude", "codex"])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.project.is_dir():
        parser.error("--project must be a directory")
    rows = diagnose(args.project, (args.host,) if args.host else ("claude", "codex"), env)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print("{status:<4} {check}: {detail}".format(**row) + (". Fix: " + row["fix"] if row["fix"] else ""))
    return 1 if any(row["status"] == "FAIL" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
