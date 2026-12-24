"""Claude Code PreToolUse hook: ask before a shell command that destroys work runs.

Opt-in, and a seat belt, not a sandbox. It reads the command a Bash tool call is about to run
and returns "ask" for a short list of destructive shapes: recursive deletion of the root, home,
the current or parent folder, or a `.git` folder; a hard git reset, forced `git clean`,
whole-tree `checkout`/`restore`, force push without lease, remote branch deletion; writing to a
disk device; `terraform destroy`; deleting a namespace or Docker volumes; recursive bucket
deletion; and `DROP`, `TRUNCATE`, or `DELETE`/`UPDATE` without `WHERE` handed to a database
client. Everything else is left to the normal permission flow.

It looks at the command text only. A script file, a variable that holds a command, or an
encoded payload is not read, so it catches slips, not a determined bypass.

Safety: the only decision it ever returns is "ask" (or "deny" when LAZY_DEV_COMMAND_GUARD=deny,
for a host that cannot ask). It never allows a call, never edits it, records nothing, and fails
open: on any error the call continues as if the hook were not installed.

Environment: LAZY_DEV_COMMAND_GUARD=off disables it; =deny blocks instead of asking.
Try a command without running it: python3 command_guard.py --check 'git stash clear'
"""

import json
import os
import re
import sys

MAX_COMMAND = 200000
MAX_DEPTH = 6
DOLLAR, STAR, TILDE, UNKNOWN, HEREDOC = "\ue000", "\ue001", "\ue002", "\ue003", "\ue010"
LITERAL = {"$": DOLLAR, "*": STAR, "~": TILDE}
HEREDOC_START = re.compile(r"(?<!<)<<(-?)\s*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([A-Za-z_][\w.-]*))")
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=")
ASSIGNED = re.compile(r"(?:^|[\s;&|(`])(?:(?:export|local|declare|typeset|readonly)\s+(?:-\w+\s+)*)?([A-Za-z_]\w*)\+?=|"
                      r"\bfor\s+([A-Za-z_]\w*)\s+in\b|\bread\s+(?:-\w+\s+)*([A-Za-z_]\w*)", re.M)
KEYWORDS = {"if", "then", "elif", "else", "fi", "while", "until", "do", "done", "!", "{", "}", "esac", "function"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "ash"}
SQL_CLIENTS = {"psql", "mysql", "mariadb", "sqlite3", "sqlplus", "sqlcmd", "duckdb", "clickhouse-client", "cockroach"}
PRINTERS = {"echo", "printf", "grep", "egrep", "fgrep", "rg", "ag", "cat", "less", "more", "head", "tail", "sed", "awk",
            "man", "which", "type", "ls", "wc", "diff", "tee", "test", "[", "[[", "git", "gh", "jq", "tr", "cut", "sort"}
SYSTEM = {"bin", "sbin", "etc", "usr", "var", "lib", "lib64", "opt", "boot", "dev", "proc", "sys", "root", "srv", "mnt",
          "System", "Library", "Applications", "Volumes", "private", "cores", "snap", "run", "media"}
TEMPORARY = (("tmp",), ("var", "tmp"), ("var", "folders"), ("private", "tmp"), ("private", "var", "folders"),
             ("private", "var", "tmp"), ("dev", "shm"), ("run", "user"))
SUDO_VALUES = {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U", "-r", "-t", "--user", "--group", "--host", "--prompt"}
XARGS_VALUES = {"-I", "-n", "-P", "-L", "-s", "-E", "-d", "-a", "--max-args", "--max-procs", "--delimiter", "--arg-file"}
SSH_VALUES = set("-b -c -D -E -e -F -I -i -J -L -l -m -O -o -p -Q -R -S -W -w".split())
FIND_FILTERS = {"-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename", "-regex", "-iregex", "-mtime", "-mmin",
                "-atime", "-amin", "-ctime", "-cmin", "-newer", "-newermt", "-size", "-user", "-group", "-perm", "-empty",
                "-lname", "-inum", "-links", "-samefile"}
KUBECTL_VALUES = {"-n", "--namespace", "-l", "--selector", "-f", "--filename", "--context", "--kubeconfig", "--cluster",
                  "--grace-period", "--timeout", "-o", "--output", "--field-selector", "--cascade", "-k", "--kustomize"}


def take_heredocs(text):
    """Replace each `<<WORD` with a marker and move its body out of the command text."""
    lines, kept, bodies, index = text.split("\n"), [], [], 0
    while index < len(lines):
        line = lines[index]
        index += 1
        marks = list(HEREDOC_START.finditer(line))
        position, taken = index, []
        for mark in marks:
            word = mark.group(2) or mark.group(3) or mark.group(4)
            end = next((at for at in range(position, len(lines))
                        if (lines[at].lstrip("\t") if mark.group(1) else lines[at]) == word), None)
            if end is None:
                taken = None
                break
            taken.append("\n".join(lines[position:end]))
            position = end + 1
        if marks and taken:
            for offset, mark in reversed(list(enumerate(marks))):
                line = "{} {}{}{} {}".format(line[:mark.start()], HEREDOC, len(bodies) + offset, HEREDOC, line[mark.end():])
            bodies.extend(taken)
            index = position
        kept.append(line)
    return "\n".join(kept), bodies


def closing(text, start):
    """Index of the `)` that closes the `(` at `start`, or the end of the text."""
    depth, index, quote = 0, start, ""
    while index < len(text):
        char = text[index]
        if quote:
            if char == "\\" and quote == '"':
                index += 1
            elif char == quote:
                quote = ""
        elif char == "\\":
            index += 1
        elif char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if not depth:
                return index
        index += 1
    return len(text)


def parse(text):
    """Pipelines of commands. A command: words, stdin (here-strings), heredocs, inner (substitutions)."""
    pipelines, state = [], {"pipeline": [], "command": None, "word": [], "open": False, "pending": None}

    def fresh():
        return {"words": [], "stdin": [], "heredocs": [], "inner": []}

    state["command"] = fresh()

    def end_word():
        if state["open"]:
            value, command = "".join(state["word"]), state["command"]
            marker = re.fullmatch(HEREDOC + r"(\d+)" + HEREDOC, value)
            if marker:
                command["heredocs"].append(int(marker.group(1)))
            else:
                if state["pending"] == "stdin":
                    command["stdin"].append(value)
                elif state["pending"] is None:
                    command["words"].append(value)
                state["pending"] = None
        state["word"], state["open"] = [], False

    def end_command():
        end_word()
        command = state["command"]
        if command["words"] or command["stdin"] or command["heredocs"] or command["inner"]:
            state["pipeline"].append(command)
        state["command"], state["pending"] = fresh(), None

    def end_pipeline():
        end_command()
        if state["pipeline"]:
            pipelines.append(state["pipeline"])
        state["pipeline"] = []

    def add(value):
        state["word"].append(value)
        state["open"] = True

    def substitution(start):
        """Text[start] is `(`; record the inner command and return the index after its `)`."""
        end = closing(text, start)
        state["command"]["inner"].append(text[start + 1:end])
        add(UNKNOWN)
        return end + 1

    index, size = 0, len(text)
    while index < size:
        char = text[index]
        if char in " \t":
            end_word()
            index += 1
        elif char == "\n":
            end_pipeline()
            index += 1
        elif char == "#" and not state["open"]:
            index = text.find("\n", index) if "\n" in text[index:] else size
        elif char == "\\" and index + 1 < size:
            if text[index + 1] != "\n":
                add(LITERAL.get(text[index + 1], text[index + 1]))
            index += 2
        elif char == "'" or (char == "$" and text[index + 1:index + 2] == "'"):
            start = index + (2 if char == "$" else 1)
            end = text.find("'", start)
            end = size if end < 0 else end
            add("".join(LITERAL.get(item, item) for item in text[start:end]))
            index = end + 1
        elif char == '"':
            state["open"] = True
            index += 1
            while index < size and text[index] != '"':
                inner = text[index]
                if inner == "\\" and index + 1 < size and text[index + 1] in '"\\$`\n':
                    if text[index + 1] != "\n":
                        add(LITERAL.get(text[index + 1], text[index + 1]))
                    index += 2
                elif inner == "$" and text.startswith("$((", index):
                    end = text.find("))", index)
                    index = size if end < 0 else end + 2
                    add(UNKNOWN)
                elif inner == "$" and text.startswith("$(", index):
                    index = substitution(index + 1)
                elif inner == "`":
                    end = text.find("`", index + 1)
                    end = size if end < 0 else end
                    state["command"]["inner"].append(text[index + 1:end])
                    add(UNKNOWN)
                    index = end + 1
                else:
                    add(LITERAL.get(inner, inner) if inner in "*~" else inner)
                    index += 1
            index += 1
        elif char == "$" and text.startswith("$((", index):
            end = text.find("))", index)
            index = size if end < 0 else end + 2
            add(UNKNOWN)
        elif char == "$" and text.startswith("$(", index):
            index = substitution(index + 1)
        elif char == "$" and text.startswith("${", index):
            end = text.find("}", index)
            end = size - 1 if end < 0 else end
            add(text[index:end + 1])
            index = end + 1
        elif char == "`":
            end = text.find("`", index + 1)
            end = size if end < 0 else end
            state["command"]["inner"].append(text[index + 1:end])
            add(UNKNOWN)
            index = end + 1
        elif char in "<>" and text[index + 1:index + 2] == "(":
            index = substitution(index + 1)
        elif char in "<>" or (char == "&" and text[index + 1:index + 2] == ">"):
            if state["open"] and "".join(state["word"]).isdigit():
                state["word"], state["open"] = [], False
            end_word()
            if text.startswith("<<<", index):
                state["pending"], index = "stdin", index + 3
                continue
            index += 1
            while index < size and text[index] in "<>":
                index += 1
            if index < size and text[index] in "&|":
                index += 1
            state["pending"] = "skip"
        elif char == "&":
            end_pipeline()
            index += 2 if text.startswith("&&", index) else 1
        elif char == "|":
            if text.startswith("||", index):
                end_pipeline()
                index += 2
            else:
                end_command()
                index += 2 if text.startswith("|&", index) else 1
        elif char in ";()":
            end_pipeline()
            index += 1
        else:
            add(char)
            index += 1
    end_pipeline()
    return pipelines


def base(word):
    return word.rsplit("/", 1)[-1]


def shell_text(text):
    """A quoted argument that another shell will read again: put its special characters back."""
    return text.replace(DOLLAR, "$").replace(STAR, "*").replace(TILDE, "~")


def skip_options(words, values=()):
    index = 0
    while index < len(words):
        word = words[index]
        if word == "--":
            return words[index + 1:]
        if not word.startswith("-") or word == "-":
            break
        index += 2 if word in values else 1
    return words[index:]


def unwrap(words):
    """Drop shell keywords, leading assignments, and wrappers such as sudo, env, and timeout."""
    words = list(words)
    for _ in range(20):
        if not words:
            break
        head, name = words[0], base(words[0])
        if head in KEYWORDS or ASSIGNMENT.match(head):
            words = words[1:]
        elif name in ("sudo", "doas"):
            words = skip_options(words[1:], SUDO_VALUES)
        elif name == "env":
            words = skip_options(words[1:], {"-u", "--unset", "-C", "--chdir"})
        elif name == "timeout":
            words = skip_options(words[1:], {"-k", "-s", "--kill-after", "--signal"})[1:]
        elif name == "nice":
            words = skip_options(words[1:], {"-n", "--adjustment"})
        elif name == "command":
            if any(item in ("-v", "-V") for item in words[1:3]):
                return []
            words = skip_options(words[1:])
        elif name == "exec":
            words = skip_options(words[1:], {"-a"})
        elif name == "xargs":
            words = skip_options(words[1:], XARGS_VALUES)
        elif name == "caffeinate":
            words = skip_options(words[1:], {"-t", "-w"})
        elif name in ("time", "nohup", "builtin", "setsid", "stdbuf", "chronic", "unbuffer", "ionice"):
            words = skip_options(words[1:], {"-c", "-n", "-p"} if name == "ionice" else ())
        else:
            break
    return words


def plain_path(path, shallow=False):
    """Why deleting this literal path recursively is destructive, or None."""
    path = re.sub(r"/+", "/", path)
    if path in ("*", ".*") or path.endswith(("/*", "/.*")):
        path = (path.rsplit("/", 1)[0] or "/") if "/" in path else "."
    if len(path) > 1:
        path = path.rstrip("/")
    while path.endswith("/.") and len(path) > 2:
        path = path[:-2]
    if path == "/":
        return "the filesystem root"
    if re.fullmatch(r"~[\w.-]*", path):
        return "the home folder"
    if shallow:
        parts = path.split("/")[1:] if path.startswith("/") else []
        if (len(parts) == 2 and parts[0] in ("Users", "home")) or (len(parts) == 1 and parts[0] in SYSTEM | {"Users", "home"}):
            return "the folder {}".format(path)
        return None
    if path in (".", "./"):
        return "everything in the current folder"
    if path and all(part == ".." for part in path.split("/")):
        return "a parent folder"
    if re.fullmatch(r"~[\w.-]*/[^/]+", path):
        return "a top-level folder of the home folder"
    if base(path) == ".git":
        return "a .git folder"
    if not path.startswith("/") or any(char in path for char in "{}" + UNKNOWN):
        return None
    parts = tuple(path.split("/")[1:])
    if any(parts[:len(prefix)] == prefix for prefix in TEMPORARY):
        return None
    if parts[0] in ("Users", "home"):
        return "the folder {}".format(path) if len(parts) <= 3 else None
    if len(parts) == 1 or (parts[0] in SYSTEM and len(parts) == 2):
        return "the folder {}".format(path)
    return None


def target(path, assigned, shallow=False):
    """Why this deletion or permission target is destructive, or None. Variables are judged as if empty."""
    if UNKNOWN in path:
        return None
    path = re.sub(r"\$\{HOME\}|\$HOME(?!\w)", "~", path)
    path = re.sub(r"\$\{PWD\}|\$PWD(?!\w)", ".", path)
    if re.search(r"\$\{\w+:?[?=+-][^}]*\}", path):
        return None     # ${DIR:?} stops when unset; ${DIR:-x} has a default
    names = re.findall(r"\$\{?(\w+)", path)
    if not names:
        return plain_path(path, shallow)
    stripped = re.sub(r"\$\{[^}]*\}|\$\w+", "", path)
    if not stripped.startswith("/") or any(name in assigned or name.isdigit() for name in names):
        return None
    parts = [part for part in stripped.split("/") if part and part not in ("*", ".*")]
    if parts and parts[0] not in SYSTEM | {"Users", "home"}:
        return None     # an empty variable would leave a path that is not a system folder
    reason = plain_path(stripped, shallow)
    return "{} if ${} is empty".format(reason, names[0]) if reason else None


def flags(words):
    """Short flag letters and long options before `--`, and the other words."""
    letters, longs, rest, ended = set(), set(), [], False
    for word in words:
        if ended or not word.startswith("-") or word == "-":
            rest.append(word)
        elif word == "--":
            ended = True
        elif word.startswith("--"):
            longs.add(word.split("=")[0])
        else:
            letters.update(word[1:])
    return letters, longs, rest


SQL_START = re.compile(r"(?:^|[;\n])[ \t]*(drop\s+(table|database|schema)|truncate|delete\s+from|update\s+\S+(?:\s+\S+)?\s+set)\b", re.I)


def sql_reasons(text):
    """Destructive statements at the start of a statement or line (client commands such as `\\c` end without `;`)."""
    found = []
    text = re.sub(r"--[^\n]*|/\*.*?\*/", " ", text.replace(DOLLAR, "$").replace(STAR, "*"), flags=re.S)
    for match in SQL_START.finditer(text):
        verb = match.group(1).lower()
        end = text.find(";", match.end())
        statement = text[match.start(1):len(text) if end < 0 else end]
        if match.group(2):
            found.append("SQL drops a {}".format(match.group(2).lower()))
        elif verb == "truncate":
            found.append("SQL truncates a table")
        elif not re.search(r"\bwhere\b", statement, re.I):
            found.append("SQL {} every row (no WHERE)".format("deletes" if verb.startswith("delete") else "updates"))
    return found


def after_known(words):
    """The command a container or remote wrapper runs, when a later word is a command this file knows."""
    for index in range(1, len(words)):
        name = base(words[index])
        if name in KNOWN or name.startswith("mkfs"):
            return words[index:]
    return []


def git_reasons(words):
    words = list(words)
    while words and words[0].startswith("-"):
        words = words[2:] if words[0] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else words[1:]
    if not words:
        return []
    verb, rest = words[0], words[1:]
    letters, longs, plain = flags(rest)
    after_dashes = rest[rest.index("--") + 1:] if "--" in rest else []
    whole = {".", "./", ":/", "*", ":/*"}
    if verb == "reset" and "--hard" in longs:
        return ["a hard git reset discards uncommitted changes"]
    if verb == "clean" and ("f" in letters or "--force" in longs) and "n" not in letters and "--dry-run" not in longs:
        return ["git clean deletes untracked files"]
    if verb == "checkout":
        if whole & set(after_dashes or plain):
            return ["git checkout of the whole tree discards uncommitted changes"]
        if "f" in letters or "--force" in longs:
            return ["a forced git checkout discards uncommitted changes"]
    if verb == "restore" and whole & set(after_dashes or plain):
        staged_only = ("--staged" in longs or "S" in letters) and "--worktree" not in longs and "W" not in letters
        if not staged_only:
            return ["git restore of the whole tree discards uncommitted changes"]
    if verb == "stash" and plain[:1] == ["clear"]:
        return ["git stash clear deletes every stash"]
    if verb == "push":
        refs = [item for item in rest if not item.startswith("-")]
        if "--mirror" in longs:
            return ["a mirror push overwrites the remote"]
        if "--delete" in longs or "d" in letters or any(item.startswith(":") for item in refs[1:]):
            return ["git push deletes a remote branch"]
        if "--force" in longs or "f" in letters or any(item.startswith("+") for item in refs[1:]):
            return ["a force push overwrites remote history without a lease"]
    return []


def docker_reasons(name, words):
    words = list(words)
    while words and words[0].startswith("-"):
        words = words[2:] if words[0] in ("--context", "-H", "--host", "-c", "--config", "-l", "--log-level") else words[1:]
    if name in ("docker-compose", "podman-compose"):
        words = ["compose"] + words
    if not words:
        return []
    verb, rest = words[0], words[1:]
    letters, longs, plain = flags(rest)
    if verb == "volume" and plain[:1] and plain[0] in ("rm", "remove", "prune"):
        return ["docker volume {} deletes volume data".format(plain[0])]
    if verb == "system" and plain[:1] == ["prune"] and "--volumes" in longs:
        return ["docker system prune with volumes deletes volume data"]
    if verb == "compose":
        if "down" in rest:
            letters, longs, _ = flags(rest[rest.index("down") + 1:])
            if "v" in letters or "--volumes" in longs:
                return ["docker compose down with volumes deletes volume data"]
        if any(item in ("exec", "run") for item in rest):
            return simple(after_known(rest), [], set(), 1)
    if verb in ("exec", "run"):
        return simple(after_known(rest), [], set(), 1)
    return []


def find_reasons(words, assigned):
    words = list(words)
    while words and words[0] in ("-H", "-L", "-P", "-E", "-X", "-d", "-s", "-x"):
        words = words[1:]
    roots = []
    while words and not words[0].startswith(("-", "(", "!")):
        roots.append(words.pop(0))
    deletes = "-delete" in words
    for index, word in enumerate(words):
        if word in ("-exec", "-execdir", "-ok") and "rm" in [base(item) for item in unwrap(words[index + 1:index + 6])[:1]]:
            deletes = True
    if not deletes:
        return []
    for root in roots:
        reason = target(root, assigned, shallow=True)
        if reason:
            return ["find deletes under {}".format(reason)]
    if all(root in (".", "./") for root in roots) and not FIND_FILTERS & set(words):
        return ["find deletes everything under the current folder (no filter)"]
    return []


def simple(words, stdin, assigned, depth):
    """Reasons for one command: its words after wrappers, and any text it reads on standard input."""
    words = unwrap(words)
    if not words or UNKNOWN in words[0] or "$" in words[0]:
        return []
    name, rest = base(words[0]), words[1:]
    letters, longs, plain = flags(rest)
    lowered = [item.lower() for item in rest]
    if name == "rm":
        if not ({"r", "R"} & letters or "--recursive" in longs):
            return []
        reasons = [target(item, assigned) for item in plain]
        return ["recursive delete of {}".format(reason) for reason in reasons if reason]
    if name == "git":
        return git_reasons(rest)
    if name in SHELLS:
        for index, word in enumerate(rest):
            if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", word) and index + 1 < len(rest):
                return check(shell_text(rest[index + 1]), depth + 1, assigned)
        return [reason for text in stdin for reason in check(text, depth + 1, assigned)] if not plain or "s" in letters else []
    if name == "eval":
        return check(shell_text(" ".join(rest)), depth + 1, assigned)
    if name == "ssh":
        remote = skip_options(rest, SSH_VALUES)[1:]
        if remote:
            return check(shell_text(" ".join(remote)), depth + 1)
        return [reason for item in stdin for reason in check(item, depth + 1)]
    if "--help" in rest:
        return []       # prints usage, runs nothing
    if name == "dd":
        device = [item[3:] for item in rest if item.startswith("of=/dev/")]
        safe = ("/dev/null", "/dev/zero", "/dev/stdout", "/dev/stderr", "/dev/tty", "/dev/fd/")
        return ["dd writes to the device {}".format(item) for item in device if not item.startswith(safe)]
    if name.startswith(("mkfs", "newfs")) or (name == "wipefs" and ("a" in letters or "--all" in longs)):
        return ["{} erases a filesystem".format(name)]
    if name == "diskutil" and lowered[:1] and lowered[0] in ("erasedisk", "erasevolume", "reformat", "zerodisk", "randomdisk",
                                                               "secureerase", "partitiondisk"):
        return ["diskutil {} erases a disk".format(rest[0])]
    if name in ("chmod", "chown", "chgrp") and ("R" in letters or "--recursive" in longs):
        reasons = [target(item, assigned, shallow=True) for item in plain[1:]]
        return ["recursive {} of {}".format(name, reason) for reason in reasons if reason]
    if name in ("terraform", "tofu", "terragrunt"):
        verb = next((item for item in rest if not item.startswith("-")), "")
        if verb == "destroy" or (verb == "apply" and any(item in ("-destroy", "--destroy") for item in rest)):
            return ["{} destroy removes managed infrastructure".format(name)]
    if name in ("kubectl", "oc") and "delete" in rest:
        after = rest[rest.index("delete") + 1:]
        kinds, index = [], 0
        while index < len(after):
            if after[index] in KUBECTL_VALUES:
                index += 2
                continue
            if not after[index].startswith("-"):
                kinds.append(after[index])
            index += 1
        if kinds and {"namespace", "namespaces", "ns"} & set(re.split(r"[,/]", kinds[0].lower())[:1] + kinds[0].lower().split(",")):
            return ["kubectl delete removes a namespace and everything in it"]
        if any(item == "--all" or item.startswith("--all=t") for item in after):
            return ["kubectl delete --all removes every resource of that kind"]
    if name in ("docker", "podman", "docker-compose", "podman-compose", "nerdctl"):
        return docker_reasons(name, rest)
    if name == "aws" and "s3" in rest:
        after = rest[rest.index("s3") + 1:]
        if after[:1] == ["rm"] and "--recursive" in after:
            return ["a recursive aws s3 rm deletes every object under the prefix"]
        if after[:1] == ["rb"] and "--force" in after:
            return ["a forced aws s3 rb deletes a bucket and its objects"]
    if name == "find":
        return find_reasons(rest, assigned)
    if name == "dropdb":
        return ["dropdb deletes a database"]
    if name == "mysqladmin" and "drop" in lowered:
        return ["mysqladmin drop deletes a database"]
    if name == "redis-cli" and {"flushall", "flushdb"} & set(lowered):
        return ["redis-cli flush deletes every key"]
    if name in ("mongosh", "mongo") and any("dropDatabase(" in item for item in rest):
        return ["dropDatabase() deletes a database"]
    if name in SQL_CLIENTS:
        texts = [item.split("=", 1)[1] if item.startswith("--") and "=" in item else item for item in rest] + list(stdin)
        return [reason + " through " + name for text in texts for reason in sql_reasons(text)]
    if name == "kubectl" and "exec" in rest and "--" in rest:
        return simple(rest[rest.index("--") + 1:], stdin, set(), depth + 1)
    if name not in PRINTERS:
        head = [base(item) for item in words[:6]]
        for index, item in enumerate(head):
            following = words[index + 1:]
            if item == "prisma" and (following[:2] == ["migrate", "reset"] or (following[:2] == ["db", "push"] and "--force-reset" in following)):
                return ["prisma resets the database"]
            if item in ("rails", "rake") and any(re.fullmatch(r"db:(drop|reset|purge|migrate:reset)(:\w+)*", word) for word in following):
                return ["{} drops or resets the database".format(item)]
            if item in ("manage.py", "django-admin") and following[:1] and following[0] in ("flush", "reset_db"):
                return ["manage.py {} deletes all data".format(following[0])]
    return []


KNOWN = SHELLS | SQL_CLIENTS | {"rm", "git", "dd", "find", "dropdb", "redis-cli", "mysqladmin", "mongosh", "mongo", "chmod",
                                "chown", "chgrp", "eval", "wipefs", "sudo", "env", "prisma", "rails", "rake", "npx", "python",
                                "python3", "bundle"}


def printed(command, bodies):
    """Text a command writes to the next command of its pipeline, when that is visible."""
    words = unwrap(command["words"])
    if not words:
        return None
    if base(words[0]) in ("echo", "printf"):
        return shell_text(" ".join(item for item in words[1:] if not re.fullmatch(r"-[neE]+", item)))
    if base(words[0]) == "cat" and command["heredocs"] and len(words) == 1:
        return "\n".join(bodies[index] for index in command["heredocs"] if index < len(bodies))
    return None


def check(command, depth=0, assigned=None):
    """Reasons to ask before running `command`; an empty list means the guard has no objection."""
    if depth > MAX_DEPTH or not isinstance(command, str) or len(command) > MAX_COMMAND:
        return []
    text, bodies = take_heredocs(command)
    names = set(assigned or ())
    for match in ASSIGNED.finditer(text):
        names.update(item for item in match.groups() if item)
    reasons = []
    for pipeline in parse(text):
        previous = None
        for command in pipeline:
            for inner in command["inner"]:
                reasons.extend(check(inner, depth + 1, names))
            stdin = list(command["stdin"]) + [bodies[index] for index in command["heredocs"] if index < len(bodies)]
            if previous is not None and printed(previous, bodies) is not None:
                stdin.append(printed(previous, bodies))
            reasons.extend(simple(command["words"], stdin, names, depth))
            previous = command
    return list(dict.fromkeys(reasons))


def decision(payload, env):
    mode = str(env.get("LAZY_DEV_COMMAND_GUARD", "ask")).strip().lower()
    if mode in ("off", "0", "false", "no") or not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return None
    tool_input = payload.get("tool_input")
    reasons = check(tool_input.get("command")) if isinstance(tool_input, dict) else []
    if not reasons:
        return None
    reason = "Lazy Developer command guard: {}. Continue only if that is intended.".format("; ".join(reasons[:4]))
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny" if mode == "deny" else "ask",
                                   "permissionDecisionReason": reason}}


def main(argv=None, stdin=None, stdout=None, env=None):
    argv = sys.argv[1:] if argv is None else argv
    stdout = stdout or sys.stdout
    try:
        if argv[:1] == ["--check"]:
            reasons = check(" ".join(argv[1:]))
            stdout.write(("ask: " + "; ".join(reasons) if reasons else "no objection") + "\n")
            return 0
        result = decision(json.load(stdin or sys.stdin), os.environ if env is None else env)
        if result:
            stdout.write(json.dumps(result) + "\n")
    except Exception:       # fail open: a guard that breaks must not stop the session
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
