"""check_diagrams.py: block discovery, each structural rule, no false errors, the renderer path, and exit codes."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from scripts.evaluate_project_search import ROOT, load

checker = load("check_diagrams", ROOT / ".agents/skills/architecture-map/scripts/check_diagrams.py")

# Every diagram here was accepted by the parser of Mermaid 11.16.0, except the zenuml one, which needs a plugin.
VALID = {
    "flow_every_shape": """flowchart TD
    A[rect] --> B(round) --> C([stadium]) --> D[[subroutine]] --> E[(database)]
    E --> F((circle)) --> G>flag > x] --> H{choice} --> I{{hexagon}}
    I --> J[/lean right/] --> K[\\lean left\\] --> L[/trapezoid\\] --> M[\\inverted/]
    M --> N(((double))) --> O(-ellipse-)
""",
    "flow_quoted_labels": """flowchart LR
    A["call(a, b[0])"] --> B("x (y) ]") --> C{"ok {maybe}?"}
    C --> D[("db (main)")] --> E[["sub [1]"]] --> F(["s ([x"])
    F --> G["first (line
second ] line"] --> H["`**bold** (x)`"] --> I[/"path (a)"/]
""",
    "flow_edges": """graph TB
    A -->|text| B
    A -->|"quoted (text"| B
    A -- plain (text --> B
    A -- a) b ] c --- B
    A -. dotted [text .-> B
    A == thick {text ==> B
    A --- B; A -.- B; A === B; A ~~~ B
    A <--> B; A o--o B; A x--x B; A ---> B; A -..-> B; A ===> B
    A & B --> C & D
    A --> B --> C
    A -->
    B
    e1@{ shape: rect, label: "x } (y" }
    A e2@--> B
    e2@{ animate: true }
""",
    "flow_end_words": """flowchart TD
    A["the end"] --> B[end of it] --> C{end}
    A -->|end| End --> endpoint --> the-end --> backend_end
    A -- end --> END
    subgraph weekend plan
        X --> weekend
    end
""",
    "flow_nested_subgraphs": """flowchart TB
    subgraph one["First (group)"]
        direction LR
        subgraph two [Second]
            a --> b
        end
        subgraph "Third (group)"
            c
        end;
    end
    subgraph My four; d; end
    one --> d
""",
    "flow_styling": """flowchart LR;
    A:::hot-->B;
    A[a#40;b#41;] --> C[50% of x]
    classDef hot fill:#f96,stroke:#333,stroke-width:4px;
    class B,C hot
    style A fill:#bbf,stroke-dasharray: 5 5
    linkStyle 0 stroke:#ff3,stroke-width:4px,color:red;
    click A "https://example.com/a(b" "tip (one"
    click B call back("x )
    click C href "https://example.com" _blank
""".replace('"x )', '"x")'),
    "flow_comments_and_directive": """%%{init: {'theme': 'dark', 'flowchart': {'curve': 'basis'}}}%%
%% a comment with ( [ " and end
flowchart TD
    %% another ( comment
    A --> B
    %%no space [
""",
    "flow_front_matter": """---
title: A (title [
config:
  look: handDrawn
---

flowchart
    A --> B
""",
    "flow_accessibility": """flowchart LR
    accTitle: Title ( with "
    accDescr {
        end
        text [ here
    }
    A --> B
""",
    "flow_other_headers": "flowchart-elk TD\n    A --> B",
    "flow_symbol_direction": "graph >\n    A --> B",
    "flow_unicode": "flowchart TD\n    Mulai[Masuk（baru）] --> é[Café] --> 日本[東京]",
    "sequence_blocks": """sequenceDiagram
    autonumber
    participant A as Alice (admin)
    actor B as end user
    A->>+B: Hello (there
    B-->>-A: end
    alt ok
        A->>B: x
    else bad -> retry
        loop every minute
            A-xB: y
        end
    else
        A--)B: z
    end
    par first
        A->>B: one
    and second
        A->>B: two
    end
    critical connect
        A->>B: c
    option timeout
        A->>B: d
    end
    break when done
        A->>B: stop
    end
    rect rgb(0, 255, 0)
        Note right of A: loop
        Note over A,B: else -> x
    end
    opt extra
        A->>A: self
    end
""",
    "sequence_inline": "sequenceDiagram; loop x; A->>B: hi; end\n    LOOP y\n    A->>B: #59; end; A->>B: z # note; end\n    END opt z\n    end %% a->b",
    "sequence_names": """sequenceDiagram
    box Aqua Group
        participant Payment
        participant Loopback
    end
    participant Q@{ "type": "queue" }
    Payment->>Loopback: x
    Loopback-->>Endpoint: a->b
    a-b->>Endpoint : spaced
    C#1->>Endpoint: hash in a name
    activate Payment
    deactivate Payment
    links Payment: {"Docs": "https://example.com/a->b"}
    create participant Z
    Payment->>Z: made
    destroy Z
    Z-xPayment: gone
""",
    "er_attributes": """erDiagram
    CUSTOMER ||--o{ ORDER : places
    ORDER ||--|{ LINE-ITEM : "contains (many) }"
    CUSTOMER }|..|{ ADDRESS : uses
    A |o--o| B : maybe
    CUSTOMER {
        string id PK "the } key"
        string email UK
        int org_id FK, UK
        varchar(10)[] codes
        list~string~ tags
    }
    EMPTY {}
    INLINE { string x }
""",
    "er_words_and_aliases": """erDiagram
    direction LR
    p[Person] { string one }
    a["Address (home"]
    p one or more to zero or one a : has
    p only one optionally to many(0) a : has
    p ||--zero or more a : mixed
    "Line Item"||..o{p: tight
    p 1 to 0+ a : numbers
    p ||--|| a : "two {
lines"
    LINE--ITEM
    style p fill:#f9f
    p:::hot ||--|| a:::cold : styled
    p ||--|| a : same r { string x }
    classDef hot fill:#f96
""",
    "er_wrapped": "erDiagram\n    A ||--o{ \n    B : \n    has",
    "state_composite": """stateDiagram-v2
    direction LR
    [*] --> First
    state First {
        [*] --> Second
        state "Quoted { name" as Second {
            x --> y
            --
            z --> w
        }
    }
    state fork <<fork>>
    First --> fork : uses {
    Third : text with } brace
    note right of First
        a { note
    end note
    note left of fork : one { line
    classDef bad fill:#f00
    class First bad
""",
    "state_v1": "stateDiagram\n    [*] --> A\n    state A { B --> C }\n    state D\n    {\n        E\n    }\n",
    "class_members": """classDiagram
    direction RL
    class Animal {
        <<abstract>>
        +String name
        +List~int~ ids
        +speak(int x) String
    }
    class Empty {}
    class Labelled["A { label"]
    class `Odd{Name}`
    Animal "1" <|-- "*" Dog : is { a
    Animal : +run() {fast
    note "text { here"
    note for Dog "more } text"
    namespace Shop {
        class Cart { +int total }
        class Item
    }
    class Dog:::hot
    click Dog href "https://example.com/{x" "tip }"
""",
    "class_v2": "classDiagram-v2\n    A <|-- B\n    A *-- C\n    A o-- D",
    "journey": "journey\n    title My day\n    section Go\n      Make tea: 5: Me, Cat",
    "gantt": "gantt\n    dateFormat YYYY-MM-DD\n    section A\n    Task (one :a1, 2026-01-01, 30d\n    end :after a1, 2d",
    "pie": 'pie showData title Pets\n    "Dogs (big" : 386\n    "Cats" : 85',
    "quadrant": "quadrantChart\n    x-axis Low --> High\n    Campaign A: [0.3, 0.6]",
    "requirement": "requirementDiagram\n    requirement r1 {\n    id: 1\n    text: hello\n    }",
    "git": "gitGraph LR:\n    commit\n    branch dev\n    commit id: \"a (b\"",
    "mindmap": "mindmap\n  root((mind))\n    A[b]\n    C(d)",
    "timeline": "timeline\n    title T\n    2002 : LinkedIn : Other",
    "c4": 'C4Context\n    title System\n    Person(a, "A (person")',
    "sankey": "sankey-beta\n\na,b,10",
    "xychart": "xychart-beta\n    x-axis [a, b]\n    bar [1, 2]",
    "block": "block-beta\n    columns 2\n    a b",
    "packet": 'packet-beta\n0-15: "Source"',
    "architecture": "architecture-beta\n    group api(cloud)[API]\n    service db(database)[DB] in api",
    "kanban": "kanban\n  Todo\n    [Task]",
    "radar": "radar-beta\n  axis a, b, c\n  curve x{1,2,3}",
    "treemap": 'treemap-beta\n"A"\n    "B": 10',
    "zenuml": "zenuml\n    A.call() { return x }",
}

# name: (diagram, rule, line within the block)
BROKEN = {
    "empty": ("  \n%% only a comment\n", "empty-block", 0),
    "unknown type": ("flowchrt TD\nA --> B", "diagram-type", 1),
    "type in the wrong case": ("%% c\nsequencediagram\nA->>B: x", "diagram-type", 2),
    "front matter": ("---\ntitle: x\nflowchart TD\nA --> B", "front-matter", 1),
    "direction": ("flowchart XY\nA --> B", "flow-direction", 1),
    "lowercase direction": ("graph td\nA --> B", "flow-direction", 1),
    "subgraph direction": ("flowchart TD\nsubgraph a\ndirection sideways\nx\nend", "flow-direction", 3),
    "unclosed label": ("flowchart TD\nA --> B[x\nB --> C(y)", "flow-brackets", 2),
    "mismatched label": ("flowchart TD\nA(x] --> B", "flow-brackets", 2),
    "stray bracket": ("flowchart TD\nA --> B\nC[x]] --> D", "flow-brackets", 3),
    "unclosed shape data": ("flowchart TD\nA@{ shape: rect", "flow-brackets", 2),
    "unclosed quote": ('flowchart TD\nA["x] --> B', "flow-quote", 2),
    "unclosed edge quote": ('flowchart TD\nA -->|"x| B', "flow-quote", 2),
    "parentheses in label": ("flowchart TD\nA --> B\nB --> C[call (x)]", "flow-label", 3),
    "one parenthesis in label": ("flowchart TD\nA[call (x] --> B", "flow-label", 2),
    "parentheses in decision": ("flowchart TD\nA{ok (x)?} --> B", "flow-label", 2),
    "parentheses in edge label": ("flowchart TD\nA -->|get (x)| B", "flow-label", 2),
    "parentheses in slanted label": ("flowchart TD\nA[/call (x)/] --> B", "flow-label", 2),
    "brackets in database label": ("flowchart TD\nA[(rows[0])] --> B", "flow-label", 2),
    "subgraph without end": ("flowchart TD\nsubgraph a\nx --> y", "flow-subgraph", 2),
    "inner subgraph without end": ("flowchart TD\nsubgraph a\nsubgraph b\nx\nend", "flow-subgraph", 2),
    "stray end": ("flowchart TD\nA --> B\nend", "flow-subgraph", 3),
    "end as target": ("flowchart TD\nA --> end", "flow-end", 2),
    "end as source": ("flowchart TD\nend --> A", "flow-end", 2),
    "end with label": ("flowchart TD\nA --> end[Done]", "flow-end", 2),
    "edge text without arrow": ("flowchart TD\nA -- yes -- B", "flow-edge", 2),
    "single dash arrow": ("flowchart TD\nA -> B", "flow-edge", 2),
    "loop without end": ("sequenceDiagram\nloop x\nA->>B: y", "sequence-block", 2),
    "box without end": ("sequenceDiagram\nbox Team\nparticipant A", "sequence-block", 2),
    "sequence stray end": ("sequenceDiagram\nA->>B: y\nend", "sequence-block", 3),
    "else outside alt": ("sequenceDiagram\nopt x\nA->>B: y\nelse z\nA->>B: y\nend", "sequence-branch", 4),
    "and outside par": ("sequenceDiagram\nand z\nA->>B: y", "sequence-branch", 2),
    "option inside loop": ("sequenceDiagram\ncritical a\nloop x\noption z\nA->>B: y\nend\nend", "sequence-branch", 4),
    "message without colon": ("sequenceDiagram\nA->>B hello", "sequence-message", 2),
    "one-character marker": ("erDiagram\nA |--o{ B : x", "er-cardinality", 2),
    "missing right marker": ("erDiagram\nA ||--{ B : x", "er-cardinality", 2),
    "single dash line": ("erDiagram\nA ||-o{ B : x", "er-cardinality", 2),
    "missing label": ("erDiagram\nA ||--o{ B\nC ||--|| D : x", "er-label", 2),
    "empty label": ("erDiagram\nA }o..|| B :", "er-label", 2),
    "missing label with words": ("erDiagram\nA one or more to one B", "er-label", 2),
    "unclosed entity": ("erDiagram\nA {\nstring x", "er-braces", 2),
    "stray entity brace": ("erDiagram\nA {\nstring x\n}\n}", "er-braces", 5),
    "unclosed state": ("stateDiagram-v2\nstate A {\nB --> C", "state-braces", 2),
    "unclosed class": ("classDiagram\nclass A {\n+int x", "class-braces", 2),
    "stray class brace": ("classDiagram\nclass A\n}", "class-braces", 3),
    "unclosed namespace": ("classDiagram\nnamespace N {\nclass A {\n}", "class-braces", 2),
}


def errors(diagram):
    return [(line, rule) for line, severity, rule, _ in checker.check_block(diagram) if severity == "error"]


class Rules(unittest.TestCase):
    def test_valid_diagrams_have_no_findings(self):
        self.assertGreaterEqual(len(VALID), 20)
        for name, diagram in VALID.items():
            with self.subTest(name):
                self.assertEqual(checker.check_block(diagram), [])

    def test_indented_diagrams_and_windows_line_ends_stay_valid(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "all.md"
            text = "\n".join("```mermaid\n" + "\n".join("  " + line for line in diagram.split("\n")) + "\n```\n"
                             for diagram in VALID.values())
            path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
            _, blocks, findings, _ = checker.check([path])
        self.assertEqual((blocks, findings), (len(VALID), []))

    def test_each_rule_reports_the_broken_line(self):
        for name, (diagram, rule, line) in BROKEN.items():
            with self.subTest(name):
                self.assertEqual(errors(diagram), [(line, rule)])

    def test_unknown_type_says_what_the_checker_knows_and_suggests_the_case(self):
        message = checker.check_block("erdiagram\nA")[0][3]
        self.assertIn("not a diagram type this checker knows", message)
        self.assertIn("erDiagram", message)

    def test_generated_data_on_one_line_is_skipped_with_a_warning(self):
        found = checker.check_block("flowchart TD\n" + "A;" * checker.MAX_LINE + "[")
        self.assertEqual([item[:3] for item in found], [(2, "warning", "block-skipped")])

    def test_accepted_but_suspicious_text_is_only_a_warning(self):
        for diagram, rule in (("erDiagram\nA o{--|| B : x", "er-cardinality"),
                              ("stateDiagram-v2\nA --> B\n}", "state-braces")):
            with self.subTest(rule):
                self.assertEqual([(item[1], item[2]) for item in checker.check_block(diagram)], [("warning", rule)])


class Discovery(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run_main(self, *arguments):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = checker.main([str(argument) for argument in arguments])
        return code, out.getvalue(), err.getvalue()

    def report(self, *arguments):
        code, out, _ = self.run_main("--json", *arguments)
        return code, json.loads(out)

    def test_line_numbers_for_every_fence_style(self):
        path = self.write("a.md", "\n".join([
            "# Title", "", "```mermaid", "flowchart TD", "A --> end", "```", "",
            "~~~~ mermaid", "~~~", "~~~~", "",
            "- item", "", "    ```mermaid", "    graph TD", "    A[x (y)]", "    ```", "",
            "1. ```mermaid", "   nope", "   ```"]))
        code, report = self.report(path)
        self.assertEqual((code, report["files"], report["blocks"]), (1, 1, 4))
        self.assertEqual([(item["line"], item["block_line"], item["rule"]) for item in report["findings"]],
                         [(5, 2, "flow-end"), (9, 1, "diagram-type"), (16, 2, "flow-label"), (20, 1, "diagram-type")])

    def test_other_fences_are_ignored(self):
        path = self.write("a.md", "```python\nmermaid\n```\n````markdown\n```mermaid\nbroken\n```\n````\n"
                                  "```mermaid``` inline\n```mermaidx\nbroken\n```\n")
        code, report = self.report(path)
        self.assertEqual((code, report["blocks"], report["findings"]), (0, 0, []))

    def test_unclosed_fence_warns_and_still_checks_an_unindented_block(self):
        whole = self.write("a.md", "```mermaid\nflowchart TD\nA --> B\n")
        code, report = self.report(whole)
        self.assertEqual((code, [(item["line"], item["severity"], item["rule"]) for item in report["findings"]]),
                         (0, [(1, "warning", "unclosed-fence")]))
        self.assertEqual(self.report(self.write("b.md", "```mermaid\nflowchart TD\nA --> end\n"))[0], 1)
        # The list item, and so the fence, ends before the last paragraph: do not guess.
        self.assertEqual(self.report(self.write("c.md", "- x\n  ```mermaid\n  graph TD\n  A\n\nText (here\n"))[0], 0)

    def test_folders_diagram_files_and_skipped_paths(self):
        self.write("docs/a.md", "```mermaid\npie\n```\n")
        self.write("docs/b.mmd", "%% note\nflowchart TD\nA --> end\n")
        self.write("docs/c.txt", "```mermaid\nbroken\n```\n")
        for skipped in ("node_modules", ".git", "build"):
            self.write("docs/" + skipped + "/x.md", "```mermaid\nbroken\n```\n")
        self.write("docs/big.md", "```mermaid\nbroken\n```\n" + "x" * checker.MAX_BYTES)
        outside = self.write("outside.md", "```mermaid\nbroken\n```\n")
        try:
            (self.root / "docs/link.md").symlink_to(outside)
        except OSError:
            pass  # links need a privilege on some Windows machines
        code, report = self.report(self.root / "docs", self.root / "docs/a.md")
        self.assertEqual((code, report["files"], report["blocks"]), (1, 3, 2))
        self.assertEqual([(Path(item["file"]).name, item["line"], item["severity"], item["rule"])
                          for item in report["findings"]],
                         [("b.mmd", 3, "error", "flow-end"), ("big.md", 1, "warning", "file-skipped")])

    def test_exit_codes_and_text_output(self):
        good = self.write("good.md", "```mermaid\npie\n```\n")
        bad = self.write("bad.md", "```mermaid\n```\n")
        code, out, _ = self.run_main(good)
        self.assertEqual(code, 0)
        self.assertIn("Only structural checks ran.", out)
        self.assertIn("structural_lint: 1 file(s), 1 diagram(s), 0 error(s), 0 warning(s)", out)
        code, out, _ = self.run_main(bad)
        self.assertEqual(code, 1)
        self.assertIn("{}:1 [error] empty-block: ".format(bad.as_posix()), out)
        code, _, err = self.run_main(bad, self.root / "missing.md")
        self.assertEqual(code, 2)
        self.assertIn("missing.md", err)
        with self.assertRaises(SystemExit) as raised:
            self.run_main("--unknown")
        self.assertEqual(raised.exception.code, 2)

    def test_json_shape(self):
        _, report = self.report(self.write("a.md", "```mermaid\n```\n"))
        self.assertEqual(list(report), ["scope", "renderer", "files", "blocks", "findings"])
        self.assertEqual((report["scope"], report["renderer"]), ("structural_lint", "not_requested"))
        self.assertEqual(list(report["findings"][0]), ["file", "line", "block_line", "severity", "rule", "message"])

    def test_missing_renderer_is_reported_and_nothing_is_run(self):
        path = self.write("a.md", "```mermaid\npie\n```\n")
        with mock.patch.object(checker.shutil, "which", return_value=None), \
                mock.patch.object(checker.subprocess, "run", side_effect=AssertionError("must not run")):
            code, report = self.report("--render", path)
            _, out, _ = self.run_main("--render", path)
        self.assertEqual((code, report["renderer"]), (0, "unavailable"))
        self.assertIn("Only structural checks ran; no mmdc executable was found.", out)

    def test_renderer_separates_a_rejected_diagram_from_a_renderer_problem(self):
        path = self.write("a.md", "text\n```mermaid\npie\n```\n```mermaid\n```\n")
        rejected = subprocess.CompletedProcess([], 1, b"", b"\nError: Parse error on line 2:\n")
        no_browser = subprocess.CompletedProcess([], 1, b"", b"Error: Could not find Chrome\n")
        for outcome, expected in ((rejected, "error"), (no_browser, "warning"),
                                  (subprocess.TimeoutExpired("mmdc", 1), "warning")):
            with self.subTest(expected), mock.patch.object(checker.shutil, "which", return_value="/x/mmdc"), \
                    mock.patch.object(checker.subprocess, "run", side_effect=[outcome]) as run:
                _, report = self.report("--render", path)
                # The empty block is not rendered, so there is one call.
                self.assertEqual(run.call_count, 1)
                self.assertEqual(report["renderer"], "mmdc")
                self.assertEqual([(item["line"], item["severity"]) for item in report["findings"]
                                  if item["rule"] == "renderer"], [(2, expected)])


if __name__ == "__main__":
    unittest.main()
