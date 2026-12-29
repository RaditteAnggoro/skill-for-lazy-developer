#!/usr/bin/env python3
"""Install, check, and remove the companion tools that give the skills their full quality.

  python3 companions.py                 what is ready, what is missing, and what that costs you
  python3 companions.py install         install what is missing, then start each tool to prove it works
  python3 companions.py remove          undo only what `install` added

Options: --host claude|codex  --pack realistic-3d  --skip NAME  --have NAME  --dry-run  --json

`install` adds servers with the host's own command and programs with uv, npm, Homebrew, or winget.
It never uses administrator rights, never stores a password or token, never changes a server you
configured yourself, and never approves a tool for you. On Windows, use `py -3` if `python3` is
unavailable.

Exit code: 0 done (status always returns 0), 1 something is still missing, 2 no host was found.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import queue
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
HOSTS = {"claude": "Claude Code", "codex": "Codex"}
START_SECONDS = 180  # the first start downloads the server
STOP_SECONDS = 5
INSTALL_SECONDS = 900
CHROME = {
    "darwin": ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"],
    "linux": ["/opt/google/chrome/chrome"],
    "win32": ["{PROGRAMFILES}/Google/Chrome/Application/chrome.exe", "{PROGRAMFILES(X86)}/Google/Chrome/Application/chrome.exe",
              "{LOCALAPPDATA}/Google/Chrome/Application/chrome.exe"],
}


def read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def catalogue(pack="core"):
    """Companions of the core pack, plus those of one extra pack. Server commands live in mcp.json only."""
    servers = read_json(HERE / "mcp.json").get("mcpServers", {})
    items = []
    for item in read_json(HERE / "companions.json").get("companions", []):
        if "core" in item["packs"] or pack in item["packs"]:
            server = servers.get(item["id"])
            items.append(dict(item, server=[server["command"]] + server["args"] if server else None))
    return items


# ---- what this machine has ----

class Machine:
    """Read-only view of the programs and host configuration on this computer."""

    def __init__(self, env=None, project=None, platform=None):
        self.env = dict(os.environ if env is None else env)
        self.project = Path(project or Path.cwd()).resolve()
        self.platform = platform or sys.platform
        self.home = Path(self.env.get("HOME") or self.env.get("USERPROFILE") or Path.home())
        self.claude = Path(self.env.get("CLAUDE_CONFIG_DIR") or self.home / ".claude")
        self.codex = Path(self.env.get("CODEX_HOME") or self.home / ".codex")
        self._node = None

    def which(self, name):
        return shutil.which(name, path=self.env.get("PATH", ""))

    def hosts(self):
        return [host for host in HOSTS if self.which(host) or getattr(self, host).is_dir()]

    def run(self, command, seconds=60):
        """(succeeded, last lines of output). The program is looked up first, so Windows finds .cmd files."""
        program = self.which(command[0])
        if not program:
            return False, "{} is not installed".format(command[0])
        try:
            done = subprocess.run([program] + command[1:], env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=seconds, check=False)
        except subprocess.TimeoutExpired:
            return False, "no result after {} seconds".format(seconds)
        except OSError as error:
            return False, str(error)
        lines = [line.strip() for line in done.stdout.decode("utf-8", "replace").splitlines() if line.strip()]
        cause = next((line for line in lines if done.returncode and re.search(r"\berror\b", line, re.I)), None)
        return done.returncode == 0, (cause or " ".join(lines[-3:]))[:300]

    def node(self):
        if self._node is None:
            found = re.search(r"v(\d+)\.(\d+)", self.run(["node", "--version"], 20)[1])
            self._node = (int(found.group(1)), int(found.group(2))) if found else ()
        return self._node

    def chrome(self):
        places = CHROME.get("linux" if self.platform.startswith("linux") else self.platform, [])
        names = {key.upper(): value for key, value in self.env.items()}
        for place in places:
            place = re.sub(r"\{([^}]+)\}", lambda found: names.get(found.group(1), "?"), place)
            if Path(place).is_file():
                return True
        return any(self.which(name) for name in ("google-chrome", "google-chrome-stable"))

    def lacks(self, item):
        """The first missing prerequisite in plain words, or None."""
        needs = item.get("needs", {})
        if "node" in needs:
            versions = [tuple(int(part) for part in text.split(".")) for text in needs["node"]]
            have = self.node()
            fits = have and (have[0] > versions[-1][0] or any(have[0] == want[0] and have[1] >= want[1] for want in versions))
            if not fits:
                return "needs Node.js {} or newer from https://nodejs.org/ ({})".format(
                    needs["node"][-1] if have and have[0] > versions[0][0] else needs["node"][0],
                    "found {}.{}".format(*have) if have else "not found")
        if "command" in needs and not self.which(needs["command"]):
            return "needs {}".format("uv from https://docs.astral.sh/uv/" if needs["command"] == "uvx" else needs["command"])
        if needs.get("chrome") and not self.chrome():
            return "needs Google Chrome from https://www.google.com/chrome/"
        return None

    def program(self, item):
        return self.which(item["executable"]) or next((path for path in item.get("app_paths", []) if Path(path).is_file()), None)

    # ---- configured servers ----

    def servers(self, host):
        """Servers a host knows: name, where it is configured, whether it is on, and its definition as text.

        `same` is what the host compares before it starts a second copy: Claude Code the command, Codex the name.
        Connectors and plugins that the Claude desktop app manages itself are not listed in these files.
        """
        found = self._claude_servers() if host == "claude" else self._codex_servers()
        for server in found:
            program = re.search(r"""(?m)^\s*command\s*=\s*["']([^"']+)["']|"command": "([^"]+)\"""", server["text"])
            program = next(filter(None, program.groups()), "") if program else ""
            server["gone"] = program if Path(program).is_absolute() and not Path(program).exists() else None
        return found

    def _claude_servers(self):
        base = Path(self.env["CLAUDE_CONFIG_DIR"]) if self.env.get("CLAUDE_CONFIG_DIR") else self.home
        config = read_json(base / ".claude.json")
        project = config.get("projects", {}).get(str(self.project), {})
        off = set(project.get("disabledMcpServers") or [])
        found = []

        def add(servers, origin, prefix=""):
            for name, server in (servers or {}).items():
                found.append({"name": name, "origin": origin, "on": prefix + name not in off, "text": json.dumps(server),
                              "same": json.dumps([server.get("command"), server.get("args"), server.get("url")])})

        add(config.get("mcpServers"), "user")
        add(project.get("mcpServers"), "this project")
        add(read_json(self.project / ".mcp.json").get("mcpServers"), "this project")
        enabled = read_json(self.claude / "settings.json").get("enabledPlugins", {})
        for plugin, installs in read_json(self.claude / "plugins/installed_plugins.json").get("plugins", {}).items():
            if enabled.get(plugin) is False or not installs:
                continue
            root = Path(installs[0].get("installPath", ""))
            servers = dict(read_json(root / ".mcp.json").get("mcpServers", {}))
            servers.update(self._manifest_servers(root, ".claude-plugin/plugin.json"))
            add(servers, "plugin", "plugin:{}:".format(plugin.split("@")[0]))
        return found

    def _codex_servers(self):
        found = []
        for path, origin in ((self.codex / "config.toml", "user"), (self.project / ".codex/config.toml", "this project")):
            tables = toml_tables(path)
            for name, body in tables:
                keys = table_keys(name)
                if keys[0] == "mcp_servers" and len(keys) == 2:
                    found.append({"name": keys[1], "origin": origin, "on": not is_off(body), "text": body, "same": keys[1]})
            for name, body in tables:
                keys = table_keys(name)
                if keys[0] != "plugins" or len(keys) != 2 or not re.search(r"(?m)^\s*enabled\s*=\s*true", body):
                    continue
                plugin, _, market = keys[1].partition("@")
                off = {table_keys(other)[3] for other, text in tables
                       if table_keys(other)[:3] == ["plugins", keys[1], "mcp_servers"] and len(table_keys(other)) == 4 and is_off(text)}
                for root in sorted((self.codex / "plugins/cache" / market / plugin).glob("*"))[-1:]:
                    for server, definition in self._manifest_servers(root, ".codex-plugin/plugin.json").items():
                        found.append({"name": server, "origin": "plugin", "on": server not in off,
                                      "text": json.dumps(definition), "same": server})
        return found

    @staticmethod
    def _manifest_servers(root, manifest):
        servers = {}
        value = read_json(root / manifest).get("mcpServers")
        for part in value if isinstance(value, list) else [value]:
            if isinstance(part, str):
                part = read_json(root / part)
                part = part.get("mcpServers", part)
            servers.update(part or {})
        return servers


def toml_tables(path):
    """(name, body) of each table. Enough for server and plugin tables, and works before Python 3.11."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    parts = re.split(r"(?m)^[ \t]*\[([^\[\]\n]+)\][ \t]*(?:#.*)?$", text)
    return list(zip(parts[1::2], parts[2::2]))


def table_keys(name):
    return [quoted or bare for quoted, bare in re.findall(r'"([^"]*)"|([^\s."]+)', name)] or [""]


def is_off(body):
    return bool(re.search(r"(?m)^\s*enabled\s*=\s*false", body))


# ---- status ----

def matches(item, server):
    """The same package or address, or an entry of yours with the same name, such as a local build."""
    return server["name"] == item["id"] or any(text in server["text"] for text in item.get("match", []))


def reviewed(item, server):
    """The entry runs the exact command of this catalogue."""
    return bool(item["server"]) and all(part in server["text"] for part in item["server"])


def unpinned(item, server):
    names = [text for text in item.get("match", []) if text in server["text"] and ".com" not in text]
    return bool(names) and not any(re.search(re.escape(name) + r"(@|==)v?\d", server["text"]) for name in names)


def inspect(item, machine, hosts):
    """One row: READY, MISSING, OFF, or BLOCKED; FOUND or YOURS for tools that only the user can set up."""
    row = {"id": item["id"], "title": item["title"], "kind": item["kind"], "setup": item["setup"], "gives": item["gives"],
           "loss": item["loss"], "where": {}, "notes": [], "missing_on": [], "fix": None, "reviewed": False}
    gone = []
    if item["kind"] == "mcp":
        for host in hosts:
            known = [server for server in machine.servers(host) if matches(item, server)]
            active = [server for server in known if server["on"]]
            if active:
                row["where"][host] = active[0]["origin"]
                row["reviewed"] = row["reviewed"] or reviewed(item, active[0])
                if active[0]["gone"]:
                    gone.append("your entry in {} starts {}, which no longer exists; remove it with `{}` and run install again".format(
                        HOSTS[host], active[0]["gone"], " ".join(remove_command(host, active[0]["name"]))))
                if unpinned(item, active[0]):
                    row["notes"].append("{}: your own entry runs whatever version is newest at every start".format(HOSTS[host]))
                if len({server["same"] for server in active}) > 1:
                    row["notes"].append("{}: more than one copy runs ({}); keep one".format(
                        HOSTS[host], ", ".join("{} from {}".format(server["name"], server["origin"]) for server in active)))
            elif known:
                row["where"][host] = "off"
            else:
                row["missing_on"].append(host)
    if item["setup"] == "yours":
        found = row["where"] or ("executable" in item and machine.program(item))
        row["status"] = "FOUND" if found else "YOURS"
        row["fix"] = None if found else item["action"]
        if found:
            row["notes"].append("sign-in and settings were not checked")
        return row
    if item["kind"] == "built-in":
        row["status"] = "READY" if has_search() else "BLOCKED"
        row["fix"] = None if row["status"] == "READY" else item["manual"]
        return row
    if item["kind"] == "program":
        row["status"] = "READY" if machine.program(item) else "MISSING"
        return row
    lacks = machine.lacks(item)
    if lacks:
        row["status"], row["fix"] = "BLOCKED", lacks
    elif gone:
        row["status"], row["fix"] = "BLOCKED", "; ".join(gone)
    elif row["missing_on"]:
        row["status"] = "MISSING"
    elif "off" in row["where"].values():
        off = [HOSTS[host] for host, origin in row["where"].items() if origin == "off"]
        row["status"], row["fix"] = "OFF", "you switched it off in {}; switch it on there to use it".format(" and ".join(off))
    else:
        row["status"] = "READY"
    return row


def has_search():
    try:
        db = sqlite3.connect(":memory:")
        db.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        db.close()
        return True
    except sqlite3.Error:
        return False


def survey(items, machine, hosts, skip=(), have=()):
    rows = [inspect(item, machine, hosts) for item in items]
    for row in rows:
        if row["id"] in have and row["status"] == "MISSING":
            row["status"], row["missing_on"] = "READY", []
            row["notes"].append("you reported it as available; this command cannot see it")
        if row["id"] in skip and row["status"] == "MISSING":
            row["status"] = "SKIPPED"  # left out on purpose, and still a loss
    automatic = [row for row in rows if row["setup"] == "automatic"]
    ready = [row for row in automatic if row["status"] == "READY"]
    return {"quality": "full" if len(ready) == len(automatic) else "reduced", "ready": len(ready), "automatic": len(automatic),
            "hosts": hosts, "companions": rows}


def render(report, command):
    rows = [row for row in report["companions"] if row["setup"] == "automatic"]
    yours = [row for row in report["companions"] if row["setup"] == "yours"]
    lines = ["Quality level: {} ({} of {} companions ready)".format(report["quality"].upper(), report["ready"], report["automatic"]), ""]
    for row in rows:
        where = ", ".join("{}: {}".format(HOSTS[host], origin) for host, origin in row["where"].items())
        lines.append("{:<8} {:<16} {}{}".format(row["status"], row["id"], row["gives"], " ({})".format(where) if where else ""))
        if row["status"] != "READY":
            lines.append("         You lose: " + row["loss"])
            if row["missing_on"] and row["status"] == "MISSING":
                lines.append("         Not set up in: " + ", ".join(HOSTS[host] for host in row["missing_on"]))
        if row["fix"]:
            lines.append("         Fix: " + row["fix"])
        lines += ["         Note: " + note for note in row["notes"]]
    lines += ["", "Only you can set these up:"]
    for row in yours:
        lines.append("{:<8} {:<16} {}".format(row["status"], row["id"], row["gives"]))
        if row["fix"]:
            lines += ["         You lose: " + row["loss"], "         " + row["fix"]]
        lines += ["         Note: " + note for note in row["notes"]]
    if any(row["status"] == "MISSING" for row in rows):
        lines += ["", "Install what is missing: " + command]
    if any(row["status"] == "MISSING" and "claude" in row["missing_on"] for row in rows):
        lines.append("Connectors and plugins managed by the Claude desktop app are not visible here. If your session already has"
                     " the same tools, add --have NAME.")
    lines += ["", "The level counts available tools. It is not a measured score. `install` also starts each tool once."]
    return "\n".join(lines)


# ---- install and remove ----

def add_command(host, name, server):
    scope = ["--scope", "user"] if host == "claude" else []
    return [host, "mcp", "add"] + scope + [name, "--"] + server


def remove_command(host, name):
    return [host, "mcp", "remove"] + (["--scope", "user"] if host == "claude" else []) + [name]


def installer(item, machine):
    """The first listed way to install a program that works on this computer."""
    return next((way for way in item["install"] if machine.which(way["with"])
                 and not (way["with"] == "npm" and machine.lacks(item))), None)


def plan(items, report, machine):
    """Steps for everything missing: a command to run, or what you have to do yourself."""
    steps = []
    for item, row in zip(items, report["companions"]):
        if row["setup"] != "automatic" or row["status"] != "MISSING":
            continue
        if item["kind"] == "mcp":
            for host in row["missing_on"]:
                manual = None if machine.which(host) else "the `{}` command is not on PATH; run this where it is".format(host)
                steps.append({"id": item["id"], "host": host, "with": host, "manual": manual,
                              "command": add_command(host, item["id"], item["server"])})
            continue
        chosen = installer(item, machine)
        steps.append({"id": item["id"], "host": None, "with": chosen["with"] if chosen else None,
                      "command": chosen["run"] if chosen else None, "manual": None if chosen else item["manual"]})
    return steps


def state_file(machine):
    env = machine.env
    if env.get("LAZY_DEV_CACHE_DIR"):
        folder = Path(env["LAZY_DEV_CACHE_DIR"])
    elif machine.platform.startswith("win"):
        folder = Path(env.get("LOCALAPPDATA") or machine.home / "AppData/Local") / "lazy-developer"
    else:
        folder = Path(env.get("XDG_CACHE_HOME") or machine.home / ".cache") / "lazy-developer"
    return folder / "companions.json"


def write_state(machine, added):
    path = state_file(machine)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"added": added}, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def undo_command(entry, items):
    """The command that reverses one recorded step. It comes from the catalogue, never from the record."""
    item = next((item for item in items if item["id"] == entry.get("id")), None)
    if item is None:
        return None
    if entry.get("host") in HOSTS:
        return remove_command(entry["host"], item["id"])
    return next((way["undo"] for way in item.get("install", []) if way["with"] == entry.get("with")), None)


def try_server(command, machine, seconds=START_SECONDS):
    """Start a server in an empty folder, ask for its tools, and stop it. Returns (works, detail)."""
    program = machine.which(command[0])
    if not program:
        return False, "{} is not installed".format(command[0])
    folder = tempfile.mkdtemp(prefix="lazy-companion-")
    answers, errors, end = queue.Queue(), [], time.monotonic() + seconds
    try:
        process = subprocess.Popen([program] + command[1:], cwd=folder, env=machine.env, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=os.name == "posix")
    except OSError as error:
        shutil.rmtree(folder, ignore_errors=True)
        return False, str(error)
    readers = [threading.Thread(target=lambda: [answers.put(line) for line in process.stdout] + [answers.put(None)], daemon=True),
               threading.Thread(target=lambda: [errors.append(line) for line in process.stderr], daemon=True)]
    for reader in readers:
        reader.start()

    def send(message):
        process.stdin.write(json.dumps(dict(message, jsonrpc="2.0")).encode("utf-8") + b"\n")
        process.stdin.flush()

    def ask(number, method, params):
        send({"id": number, "method": method, "params": params})
        while True:
            line = answers.get(timeout=max(0.1, end - time.monotonic()))
            if line is None:
                raise OSError("it stopped before answering")
            try:
                message = json.loads(line.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(message, dict) and message.get("id") == number:
                if "result" not in message:
                    raise OSError(str(message.get("error"))[:200])
                return message["result"]

    try:
        ask(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "lazy-developer-companions", "version": "1"}})
        send({"method": "notifications/initialized"})
        tools = ask(2, "tools/list", {}).get("tools", [])
        return bool(tools), "{} tools".format(len(tools))
    except queue.Empty:
        return False, "no answer after {} seconds".format(seconds)
    except OSError as error:
        last = b"".join(errors).decode("utf-8", "replace").strip().splitlines()[-1:]
        return False, " ".join([str(error)] + last)[:300]
    finally:
        stop(process)
        for reader, stream in zip(readers, (process.stdout, process.stderr)):
            reader.join(STOP_SECONDS)
            if not reader.is_alive():
                stream.close()
        shutil.rmtree(folder, ignore_errors=True)


def try_program(item, machine):
    """Run a program once, on a small sample when the catalogue has one. Returns (works, detail)."""
    folder = Path(tempfile.mkdtemp(prefix="lazy-companion-"))
    try:
        (folder / "sample.txt").write_bytes(item.get("sample", "").encode("utf-8"))
        words = [word.replace("{input}", str(folder / "sample.txt")).replace("{output}", str(folder / "result")) for word in item["proof"]]
        works, detail = machine.run([machine.program(item)] + words, 120)
        return works, "runs" if works else detail
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def prove(item, machine):
    return try_server(item["server"], machine) if item["server"] else try_program(item, machine)


def stop(process):
    """Close the input, which ends a well-behaved server, then end whatever is left of its process group."""
    try:
        process.stdin.close()
        process.wait(STOP_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGTERM)
        elif process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    except OSError:
        pass
    try:
        process.wait(STOP_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def install(items, machine, hosts, skip, have, dry_run, say):
    report = survey(items, machine, hosts, skip, have)
    steps = plan(items, report, machine)
    details = {item["id"]: item for item in items}
    if steps:
        say("Plan:")
    for step in steps:
        item = details[step["id"]]
        say("  {}{}: {}".format(step["id"], " for " + HOSTS[step["host"]] if step["host"] else "",
                                " ".join(step["command"]) if step["command"] and not step["manual"] else "yours: " + step["manual"]))
        if step["manual"] and step["command"]:
            say("      " + " ".join(step["command"]))
        say("      License {}. Leaves this machine: {}".format(item["license"], item["leaves_machine"]))
    if dry_run:
        say("Nothing was changed." if steps else "Nothing is missing that this command can install.")
        return report, []
    results, added = [], read_json(state_file(machine)).get("added", [])
    for step in steps:
        if step["manual"]:
            results.append(dict(step, ok=False, detail=step["manual"]))
            continue
        say("Installing {}{} ...".format(step["id"], " for " + HOSTS[step["host"]] if step["host"] else ""))
        ok, detail = machine.run(step["command"], INSTALL_SECONDS)
        if ok:
            added.append({key: step[key] for key in ("id", "host", "with")})
            write_state(machine, added)
            if step["host"] is None and not machine.program(details[step["id"]]):
                ok, detail = False, "installed, but `{}` is not on PATH; open a new terminal and check again".format(
                    details[step["id"]]["executable"])
        results.append(dict(step, ok=ok, detail=detail))
        if not ok:
            say("  FAILED: " + detail)
    report = survey(items, machine, hosts, skip, have)
    present = [(item, row) for item, row in zip(items, report["companions"])
               if row["status"] == "READY" and (row["reviewed"] or item["kind"] == "program")]
    if present:
        say("Starting each tool once (the first start of a server downloads it) ...")
        with ThreadPoolExecutor(len(present)) as pool:
            for (item, row), (works, detail) in zip(present, pool.map(lambda pair: prove(pair[0], machine), present)):
                results.append({"id": item["id"], "host": None, "command": item["server"], "ok": works, "detail": detail})
                say("  {:<7} {}: {}".format("WORKS" if works else "FAILED", item["id"], detail))
                if not works:
                    again = installer(item, machine) if item["kind"] == "program" else None
                    row["status"], row["fix"] = "BLOCKED", "it did not start: {}{}".format(
                        detail, ". Reinstall it: " + " ".join(again["run"]) if again else "")
        automatic = [row for row in report["companions"] if row["setup"] == "automatic"]
        report["ready"] = sum(row["status"] == "READY" for row in automatic)
        report["quality"] = "full" if report["ready"] == report["automatic"] else "reduced"
    return report, results


def remove(items, machine, dry_run, say):
    """Undo recorded steps, newest first. A step that fails stays recorded."""
    added = read_json(state_file(machine)).get("added", [])
    if not added:
        say("Nothing is recorded as installed by this command. Your own servers and programs are left alone.")
        return True
    kept = []
    for entry in reversed(added):
        command = undo_command(entry, items)
        if command is None:
            say("  skipped an unknown record: {}".format(entry.get("id")))
            continue
        say("  " + " ".join(command))
        if dry_run:
            continue
        ok, detail = machine.run(command, INSTALL_SECONDS)
        if not ok:
            kept.insert(0, entry)
            say("  FAILED: " + detail)
    if dry_run:
        say("Nothing was changed.")
    else:
        write_state(machine, kept)
    return not kept


def main(argv=None, env=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("action", nargs="?", choices=["status", "install", "remove"], default="status")
    parser.add_argument("--host", choices=sorted(HOSTS), help="only this host (default: every host found)")
    parser.add_argument("--pack", choices=["core", "realistic-3d"], default="core", help="also cover the tools of this extra pack")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="project whose own server settings count (default: current folder)")
    parser.add_argument("--skip", action="append", default=[], metavar="NAME", help="do not install this companion; repeat for more")
    parser.add_argument("--have", action="append", default=[], metavar="NAME",
                        help="your session already has this companion from elsewhere, such as a connector; repeat for more")
    parser.add_argument("--dry-run", action="store_true", help="show the plan and change nothing")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    machine = Machine(env, args.project)
    items = catalogue(args.pack)
    unknown = sorted(set(args.skip + args.have) - {item["id"] for item in items})
    if unknown:
        parser.error("unknown companion: {}. Known: {}".format(", ".join(unknown), ", ".join(item["id"] for item in items)))
    hosts = [args.host] if args.host else machine.hosts()
    say = (lambda text: print(text, file=sys.stderr)) if args.json else print
    if args.action == "remove":
        return 0 if remove(catalogue("realistic-3d"), machine, args.dry_run, say) else 1
    if not hosts:
        print("Neither Claude Code nor Codex was found. Install one of them first, or name it with --host.", file=sys.stderr)
        return 2
    results = []
    if args.action == "install":
        report, results = install(items, machine, hosts, args.skip, args.have, args.dry_run, say)
        say("")
    else:
        report = survey(items, machine, hosts, args.skip, args.have)
    if args.json:
        print(json.dumps(dict(report, steps=results), indent=2))
    else:
        extra = " --pack " + args.pack if args.pack != "core" else ""
        print(render(report, "python3 {} install{}".format(Path(__file__).resolve(), extra)))
        if args.action == "install" and not args.dry_run:
            print("Open a new session so that the host loads what was added.")
    open_rows = [row for row in report["companions"] if row["setup"] == "automatic" and row["status"] not in ("READY", "SKIPPED")]
    return 1 if open_rows and args.action == "install" and not args.dry_run else 0


if __name__ == "__main__":
    sys.exit(main())
