"""Find Mermaid diagrams in Markdown and report the ones that will not parse, as path:line.

This is a structural lint, not a Mermaid parser: it looks for a short list of mistakes that break
a diagram, and stays silent or warns when it is unsure. A clean result does not prove that a
diagram renders. Standard library only, no network, nothing is downloaded or installed.

Reads mermaid fences in .md, .mdx, and .markdown files, and whole .mmd and .mermaid files. With
--render, an `mmdc` executable that is already installed also parses every block.
Usage:
  python3 check_diagrams.py [FILE_OR_FOLDER ...] [--json] [--render] [--mmdc PATH]
Exit code: 0 without errors (warnings allowed), 1 with at least one error, 2 for a usage or read error.
On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

MARKDOWN = {".md", ".mdx", ".markdown"}
DIAGRAM = {".mmd", ".mermaid"}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "target", "__pycache__"}
MAX_BYTES = 1024 * 1024
MAX_LINE = 5000  # a longer line is generated data, and would make the checks slow
RENDER_TIMEOUT = 60
TYPES = set("""flowchart flowchart-elk graph sequenceDiagram classDiagram classDiagram-v2 stateDiagram stateDiagram-v2
    erDiagram journey gantt pie quadrantChart requirementDiagram requirement gitGraph mindmap timeline C4Context
    C4Container C4Component C4Dynamic C4Deployment sankey-beta sankey xychart-beta xychart block-beta block packet-beta
    packet architecture-beta architecture kanban radar-beta treemap-beta treemap zenuml info swimlane-beta treeView-beta
    eventmodeling ishikawa ishikawa-beta venn-beta wardley-beta cynefin-beta railroad-beta railroad-ebnf-beta
    railroad-abnf-beta railroad-peg-beta""".split())
FENCE = re.compile(r"^([ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)*)(`{3,}|~{3,})(.*)$")

# Flowchart tokens, close to Mermaid's own lexer so that valid text is never misread.
FLOW_DIRECTION = re.compile(r"[ \t]*(?:(?:TB|TD|BT|RL|LR|BR|v)\b|[<>^])")
FLOW_LINK = re.compile(r"[xo<]?--+[-xo>]|[xo<]?==+[=xo>]|[xo<]?-?\.+-[xo>]?|~~~+")
FLOW_EDGE_TEXT = re.compile(r"[xo<]?(--|==|-\.)")
FLOW_EDGE_END = {"--": re.compile(r"[xo<]?--+[-xo>]"), "==": re.compile(r"[xo<]?==+[=xo>]"),
                 "-.": re.compile(r"[xo<]?-?\.+-[xo>]?")}
FLOW_NODE = re.compile(r"(?:[\w!\"#$%&'*+.`?\\/]|-(?=[^>\-.])|=(?!=))+")
FLOW_STYLING = re.compile(r"(?:style|linkStyle|classDef|class)\b|click\s")
FLOW_END_AS_ID = re.compile(r"[ \t]*(?:[xo<]?--|[xo<]?==|[xo<]?-\.|[-\[({&@>]|:::)")
CLOSER = {"[": "]", "(": ")", "{": "}", ">": "]"}
SHAPES = {"[": (("[", "]"), ("(", ")"), ("/", "/"), ("/", "\\"), ("\\", "\\"), ("\\", "/")),
          "(": (("((", "))"), ("(", ")"), ("[", "]")), "{": (("{", "}"),), ">": ()}

SEQUENCE_BLOCK = re.compile(r"(loop|alt|opt|par_over|par|critical|break|rect|box)\b", re.I)
SEQUENCE_BRANCH = re.compile(r"(else|and|option)\b", re.I)
SEQUENCE_OTHER = re.compile(r"(?:participant|actor|create|destroy|note|activate|deactivate|title|autonumber|links?|"
                            r"properties|details|accTitle|accDescr)\b", re.I)
SEQUENCE_ARROW = re.compile(r"--?(?:>>?|[x)])")
BRANCH_OF = {"else": ("alt",), "and": ("par", "par_over"), "option": ("critical",)}

ER_LEFT = r"\|o|\|\||\}o|\}\|"
ER_RIGHT = r"o\||\|\||o\{|\|\{"
ER_WORDS = (r"\b(?:only one|one or (?:zero|more|many)|zero or (?:one|more|many)|many\([01]\)|[01]\+|"
            r"(?:one|many|u|1)(?!\w))")
ER_NAME = r"(?:\"[^\"]*\"|[^\s\"|{}:]+?)"
ER_CLASS = r"(?::::[\w,-]+)?"
ER_RELATION = re.compile(
    r"(?:^|(?<=\s)){name}{cls}\s*(?P<left>{left}|{right}|{words})\s*(?:--|\.\.|\.-|-\.|\b(?:optionally )?to\b)\s*"
    r"(?P<right>{left}|{right}|{words})(?P<rest>.*)$".format(name=ER_NAME, cls=ER_CLASS, left=ER_LEFT, right=ER_RIGHT,
                                                           words=ER_WORDS), re.I)
ER_TARGET = re.compile(r"\s*(?:\"[^\"]*\"|[^\s\":]+){cls}\s*(?P<label>.*)$".format(cls=ER_CLASS))
ER_SYMBOLS = re.compile(r"\||\}o?\s*[-.]")
ER_OTHER = re.compile(r"\s*(?:style|classDef|class|title|accTitle|accDescr)\b|.*direction\s+(?:TB|BT|RL|LR)", re.I)

RENDER_REJECTED = re.compile(r"parse error|lexical error|syntax error|parsing failed|no diagram type|unknowndiagram|"
                             r"diagrams beginning with|expecting ", re.I)


def blank(text):
    """Remove text but keep its line breaks, so later line numbers stay right."""
    return re.sub(r"[^\n]", " ", text)


def blank_all(pattern, text):
    return re.sub(pattern, lambda match: blank(match.group(0)), text)


class Report:
    """Findings for one block; `at` takes an offset and `add` a line number within the block."""

    def __init__(self, text):
        self.text = text
        self.found = []

    def add(self, line, rule, message, severity="error"):
        item = (line, severity, rule, message)
        if item not in self.found:
            self.found.append(item)

    def at(self, offset, rule, message, severity="error"):
        self.add(self.text.count("\n", 0, offset) + 1, rule, message, severity)


def meaningful(text):
    """Blank directives, comment lines, front matter, and accessibility blocks. None: front matter never ends."""
    if "}%%" in text:
        text = blank_all(r"(?s)%%\{.*?\}%%", text)
    text = blank_all(r"(?m)^[ \t]*%%[^\n]*$", text)
    opening = re.match(r"\s*---[ \t]*(?=\n|\Z)", text)
    if opening:
        closing = re.compile(r"\n[ \t]*---[ \t]*(?=\n|\Z)").search(text, opening.end())
        if closing is None:
            return None
        text = blank(text[:closing.end()]) + text[closing.end():]
    text = blank_all(r"(?m)^[ \t]*accDescr[ \t]*\{[^}]*\}?", text)
    return blank_all(r"(?m)^[ \t]*acc(?:Title|Descr)[ \t]*:[^\n]*", text)


def skip_string(text, start):
    """Return the offset after the string that opens at `start`, or None when it never closes."""
    end = text.find('"', start + 1)
    return None if end < 0 else end + 1


def read_label(text, start, opener):
    """Return (end, label without quoted text) for a node or edge label, (None, opening quote) when it never closes."""
    closer, depth, position, kept = CLOSER.get(opener, "|"), 1, start + 1, []
    while position < len(text):
        char = text[position]
        if char == '"':
            after = skip_string(text, position)
            if after is None:
                return None, position
            kept.append("_")
            position = after
            continue
        if char == closer:
            depth -= 1
            if not depth:
                return position + 1, "".join(kept)
        elif char == opener and opener != ">":
            depth += 1
        kept.append(char)
        position += 1
    return None, None


def label_brackets(opener, label):
    """Brackets left in an unquoted label once the brackets that draw the node shape are removed."""
    for left, right in SHAPES.get(opener, ()):
        if label.startswith(left) and label.endswith(right) and len(label) > len(left) + len(right):
            label = label[len(left):len(label) - len(right)]
            break
    return sorted(set(re.findall(r"[\[\](){}]", label)))


def skip_edge_text(text, start, kind, report):
    """Return the offset after the arrow that ends `-- text -->`, or None after reporting a broken edge."""
    position = start
    while position < len(text):
        closing = FLOW_EDGE_END[kind].match(text, position)
        if closing:
            return closing.end()
        if text[position] == '"':
            after = skip_string(text, position)
            if after is None:
                report.at(position, "flow-quote", "double quote is never closed")
                return None
            position = after
            continue
        if kind != "-." and text.startswith(kind, position):
            break
        position += 1
    report.at(start - 1, "flow-edge", "edge text after `{}` is not closed by an arrow such as `-->`".format(kind))
    return None


def skip_styling(text, position):
    """Skip a style, class, or click statement. Its callback arguments and strings can hold any character."""
    call = re.compile(r"click\s[^\n;\"]*\bcall\s[^\n;(]*\([^)]*\)").match(text, position)
    position = call.end() if call else position
    while position < len(text) and text[position] not in "\n;":
        position = (skip_string(text, position) or len(text)) if text[position] == '"' else position + 1
    return position


def check_flow_direction(text, position, report):
    line_end = text.find("\n", position)
    header = text[position:len(text) if line_end < 0 else line_end]
    valid = FLOW_DIRECTION.match(header)
    if valid:
        return position + valid.end()
    token = header.strip().rstrip(";").strip()
    if token and not header.lstrip().startswith((";", "%%")):
        report.at(position, "flow-direction", "`{}` is not a direction; use TB, TD, BT, RL, or LR".format(token.split()[0]))
        return position + len(header)
    return position


def check_flowchart(text, position, report):
    """Scan once, skipping quoted text, edge text, and styling, where brackets have no meaning."""
    position = check_flow_direction(text, position, report)
    subgraphs, fresh, title = [], True, False
    while position < len(text):
        char = text[position]
        if char in "\n;":
            fresh, title, position = True, False, position + 1
            continue
        if char.isspace():
            position += 1
            continue
        started, fresh = fresh, False
        if text.startswith("%%", position):  # older releases accept a comment at the end of a line
            position = (text.find("\n", position) + 1 or len(text) + 1) - 1
            continue
        if started and re.compile(r"subgraph\b").match(text, position):
            subgraphs.append(position)
            title, position = True, position + len("subgraph")
            continue
        if not title and re.compile(r"end\b", re.ASCII).match(text, position):
            if not started or FLOW_END_AS_ID.match(text, position + 3):
                report.at(position, "flow-end", "lowercase `end` is reserved; put it on its own line to close a "
                          "subgraph, or rename the node, for example `End`")
            elif subgraphs:
                subgraphs.pop()
            else:
                report.at(position, "flow-subgraph", "`end` has no matching `subgraph`")
            position += 3
            continue
        if started and FLOW_STYLING.match(text, position):
            position = skip_styling(text, position)
            continue
        if started:
            # Mermaid reads any line that holds `direction LR` as one direction statement.
            whole = re.compile(r"[^\n]*direction[ \t]+(?:TB|BT|RL|LR|TD)[^\n]*").match(text, position)
            wrong = re.compile(r"direction[ \t]+(\w+)[ \t]*(?=[\n;]|\Z)").match(text, position)
            if whole or wrong:
                if not whole:
                    report.at(position, "flow-direction",
                              "`{}` is not a direction; use TB, TD, BT, RL, or LR".format(wrong.group(1)))
                position = (whole or wrong).end()
                continue
        if char == '"':
            after = skip_string(text, position)
            if after is None:
                report.at(position, "flow-quote", "double quote is never closed")
                return
            position = after
            continue
        if text.startswith("@{", position):
            data = re.compile(r"@\{(?:\"[^\"]*\"|[^}\"])*\}").match(text, position)
            if data is None:
                report.at(position, "flow-brackets", "`@{` is never closed")
                return
            position = data.end()
            continue
        link = FLOW_LINK.match(text, position)
        if link:
            position = link.end()
            continue
        edge = FLOW_EDGE_TEXT.match(text, position)
        if edge:
            position = skip_edge_text(text, edge.end(), edge.group(1), report)
            if position is None:
                return
            continue
        if text.startswith("->", position):
            report.at(position, "flow-edge", "`->` is not a flowchart arrow; use `-->`")
            position += 2
            continue
        if char in "[({|" or (char == ">" and position and not text[position - 1].isspace()):
            end, label = read_label(text, position, char)
            if end is None:
                if label is not None:
                    report.at(label, "flow-quote", "double quote is never closed")
                else:
                    report.at(position, "flow-brackets", "`{}` is never closed".format(char))
                return
            extra = label_brackets(char, label)
            if extra:
                report.at(position, "flow-label", "unquoted label contains `{}`; put the label in double quotes".format(
                    " ".join(extra)))
            position = end
            continue
        if char in "])}":
            report.at(position, "flow-brackets", "`{}` has no matching opening bracket".format(char))
            position += 1
            continue
        if text.startswith(":::", position):
            position += 3
        node = FLOW_NODE.match(text, position)
        position = node.end() if node else position + 1
    for start in subgraphs:
        report.at(start, "flow-subgraph", "`subgraph` has no matching `end`")


def sequence_statements(line):
    """Split at `;`. A `#` starts a comment, except inside a participant name or an entity such as `#59;`."""
    line = re.sub(r"#\w+;", "_", line)
    while line.strip():
        line = line.lstrip()
        if line.startswith("#"):
            return
        head = 0 if SEQUENCE_BLOCK.match(line) or SEQUENCE_BRANCH.match(line) or SEQUENCE_OTHER.match(line) else line.find(":")
        comment, stop = line.find("#", head) if head >= 0 else -1, line.find(";")
        if comment >= 0 and (stop < 0 or comment < stop):
            yield line[:comment].strip()
            return
        yield (line if stop < 0 else line[:stop]).strip()
        line = "" if stop < 0 else line[stop + 1:]


def check_sequence(text, position, report):
    text = blank(text[:position]) + text[position:]
    text = blank_all(r"@\{[^}]*\}", text)
    blocks = []
    for number, line in enumerate(text.split("\n"), 1):
        for statement in sequence_statements(line):
            while re.match(r"end\b", statement, re.I):  # another statement may follow on the same line
                if blocks:
                    blocks.pop()
                else:
                    report.add(number, "sequence-block", "`end` has no matching block")
                statement = re.sub(r"^\s*(?:[%#].*)?", "", statement[3:])
            opened, branch = SEQUENCE_BLOCK.match(statement), SEQUENCE_BRANCH.match(statement)
            if opened:
                blocks.append((opened.group(1).lower(), number))
            elif branch:
                word = branch.group(1).lower()
                if not blocks or blocks[-1][0] not in BRANCH_OF[word]:
                    report.add(number, "sequence-branch", "`{}` belongs directly inside `{}`".format(word, BRANCH_OF[word][0]))
            elif not SEQUENCE_OTHER.match(statement) and ":" not in statement and SEQUENCE_ARROW.search(statement):
                report.add(number, "sequence-message", "message needs `:` after the receiver, for example `A->>B: text`")
    for word, number in blocks:
        report.add(number, "sequence-block", "`{}` has no matching `end`".format(word))


def check_er_line(line, offset, report):
    """Return the column after the relationship, if there is one: braces before it are cardinality markers."""
    masked = re.sub(r"\"[^\"]*\"", lambda match: '"' + "_" * (len(match.group(0)) - 2) + '"', line)
    if masked.count('"') % 2:
        return 0
    found = ER_RELATION.search(masked)
    if found is None:
        head = re.split(r"(?<!:):(?!:)", masked)[0]
        if not ER_SYMBOLS.search(head):
            return 0
        # Without an entity on the left, this may continue the previous line, so do not call it an error.
        report.at(offset, "er-cardinality", "relationship is malformed; expected for example `A ||--o{ B : label`",
                  "warning" if head.lstrip()[:1] in ("|", "}") else "error")
        return len(line)
    if re.fullmatch(ER_RIGHT, found.group("left"), re.I) and found.group("left") != "||" \
            or re.fullmatch(ER_LEFT, found.group("right"), re.I) and found.group("right") != "||":
        report.at(offset, "er-cardinality", "cardinality marker is written for the other side of the line", "warning")
    target = ER_TARGET.match(found.group("rest"))
    if target and (not target.group("label").startswith(":") or not target.group("label").strip(": \t")):
        report.at(offset, "er-label", "relationship needs a label, for example `A ||--o{ B : has`")
    return found.start("rest") + target.start("label") if target else len(line)


def check_er(text, position, report):
    block_end = re.compile(r"\"[^\"]*\"|`[^`]*`|\}")
    while position < len(text):
        stop = text.find("\n", position)
        stop = len(text) if stop < 0 else stop
        line = text[position:stop]
        while stop < len(text) and (line.count('"') % 2 or line[-1:].isspace() and "|" in line
                                    and (":" not in line or line.rstrip().endswith(":"))):
            # A string can span lines, and trailing white space carries an unfinished relationship on.
            stop = (text.find("\n", stop + 1) + 1 or len(text) + 1) - 1
            line = text[position:stop].replace("\n", " ")
        column = len(line) if ER_OTHER.match(line) else check_er_line(line, position, report)
        brace = re.compile(r"[{}]").search(re.sub(r"\"[^\"]*\"", lambda match: "_" * len(match.group(0)), line), column)
        if brace is None:
            position = stop + 1
            continue
        offset = position + brace.start()
        position = offset + 1
        if brace.group(0) == "}":
            report.at(offset, "er-braces", "`}` has no matching `{`")
            continue
        while True:
            token = block_end.search(text, position)
            if token is None:
                report.at(offset, "er-braces", "entity block `{` is never closed")
                return
            position = token.end()
            if token.group(0) == "}":
                break


def check_state(text, position, report):
    """Only `state ... {` opens a block; notes, descriptions, and strings can hold any brace."""
    text = blank(text[:position]) + text[position:]
    text = blank_all(r"\"[^\"\n]*\"|%%[^\n]*", text)
    if re.search(r"end note", text, re.I):
        text = blank_all(r"(?mi)^[ \t]*note[ \t]+(?:left|right) of[ \t]+[^:\n]+\n(?:[^\n]*\n)*?[ \t]*end note\b", text)
    text = blank_all(r"(?mi)^[ \t]*(?:note|classDef|class|style|click)\b[^\n]*", text)
    blocks = []
    for token in re.finditer(r"(?mi)(?:^|(?<=[;{}]))[ \t]*state\b[^\n{]*\s*\{|(?<!:):(?!:)[^\n;]*|\}", text):
        if token.group(0) == "}":
            if blocks:
                blocks.pop()
            else:
                report.at(token.start(), "state-braces", "`}` has no matching `state ... {`", "warning")
        elif token.group(0).endswith("{") and not token.group(0).startswith(":"):
            blocks.append(token.end() - 1)
    for start in blocks:
        report.at(start, "state-braces", "state block `{` is never closed")


def check_class(text, position, report):
    """Class bodies hold free text up to their brace; namespaces hold statements."""
    skipped = re.compile(r"(?:click|callback|link|style|classDef|cssClass)\b")
    head = re.compile(r"(class|namespace)\b(?:\"[^\"]*\"|`[^`]*`|[^\n{\"`])*\{")
    namespaces, fresh = [], True
    while position < len(text):
        char = text[position]
        if char.isspace() or char == ";":
            fresh, position = fresh or char in "\n;", position + 1
            continue
        started, fresh = fresh, False
        opened = head.match(text, position) if started else None
        if opened and opened.group(1) == "namespace":
            namespaces.append(opened.end() - 1)
            fresh, position = True, opened.end()
        elif opened:
            depth, position = 1, opened.end()
            while depth and position < len(text):
                depth += {"{": 1, "}": -1}.get(text[position], 0)
                position += 1
            if depth:
                report.at(opened.end() - 1, "class-braces", "class body `{` is never closed")
                return
            fresh = True
        elif started and skipped.match(text, position):
            position = skip_styling(text, position)
        elif text.startswith("%%", position):
            position = (text.find("\n", position) + 1 or len(text) + 1) - 1
        elif char in "\"`":
            end = text.find(char, position + 1)
            if end < 0:
                return
            position = end + 1
        elif text.startswith(":::", position):
            position += 3
        elif char == ":":
            position = (text.find("\n", position) + 1 or len(text) + 1) - 1
        elif char == "}":
            if namespaces:
                namespaces.pop()
            else:
                report.at(position, "class-braces", "`}` has no matching `{`")
            fresh, position = True, position + 1
        else:
            position += 1
    for start in namespaces:
        report.at(start, "class-braces", "namespace `{` is never closed")


CHECKS = {"flowchart": check_flowchart, "flowchart-elk": check_flowchart, "graph": check_flowchart,
          "sequenceDiagram": check_sequence, "erDiagram": check_er, "stateDiagram": check_state,
          "stateDiagram-v2": check_state, "classDiagram": check_class, "classDiagram-v2": check_class}


def check_block(source):
    """Return (block line, severity, rule, message) findings for one diagram. Line 0 is the opening fence."""
    text = meaningful(source)
    report = Report(source)
    long_lines = [number for number, line in enumerate(source.split("\n"), 1) if len(line) > MAX_LINE]
    if long_lines:
        report.add(long_lines[0], "block-skipped", "line is too long, so this diagram was not checked", "warning")
        return report.found
    if text is None:
        report.at(len(source) - len(source.lstrip()), "front-matter", "front matter that starts with `---` is never closed")
        return report.found
    if not text.strip():
        report.add(0, "empty-block", "diagram is empty")
        return report.found
    start = len(text) - len(text.lstrip())
    kind = re.compile(r"[A-Za-z][\w-]*|\S+").match(text, start).group(0)
    known = TYPES | {kind} if re.fullmatch(r"(?:ishikawa|railroad).*", kind, re.I) else TYPES
    if kind not in known:
        near = [name for name in TYPES if name.lower() == kind.lower()]
        report.at(start, "diagram-type", "`{}` is not a diagram type this checker knows{}".format(
            kind[:40], "; did you mean `{}`?".format(near[0]) if near else ""))
    elif kind in CHECKS:
        CHECKS[kind](text, start + len(kind), report)
    return report.found


def blocks_in(text, suffix):
    """Yield (line of the opening fence, diagram text, state). A diagram file starts at line 0."""
    if suffix in DIAGRAM:
        yield 0, text, "closed"
        return
    fence, start, body = None, 0, []
    for number, line in enumerate(text.split("\n"), 1):
        if fence is None:
            opening = FENCE.match(line)
            if opening and not (opening.group(2)[0] == "`" and "`" in opening.group(3)):
                words = opening.group(3).split()
                fence, start, body = opening.group(2), number, []
                wanted, indented = bool(words) and words[0].lower() == "mermaid", bool(opening.group(1))
        elif re.fullmatch(r"[ \t]*{}{{{},}}[ \t]*".format(re.escape(fence[0]), len(fence)), line):
            if wanted:
                yield start, textwrap.dedent("\n".join(body)), "closed"
            fence = None
        else:
            body.append(line)
    if fence is not None and wanted:
        # An indented fence can end with its list item, so only an unindented one surely runs to the end.
        yield start, textwrap.dedent("\n".join(body)), "indented" if indented else "open"


def render_block(mmdc, source):
    """Parse one diagram with an installed renderer. Return (severity, message) or None."""
    with tempfile.TemporaryDirectory(prefix="check-diagrams-") as folder:
        diagram = Path(folder) / "diagram.mmd"
        diagram.write_text(source, encoding="utf-8")
        try:
            done = subprocess.run([mmdc, "-i", str(diagram), "-o", str(Path(folder) / "diagram.svg")],
                                  capture_output=True, timeout=RENDER_TIMEOUT, check=False, cwd=folder)
        except (OSError, subprocess.SubprocessError) as exc:
            return "warning", "renderer did not finish: {}".format(type(exc).__name__)
    if done.returncode == 0:
        return None
    lines = [line.strip() for line in (done.stderr + b"\n" + done.stdout).decode("utf-8", "replace").splitlines()]
    rejected = [line for line in lines if RENDER_REJECTED.search(line)]
    if rejected:
        return "error", rejected[0][:200]
    return "warning", "renderer failed without a parse error: {}".format(next(filter(None, lines), "no output")[:200])


def discover(paths, problems):
    """Return files in a stable order. Links are not followed; an unusable argument is a problem."""
    found = {}
    for path in paths:
        if path.is_symlink():
            problems.append("{}: symbolic links are not followed".format(path))
        elif path.is_file():
            found.setdefault(path.resolve(), path)
        elif path.is_dir():
            for folder, dirs, files in os.walk(path, onerror=lambda exc: problems.append(str(exc))):
                dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS)
                for name in sorted(files):
                    file = Path(folder) / name
                    if file.suffix.lower() in MARKDOWN | DIAGRAM and file.is_file() and not file.is_symlink():
                        found.setdefault(file.resolve(), file)
        else:
            problems.append("{}: no such file or folder".format(path))
    return list(found.values())


def check(paths, mmdc=None):
    """Return (files, blocks, findings, problems)."""
    findings, problems, blocks = [], [], 0
    files = discover(paths, problems)
    for file in files:
        name = file.as_posix()

        def add(start, line, severity, rule, message):
            findings.append({"file": name, "line": max(1, start + line), "block_line": line, "severity": severity,
                             "rule": rule, "message": message})

        try:
            if file.stat().st_size > MAX_BYTES:
                add(0, 0, "warning", "file-skipped", "file is larger than 1 MiB and was not checked")
                continue
            text = file.read_bytes().decode("utf-8-sig", "replace").replace("\r\n", "\n")
        except OSError as exc:
            problems.append("{}: {}".format(name, exc.strerror or exc))
            continue
        for start, source, state in blocks_in(text, file.suffix.lower()):
            blocks += 1
            if state != "closed":
                add(start, 0, "warning", "unclosed-fence", "mermaid fence is never closed, so it runs to the end of the file")
            if state == "indented":
                continue
            found = check_block(source)
            for item in sorted(found):
                add(start, *item)
            if mmdc and not any(item[2] == "empty-block" for item in found):
                failure = render_block(mmdc, source)
                if failure:
                    add(start, 0, failure[0], "renderer", failure[1])
    return len(files), blocks, findings, problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Structural lint for Mermaid diagrams in Markdown")
    parser.add_argument("paths", nargs="*", type=Path, default=[Path(".")], help="files or folders (default: current)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--render", action="store_true", help="also parse with an installed mmdc")
    parser.add_argument("--mmdc", metavar="PATH", help="mmdc executable to use; implies --render")
    args = parser.parse_args(argv)
    wanted = args.render or bool(args.mmdc)
    mmdc = shutil.which(args.mmdc or "mmdc") if wanted else None
    renderer = "mmdc" if mmdc else "unavailable" if wanted else "not_requested"
    # The renderer runs in a temporary folder, so a relative path must be made absolute first.
    files, blocks, findings, problems = check(args.paths, os.path.abspath(mmdc) if mmdc else None)
    errors = sum(item["severity"] == "error" for item in findings)
    for problem in problems:
        print("read error: {}".format(problem), file=sys.stderr)
    if args.json:
        print(json.dumps({"scope": "structural_lint", "renderer": renderer, "files": files, "blocks": blocks,
                          "findings": findings}, indent=2, ensure_ascii=False))
    else:
        for item in findings:
            print("{file}:{line} [{severity}] {rule}: {message}".format(**item))
        if not mmdc:
            print("Only structural checks ran{}.".format("; no mmdc executable was found" if wanted else ""))
        print("structural_lint: {} file(s), {} diagram(s), {} error(s), {} warning(s)".format(
            files, blocks, errors, len(findings) - errors))
    return 2 if problems else 1 if errors else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
