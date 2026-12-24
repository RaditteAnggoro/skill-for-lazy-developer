"""List where a system can be entered: HTTP routes, jobs, message listeners, and commands.

The output is a starting inventory with `file:line` citations, found by pattern matching. It
shows where to look; it is not a use-case list. Read the code behind an entry before describing
it. Output holds paths, line numbers, and matched routes or names, never surrounding source.

Standard library only, no network, no writes. Files come from Git (tracked plus untracked,
minus ignored) or a plain walk. Test paths are left out unless --include-tests is given.

Entry fields: kind, framework, method, route, handler, file, line. A class or router prefix, and
the mounts of FastAPI, Flask, Express or Koa-style routers and Django URLconfs in other files,
are joined to the route: `route` is the full path, `declared_route` the path as written, and
`route_joined` true. When a mount cannot be traced, `route` stays as written, `route_joined` is
false, and the report's `notes` names the mount; `notes` is present only when there is one.
Entries without a route may carry `name`: a topic, queue, script, or scheduled workflow name.
A package.json script is listed only when it runs a source file of the project that does not start
a server; the entry points at that file and `declared_in` holds the script's own location.
Usage:
  python3 list_entry_points.py [--root DIR] [--path src] [--kind http|job|listener|command]
      [--include-tests] [--limit 500] [--json]
On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
import bisect
from collections import Counter
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

KINDS = ("http", "job", "listener", "command")
NOT_DETECTED = ("Dynamic registration, routes built from variables, prefixes set in an enclosing block or by mounts other "
                "than those of FastAPI, Flask, Express or Koa-style routers, and Django, and framework conventions outside the built-in list are not detected.")
JVM = {".java", ".kt", ".groovy"}
NODE = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}
YAML = {".yml", ".yaml"}
SUFFIXES = JVM | NODE | YAML | {".py", ".go", ".php", ".rb", ".cs"}
NAMES = {"package.json", "pyproject.toml"}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "target", "out", ".next", "__pycache__", "vendor"}
SKIP_FILES = re.compile(r"\.min\.[cm]?js$|\.d\.[cm]?ts$")
TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__|__mocks__|specs?|fixtures|testdata|[^/]*\.\w*Tests?)/"
    r"|(^|/)(test_[^/]*\.py|conftest\.py|[^/]*_test\.(py|go)|[^/]*_spec\.rb|[^/]*[._-](test|spec)\.[cm]?[jt]sx?"
    r"|[^/]*[a-z0-9](Tests?|IT)\.(java|kt|groovy|cs|php))$")
MAX_BYTES = 512 * 1024

# Comments and strings, tokenised together so a marker inside a string does not start a comment.
QUOTED = r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''
BLOCK = r"/\*[\s\S]*?(?:\*/|\Z)|//[^\n]*"
REGEX = r"(?<=[(,=:\[!&|?{};])\s*/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/"
TOKENS = {
    "jvm": re.compile(r'"""[\s\S]*?"""|' + BLOCK + "|" + QUOTED),
    "cs": re.compile(r'@"(?:[^"]|"")*"|"""[\s\S]*?"""|' + BLOCK + "|" + QUOTED),
    "node": re.compile(BLOCK + "|" + REGEX + "|" + QUOTED + r"|`(?:\\[\s\S]|[^`\\])*`"),
    "go": re.compile(BLOCK + "|" + QUOTED + r"|`[^`]*`"),
    "php": re.compile(BLOCK + r"|#(?!\[)[^\n]*|" + QUOTED),
    "py": re.compile(r'"""(?:\\[\s\S]|[^\\])*?"""|\'\'\'(?:\\[\s\S]|[^\\])*?\'\'\'|#[^\n]*|' + QUOTED),
    "rb": re.compile(r"^=begin[\s\S]*?^=end|#[^\n]*|" + QUOTED, re.M),
    "yaml": re.compile(r"(?:^|(?<=\s))#[^\n]*", re.M),
}
COMMENT = ("//", "/*", "#", "=begin")
IN_STRING = "\x01"
LITERAL = re.compile(r'[rRuU]?(?:"((?:\\.|[^"\\\n])*)"|\'((?:\\.|[^\'\\\n])*)\'|`([^`]*)`)')
DOTTED = r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*"
VERBS = "get|post|put|patch|delete|head|options"
ROUTERS = {"app", "router", "api", "server", "route", "r", "e", "g", "mux", "fastify"}
ROUTER_NAME = re.compile(r"(?:[rR]outer|[rR]outes|app|App)$")


class Source:
    """One file as `code` (comments blanked) and `bare` (string contents masked too), same offsets."""

    def __init__(self, name, text):
        self.name, self.path, self.text = name, Path(name), text
        self.suffix = self.path.suffix.lower()
        family = next((key for key, group in (("jvm", JVM), ("node", NODE), ("yaml", YAML)) if self.suffix in group),
                      self.suffix[1:])
        self.code = self.bare = text
        if family in TOKENS:
            def blank(match):
                found = match.group(0)
                return re.sub(r"[^\n]", " ", found) if found.startswith(COMMENT) else found

            def hide(match):
                found = match.group(0)
                return re.sub(r"[^\n]", " " if found.startswith(COMMENT) else IN_STRING, found)

            self.code = TOKENS[family].sub(blank, text)
            self.bare = TOKENS[family].sub(hide, text)
        self.breaks = [m.start() for m in re.finditer("\n", text)]
        self.pairs, opened = {}, []  # opening bracket -> offset just past its partner
        for match in re.finditer(r"[()\[\]{}]", self.bare):
            if match.group(0) in "([{":
                opened.append(match.start())
            elif opened:
                self.pairs[opened.pop()] = match.end()
        self.entries, self.seen = [], set()
        # For link(): routers by variable, mounts, entries with their router, Django URLs, console scripts.
        self.routers, self.mounts, self.links, self.urls, self.scripts = {}, [], [], [], []
        self.tasks, self.groups = [], []  # package.json scripts; (group, listed entry or name of a subgroup)

    def line(self, pos):
        return bisect.bisect_left(self.breaks, pos) + 1

    def find(self, pattern, flags=0):
        """Matches in code that do not begin inside a string."""
        for match in re.finditer(pattern, self.code, flags):
            if self.bare[match.start()] != IN_STRING:
                yield match

    def skip_space(self, pos):
        while pos < len(self.bare) and self.bare[pos].isspace():
            pos += 1
        return pos

    def close(self, opening):
        """Offset just past the bracket that closes the one at `opening`, or None."""
        return self.pairs.get(opening)

    def split(self, start, end):
        """Trimmed top-level comma-separated spans between two offsets."""
        spans, first, pos, mark = [], start, start, re.compile(r"[(\[{,]")
        while pos < end:
            match = mark.search(self.bare, pos, end)
            if not match:
                break
            pos = match.end()
            if match.group(0) == ",":
                spans.append((first, match.start()))
                first = pos
            else:
                pos = self.pairs.get(match.start(), pos)
        spans.append((first, end))
        trimmed = []
        for first, last in spans:
            first = min(self.skip_space(first), last)
            while last > first and self.bare[last - 1].isspace():
                last -= 1
            if last > first:
                trimmed.append((first, last))
        return trimmed

    def call(self, opening):
        """(end, argument spans) for the call whose bracket opens at `opening`."""
        end = self.close(opening)
        return (None, []) if end is None else (end, self.split(opening + 1, end - 1))

    def literals(self, span):
        """The strings in a literal or a list of literals; None when any part is not a plain literal."""
        text = self.code[span[0]:span[1]]
        group = re.match(r"(?:arrayOf|listOf|new\s*(?:String)?\s*\[\s*\]\s*)?\s*([({\[])", text)
        if group and self.close(span[0] + group.end() - 1) == span[1]:
            found = [self.literals(part) for part in self.split(span[0] + group.end(), span[1] - 1)]
            return None if None in found else [value for part in found for value in part]
        match = LITERAL.fullmatch(text)
        if not match:
            return None
        value = next(part for part in match.groups() if part is not None)
        dynamic = text.startswith("`") and "${" in value or self.suffix == ".kt" and re.search(r"(?<!\\)\$", value)
        return None if dynamic else [value]

    def named(self, args, *names):
        """The value span of the first `name = value`, `name: value`, or `name=value` argument."""
        for first, last in args or []:
            match = re.compile(r"(\w+)\s*(?:=(?![=>])|:(?!:))\s*").match(self.bare, first, last)
            if match and match.group(1) in names:
                return match.end(), last
        return None

    def positional(self, args):
        if args and not re.compile(r"\w+\s*(?:=(?![=>])|:(?!:))").match(self.bare, *args[0]):
            return args[0]
        return None

    def imports(self, *modules):
        """The first of `modules` that this file names in an import-like position."""
        for module in modules:
            if module in self.code and re.search(r"(?:\b(?:import|from|using|require)\b[^\n;]{0,200}?|^\s*(?:[\w.]+\s+)?[\"'])" + r"(?<![\w-])"
                         + re.escape(module) + r"(?![\w-])", self.code, re.M):
                return module
        return None

    def add(self, kind, framework, pos, method=None, route=None, handler=None, prefix=None, name=None,
            router=None):
        entry = {"kind": kind, "framework": framework, "method": method, "route": route, "handler": handler,
                 "file": self.name, "line": self.line(pos)}
        if prefix and prefix.strip("/"):
            entry["prefix"] = prefix
            if route is not None:
                entry.update(route=join(prefix, route), declared_route=route, route_joined=True)
        if name:
            entry["name"] = name
        key = (kind, entry["line"], method, entry["route"], name)
        if key not in self.seen:
            self.seen.add(key)
            self.entries.append(entry)
            if router:
                self.links.append((entry, router))
            return entry
        return None


def join(prefix, route):
    base = prefix.strip("/")
    return ("/" + base if base else "") + ("/" + route.lstrip("/") if route else "") or "/"


def constant(src, span):
    """A literal, a name assigned one literal exactly once in this file, or a template made of those."""
    found, text = src.literals(span), src.code[span[0]:span[1]]
    if found is not None:
        return found[0] if len(found) == 1 else None
    if re.fullmatch(r"[A-Za-z_$][\w$]*", text):
        assigned = list(src.find(r"(?<![\w$.])" + re.escape(text) + r"\s*(?::[^=\n]+)?=(?!=)[ \t]*"))
        value = LITERAL.match(src.code, assigned[0].end()) if len(assigned) == 1 else None
        if value and re.compile(r"[ \t]*(?:;|\n|$|as const\b)").match(src.code, value.end()):
            return (src.literals(value.span()) or [None])[0]
        return None
    template = re.fullmatch(r"`([^`]*)`|[fF]\"([^\"\n]*)\"|[fF]'([^'\n]*)'", text)
    if not template:
        return None
    parts = re.split(r"\$?\{\s*([A-Za-z_$][\w$]*)\s*\}", next(part for part in template.groups() if part is not None))
    for index in range(1, len(parts), 2):
        name = re.compile(r"(?<![\w$])" + re.escape(parts[index]) + r"(?![\w$])").search(src.code, *span)
        parts[index] = constant(src, name.span())
    return None if None in parts or re.search(r"[{}]", "".join(parts[::2])) else "".join(parts)


def plausible(receiver):
    last = receiver.split(".")[-1]
    return last in ROUTERS or bool(ROUTER_NAME.search(last))


def handler_name(src, span):
    """A handler written as a name, a member, a method reference, or a named function."""
    text = src.code[span[0]:span[1]]
    match = (re.fullmatch("(" + DOTTED + r")(?:\.bind\([^()]*\))?", text)
             or re.match(r"(?:async\s+)?function\s*\*?\s*([\w$]+)\s*\(", text) or re.fullmatch(r"(\w+::\w+)", text))
    return match.group(1) if match else None


# Annotations and attributes: JVM languages, NestJS, ASP.NET

def annotations(src):
    """Every annotation with its arguments and the offset of the declaration it belongs to."""
    found = []
    for match in re.finditer(r"(?<![\w$)\x01])@([A-Za-z_][\w.]*)[ \t]*(\()?", src.bare):
        if match.group(1) == "interface":
            continue
        end, args = src.call(match.end() - 1) if match.group(2) else (match.end(1), [])
        if end is not None:
            found.append({"name": match.group(1).split(".")[-1], "start": match.start(), "end": end, "args": args})
    following = None
    for item in reversed(found):
        after = src.skip_space(item["end"])
        item["decl"] = following["decl"] if following and following["start"] == after else after
        following = item
    return found


def attributes(src):
    """C# attribute lists in the same shape as annotations()."""
    found = []
    for match in re.finditer(r"\[(?=\s*[A-Z])", src.bare):
        before = src.bare[max(0, match.start() - 200):match.start()].rstrip()[-1:]
        end = src.close(match.start()) if before in ("", "{", "}", ";", "]") else None
        if end is None:
            continue
        for first, last in src.split(match.end(), end - 1):
            name = re.compile(r"([\w.]+)\s*(\()?").match(src.bare, first, last)
            if name:
                found.append({"name": re.sub(r"Attribute$", "", name.group(1).split(".")[-1]), "start": first, "end": end,
                              "args": src.call(name.end() - 1)[1] if name.group(2) else [], "list": match.start()})
    following = None
    for item in reversed(found):
        after = src.skip_space(item["end"])
        if following and following["list"] in (after, item["list"]):
            item["decl"] = following["decl"]
        else:
            item["decl"] = after
        following = item
    return found


def declaration(src, pos):
    """("class" or "method", name) for the declaration at `pos`."""
    head = re.split(r"[{;]", src.bare[pos:pos + 600], maxsplit=1)[0]
    match = re.match(r"(?:\w+\s+){0,6}?(?:enum\s+class|class|interface|record|object|enum|struct)\s+(\w+)", head)
    if match:
        return "class", match.group(1)
    match = re.search(r"([\w$]+)\s*(?:<[^<>()]*>\s*)?\(", head)
    return "method", match.group(1) if match else None


def class_values(src, items, names, keys):
    """(start, end, literals) for each class that carries one of the named annotations."""
    spans = []
    for item in items:
        if item["name"] in names and declaration(src, item["decl"])[0] == "class":
            body = src.bare.find("{", item["decl"])
            end = src.close(body) if body >= 0 else None
            spans.append((item["decl"], end or len(src.bare), values(src, item["args"], *keys)))
    return spans


def values(src, args, *keys):
    """Literals of the positional or named argument; [""] when absent, [None] when not a literal."""
    span = src.positional(args) or src.named(args, *keys)
    return [""] if span is None else (src.literals(span) or [None])


def prefixes_at(spans, pos):
    inside = [span for span in spans if span[0] <= pos < span[1]]
    return max(inside)[2] if inside else [None]


def add_routes(src, framework, item, method, routes, spans):
    kind, handler = declaration(src, item["decl"])
    if kind == "method":
        for prefix in prefixes_at(spans, item["start"]):
            for route in routes:
                src.add("http", framework, item["start"], method, route, handler, prefix)


SPRING_VERBS = {"GetMapping": "GET", "PostMapping": "POST", "PutMapping": "PUT", "PatchMapping": "PATCH",
                "DeleteMapping": "DELETE", "RequestMapping": None}
SPRING_LISTENERS = {"KafkaListener": "spring-kafka", "RabbitListener": "spring-rabbit", "JmsListener": "spring-jms",
                    "SqsListener": "spring-sqs", "EventListener": "spring", "TransactionalEventListener": "spring",
                    "StreamListener": "spring-cloud-stream"}
OUTBOUND = ("FeignClient", "RegisterRestClient")


def jvm_entries(src):
    items = annotations(src)
    declared = {i["decl"]: i["args"] for i in items if i["name"] == "Path"}
    spring = class_values(src, items, ("RequestMapping",), ("value", "path"))
    outbound = class_values(src, items, OUTBOUND, ("value",))
    jaxrs = bool(re.search(r"\b(?:javax|jakarta)\.ws\.rs\b", src.code))
    paths = class_values(src, items, ("Path",), ("value",)) if jaxrs else []
    for item in items:
        name, args, pos = item["name"], item["args"], item["start"]
        if any(first <= pos < last for first, last, _ in outbound):
            continue  # a declared client calls another system; it is not an entrance to this one
        if name in SPRING_VERBS:
            method = SPRING_VERBS[name]
            span = src.named(args, "method")
            if name == "RequestMapping" and span:
                method = "|".join(re.findall(r"\b[A-Z]{3,7}\b", src.bare[span[0]:span[1]])) or None
            add_routes(src, "spring", item, method, values(src, args, "value", "path"), spring)
        elif jaxrs and name in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS") and not args:
            own = declared.get(item["decl"])
            add_routes(src, "jax-rs", item, name, values(src, own, "value") if own else [""], paths)
        elif name == "Scheduled":
            framework = "quarkus" if "io.quarkus" in src.code else "micronaut" if "io.micronaut" in src.code else "spring"
            src.add("job", framework, pos, handler=declaration(src, item["decl"])[1])
        elif name in SPRING_LISTENERS:
            topics = [] if SPRING_LISTENERS[name] == "spring" else values(
                src, args, "topics", "topicPattern", "queues", "queueNames", "destination", "value")
            for topic in topics or [None]:
                src.add("listener", SPRING_LISTENERS[name], pos, handler=declaration(src, item["decl"])[1], name=topic)
        elif name == "Bean":
            head = src.bare[item["decl"]:item["decl"] + 600]
            match = re.match(r"(?:\w+\s+)*?(\w+)\s+(\w+)\s*\(", head)
            result, handler = match.groups() if match else (None, None)
            if result == "fun":
                end = src.close(item["decl"] + match.end() - 1) or 0
                after = re.compile(r"\s*:\s*(\w+)").match(src.bare, end)
                result = after.group(1) if after else None
            if result == "Job" and "springframework.batch" in src.code:
                src.add("job", "spring-batch", pos, handler=handler)
            elif result in ("CommandLineRunner", "ApplicationRunner"):
                src.add("command", "spring", pos, handler=handler)
    for match in re.finditer(r"\bclass\s+(\w+)([^{;]{0,400})\{", src.bare):
        parents = match.group(2)
        if "org.quartz" in src.code and re.search(r"(?:implements|extends|:|,)\s*(?:\w*Job|QuartzJobBean)\b", parents):
            src.add("job", "quartz", match.start(), handler=match.group(1))
        if re.search(r"\b(?:CommandLineRunner|ApplicationRunner)\b", parents):
            src.add("command", "spring", match.start(), handler=match.group(1))
    if "RouterFunction" in src.bare:
        for match in src.find(r"\b(GET|POST|PUT|PATCH|DELETE)\("):
            _, args = src.call(match.end() - 1)
            for route in (src.literals(args[0]) or []) if args else []:
                handler = handler_name(src, args[-1]) if len(args) > 1 else None
                if route.startswith("/"):
                    src.add("http", "spring", match.start(), match.group(1), route, handler)
    main = r"^fun\s+main\s*\(" if src.suffix == ".kt" else r"\b(?:public\s+static|static\s+public)\s+(?:final\s+)?void\s+main\s*\("
    for match in src.find(main, re.M):
        src.add("command", "kotlin" if src.suffix == ".kt" else "java", match.start(), handler="main")


def nest_entries(src):
    items = annotations(src)
    controllers = []
    for item in items:
        if item["name"] == "Controller":
            span = item["args"][0] if item["args"] else None
            if span and src.bare[span[0]] == "{":  # @Controller({ path: 'x' })
                span = src.named(src.split(span[0] + 1, span[1] - 1), "path")
            body = src.bare.find("{", item["decl"])
            end = src.close(body) if body >= 0 else None
            controllers.append((item["decl"], end or len(src.bare), (src.literals(span) or [None]) if span else [None]))
    for item in items:
        name, args, pos = item["name"], item["args"], item["start"]
        handler = declaration(src, item["decl"])[1]
        if name in ("Get", "Post", "Put", "Patch", "Delete", "Head", "Options", "All"):
            routes = (src.literals(args[0]) or [None]) if args else [""]
            add_routes(src, "nestjs", item, None if name == "All" else name.upper(), routes, controllers)
        elif name in ("Cron", "Interval"):
            src.add("job", "nestjs", pos, handler=handler)
        elif name in ("Processor", "MessagePattern", "EventPattern"):
            topics = src.literals(args[0]) if args else None
            src.add("job" if name == "Processor" else "listener", "nestjs", pos, handler=handler,
                    name=topics[0] if topics else None)


def csharp_entries(src):
    items = attributes(src)
    spans = class_values(src, items, ("Route",), ("template",))
    declared = {i["decl"]: i["args"] for i in items if i["name"] == "Route"}
    verbs = {i["decl"] for i in items if i["name"].startswith("Http")}
    for item in items:
        verb = re.fullmatch(r"Http(Get|Post|Put|Patch|Delete|Head|Options)", item["name"])
        if verb:
            routes = values(src, item["args"], "template")
            if routes == [""] and item["decl"] in declared:
                routes = values(src, declared[item["decl"]], "template")
        elif item["name"] == "Route" and item["decl"] not in verbs:
            routes = values(src, item["args"], "template")
        else:
            continue
        absolute = [route for route in routes if route and route.startswith(("/", "~/"))]  # overrides the class route
        add_routes(src, "aspnet", item, verb.group(1).upper() if verb else None, absolute, [])
        add_routes(src, "aspnet", item, verb.group(1).upper() if verb else None,
                   [route for route in routes if route not in absolute], spans)
    groups = {}
    for match in src.find(r"\b(\w+)\s*=\s*([\w.]+)\s*\.\s*MapGroup\("):
        _, args = src.call(match.end() - 1)
        found = src.literals(args[0]) if args else None
        if found:
            groups[match.group(1)] = join(groups.get(match.group(2), ""), found[0])
    for match in src.find(r"(?<![\w.])([\w.]+)\s*\.\s*Map(Get|Post|Put|Patch|Delete)\("):
        receiver = match.group(1).split(".")[-1]
        _, args = src.call(match.end() - 1)
        routes = src.literals(args[0]) if len(args) > 1 else None
        if receiver in groups or plausible(receiver) or re.search(r"(?i)(?:group|endpoints|builder)$", receiver):
            for route in routes or []:
                if route.startswith("/"):
                    src.add("http", "aspnet", match.start(), match.group(2).upper(), route,
                            handler_name(src, args[-1]), groups.get(receiver))


# Python

def python_target(src, pos):
    """Match for the function or class under a decorator, past any further decorators."""
    while True:
        pos = src.skip_space(pos)
        match = re.compile(r"@[\w.]+[ \t]*(\()?").match(src.bare, pos)
        if not match:
            break
        pos = src.close(match.end() - 1) if match.group(1) else match.end()
        if pos is None:
            return None
    return re.compile(r"(?:async\s+def|def|class)\s+(\w+)").match(src.bare, pos)


def python_routers(src):
    """Record every variable built from a router constructor, and every mount call."""
    for match in src.find(r"\b(\w+)\s*(?::\s*[\w.]+\s*)?=\s*(?:\w+\.)?(APIRouter|Blueprint|FastAPI|Flask|Starlette|Quart)\("):
        span = src.named(src.call(match.end() - 1)[1], "prefix", "url_prefix")
        root = match.group(2) not in ("APIRouter", "Blueprint")
        src.routers[match.group(1)] = (constant(src, span) if span else "", root, match.start())
    for match in src.find(r"(?<![\w.])([\w.]+)\.(include_router|register_blueprint|mount)\("):
        _, args = src.call(match.end() - 1)
        span, flask = src.named(args, "prefix", "url_prefix"), match.group(2) == "register_blueprint"
        target = src.positional(args) or src.named(args, "router", "blueprint")
        if match.group(2) == "mount":
            target, span = (args[1], args[0]) if len(args) > 1 and src.positional(args) else (None, None)
            target = src.named([target], "app") or target if target else None
            if not target or not re.fullmatch(r"[\w.]+", src.code[target[0]:target[1]]):
                continue  # StaticFiles(...) and the like hold no routes
        if target:
            prefix = constant(src, span) if span else "" if "**" not in src.bare[args[0][0]:args[-1][1]] else None
            src.mounts.append({"pos": match.start(), "parent": match.group(1), "target": target, "prefix": prefix,
                               "replace": flask and bool(span)})


def python_entries(src):
    python_routers(src)
    web = src.imports("fastapi", "flask", "sanic", "quart", "bottle", "starlette", "aiohttp", "litestar")
    for match in re.finditer(r"^[ \t]*@([\w.]+)[ \t]*(\()?", src.bare, re.M):
        pos = match.start(1) - 1
        end, args = src.call(match.end() - 1) if match.group(2) else (match.end(1), [])
        if end is not None:
            python_decorator(src, pos, match.group(1), args, end, web)
    if src.path.name == "urls.py" or "urlpatterns" in src.bare and "django" in src.code:
        django_urls(src)
    if "rest_framework" in src.code:
        for match in src.find(r"\b(\w*[rR]outer)\.register\("):
            _, args = src.call(match.end() - 1)
            route = src.literals(args[0]) if len(args) > 1 else None
            if route:
                entry = src.add("http", "django-rest-framework", match.start(), None, route[0], handler_name(src, args[1]))
                src.urls.append({"pos": match.start(), "key": match.group(1), "route": route[0], "entry": entry, "view": args[1]})
    for match in src.find(r"(?<![\w.])([\w.]+)\.(?:add_command|add_typer)\(\s*([\w.]+)"):
        src.groups.append(match.groups())
    for match in src.find(r"\.basic_consume\("):
        _, args = src.call(match.end() - 1)
        queue, callback = src.named(args, "queue"), src.named(args, "on_message_callback")
        topics = src.literals(queue) if queue else None
        src.add("listener", "pika", match.start(), handler=handler_name(src, callback) if callback else None,
                name=topics[0] if topics else None)
    if src.imports("kafka", "aiokafka", "confluent_kafka"):
        for match in src.find(r"\b(?:AIO)?KafkaConsumer\(|\b\w*consumer\.subscribe\("):
            _, args = src.call(match.end() - 1)
            for topic in (src.literals(args[0]) or []) if args else []:
                src.add("listener", "kafka", match.start(), name=topic)
    for match in src.find(r"^if\s+__name__\s*==\s*[\"']__main__[\"']\s*:", re.M):
        block = "\n".join(src.bare[match.end():].split("\n")[:4])
        called = re.match(r"\s*(?:(?:raise\s+|sys\.)?(?:SystemExit|exit)\(|asyncio\.run\()*\s*([A-Za-z_][\w.]*)\(", block)
        src.add("command", "python", match.start(), handler=called.group(1) if called else None)
    if re.search(r"(^|/)management/commands/[^_/][^/]*\.py$", src.name):
        for match in src.find(r"^class\s+Command\b", re.M):
            handle = class_methods(src, match.start()).get("handle")
            src.add("command", "django", match.start() if handle is None else handle,
                    handler="Command" if handle is None else "Command.handle", name=src.path.stem)


def python_decorator(src, pos, dotted, args, end, web):
    receiver, _, last = dotted.rpartition(".")
    base = receiver.split(".")[-1]
    first = (src.literals(args[0]) or [None]) if args else [None]
    target = python_target(src, end)
    handler = target.group(1) if target else None
    if receiver and last in VERBS.split("|") + ["route", "api_route", "websocket"]:
        method = last.upper()
        if last in ("route", "api_route"):
            span = src.named(args, "methods")
            listed = src.literals(span) if span else ["GET"]
            method = "|".join(item.upper() for item in listed) if listed else None
        for route in first:
            known = base in src.routers or plausible(base)
            if route is not None and (route.startswith("/") or route == "" and known):
                src.add("http", web or ("flask" if last == "route" else "fastapi"), pos, method, route, handler,
                        src.routers.get(base, (None,))[0], router=receiver)
    elif last == "api_view":
        listed = src.literals(args[0]) if args else ["GET"]
        src.add("http", "django-rest-framework", pos, "|".join(listed) if listed else None, None, handler)
    elif last == "shared_task" or last == "task" and receiver and not src.imports("huey", "procrastinate", "taskiq", "invoke"):
        if last == "shared_task" or "celery" in src.code.lower() or base == "app":
            src.add("job", "celery", pos, handler=handler)
    elif dotted == "dramatiq.actor" or dotted == "actor" and src.imports("dramatiq"):
        src.add("listener", "dramatiq", pos, handler=handler)
    elif last == "agent" and receiver and src.imports("faust"):
        src.add("listener", "faust", pos, handler=handler, name=first[0])
    elif last == "subscriber" and receiver and src.imports("faststream"):
        src.add("listener", "faststream", pos, handler=handler, name=first[0])
    elif "consumer" in last.lower() and src.imports("kafka", "aiokafka", "confluent_kafka", "faust"):
        src.add("listener", "kafka", pos, handler=handler, name=first[0])
    elif last == "command":
        library = "flask" if base == "cli" and "." in receiver else src.imports("typer", "click")
        if not library and base in ("app", "cli") and not src.imports("slack_bolt", "discord") and not (first[0] or "").startswith("/"):
            library = "typer" if base == "app" else "click"
        if library or receiver == "click":
            entry = src.add("command", library or "click", pos, handler=handler, name=first[0])
            src.groups.append((receiver, entry))
    elif last == "group" and handler:
        src.groups.append((receiver, handler))


def class_methods(src, pos):
    """Offset of each method defined directly in the module-level class at `pos`."""
    after = re.compile(r"^[^\s\x01)\]}]", re.M).search(src.bare, pos + 1)
    found = list(re.compile(r"^([ \t]+)((?:async[ \t]+)?def[ \t]+(\w+))", re.M).finditer(
        src.bare, pos, after.start() if after else len(src.bare)))
    inner = min((len(m.group(1)) for m in found), default=0)
    return {m.group(3): m.start(2) for m in found if len(m.group(1)) == inner}


def django_urls(src):
    """Record each path() with the list that holds it, so includes can be joined later."""
    assigned = [(m.start(), m.group(1)) for m in re.finditer(
        r"^(?:(?=\w)|[ \t]+(?=urlpatterns\b))(\w+)[ \t]*(?::[^=\n]+)?\+?=(?!=)", src.bare, re.M)]
    nested, translated = [], [(m.end() - 1, src.close(m.end() - 1) or 0) for m in src.find(r"\bi18n_patterns\(")]
    for match in src.find(r"(?<![\w.])(?:path|re_path|url)\("):
        end, args = src.call(match.end() - 1)
        if len(args) < 2:
            continue
        pos, route = match.start(), constant(src, args[0])
        holder = max((span for span in nested if span[0] < pos < span[1]), default=None)
        before = [name for start, name in assigned if start < pos]
        item = {"pos": pos, "route": route, "entry": None, "view": args[1], "include": None,
                "key": holder[0] if holder else before[-1] if before else "urlpatterns",
                "translated": not holder and any(first < pos < last for first, last in translated)}
        view = re.match(r"([\w.]+)(\s*\()?", src.code[args[1][0]:args[1][1]])
        if view and view.group(1).split(".")[-1] == "include" and view.group(2):
            inner = src.call(args[1][0] + view.end() - 1)[1]
            span = inner[0] if inner else None
            if span and src.bare[span[0]] == "(":  # include((patterns, "app_name"))
                span = (src.split(span[0] + 1, span[1] - 1) or [None])[0]
            item["include"] = span or args[1]
            nested.append((pos, end))
        elif route is not None:
            handler = re.sub(r"\.as_view$", "", view.group(1)) if view and view.group(1) != "lambda" else None
            item["entry"] = src.add("http", "django", pos, None, route, handler)
        src.urls.append(item)


# Node

SERVERS = ("express", "fastify", "@koa/router", "koa-router", "koa", "hono", "restify", "polka")
BROKERS = ("kafkajs", "node-rdkafka", "mqtt", "amqplib", "ioredis", "redis", "nats", "@google-cloud/pubsub")


def node_entries(src):
    if "@nestjs/" in src.code:
        nest_entries(src)
    next_entries(src)
    server = src.imports(*SERVERS)
    framework = "koa" if server and "koa" in server else server
    routers = src.routers
    for match in src.find(r"\b([\w$]+)\s*(?::\s*[\w.]+\s*)?=\s*(?:new\s+|await\s+)?"
                          r"(express(?:\.Router)?|Router|KoaRouter|Koa|[fF]astify|Hono|restify\.createServer)\s*(?:<[^()]{0,120}>\s*)?\("):
        _, args = src.call(match.end() - 1)
        inner = src.split(args[0][0] + 1, args[0][1] - 1) if args and src.bare[args[0][0]] == "{" else []
        span = src.named(inner, "prefix")
        routers[match.group(1)] = (constant(src, span) if span else "", "Router" not in match.group(2), match.start())
    verb = r"\s*\.\s*(" + VERBS + r"|del|all|route)\s*(?:<[^()]{0,120}>\s*)?\("
    for match in src.find(r"(?<![\w$.)])((?:[\w$]+\.)*[\w$]+)" + verb):
        base = match.group(1).split(".")[-1]
        if base in routers or plausible(base):
            node_calls(src, match, verb, base, framework or ("fastify" if base == "fastify" else "express-style"),
                       routers.get(base, (None,))[0], bool(server) or base in routers)
    node_mounts(src)
    node_background(src)


# A first argument that names a path rather than middleware.
PATH_NAME = re.compile(r"(?i)(?:path|prefix|base|url|version|root)$|^[\w$.]*[A-Z][A-Z0-9_]+$|^api")


def node_mounts(src):
    """Record app.use('/x', router) and the calls chained on it."""
    if not re.search(r"\.\s*(?:use|route)\s*\(", src.bare):
        return
    for match in src.find(r"(?<![\w$.)])((?:[\w$]+\.)*[\w$]+)(?=\s*\.\s*(?:use|route|" + VERBS + r"|all|del)\s*\()"):
        end = match.end()
        while end is not None:
            call = re.compile(r"\s*\.\s*([\w$]+)\s*\(").match(src.bare, end)
            if not call:
                break
            end, args = src.call(call.end() - 1)
            if call.group(1) == "use" and args or call.group(1) == "route" and len(args) == 2:
                prefixes, targets = mount_paths(src, args)
                src.mounts += [{"pos": call.start(1), "parent": match.group(1), "target": target, "prefix": prefix, "replace": False}
                               for prefix in prefixes for target in targets
                               if not re.search(r"\.allowedMethods\([^()]*\)$", src.bare[target[0]:target[1]])]


def mount_paths(src, args):
    """(prefixes, router arguments); a prefix is None when the path is not a literal."""
    first, text = args[0], src.code[args[0][0]:args[0][1]]
    listed = src.literals(first)
    if listed is None:
        value = constant(src, first)
        listed = None if value is None else [value]
    if listed:
        return [None if re.search(r"[*()]", path) else path for path in listed], args[1:]
    computed = src.bare[first[0]] == IN_STRING or re.match(r"[\w$.]+\s*\+", text)
    if len(args) > 1 and (computed or re.fullmatch(DOTTED, text) and PATH_NAME.search(text)):
        return [None], args[1:]
    return [""], args


def node_target(text):
    """(module, names) for a router argument: a name, a member, or an inline require()."""
    text = re.sub(r"\s*\.\s*(?:routes|middleware)\(\)$", "", text)
    match = re.fullmatch(r"require\(\s*['\"]([^'\"]+)['\"]\s*\)((?:\.[\w$]+)*)", text)
    if match:
        return match.group(1), [part for part in match.group(2).split(".") if part]
    return (None, re.sub(r"^this\.", "", text).split(".")) if re.fullmatch(DOTTED, text) else (None, [])


def node_calls(src, match, verb, base, framework, prefix, certain):
    """One call and the calls chained on it: router.get(...).post(...), router.route('/x').get(...)."""
    shared = None
    while match:
        name, pos = match.group(match.lastindex), match.start(match.lastindex)
        end, args = src.call(match.end() - 1)
        if end is None:
            return
        method = None if name == "all" else "DELETE" if name == "del" else name.upper()
        if name == "route" and args and src.bare[args[0][0]] == "{":
            options = src.split(args[0][0] + 1, args[0][1] - 1)
            url, verbs, handler = src.named(options, "url", "path"), src.named(options, "method"), src.named(options, "handler")
            for route in (src.literals(url) or []) if url else []:
                listed = src.literals(verbs) if verbs else None
                src.add("http", framework, pos, "|".join(listed).upper() if listed else None, route,
                        handler_name(src, handler) if handler else None, prefix, router=base)
        elif name == "route":
            shared = src.literals(args[0]) if len(args) == 1 else None
        elif args:
            routes = shared if shared else src.literals(args[0]) if len(args) > 1 else None
            handler = handler_name(src, args[-1])
            # `api.post('/x', data)` is usually a client call, so that name needs a server import or a function.
            inline = re.search(r"=>|\bfunction\b", src.bare[args[-1][0]:args[-1][1]])
            if routes and all(r.startswith("/") for r in routes) and (base != "api" or certain or inline):
                for route in routes:
                    src.add("http", framework, pos, method, route, handler, prefix, router=base)
        match = re.compile(verb).match(src.code, end)


def next_entries(src):
    app = re.search(r"(?:^|/)app/((?:.+/)?)route\.[cm]?[jt]sx?$", src.name)
    page = re.search(r"(?:^|/)pages/(api/.+)\.[cm]?[jt]sx?$", src.name)
    if app:
        parts = [p for p in app.group(1).split("/") if p and not re.match(r"\(.*\)$|@", p)]
        route = "/" + "/".join(parts)
        methods = r"(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\b"
        for match in src.find(r"\bexport\s+(?:async\s+)?(?:function|const|let|var)\s+" + methods):
            src.add("http", "nextjs", match.start(), match.group(1), route, match.group(1))
        for match in src.find(r"\bexport\s*(?:const\s*)?\{([^{}]*)\}"):
            for name in re.finditer(r"(?:^|,|\bas\s)\s*" + methods + r"(?!\s+as\b)", match.group(1)):
                src.add("http", "nextjs", match.start(1) + name.start(1), name.group(1), route, name.group(1))
    elif page:
        route = "/" + re.sub(r"/index$", "", page.group(1))
        default = r"(?:\bexport\s+default|\bmodule\.exports\s*=)\s+(?!\{|class\b)(?:async\s+)?(?:function\s*([\w$]*)|([\w$]+)\s*(?:;|$)|)"
        for match in src.find(default, re.M):
            src.add("http", "nextjs", match.start(), None, route, match.group(1) or match.group(2) or None)


def node_background(src):
    def last_name(args):
        return handler_name(src, args[-1]) if len(args) > 1 else None

    def first_literal(args):
        found = src.literals(args[0]) if args else None
        return found[0] if found else None

    for match in src.find(r"\b(?:cron|nodeCron)\.schedule\(|\bschedule\.scheduleJob\(|\bnew\s+CronJob\("):
        _, args = src.call(match.end() - 1)
        if len(args) > 1 or "CronJob" in match.group(0) and args:
            framework = "node-schedule" if "scheduleJob" in match.group(0) else "cron" if "CronJob" in match.group(0) else "node-cron"
            src.add("job", framework, match.start(), handler=last_name(args))
    if src.imports("bullmq"):
        for match in src.find(r"\bnew\s+Worker\s*(?:<[^()]{0,120}>\s*)?\("):
            _, args = src.call(match.end() - 1)
            src.add("job", "bullmq", match.start(), handler=handler_name(src, args[1]) if len(args) > 1 else None,
                    name=first_literal(args))
    bull = src.imports("bull", "bullmq")
    if bull:
        queues = {m.group(1) for m in src.find(r"\b([\w$]+)\s*=\s*new\s+(?:Queue|Bull)\s*[<(]")}
        for match in src.find(r"\b([\w$]+)\.process\("):
            if match.group(1) in queues or match.group(1).lower().endswith("queue"):
                _, args = src.call(match.end() - 1)
                src.add("job", bull, match.start(), handler=handler_name(src, args[-1]) if args else None, name=first_literal(args))
    broker = src.imports(*BROKERS)
    for match in src.find(r"(?<![\w$])([\w$]+)\.(run|subscribe|consume)\("):
        consumer = match.group(1).lower().endswith("consumer")
        _, args = src.call(match.end() - 1)
        if match.group(2) == "run":
            if consumer:
                src.add("listener", broker or "node-consumer", match.start())
            continue
        if not args or not (consumer or broker) or match.group(2) == "consume" and broker != "amqplib":
            continue
        span = args[0]
        if src.bare[span[0]] == "{":
            span = src.named(src.split(span[0] + 1, span[1] - 1), "topic", "topics", "queue")
        for topic in (src.literals(span) or []) if span else []:
            src.add("listener", broker or "node-consumer", match.start(), handler=last_name(args), name=topic)


# Go, PHP, Ruby

def go_entries(src):
    imported = next((label for module, label in (("gin-gonic/gin", "gin"), ("labstack/echo", "echo"), ("go-chi/chi", "chi"),
                                                 ("gofiber/fiber", "fiber"), ("gorilla/mux", "gorilla-mux"))
                     if module in src.code), None)
    routers = []  # (offset, variable, prefix); a later assignment in the same function replaces an earlier one

    def lookup(name, pos):
        for start, variable, prefix in reversed(routers):
            if start < pos and variable == name and not re.search(r"^func\b", src.bare[start:pos], re.M):
                return True, prefix
        return False, None

    for match in src.find(r"\b(\w+)\s*:?=\s*(?:(?:gin|echo|chi|fiber|mux|http)\.(?:Default|New\w*)\(|([\w.]+)\.(?:Group|PathPrefix)\()"):
        prefix = None
        if match.group(2):
            _, args = src.call(match.end() - 1)
            found = src.literals(args[0]) if args else None
            prefix = join(lookup(match.group(2), match.start())[1] or "", found[0]) if found else None
        routers.append((match.start(), match.group(1), prefix))

    calls = (r"(?<![\w.)])((?:\w+\.)*\w+)\.(HandleFunc|Handle|MethodFunc|Method|Any"
             r"|GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS|Get|Post|Put|Patch|Delete|Head|Options)\(")
    for match in src.find(calls):
        receiver, call = match.group(1).split(".")[-1], match.group(2)
        known, prefix = lookup(match.group(1), match.start())
        end, args = src.call(match.end() - 1)
        listed = src.literals(args[0]) if len(args) > 1 else None
        if not listed:
            continue
        route, method = listed[0], None if call.startswith(("Handle", "Method")) or call == "Any" else call.upper()
        router = known or plausible(receiver) or receiver.lower().endswith("mux")
        if call.startswith(("Handle", "Method")):
            router = router or call == "HandleFunc" or match.group(1) == "http"
            pattern = re.fullmatch(r"([A-Z]+) +(/.*)", route)  # net/http since Go 1.22
            if pattern:
                method, route = pattern.groups()
            elif re.fullmatch(r"[A-Z]+", route) and len(args) > 2:  # Handle("GET", "/x", h)
                method, route = route, (src.literals(args[1]) or [""])[0]
            chained = re.compile(r"\s*\.Methods\(").match(src.bare, end)
            verbs = [src.literals(span) for span in src.call(chained.end() - 1)[1]] if chained else []
            method = "|".join(v[0] for v in verbs if v) or method
        if router and (route.startswith("/") or route == "" and prefix):
            default = "net/http" if call.startswith("Handle") else "go-router"
            src.add("http", imported or default, match.start(), method, route, handler_name(src, args[-1]), prefix)
    if re.search(r"cron", src.code):
        for match in src.find(r"\b[\w.]+\.Add(?:Func|Job)\("):
            _, args = src.call(match.end() - 1)
            if len(args) > 1:
                src.add("job", "go-cron", match.start(), handler=handler_name(src, args[-1]))
    if re.search(r"^package\s+main\b", src.bare, re.M):
        for match in src.find(r"^func\s+main\s*\(\s*\)", re.M):
            src.add("command", "go", match.start(), handler="main")


def php_entries(src):
    for match in src.find(r"\bRoute::(" + VERBS + r"|any|match|resource|apiResource)\("):
        call = match.group(1)
        _, args = src.call(match.end() - 1)
        listed = src.literals(args[0]) if call == "match" and args else None
        args = args[1:] if call == "match" else args
        route = src.literals(args[0]) if len(args) > 1 else None
        if not route:
            continue
        target = src.code[args[1][0]:args[1][1]]
        pair = re.match(r"\[\s*([\w\\]+)::class\s*,\s*['\"](\w+)['\"]", target)
        single = re.match(r"['\"]([\w\\@]+)['\"]$|([\w\\]+)::class$", target)
        handler = "@".join(pair.groups()) if pair else (single.group(1) or single.group(2)) if single else None
        method = call.upper() if call in VERBS.split("|") else "|".join(listed).upper() if listed else None
        src.add("http", "laravel", match.start(), method, route[0], handler)


def ruby_entries(src):
    if not re.search(r"(^|/)(routes\.rb|config/routes/.+\.rb)$", src.name):
        return
    target = r"(?:\bto:|=>)\s*['\"]([\w/]+#\w+)['\"]"
    for match in src.find(r"^[ \t]*(get|post|put|patch|delete|match)[ \t(]+(['\"])([^'\"\n]+)\2([^\n]*)", re.M):
        handler = re.search(target, match.group(4))
        method = match.group(1).upper()
        if method == "MATCH":
            via = re.search(r"\bvia:\s*(\[[^\]]*\]|:\w+)", match.group(4))
            method = "|".join(re.findall(r"\w+", via.group(1))).upper() if via else None
        src.add("http", "rails", match.start(1), method, match.group(3), handler.group(1) if handler else None)
    for match in src.find(r"^[ \t]*root\b[ \t(]*(?:to:[ \t]*)?['\"]([\w/]+#\w+)['\"]", re.M):
        src.add("http", "rails", match.start() + match.group(0).index("root"), "GET", "/", match.group(1))
    for match in src.find(r"^[ \t]*(resources?)[ \t(]+(:\w+(?:[ \t]*,[ \t]*:\w+(?!\s*=>))*)", re.M):
        for name in re.findall(r":(\w+)", match.group(2)):  # expands to the conventional REST actions
            src.add("http", "rails", match.start(1), None, name)


# Configuration files

CRON = re.compile(r"(?:@(?:hourly|daily|midnight|weekly|monthly|yearly|annually|every\s+\S+)|(?:cron|rate)\([^)]*\)"
                  r"|[\d*?][\w*/,#?-]*(?:\s+[\w*/,#?-]+){4,5})")


def ancestors(lines, index):
    """YAML keys that enclose a line, nearest first, judged by indentation."""
    found, depth = [], len(lines[index]) - len(lines[index].lstrip(" -"))
    for line in reversed(lines[:index]):
        match = re.match(r"([ ]*)(?:- +)?([\w.-]+)\s*:", line)
        if match and len(match.group(1)) < depth:
            found.append(match.group(2))
            depth = len(match.group(1))
    return found


def yaml_document(text):
    """(whether it is a Kubernetes CronJob, its title match)."""
    kubernetes = bool(re.search(r"^kind:\s*[\"']?CronJob\b", text, re.M))
    title = r"^metadata:[ ]*\n(?:[ ]+[^\n]*\n)*?[ ]+name:[ ]*([\w.\"'-]+)[ ]*$" if kubernetes else r"^name:[ ]*([^\n]+?)[ ]*$"
    return kubernetes, re.search(title, text, re.M)


def yaml_entries(src):
    lines, serverless = src.code.split("\n"), bool(re.fullmatch(r"serverless(\.\w+)?\.ya?ml", src.path.name))
    sam = "AWS::Serverless::Function" in src.code or "AWS::Lambda::Function" in src.code
    starts = [0] + [m.start() for m in re.finditer(r"^---", src.code, re.M) if m.start()]
    documents = [yaml_document(src.code[first:last]) for first, last in zip(starts, starts[1:] + [len(src.code)])]
    offset = 0
    for index, line in enumerate(lines):
        pos, offset = offset, offset + len(line) + 1
        match = re.match(r"\s*(?:- +)?(schedule|cron|rate)\s*:\s*(.*?)\s*$", line, re.I)
        if match and match.group(2):
            value = match.group(2).strip("'\"").strip()
            kubernetes, title = documents[bisect.bisect_right(starts, pos) - 1]
            if CRON.fullmatch(value) or kubernetes and match.group(1) == "schedule":
                workflow = re.search(r"(^|/)\.github/workflows/", src.name)
                framework = ("kubernetes" if kubernetes else "github-actions" if workflow
                             else "serverless" if serverless else "aws-sam" if sam else "yaml-schedule")
                titled = title and (kubernetes or workflow)
                src.add("job", framework, pos, name=title.group(1).strip("'\"") if titled else None)
        match = re.match(r"\s+(handler|Handler)\s*:\s*[\"']?([\w./:-]+)[\"']?\s*$", line) if serverless or sam else None
        if match:
            above = ancestors(lines, index)
            if serverless and above[-1:] == ["functions"] and len(above) == 2:
                src.add("listener", "serverless", pos, handler=match.group(2), name=above[0])
            elif sam and above[:1] == ["Properties"] and len(above) > 1:
                src.add("listener", "aws-sam", pos, handler=match.group(2), name=above[1])


def package_entries(src):
    try:
        data = json.loads(src.text)
    except ValueError:
        return
    if not isinstance(data, dict):
        return
    depth, section = 0, None
    for match in re.finditer(r'("(?:\\.|[^"\\])*")(\s*:)?|[{}\[\]]', src.text):
        if not match.group(1):
            depth += 1 if match.group(0) in "{[" else -1
        elif match.group(2):
            key = json.loads(match.group(1))
            if depth == 1:
                section = key
                if key == "bin" and isinstance(data.get("bin"), str):
                    name = data.get("name")
                    src.add("command", "npm-bin", match.start(), name=name if isinstance(name, str) else None)
            elif depth == 2 and section in ("bin", "scripts") and isinstance(data.get(section), dict):
                entry = src.add("command", "npm-bin" if section == "bin" else "npm-script", match.start(), name=key)
                if entry and section == "scripts":
                    src.tasks.append((entry, data["scripts"].get(key)))


RUNNERS = {"node", "nodejs", "tsx", "ts-node", "ts-node-esm", "bun", "deno", "python", "python3"}
RUNNER_VALUES = {"-r", "--require", "--import", "--loader", "--experimental-loader", "-P", "--project", "--tsconfig", "--env-file",
                 "-C", "--conditions", "-W", "-X", "--config"}
SOURCE_FILE = re.compile(r"\.(?:[cm]?[jt]sx?|py)$")


def script_files(command):
    """Relative paths of the source files that a package.json script runs directly."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split, lexer.commenters = True, ""
        words = list(lexer)
    except ValueError:
        return []
    found, folder, segment = [], ".", []
    for word in words + [";"]:
        if not re.fullmatch(r"[;&|()<>]+", word):
            segment.append(word)
            continue
        if len(segment) == 2 and segment[0] == "cd":
            folder = os.path.join(folder, segment[1])
        name = script_file(segment)
        if name:
            found.append(os.path.join(folder, name))
        segment = []
    return found


def script_file(words):
    """The file one command runs, past environment wrappers, or None when it only calls a tool."""
    while words and (words[0] in ("cross-env", "npx", "dotenv", "env") or re.match(r"[A-Za-z_]\w*=", words[0])):
        words = words[words.index("--") + 1:] if words[0] == "dotenv" and "--" in words else words[1:]
    if not words or words[0] not in RUNNERS:
        return None
    words = words[1:]
    if words and words[0] in ("run", "watch"):
        words = words[1:]
    while words and words[0].startswith("-"):
        if words[0] in ("-e", "--eval", "-p", "--print", "-c", "-m", "--test"):
            return None
        words = words[2:] if words[0] in RUNNER_VALUES else words[1:]
    return words[0] if words and SOURCE_FILE.search(words[0]) else None


def pyproject_entries(src):
    section, offset = "", 0
    for line in src.text.split("\n"):
        pos, offset = offset, offset + len(line) + 1
        header = re.match(r"\s*\[\s*([^\[\]]+?)\s*\]", line)
        if header:
            section = header.group(1)
        script = re.match(r"\s*[\"']?([\w.-]+)[\"']?\s*=\s*[\"']([\w.:]+)[\"']", line)
        if script and section in ("project.scripts", "project.gui-scripts", "tool.poetry.scripts"):
            entry = src.add("command", "python-script", pos, handler=script.group(2), name=script.group(1))
            src.scripts.append((entry, script.group(2)))


def extract(name, text):
    """Every entry point found in one file, before mounts in other files are joined."""
    return parse(name, text).entries


def parse(name, text):
    src = Source(name, text)
    if src.path.name == "package.json":
        package_entries(src)
    elif src.path.name == "pyproject.toml":
        pyproject_entries(src)
    elif src.suffix in JVM:
        jvm_entries(src)
    elif src.suffix in NODE:
        node_entries(src)
    elif src.suffix in YAML:
        yaml_entries(src)
    else:
        {".py": python_entries, ".go": go_entries, ".php": php_entries, ".rb": ruby_entries, ".cs": csharp_entries}[src.suffix](src)
    return src


# Mounts and definitions across files

PYTHON_IMPORT = re.compile(r"^[ \t]*(?:from[ \t]+(\.*)([\w.]*)[ \t]+import[ \t]+(\([^)]*\)|(?:[^\n\\]|\\\n)+)|import[ \t]+([^\n]+))", re.M)
NODE_FILES = [end for base in ("", "/index") for end in (base + s for s in
              (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"))]
VIEW_WRAPPERS = {"csrf_exempt", "csrf_protect", "login_required", "never_cache", "cache_page", "cache_control", "permission_required",
                 "user_passes_test", "staff_member_required", "transaction.atomic", "xframe_options_exempt", "ensure_csrf_cookie"}
VIEW_DECORATORS = {"require_GET": "GET", "require_POST": "POST", "require_safe": "GET|HEAD"}
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


class Linker:
    """Follows imports between the scanned files to join mounts and to locate handlers."""

    def __init__(self, sources):
        self.files = {src.name: src for src in sources}
        self.folders = {parent.as_posix() for src in sources if src.suffix == ".py" for parent in src.path.parents}
        self.nodes, self.edges, self.known = {}, {}, {}
        self.notes = {}  # text -> files it concerns
        self.unclear = {}  # file -> note for a mount that reaches the file but no particular router
        self.cache = {}
        self.replaced, self.resolved = {}, set()

    def note(self, src, pos, text, *files):
        line = "{}:{}: {}".format(src.name, src.line(pos), text)
        self.notes.setdefault(line, set()).update((src.name,) + files)

    # Python names

    def python_names(self, src):
        """(names defined, imports, star imports) of one module; import: local name -> (dots, module, name)."""
        if src.name not in self.cache:
            defined = {m.group(1) or m.group(2) for m in re.finditer(
                r"^[ \t]*(?:(?:async[ \t]+)?def|class)[ \t]+(\w+)|^[ \t]*(\w+)[ \t]*(?::[^=\n]+)?\+?=(?!=)", src.bare, re.M)}
            imports, stars = {}, []
            for match in PYTHON_IMPORT.finditer(src.bare):
                dots, module, names, plain = match.groups()
                for part in re.sub(r"[()\\]", " ", names or plain).split(","):
                    words = part.split()
                    if words == ["*"]:
                        stars.append((len(dots), module))
                    elif words and names:
                        imports[words[-1]] = (len(dots), module, words[0])
                    elif words and len(words) == 3:
                        imports[words[2]] = (0, words[0], None)
                    elif words:
                        imports[words[0].split(".")[0]] = (0, words[0].split(".")[0], None)
            self.cache[src.name] = defined, imports, stars
        return self.cache[src.name]

    def module_file(self, base):
        return next((name for name in (base + ".py", (base + "/" if base else "") + "__init__.py") if name in self.files), None)

    def module(self, src, dots, dotted):
        """Path without suffix for a module or package in this project, or None."""
        tail = dotted.replace(".", "/")
        folders = [parent.as_posix() for parent in src.path.parents]
        if dots:
            tries = [folders[dots - 1]] if dots <= len(folders) else []
        else:
            tries = folders + [f + "/src" if f != "." else "src" for f in folders]
        for folder in tries:
            base = "/".join(part for part in ("" if folder == "." else folder, tail) if part)
            if self.module_file(base) or base in self.folders or not base:
                return base
        if not dots and "/" in tail:
            ends = {re.sub(r"(/__init__)?\.py$", "", n) for n in self.files if n.endswith(("/" + tail + ".py", "/" + tail + "/__init__.py"))}
            if len(ends) == 1:
                return ends.pop()
        return None

    def python_name(self, src, parts, depth=0):
        """(file, name) where a dotted name is defined, (file, None) for a module, or None."""
        defined, imports, stars = self.python_names(src)
        if depth > 12 or not parts:
            return None
        if parts[0] in imports:
            dots, module, name = imports[parts[0]]
            base = self.module(src, dots, module)
            return None if base is None else self.python_member(base, ([name] if name else []) + parts[1:], depth + 1, src.name)
        if parts[0] in defined:
            return (src.name, parts[0]) if len(parts) == 1 else None
        for dots, module in stars:
            base = self.module(src, dots, module)
            found = self.python_member(base, parts, depth + 1, src.name) if base is not None else None
            if found:
                return found
        return None

    def python_member(self, base, parts, depth, origin):
        name = self.module_file(base)
        if not parts:
            return (name, None) if name else None
        found = self.python_name(self.files[name], parts, depth) if name and name != origin else None
        below = (base + "/" if base else "") + parts[0]
        if not found and (self.module_file(below) or below in self.folders):
            found = self.python_member(below, parts[1:], depth + 1, None)
        return found

    def definition(self, name, symbol):
        """(kind, offset) of a module-level class, function, or assignment."""
        src = self.files[name]
        match = re.search(r"^(?:(class)|(?:async[ \t]+)?def)[ \t]+" + re.escape(symbol) + r"\b", src.bare, re.M)
        if match:
            return "class" if match.group(1) else "function", match.start()
        match = re.search(r"^" + re.escape(symbol) + r"[ \t]*(?::[^=\n]+)?=(?!=)[ \t]*", src.bare, re.M)
        return ("value", match.start()) if match else (None, None)

    # Node names

    def node_names(self, src):
        """(imports, exports, re-exported modules); values are (module or None, names)."""
        if src.name not in self.cache:
            imports, exports, stars = {}, {}, []

            def pairs(text, separator):
                for part in text.split(","):
                    words = re.split(separator, re.sub(r"^\s*type\s+", "", part).strip())
                    if re.fullmatch(r"[\w$]+", words[0]) and re.fullmatch(r"[\w$]+", words[-1]):
                        yield words[0], words[-1]

            for match in src.find(r"\bimport\s+(?:type\s+)?([^;'\"()]{1,2000}?)\s*from\s*['\"]([^'\"\n]+)['\"]"):
                clause, module = match.groups()
                single = re.match(r"([\w$]+)\s*(?:,|$)", clause)
                whole, group = re.search(r"\*\s*as\s+([\w$]+)", clause), re.search(r"\{([^{}]*)\}", clause)
                if single:
                    imports[single.group(1)] = (module, ["default"])
                if whole:
                    imports[whole.group(1)] = (module, [])
                for name, local in pairs(group.group(1), r"\s+as\s+") if group else ():
                    imports[local] = (module, [name])
            for match in src.find(r"\b(?:const|let|var|import)\s+(?:([\w$]+)|\{([^{}]*)\})\s*=\s*require\(\s*['\"]([^'\"\n]+)['\"]\s*\)((?:\.[\w$]+)*)"):
                members = [part for part in match.group(4).split(".") if part]
                if match.group(1):
                    imports[match.group(1)] = (match.group(3), members)
                for name, local in pairs(match.group(2) or "", r"\s*:\s*"):
                    imports[local] = (match.group(3), members + [name])
            for match in src.find(r"\bexport\s+(?:const|let|var)\s+([\w$]+)"):
                exports[match.group(1)] = (None, [match.group(1)])
            for match in src.find(r"\bexport\s*\{([^{}]*)\}(?:\s*from\s*['\"]([^'\"\n]+)['\"])?"):
                for name, public in pairs(match.group(1), r"\s+as\s+"):
                    exports[public] = (match.group(2), [name])
            for match in src.find(r"\bexport\s*\*\s*from\s*['\"]([^'\"\n]+)['\"]"):
                stars.append(match.group(1))
            whole = r"\b(?:export\s+default\s+|export\s*=\s*|module\.exports(?:\.([\w$]+))?\s*=\s*|exports\.([\w$]+)\s*=\s*)"
            for match in src.find(whole):
                name = match.group(1) or match.group(2) or "default"
                if src.bare[match.end():match.end() + 1] == "{" and src.close(match.end()):
                    for first, last in src.split(match.end() + 1, src.close(match.end()) - 1):
                        key, _, value = src.code[first:last].partition(":")
                        exports[key.strip()] = node_target((value or key).strip())
                else:
                    value = re.compile(r"(?:require\([^()\n]*\))?[\w$.]*(?:\(\))?").match(src.code, match.end()).group(0)
                    exports[name] = node_target(value)
            self.cache[src.name] = imports, exports, stars
        return self.cache[src.name]

    def node_file(self, src, module):
        if not module.startswith("."):
            return None
        base = os.path.normpath((src.path.parent / module).as_posix()).replace(os.sep, "/")
        bases = [base, re.sub(r"\.([cm]?)js$", "", base)]
        return next((b + end for b in bases for end in [""] + NODE_FILES if b + end in self.files), None)

    def node_name(self, src, module, parts, depth=0):
        """(file, variable) of the router that a name or a require() refers to, or None."""
        if depth > 12 or not module and not parts:
            return None
        if not module:
            if parts[0] in src.routers:
                return (src.name, parts[0]) if len(parts) == 1 else None
            if parts[0] not in self.node_names(src)[0]:
                return None
            module, names = self.node_names(src)[0][parts[0]]
            parts = names + parts[1:]
        name = self.node_file(src, module)
        if not name or self.files[name].suffix not in NODE:
            return None
        target = self.files[name]
        _, exports, stars = self.node_names(target)
        for key, rest in ((parts[0] if parts else "default", parts[1:]), (parts[1] if parts[:1] == ["default"] and parts[1:] else None, parts[2:])):
            if key in exports:
                found = self.node_name(target, exports[key][0], exports[key][1] + rest, depth + 1)
                if found:
                    return found
        for star in stars:
            found = self.node_name(target, star, parts, depth + 1)
            if found:
                return found
        return None

    # Routers and their mounts

    def router(self, src, dotted):
        parts = re.sub(r"^(?:self|this)\.", "", dotted).split(".")
        found = self.python_name(src, parts) if src.suffix == ".py" and parts[0] not in src.routers else None
        if src.suffix in NODE:
            found = self.node_name(src, None, parts)
        elif parts[0] in src.routers and len(parts) == 1:
            found = src.name, parts[0]
        return found if found in self.nodes else None

    def build(self):
        for src in self.files.values():
            for name, (prefix, root, pos) in src.routers.items():
                self.nodes[src.name, name] = {"own": prefix, "root": root, "src": src, "pos": pos, "label": name}
        for src in self.files.values():
            for mount in src.mounts:
                self.add_mount(src, mount)

    def add_mount(self, src, mount):
        text = src.code[mount["target"][0]:mount["target"][1]]
        if src.suffix == ".py":
            child = self.router(src, text) if re.fullmatch(r"[\w.]+", text) else None
        else:
            child = self.node_name(src, *node_target(text))
            child = child if child in self.nodes else None
        label = text if re.fullmatch(DOTTED, text) else "a computed router"
        if child:
            parent = self.router(src, mount["parent"])
            if not parent and re.search(r"(?:^|[a-z._])(?:app|application|App|server)$", mount["parent"]):
                parent = "application"  # passed in as a parameter: the application itself has no prefix
                self.nodes[parent] = {"own": "", "root": True}
            self.edges.setdefault(child, []).append((parent, mount["prefix"], mount["replace"], src, mount["pos"], label))
            return
        reached = self.reached_files(src, mount["target"])
        alias = src.suffix in NODE and any(self.node_names(src)[0].get(word, ("",))[0].startswith(("@/", "~/", "#"))
                                           for word in re.findall(r"[\w$]+", text))
        # In Node most arguments of use() are middleware, so only router-like ones deserve a note.
        if src.suffix == ".py" or reached or alias or mount["prefix"] != "" and re.search(r"(?i)rout", label):
            self.note(src, mount["pos"], "mount of {} not joined: the router could not be traced".format(label), *reached)
            for name in reached:
                self.unclear[name] = True

    def reached_files(self, src, span):
        """Files with routers that a mount argument imports from, without naming one router."""
        found = set()
        for match in re.compile(r"(?<![\w$.])[A-Za-z_$][\w$]*").finditer(src.bare, *span):
            if src.suffix == ".py":
                dots, module, name = self.python_names(src)[1].get(match.group(0), (0, None, None))
                base = self.module(src, dots, module) if module is not None else None
                below = base + "/" + name if base and name else None
                files = [self.module_file(b) for b in (below, base) if b is not None]
            else:
                module = self.node_names(src)[0].get(match.group(0), (None,))[0]
                files = [self.node_file(src, module)] if module else []
            found.update(name for name in files if name and name != src.name and self.files[name].routers)
        return found

    def paths(self, node, stack=()):
        """[(prefix or None, state)] with state "mounted", "root", or "unmounted"."""
        if node in self.known:
            return self.known[node]
        info, found = self.nodes[node], []
        glue = info.get("glue", join_prefixes)
        for parent, prefix, replace, src, pos, label in self.edges.get(node, []):
            reason = ("its prefix is not a literal" if prefix is None else "the prefix of the router itself is not a literal"
                      if info["own"] is None and not replace else "its parent could not be traced" if parent is None else None)
            if reason:
                self.note(src, pos, "mount of {} not joined: {}".format(label, reason), node[0])
                found.append((None, "mounted"))
            elif parent not in stack and parent != node:
                tail = prefix if replace else glue(prefix, info["own"])
                for above, state in self.paths(parent, stack + (node,)):
                    if state == "unmounted" and above is not None:
                        self.note(src, pos, "mount of {} not joined: its parent has no traced mount".format(label), node[0])
                    found.append((None if above is None or state == "unmounted" else glue(above, tail), "mounted"))
        if not self.edges.get(node):
            found = [(info["own"], "root" if info["root"] else "unmounted")]
            if not info["root"]:
                self.note(info["src"], info["pos"], "no mount of {} was traced; its routes are shown as declared".format(info["label"]))
        found = list(dict.fromkeys(found)) or [(None, "mounted")]
        if not stack:
            self.known[node] = found
        return found

    def link_routers(self):
        for src in self.files.values():
            for entry, receiver in src.links:
                node = self.router(src, receiver)
                if not node or entry["route"] is None:
                    continue
                declared, results = entry.get("declared_route", entry["route"]), []
                for prefix, state in self.paths(node):
                    if state == "unmounted" and self.files[node[0]].name in self.unclear:
                        prefix = None
                    if state == "root" and not prefix:
                        results.append(entry)
                    elif state == "unmounted" and prefix == "":
                        results.append(dict(entry, declared_route=declared, route_joined=False))
                    else:
                        full = None if prefix is None else join(prefix, declared)
                        if full and src.suffix in NODE and declared == "/" and prefix.strip("/"):
                            full = full.rstrip("/")  # Express and Koa match the mount path itself
                        results.append(rewrite(entry, full, declared, prefix))
                self.replaced[id(entry)] = results

    # Django

    def link_django(self):
        sources = [src for src in self.files.values() if src.urls]
        roots = set()
        for src in self.files.values():
            for match in src.find(r"^[ \t]*ROOT_URLCONF\s*=\s*", re.M) if src.suffix == ".py" and "ROOT_URLCONF" in src.bare else ():
                value = LITERAL.match(src.code, match.end())
                base = self.module(src, 0, value.group(1) or value.group(2) or "") if value else None
                roots.add(self.module_file(base) if base else None)
        roots.discard(None)
        for src in sources:
            for item in src.urls:
                self.nodes.setdefault((src.name, "urls", item["key"]), {
                    "own": "", "root": False, "src": src, "pos": item["pos"], "glue": str.__add__,
                    "label": item["key"] if isinstance(item["key"], str) else "an inline include"})
        for src in sources:
            for item in src.urls:
                if item.get("include"):
                    self.add_include(src, item)
            self.add_lists(src)
        lists = {node for node in self.nodes if node[1:] == ("urls", "urlpatterns")}
        if not roots:  # without a settings file, the root is a URLconf nobody includes that includes others
            free = {node[0] for node in lists if not self.edges.get(node)}
            roots = {name for name in free if any(i.get("include") for i in self.files[name].urls)} or (free if len(lists) == 1 else set())
        for node in lists:
            self.nodes[node]["root"] = node[0] in roots
        located = set()
        for src in sources:
            for item in src.urls:
                if item["entry"]:
                    views = self.views(src, item["view"]) or []
                    located |= {(view[2], view[1]) for view in views}
                    self.replaced[id(item["entry"])] = self.django_entries(src, item, views)
        for src in self.files.values():  # @api_view functions already listed with their URL
            for entry in src.entries:
                if entry["framework"] == "django-rest-framework" and entry["route"] is None and (src.name, entry["handler"]) in located:
                    self.replaced[id(entry)] = []

    def add_include(self, src, item):
        first, last = item["include"]
        text, target = src.code[first:last], None
        if src.bare[first] == "[":
            target = src.name, "urls", item["pos"]
        elif src.literals(item["include"]):
            base = self.module(src, 0, src.literals(item["include"])[0])
            target = self.module_file(base) if base else None
            target = (target, "urls", "urlpatterns") if target else None
        elif re.fullmatch(r"[\w.]+", text):
            target = self.url_list(src, text)
        if target in self.nodes:
            parent = None if item.get("translated") else (src.name, "urls", item["key"])
            self.edges.setdefault(target, []).append((parent, item["route"], False, src, item["pos"], self.nodes[target]["label"]))
        else:
            label = text.strip("\"'") if re.fullmatch(r"[\"']?[\w.]+[\"']?", text) else "a computed URLconf"
            self.note(src, item["pos"], "include of {} not joined: no such URLconf in the scanned files".format(label))

    def url_list(self, src, dotted):
        """The URL list or REST framework router that a name such as `patterns` or `router.urls` refers to."""
        for parts in (dotted.split("."), re.sub(r"\.urls$", "", dotted).split(".")):
            found = self.python_name(src, parts)
            if found and (found[0], "urls", found[1] or "urlpatterns") in self.nodes:
                return found[0], "urls", found[1] or "urlpatterns"
        return None

    def add_lists(self, src):
        """Lists combined by name, as in `urlpatterns = router.urls + extra`."""
        for match in re.finditer(r"^(\w+)[ \t]*(?::[^=\n]+)?\+?=(?!=)", src.bare, re.M):
            pos, token = match.end(), re.compile(r"[(\[{\n]|[A-Za-z_][\w.]*")
            while True:
                part = token.search(src.bare, pos)
                if not part or part.group(0) == "\n":
                    break
                pos = src.close(part.start()) or part.end() if part.group(0) in "([{" else part.end()
                target = self.url_list(src, part.group(0)) if part.group(0)[0] not in "([{" else None
                parent = src.name, "urls", match.group(1)
                if target and target != parent:
                    self.nodes.setdefault(parent, dict(self.nodes[target], src=src, pos=match.start(), label=match.group(1)))
                    self.edges.setdefault(target, []).append((parent, "", False, src, match.start(), self.nodes[target]["label"]))

    def django_entries(self, src, item, views):
        entry, results = item["entry"], []
        if item.get("translated"):
            self.note(src, item["pos"], "path inside i18n_patterns not joined: its language prefix is set at run time")
            paths = [(None, "mounted")]
        else:
            paths = self.paths((src.name, "urls", item["key"]))
        for prefix, state in paths:
            full = None if prefix is None or state == "unmounted" else "/" + (prefix + item["route"]).lstrip("/")
            joined = rewrite(entry, full, item["route"], prefix)
            for method, handler, name, pos in views:
                results.append(dict(joined, method=method, handler=handler, file=name, line=self.files[name].line(pos)))
            if not views:
                results.append(joined)
        return results

    def views(self, src, span, depth=0):
        """[(method, handler, file, offset)] for a view expression, or None when it cannot be traced."""
        first, last = span
        while True:  # csrf_exempt(view), cache_page(60)(view)
            call = re.compile(r"([\w.]+)\(").match(src.bare, first, last)
            if not call or call.group(1) not in VIEW_WRAPPERS:
                break
            end, args = src.call(call.end() - 1)
            if end is not None and end < last and src.bare[end] == "(":
                end, args = src.call(end)
            if end != last or not args:
                return None
            first, last = args[0]
        match = re.fullmatch(r"([\w.]+?)(?:\.as_view\(([\s\S]*)\))?", src.code[first:last])
        found = self.python_name(src, match.group(1).split(".")) if match and depth < 5 else None
        if not found or not found[1]:
            return None
        name, symbol = found
        target = self.files[name]
        kind, pos = self.definition(name, symbol)
        if kind == "class":
            methods = self.methods(name, symbol)
            actions = re.findall(r"['\"](" + "|".join(HTTP_METHODS) + r")['\"]\s*:\s*['\"](\w+)['\"]", match.group(2) or "")
            if match.group(2) is not None and not actions:
                actions = [(verb, verb) for verb in HTTP_METHODS if verb in methods]
            return [(verb.upper(), symbol + "." + action) + methods.get(action, (name, pos)) for verb, action in actions] or [
                (None, symbol, name, pos)]
        if kind == "function":
            return [(self.view_method(target, pos), symbol, name, pos)]
        value = re.compile(r"\w+[^=\n]*=\s*([\w.]+\.as_view)\(").match(target.bare, pos) if kind else None
        end = target.close(value.end() - 1) if value else None
        return self.views(target, (value.start(1), end), depth + 1) if end else None

    def methods(self, name, symbol, depth=0):
        """{method: (file, offset)} of a class, including base classes defined in this project."""
        kind, pos = self.definition(name, symbol)
        if kind != "class" or depth > 6:
            return {}
        src, found = self.files[name], {}
        header = re.compile(r"class\s+\w+\s*(\()?").match(src.bare, pos)
        for first, last in reversed(src.call(header.end() - 1)[1]) if header.group(1) else ():
            text = src.bare[first:last]
            base = self.python_name(src, text.split(".")) if re.fullmatch(r"[\w.]+", text) else None
            if base and base[1] and base != (name, symbol):
                found.update(self.methods(base[0], base[1], depth + 1))
        found.update({method: (name, start) for method, start in class_methods(src, pos).items()})
        return found

    def view_method(self, src, pos):
        """Method allowed by the decorators of the function at `pos`, or None when they do not say."""
        key = src.name, "decorators"
        if key not in self.cache:
            found = self.cache[key] = {}
            for match in re.finditer(r"^@([\w.]+)[ \t]*(\()?", src.bare, re.M):
                name = match.group(1).split(".")[-1]
                if name in VIEW_DECORATORS or name in ("require_http_methods", "api_view"):
                    end, args = src.call(match.end() - 1) if match.group(2) else (match.end(), [])
                    target = python_target(src, end) if end else None
                    listed = src.literals(args[0]) if args else ["GET"] if name == "api_view" else None
                    if target:
                        found[target.start()] = VIEW_DECORATORS.get(name) or ("|".join(listed).upper() if listed else None)
        return self.cache[key].get(pos)

    # Console and package.json scripts

    def command_groups(self):
        """The (file, name) of every click or typer group that has a listed sub-command, directly or below."""
        children = {}
        for src in self.files.values():
            for group, child in src.groups:
                parent = self.python_name(src, group.split(".")) if group else None
                if isinstance(child, str):
                    child = self.python_name(src, child.split("."))
                if parent and child:
                    children.setdefault(parent, []).append(child)
        commands = {(e["file"], e["handler"]) for src in self.files.values() for e in src.entries if e["framework"] in ("click", "typer")}
        listed, before = set(), None
        while before != len(listed):
            before = len(listed)
            listed |= {parent for parent, below in children.items()
                       if any(isinstance(child, dict) or child in commands or child in listed for child in below)}
        return listed

    def link_tasks(self):
        """Keep a package.json script only when it runs a scanned file, and point it at that file."""
        server = re.compile(r"\.listen\s*\(|\bcreateServer\s*\(|\bserve\s*\(|\buvicorn\.run\s*\(|\bapp\.run\s*\(")
        for src in self.files.values():
            for entry, command in src.tasks:
                results = self.replaced[id(entry)] = []
                for path in script_files(command) if isinstance(command, str) else []:
                    name = os.path.normpath((src.path.parent / path).as_posix()).replace(os.sep, "/")
                    target = self.files.get(name)
                    if not target or server.search(target.bare):
                        continue
                    main = re.search(r"^(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:(?:def|function)\s+main\s*\("
                                     r"|(?:const|let|var)\s+main\s*(?::[^=\n]+)?=)", target.bare, re.M)
                    results.append(dict(entry, handler="main" if main else target.path.stem, file=name,
                                        line=target.line(main.start()) if main else 1,
                                        declared_in="{}:{}".format(src.name, entry["line"])))

    def link_scripts(self):
        groups = self.command_groups()
        for src in self.files.values():
            for entry, target in src.scripts:
                module, _, symbol = target.partition(":")
                base = self.module(src, 0, module)
                found = self.python_member(base, symbol.split("."), 0, None) if base is not None and symbol else None
                kind, pos = self.definition(*found) if found and found[1] else (None, None)
                if not kind:
                    continue
                if found in groups:  # the sub-commands are the entrances
                    self.replaced[id(entry)] = []
                    continue
                source = self.files[found[0]]
                self.replaced[id(entry)] = [dict(entry, handler=found[1], file=found[0], line=source.line(pos))]
                for other in source.entries:  # the same function listed as a click command is one entrance
                    if other["framework"] in ("click", "typer") and other["handler"] == found[1] and kind == "function":
                        self.replaced[id(other)] = []


def join_prefixes(above, below):
    return join(above, below).rstrip("/") if above.strip("/") or below.strip("/") else ""


def rewrite(entry, full, declared, prefix):
    """A copy with the joined path, or with the declared path when the mount is unknown."""
    copy = {key: value for key, value in entry.items() if key != "prefix"}
    if full is not None and prefix.strip("/"):
        copy["prefix"] = prefix
    copy.update(route=declared if full is None else full, declared_route=declared, route_joined=full is not None)
    return copy


def link(sources):
    """([(entry, file that declares it)], notes) after joining mounts and locating handlers."""
    linker = Linker([src for src in sources if src.suffix in NODE or src.suffix == ".py" or src.scripts or src.tasks])
    linker.build()
    linker.link_routers()
    linker.link_django()
    linker.link_scripts()
    linker.link_tasks()
    pairs, seen = [], set()
    for src in sources:
        for entry in src.entries:
            for result in linker.replaced.get(id(entry), [entry]):
                key = tuple(result.get(k) for k in ("kind", "method", "route", "handler", "name", "file", "line"))
                if id(entry) not in linker.replaced or key not in seen:
                    seen.add(key)
                    pairs.append((result, src.name))
    return pairs, linker.notes


# Discovery and output

def discover(root):
    """Relative names from Git when the root is a work tree, else from a walk."""
    try:
        done = subprocess.run(["git", "-C", str(root), "-c", "core.fsmonitor=false", "ls-files", "-z", "--cached", "--others",
                               "--exclude-standard"], capture_output=True, timeout=60, check=False)
        names = {n for n in done.stdout.decode("utf-8", "surrogateescape").split("\0") if n} if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        names = None
    if names:  # an ignored folder inside another repository lists nothing, so it is walked instead
        return sorted(names)
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        found += [(Path(folder) / f).relative_to(root).as_posix() for f in files]
    return sorted(found)


def read(root, name):
    """(text, None) or (None, reason)."""
    path = root / name
    try:
        if path.is_symlink() or root not in path.resolve().parents:
            return None, "symlink"
        if path.stat().st_size > MAX_BYTES:
            return None, "over 512 KiB"
        data = path.read_bytes()
    except OSError:
        return None, "unreadable"
    return (None, "binary") if b"\0" in data else (data.decode("utf-8-sig", "replace").replace("\r\n", "\n"), None)


def scan(root, scopes=(), kinds=(), include_tests=False, limit=500):
    root = Path(root).resolve(strict=True)
    sources, scanned, skipped = [], 0, Counter()

    def selected(name):
        return not scopes or any(scope in ("", ".") or name == scope or name.startswith(scope + "/") for scope in scopes)

    for name in discover(root):
        path, wanted = Path(name), selected(name)
        if path.suffix.lower() not in SUFFIXES and path.name not in NAMES or SKIP_FILES.search(path.name):
            continue
        if not wanted and path.suffix.lower() not in NODE | {".py"} and path.name not in NAMES:
            continue  # outside --path, only files that can mount or define a selected entry are read
        if any(part in SKIP_DIRS for part in path.parts[:-1]):
            skipped["excluded folder"] += wanted
        elif not include_tests and TEST_PATH.search(name):
            skipped["test path"] += wanted
        elif os.path.lexists(str(root / name)):  # Git still lists a file deleted from the work tree
            text, reason = read(root, name)
            if text is None:
                skipped[reason] += wanted
            else:
                scanned += wanted
                sources.append(parse(name, text))
    pairs, noted = link(sources)
    entries = [e for e, origin in pairs if (not kinds or e["kind"] in kinds) and (selected(origin) or selected(e["file"]))]
    notes = sorted(text for text, files in noted.items() if any(selected(name) for name in files)) if not kinds or "http" in kinds else []
    skipped = +skipped
    entries.sort(key=lambda e: (KINDS.index(e["kind"]), e["file"], e["line"]))
    counts = {"total": len(entries), "by_kind": {k: n for k in KINDS for n in [sum(e["kind"] == k for e in entries)] if n},
              "by_framework": dict(sorted(Counter(e["framework"] for e in entries).items()))}
    report = {"root": str(root), "scanned": scanned, "skipped": sum(skipped.values()), "skipped_by_reason": dict(sorted(skipped.items())),
            "truncated": len(entries) > limit, "entries": entries[:limit], "counts": counts, "not_detected": NOT_DETECTED}
    if notes:
        report["notes"] = notes
    return report


def render(report):
    lines, kind = [], None
    for entry in report["entries"]:
        if entry["kind"] != kind:
            kind = entry["kind"]
            lines += ([""] if lines else []) + ["{} ({})".format(kind, report["counts"]["by_kind"][kind])]
        label = "{} {}".format(entry["method"] or "ANY", "-" if entry["route"] is None else entry["route"] or '""')
        if kind != "http":
            label = entry.get("name") or "-"
        text = "  {}  {}  {}:{}  ({})".format(label, entry["handler"] or "-", entry["file"], entry["line"], entry["framework"])
        lines.append(re.sub(r"[\x00-\x1f\x7f]", "?", text))
    counts = report["counts"]
    lines += ([""] if lines else []) + ["{} entry points".format(counts["total"]) + (": " + ", ".join(
        "{} {}".format(k, n) for k, n in counts["by_kind"].items()) if counts["total"] else " found")]
    if counts["total"]:
        lines.append("frameworks: " + ", ".join("{} {}".format(k, n) for k, n in counts["by_framework"].items()))
    if report["truncated"]:
        lines.append("Truncated: showing {} of {}. Narrow with --path or --kind, or raise --limit.".format(
            len(report["entries"]), counts["total"]))
    notes = report.get("notes", [])
    lines += ["note: " + re.sub(r"[\x00-\x1f\x7f]", "?", text) for text in notes[:40]]
    if len(notes) > 40:
        lines.append("{} more notes; use --json to see all".format(len(notes) - 40))
    reasons = ", ".join("{} {}".format(k, n) for k, n in report["skipped_by_reason"].items())
    lines.append("{} files scanned, {} skipped{}".format(report["scanned"], report["skipped"], " (" + reasons + ")" if reasons else ""))
    lines.append(report["not_detected"] + " Trace each entry in the code before describing it.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="List HTTP routes, jobs, listeners, and commands with file:line")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--path", action="append", default=[], help="limit to a file or folder under the root; repeatable")
    parser.add_argument("--kind", action="append", default=[], choices=KINDS, help="repeatable")
    parser.add_argument("--include-tests", action="store_true", help="also scan test and fixture paths")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        parser.error("--root must be a directory")
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    root, scopes = args.root.resolve(), []
    for item in args.path:
        path = Path(os.path.normpath(str(root / item)))
        if path != root and root not in path.parents or not path.exists():
            parser.error("--path must exist under the root: {}".format(item))
        scopes.append(path.relative_to(root).as_posix())
    try:
        report = scan(root, scopes, args.kind, args.include_tests, args.limit)
    except OSError as error:
        print("cannot read the project: {}".format(error), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2) if args.json else render(report))
    if report["skipped_by_reason"].get("unreadable"):
        print("some files could not be read, so the list is incomplete", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
