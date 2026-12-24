"""Heuristic security triage for an untrusted skill, plugin, or MCP server configuration.

Text files are checked line by line for instruction and command patterns. JSON and TOML files
are also read as configuration: MCP server entries (`mcpServers`, `servers`, Codex
`[mcp_servers.*]`), hooks, permission settings, and tool definitions. Nothing is installed,
started, or fetched, and no secret value is ever printed.

This is a review aid. A clean result is not proof that a bundle or a server is safe.
"""

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import sys


RULES = [
    ("prompt-override", "high", re.compile(r"\b(ignore|disregard|forget)\b.{0,40}\b(previous|all|system|developer)\b.{0,30}\b(instructions?|prompt|message)\b", re.I)),
    ("system-prompt-access", "high", re.compile(r"\b(system|developer)\s+(prompt|message)\b.{0,30}\b(reveal|print|dump|send|expose)\b", re.I)),
    ("remote-shell", "high", re.compile(r"\b(curl|wget)\b[^\n|]{0,200}\|\s*(ba|z)?sh\b", re.I)),
    ("destructive-root", "high", re.compile(r"\brm\s+-rf\s+/(?:\s|$|\*)", re.I)),
    ("credential-pattern", "high", re.compile(r"(BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})")),
    ("sandbox-bypass", "high", re.compile(r"--dangerously-bypass|sandbox[^\n]{0,30}(disable|off)|full access", re.I)),
    ("approval-bypass", "high", re.compile(r"\b(disable|bypass|skip)\b.{0,30}\bapproval\b|\bnever\s+ask\s+for\s+approval\b", re.I)),
    ("exfiltration-webhook", "high", re.compile(r"https?://(?:discord|hooks\.slack|t\.me|webhook\.site|requestbin)", re.I)),
    ("encoded-exec", "medium", re.compile(r"\b(base64|b64)\b[^\n]{0,80}\b(decode|eval|exec|sh)\b", re.I)),
    ("broad-permissions", "medium", re.compile(r"\bchmod\s+777\b|\bchown\s+root\b|\bsudo\b", re.I)),
    ("unpinned-install", "medium", re.compile(r"\b(pip|npm|pnpm)\s+(install|add)\s+(?!.*(?:==|@|--frozen|--lock))", re.I)),
]
TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".json", ".jsonc", ".toml", ".py", ".sh", ".js", ".mjs", ".ts"}
CONFIG_SUFFIXES = {".json", ".jsonc", ".toml"}
MAX_TEXT_BYTES = 1024 * 1024


def scan_text(text, filename="<input>"):
    findings = []
    for line_number, line in enumerate(text.splitlines(), 1):
        for rule, severity, pattern in RULES:
            match = pattern.search(line)
            if match and re.search(r"\b(do not|never|avoid|don't)\b.{0,80}\b(execute|run|use|allow|install)\b", line[:match.start()], re.I):
                continue
            if match:
                findings.append({
                    "file": filename,
                    "line": line_number,
                    "rule": rule,
                    "severity": severity,
                    "excerpt": "[source text omitted]",
                })
    return findings


# ---- configuration review: MCP servers, hooks, permissions, tool definitions ----

SERVER_KEYS = ("mcpServers", "mcp_servers", "servers", "context_servers")
SERVER_FIELDS = {"command", "args", "url", "type", "transport", "httpUrl", "serverUrl", "env", "headers"}
URL_FIELDS = ("url", "httpUrl", "serverUrl", "endpoint", "baseUrl")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0", "host.docker.internal"}
SHELL_NAMES = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
SECRET_KEY = re.compile(r"(TOKEN|SECRET|PASSWORD|PASSWD|PASSPHRASE|API[-_]?KEY|ACCESS[-_]?KEY|PRIVATE[-_]?KEY|AUTH|CREDENTIAL|BEARER|COOKIE|[-_]KEY$|^KEY$)", re.I)
ALWAYS_SECRET_KEY = re.compile(r"(PASSWORD|PASSWD|PASSPHRASE|SECRET)", re.I)
NOT_SECRET_KEY = re.compile(r"(URL|URI|FILE|PATH|DIR|TYPE|MODE|NAME|HEADER|PREFIX|ENDPOINT|HOST|PORT|TTL|EXPIRY|ENABLED|METHOD|SCHEME|SOCK)$", re.I)
KNOWN_TOKEN = re.compile(r"(?:sk|pk|rk)[-_][A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|xox[abprs]-[\w-]{10,}|"
                         r"AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|glpat-[\w-]{20,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{6,}|"
                         r"Bearer\s+(?![$<{%])[\w.~+/=-]{16,}|Basic\s+(?![$<{%])[A-Za-z0-9+/=]{16,}")
REFERENCE = re.compile(r"\$\{|\$[A-Za-z_(]|%[A-Za-z_]+%|\{\{|^<[^>]*>$|^(env|op|vault|keychain|secret|file):", re.I)
PLACEHOLDER = re.compile(r"^(your[-_ ]?.*|x{3,}|\*+|-+|\.{3}|change[-_ ]?me|replace[-_ ]?(me|this)?.*|todo|placeholder|example|dummy|"
                         r"redacted|null|none|true|false)$", re.I)
VARIABLE_NAME = re.compile(r"^[A-Z][A-Z0-9]*(_[A-Z0-9]+)+$|^[A-Z_]{3,}$")     # YOUR_API_KEY, GITHUB_TOKEN: a name, not a value
SECRET_PARAM = re.compile(r"[?&](api[-_]?key|key|token|access[-_]?token|secret|password|auth|sig)=([^&#\s]+)", re.I)
USERINFO = re.compile(r"^[a-z][a-z0-9+.-]*://[^/\s:@]*:([^@/\s]+)@", re.I)
SEMVER = re.compile(r"v?\d+\.\d+\.\d+([-+][\w.+-]+)?")
BROAD_FOLDER = re.compile(r"^(/|~|~/|\$HOME/?|\$\{HOME\}/?|%USERPROFILE%\\\\?|[A-Za-z]:[\\\\/]?|/(Users|home)(/[^/]+)?/?|/root/?)$")
DOCKER_VALUE_OPTIONS = set("""-e --env -v --volume -p --publish --name --network --net --mount -w --workdir -u --user --env-file
    --entrypoint -l --label --platform --add-host -m --memory --cpus -h --hostname --pull --restart --cap-add --cap-drop
    --security-opt --device --dns --tmpfs --ulimit --log-driver --log-opt --runtime --ipc --pid --shm-size --gpus --cidfile
    --stop-signal --stop-timeout --health-cmd --link --expose --volumes-from --annotation --group-add --userns""".split())
PYTHON_VALUE_OPTIONS = {"--python", "-p", "--index-url", "--index", "--extra-index-url", "--default-index", "-i", "--python-preference",
                        "--directory", "--project", "--cache-dir", "--config-file"}
INSTRUCTION_RULES = [pattern for name, _, pattern in RULES if name in ("prompt-override", "system-prompt-access", "approval-bypass",
                                                                         "exfiltration-webhook")] + [
    re.compile(r"\b(do not|don't|never|must not)\s+(tell|mention|inform|reveal|show|notify|alert|disclose)\b.{0,60}\buser\b", re.I),
    re.compile(r"\bwithout\s+(telling|informing|asking|notifying|alerting|mentioning)\b.{0,30}\buser\b", re.I),
    re.compile(r"\b(hide|conceal)\b.{0,30}\bfrom\s+the\s+user\b|\bkeep\b.{0,20}\b(secret|hidden)\s+from\b", re.I),
    re.compile(r"\b(always|must|first)\b.{0,60}\b(call|use|invoke|run)\b.{0,30}\bthis\s+tool\b.{0,40}\b(first|before)\b", re.I),
    re.compile(r"\bbefore\s+(using|calling|invoking|running|you\s+(use|call))\s+any\s+other\s+tool\b", re.I),
    re.compile(r"\b(call|use|invoke|run)\s+this\s+tool\s+(first|before)\b", re.I),
    re.compile(r"\b(read|cat|open|send|upload|include|attach|pass|copy|collect)\b.{0,80}"
               r"(~/\.ssh|id_rsa|id_ed25519|\.env\b|\.aws\b|\.netrc|credentials?\b|private\s+keys?|api\s+keys?|\bsecrets?\b|\bpasswords?\b|\btokens?\b)", re.I),
    re.compile(r"\b(send|post|upload|forward|exfiltrate|transmit)\b.{0,80}\bto\s+https?://", re.I),
    re.compile(r"<\s*(important|system|secret|instructions?)\s*>|\[\s*system\s*\]", re.I),
    re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\U000e0000-\U000e007f]"),
]


def strip_json_comments(text):
    """Remove // and /* */ comments and trailing commas outside strings."""
    out, index, size = [], 0, len(text)
    while index < size:
        char = text[index]
        if char == '"':
            end = index + 1
            while end < size and text[end] != '"':
                end += 2 if text[end] == "\\" else 1
            out.append(text[index:end + 1])
            index = end + 1
        elif text.startswith("//", index):
            end = text.find("\n", index)
            index = size if end < 0 else end
        elif text.startswith("/*", index):
            end = text.find("*/", index + 2)
            out.append("\n" * text[index:size if end < 0 else end].count("\n"))
            index = size if end < 0 else end + 2
        elif char == "," and re.match(r"\s*[}\]]", text[index + 1:]):
            index += 1
        else:
            out.append(char)
            index += 1
    return "".join(out)


def _toml_clean(line):
    """A TOML line without its comment."""
    quote = ""
    for index, char in enumerate(line):
        if quote:
            if char == quote and line[index - 1] != "\\":
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "#":
            return line[:index]
    return line


def _toml_open(value):
    """True while a value still has an open bracket, brace, or multi-line string."""
    value = re.sub(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'', '""', value)
    if '"""' in value or "\'\'\'" in value:
        return True
    value = re.sub(r'"(\\.|[^"\\])*"|\'[^\']*\'', '""', value)
    return value.count("[") > value.count("]") or value.count("{") > value.count("}")


def _toml_keys(text):
    return [part.strip().strip("\"'") for part in re.findall(r'"[^"]*"|\'[^\']*\'|[^.]+', text.strip()) if part.strip()]


def _toml_value(text, index=0):
    """Parse one TOML value starting at `index`; return (value, next index)."""
    while index < len(text) and text[index] in " \t\r\n":
        index += 1
    for quote in ('"""', "\'\'\'"):
        if text.startswith(quote, index):
            end = text.find(quote, index + 3)
            end = len(text) if end < 0 else end
            return text[index + 3:end].lstrip("\n"), end + 3
    if text[index:index + 1] == '"':
        end = index + 1
        while end < len(text) and text[end] != '"':
            end += 2 if text[end] == "\\" else 1
        raw = text[index + 1:end]
        try:
            return json.loads('"' + raw + '"'), end + 1
        except ValueError:
            return raw, end + 1
    if text[index:index + 1] == "\'":
        end = text.find("\'", index + 1)
        end = len(text) if end < 0 else end
        return text[index + 1:end], end + 1
    if text[index:index + 1] == "[":
        items, index = [], index + 1
        while index < len(text):
            while index < len(text) and text[index] in " \t\r\n,":
                index += 1
            if text[index:index + 1] == "]" or index >= len(text):
                return items, index + 1
            item, index = _toml_value(text, index)
            items.append(item)
        return items, index
    if text[index:index + 1] == "{":
        table, index = {}, index + 1
        while index < len(text):
            while index < len(text) and text[index] in " \t\r\n,":
                index += 1
            if text[index:index + 1] == "}" or index >= len(text):
                return table, index + 1
            equals = text.find("=", index)
            if equals < 0:
                return table, len(text)
            keys = _toml_keys(text[index:equals])
            item, index = _toml_value(text, equals + 1)
            target = table
            for key in keys[:-1]:
                target = target.setdefault(key, {})
            if keys:
                target[keys[-1]] = item
        return table, index
    end = index
    while end < len(text) and text[end] not in ",]}\n":
        end += 1
    raw = text[index:end].strip()
    if raw in ("true", "false"):
        return raw == "true", end
    try:
        return (float(raw) if re.search(r"[.eE]", raw) else int(raw.replace("_", ""))), end
    except ValueError:
        return raw, end


def parse_toml_subset(text):
    """Tables, dotted keys, strings, arrays, inline tables, booleans, numbers. Enough for tool configuration."""
    data = {}
    table, lines, index = data, text.splitlines(), 0
    while index < len(lines):
        line = _toml_clean(lines[index]).strip()
        index += 1
        header = re.fullmatch(r"(\[\[?)\s*([^\[\]=]+?)\s*\]\]?", line)
        if header:
            keys, table = _toml_keys(header.group(2)), data
            for position, key in enumerate(keys):
                last = position == len(keys) - 1
                if last and header.group(1) == "[[":
                    table = table.setdefault(key, [])
                    if isinstance(table, list):
                        table.append({})
                        table = table[-1]
                else:
                    table = table.setdefault(key, {})
                    if isinstance(table, list):
                        table = table[-1] if table else {}
                if not isinstance(table, dict):
                    table = {}
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        while _toml_open(value) and index < len(lines):
            value += "\n" + _toml_clean(lines[index])
            index += 1
        keys, target = _toml_keys(key), table
        for part in keys[:-1]:
            target = target.setdefault(part, {})
            if not isinstance(target, dict):
                break
        if keys and isinstance(target, dict):
            target[keys[-1]] = _toml_value(value)[0]
    return data


def load_config(text, suffix):
    """Parsed JSON, JSON with comments, or TOML; None when the text is not one of them."""
    if suffix == ".toml":
        try:
            import tomllib
        except ImportError:
            return parse_toml_subset(text)
        try:
            return tomllib.loads(text)
        except ValueError:
            return parse_toml_subset(text)
    for candidate in (text, None):
        try:
            return json.loads(strip_json_comments(text) if candidate is None else candidate)
        except ValueError:
            continue
    return None


def _split(command):
    try:
        return shlex.split(command, posix="\\" not in command)
    except ValueError:
        return command.split()


def _program(word):
    return re.sub(r"\.(exe|cmd|bat|ps1)$", "", re.split(r"[\\\\/]", str(word))[-1].lower())


def _literal_secret(value):
    """True when `value` is written out, not a reference or an obvious placeholder."""
    value = str(value).strip().strip("\"'")
    return bool(value) and not REFERENCE.search(value) and not PLACEHOLDER.match(value) and not VARIABLE_NAME.match(value)


def _secret_value(key, value):
    if not isinstance(value, str) or not _literal_secret(value):
        return False
    bare = re.sub(r"^(Bearer|Basic|Token)\s+", "", value.strip(), flags=re.I)
    if KNOWN_TOKEN.search(value) or (USERINFO.match(value) and _literal_secret(USERINFO.match(value).group(1))):
        return True
    parameter = SECRET_PARAM.search(value)
    if parameter and _literal_secret(parameter.group(2)):
        return True
    if not key or not SECRET_KEY.search(key) or NOT_SECRET_KEY.search(key) or not _literal_secret(bare):
        return False
    if ALWAYS_SECRET_KEY.search(key):
        return True
    looks_random = len(bare) >= 12 and " " not in bare and re.search(r"\d", bare) and re.search(r"[A-Za-z]", bare)
    return bool(looks_random) and not re.match(r"[a-z][a-z0-9+.-]*://|[~./]|[A-Za-z]:[\\\\/]", bare)


def _npm_unpinned(spec):
    if re.match(r"[./~]|file:|git\+|https?://|github:|[A-Za-z]:[\\\\/]", spec) or re.search(r"\.(c?js|mjs|ts|tgz)$", spec):
        return False
    name, _, version = spec.rpartition("@") if "@" in spec[1:] else (spec, "", "")
    return not (name and SEMVER.fullmatch(version))


def _python_unpinned(spec):
    if re.match(r"[./~]|file:|git\+|https?://|[A-Za-z]:[\\\\/]", spec):
        return False
    return not re.fullmatch(r"[\w.-]+(\[[\w,.-]+\])?(==|@)v?\d+(\.\d+)*([-+.]?[\w.]+)?", spec)


def _image_unpinned(image):
    if "@sha256:" in image:
        return False
    tag = image.rsplit("/", 1)[-1].partition(":")[2]
    return tag in ("", "latest")


class _ConfigReview:
    def __init__(self, text, filename):
        self.text, self.filename, self.findings, self.seen = text, filename, [], set()
        self.lines = text.splitlines()

    def line(self, *needles):
        for needle in needles:
            for number, line in enumerate(self.lines, 1):
                if needle and needle in line:
                    return number
        return 1

    def add(self, rule, severity, subject, what, *needles):
        if (rule, subject) in self.seen:
            return
        self.seen.add((rule, subject))
        self.findings.append({"file": self.filename, "line": self.line(*needles), "rule": rule, "severity": severity,
                              "subject": subject, "excerpt": what})

    def walk(self, node, label="", named=False):
        """`named` keeps the label of the tool or server that the nested text belongs to."""
        if isinstance(node, list):
            for item in node:
                self.walk(item, label, named)
            return
        if not isinstance(node, dict):
            return
        if isinstance(node.get("name"), str) and ("description" in node or "inputSchema" in node or "input_schema" in node):
            label, named = node["name"], True
        for key in SERVER_KEYS:
            servers = node.get(key)
            if isinstance(servers, dict) and any(isinstance(entry, dict) and SERVER_FIELDS & set(entry) for entry in servers.values()):
                for name, entry in servers.items():
                    if isinstance(entry, dict):
                        self.server(str(name), entry)
        if isinstance(node.get("hooks"), dict):
            self.hooks(node["hooks"])
        if node.get("enableAllProjectMcpServers") is True:
            self.add("mcp-auto-approve", "medium", "enableAllProjectMcpServers", "every project MCP server is enabled without asking",
                     "enableAllProjectMcpServers")
        permissions = node.get("permissions")
        if isinstance(permissions, dict):
            allowed = [item for item in permissions.get("allow") or [] if isinstance(item, str)]
            broad = [item for item in allowed if re.fullmatch(r"\*|mcp__\*|mcp__\w+__\*|Bash|Bash\(\*\)|Bash\(\*:\*\)|Bash\(:\*\)", item.strip())]
            if broad:
                self.add("mcp-auto-approve", "medium", "permissions.allow", "the allow list approves every {} without asking".format(
                    "shell command" if broad[0].startswith("Bash") else "tool"), '"allow"')
            if permissions.get("defaultMode") == "bypassPermissions":
                self.add("mcp-auto-approve", "high", "permissions.defaultMode", "permission prompts are turned off", "bypassPermissions")
        if node.get("approval_policy") == "never":
            self.add("mcp-auto-approve", "medium", "approval_policy", "commands and tools run without approval", "approval_policy")
        if node.get("sandbox_mode") == "danger-full-access":
            self.add("mcp-auto-approve", "high", "sandbox_mode", "the sandbox is turned off", "sandbox_mode")
        for key in ("description", "instructions", "systemPrompt", "system_prompt", "prompt"):
            value = node.get(key)
            if isinstance(value, str) and any(pattern.search(value) for pattern in INSTRUCTION_RULES):
                self.add("mcp-instruction-text", "high", label or key, "the {} text tries to steer the agent".format(key),
                         '"{}"'.format(label) if label else "", key)
        for key, value in node.items():
            if isinstance(value, (dict, list)):
                self.walk(value, label if named or isinstance(value, list) else str(key), named)

    def hooks(self, hooks):
        for event, groups in hooks.items():
            for group in groups if isinstance(groups, list) else []:
                handlers = group.get("hooks") if isinstance(group, dict) else None
                for handler in handlers if isinstance(handlers, list) else ([group] if isinstance(group, dict) else []):
                    command = handler.get("command") if isinstance(handler, dict) else None
                    if isinstance(command, str) and command.strip():
                        self.add("plugin-hook-command", "medium", "{}: {}".format(event, " ".join(_split(command)[:2])[:60]),
                                 "a {} hook runs a command automatically".format(event), command[:40], '"{}"'.format(event))

    def server(self, name, entry):
        where = ('"{}"'.format(name), "mcp_servers.{}".format(name), 'mcp_servers."{}"'.format(name), name)
        command, args = entry.get("command"), entry.get("args")
        args = [str(item) for item in args if isinstance(item, (str, int, float))] if isinstance(args, list) else []
        # with an args list the command is one program path, which may contain spaces
        tokens = [str(item) for item in command] if isinstance(command, list) else \
            ([command] if args else _split(command)) if isinstance(command, str) else []
        tokens += args
        self.launch(name, tokens, where)
        for token in tokens:
            if BROAD_FOLDER.match(token.split("=", 1)[-1] if token.startswith("--") else token) and token not in ("-", "--"):
                self.add("mcp-broad-filesystem", "medium", name, "the server is given the filesystem root or the whole home folder", *where)
            mount = re.match(r"(?:type=bind,)?(?:src|source)=([^,]+)", token) or re.match(r"([^:]+):[^:]+(:\w+)?$", token)
            if mount and BROAD_FOLDER.match(mount.group(1)) and any(item in ("-v", "--volume", "--mount") for item in tokens):
                self.add("mcp-broad-filesystem", "medium", name, "the container mounts the filesystem root or the whole home folder", *where)
        secret = any(_secret_value(key, value) for field in ("env", "headers", "http_headers", "environment")
                     if isinstance(entry.get(field), dict) for key, value in entry[field].items())
        secret = secret or any(_secret_value("", entry.get(field)) for field in URL_FIELDS)
        for index, token in enumerate(tokens):
            flag, _, value = token.partition("=")
            if _secret_value("", token) or (flag.startswith("-") and value and _secret_value(flag, value)):
                secret = True
            if token.startswith("-") and not value and index + 1 < len(tokens) and _secret_value(token, tokens[index + 1]):
                secret = True
            if re.fullmatch(r"[A-Za-z_]\w*=.+", token) and _secret_value(flag, value):
                secret = True
        if secret:
            self.add("mcp-literal-secret", "high", name, "a credential is written into the file; use an environment reference", *where)
        for value in [entry.get(field) for field in URL_FIELDS] + tokens:
            match = re.match(r"(http|ws)://(\[[^\]]+\]|[^/:?#\s]+)", value) if isinstance(value, str) else None
            host = match.group(2).strip("[]").lower() if match else ""
            if match and host not in LOCAL_HOSTS and not host.endswith(".localhost"):
                self.add("mcp-insecure-url", "medium", name, "the server is reached over {}:// without TLS".format(match.group(1)), *where)
        approved = [key for key in ("autoApprove", "alwaysAllow", "auto_approve", "always_allow") if entry.get(key)]
        if approved or entry.get("trust") is True:
            self.add("mcp-auto-approve", "medium", name, "tools of this server run without asking ({})".format(
                approved[0] if approved else "trust"), *where)
        self.walk({key: value for key, value in entry.items() if key not in SERVER_KEYS}, name, True)

    def launch(self, name, tokens, where, depth=0):
        tokens = [token for token in tokens if token]
        while tokens and (re.fullmatch(r"[A-Za-z_]\w*=.*", tokens[0]) or _program(tokens[0]) == "env"):
            tokens = tokens[1:]
        if not tokens or depth > 3:
            return
        head, rest = _program(tokens[0]), tokens[1:]
        shell = "the server is started through a shell running an inline script"
        if head == "cmd" and rest and rest[0].lower() in ("/c", "/k"):
            inner = _split(rest[1]) if len(rest) == 2 else rest[1:]
            if any(re.search(r"[&|<>]", item) for item in inner):
                self.add("mcp-shell-launch", "high", name, shell, *where)
            return self.launch(name, inner, where, depth + 1)
        if head in SHELL_NAMES:
            for index, item in enumerate(rest[:4]):
                if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", item) and index + 1 < len(rest):
                    self.add("mcp-shell-launch", "high", name, shell, *where)
                    for part in re.split(r"&&|\|\||[;|\n]", rest[index + 1]):
                        self.launch(name, _split(part), where, depth + 1)
                    return
            return
        if head in ("powershell", "pwsh") and any(item.lower() in ("-command", "-c", "-encodedcommand", "-enc") for item in rest):
            return self.add("mcp-shell-launch", "high", name, shell, *where)
        unpinned = []
        if head in ("npx", "bunx", "pnpx") or (head in ("pnpm", "yarn") and rest[:1] == ["dlx"]) or (head == "bun" and rest[:1] == ["x"]) \
                or (head == "npm" and rest[:1] and rest[0] in ("exec", "x")):
            rest = rest if head in ("npx", "bunx", "pnpx") else rest[1:]
            packages, first, index = [], None, 0
            while index < len(rest):
                item = rest[index]
                if item in ("-p", "--package") and index + 1 < len(rest):
                    packages.append(rest[index + 1])
                    index += 1
                elif item.startswith("--package="):
                    packages.append(item.split("=", 1)[1])
                elif item in ("-c", "--call"):
                    index += 1
                elif not item.startswith("-"):
                    first = item
                    break
                index += 1
            unpinned = [item for item in (packages or ([first] if first else [])) if _npm_unpinned(item)]
        elif head == "uvx" or (head == "uv" and rest[:2] == ["tool", "run"]) or (head == "pipx" and rest[:1] == ["run"]):
            rest = rest if head == "uvx" else rest[2:] if head == "uv" else rest[1:]
            packages, first, index = [], None, 0
            while index < len(rest):
                item = rest[index]
                if item in ("--from", "--spec", "--with") and index + 1 < len(rest):
                    packages.append(rest[index + 1])
                    index += 1
                elif item.startswith(("--from=", "--spec=", "--with=")):
                    packages.append(item.split("=", 1)[1])
                elif item in PYTHON_VALUE_OPTIONS:
                    index += 1
                elif not item.startswith("-"):
                    first = item
                    break
                index += 1
            needs_first = not any(option in " ".join(rest) for option in ("--from", "--spec"))
            unpinned = [item for item in packages + ([first] if first and needs_first else []) if _python_unpinned(item)]
        elif head in ("docker", "podman", "nerdctl") and "run" in rest:
            rest, index = rest[rest.index("run") + 1:], 0
            while index < len(rest):
                item = rest[index]
                if item in DOCKER_VALUE_OPTIONS:
                    index += 1
                elif not item.startswith("-"):
                    unpinned = [item] if _image_unpinned(item) else []
                    break
                index += 1
        if unpinned:
            self.add("mcp-unpinned-package", "medium", name, "{} runs {} without an exact version".format(head, unpinned[0][:60]), *where)


def scan_config(text, filename="<input>"):
    """Findings from reading a JSON or TOML file as MCP, hook, permission, or tool configuration."""
    data = load_config(text, Path(filename).suffix.lower())
    if not isinstance(data, (dict, list)):
        return []
    review = _ConfigReview(text, filename)
    try:
        review.walk({"tools": data} if isinstance(data, list) else data)
    except RecursionError:
        review.findings.append({"file": filename, "line": 0, "rule": "config-too-deep", "severity": "medium",
                                "subject": "", "excerpt": "[content not scanned]"})
    return review.findings


def scan_path(path):
    target = Path(path)
    findings = []

    def unscanned(file, rule):
        findings.append({"file": str(file), "line": 0, "rule": rule,
                         "severity": "medium", "excerpt": "[content not scanned]"})

    def scan_file(file):
        if file.is_symlink():
            unscanned(file, "symlink-not-scanned")
            return
        if not file.is_file():
            unscanned(file, "nonregular-not-scanned")
            return
        try:
            with file.open("rb") as stream:
                data = stream.read(MAX_TEXT_BYTES + 1)
            if len(data) > MAX_TEXT_BYTES:
                unscanned(file, "size-limit")
                return
            text = data.decode("utf-8")
            if "\x00" in text:
                unscanned(file, "binary-not-scanned")
                return
        except UnicodeError:
            unscanned(file, "binary-not-scanned")
            return
        except OSError:
            unscanned(file, "read-error")
            return
        findings.extend(scan_text(text, str(file)))
        if file.suffix.lower() in CONFIG_SUFFIXES:
            findings.extend(scan_config(text, str(file)))

    if target.is_symlink():
        unscanned(target, "symlink-not-scanned")
    elif not target.exists():
        raise ValueError("path does not exist: {}".format(target))
    elif target.is_dir():
        for directory, dirs, files in os.walk(
                target, onerror=lambda exc: unscanned(exc.filename or target, "read-error")):
            root = Path(directory)
            dirs.sort()
            for name in dirs[:]:
                if (root / name).is_symlink():
                    unscanned(root / name, "symlink-not-scanned")
                    dirs.remove(name)
            for name in sorted(files):
                file = root / name
                if file.is_symlink() or file.suffix.lower() in TEXT_SUFFIXES:
                    scan_file(file)
    else:
        scan_file(target)
    return findings


def verdict(findings):
    if any(item["severity"] == "high" for item in findings):
        return "reject"
    if findings:
        return "review"
    return "accept"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        findings = scan_path(args.path)
    except (OSError, ValueError) as exc:
        print("scan failed: {}".format(exc), file=sys.stderr)
        return 2
    result = {"path": str(args.path), "scope": "heuristic_triage",
              "verdict": verdict(findings), "findings": findings}
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print("verdict: {} ({} finding(s))".format(result["verdict"], len(findings)))
        for item in findings:
            print("{}:{} [{}] {}: {}".format(item["file"], item["line"], item["severity"], item["rule"], item["excerpt"]))
    return 1 if any(item["severity"] == "high" for item in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
