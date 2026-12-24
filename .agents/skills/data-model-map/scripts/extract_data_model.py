#!/usr/bin/env python3
"""Extract tables, columns, and relations from a project, each with the evidence it came from.

Three kinds of evidence are kept apart, because they do not mean the same thing:
  constraint  a foreign key in SQL DDL or migrations: the database enforces it
  mapping     a relation declared in a mapper: Prisma, Django, SQLAlchemy, JPA/Hibernate
  join        two columns compared in SQL (.sql files, MyBatis XML, SQL strings in code)

A relation with only mapping or join evidence is not enforced by the schema files that were
read. A cardinality nobody declared is reported as unknown. The differences section lists
relations without a constraint, tables without a model, and relation columns without an index.

Standard library only, no network, no database connection. For a live database, export the
schema without data (for example `pg_dump --schema-only`) and pass that file. Not read:
Liquibase changelogs, Rails/Laravel/Alembic/Knex migrations, TypeORM, Sequelize, EF Core, and
relations that exist only in ORM query builders. Names are compared without schema or case.

Usage:
  python3 extract_data_model.py [--root DIR] [--path SUB] [--json | --mermaid]
      [--tables a,b] [--columns key|all|none] [--max-tables 40] [--include-tests]
On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "bower_components", ".venv", "venv", "__pycache__", "target",
             "build", "dist", "out", ".next", ".nuxt", "coverage", ".gradle", ".idea", ".tox", "vendor"}
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|specs|fixtures|testdata)/|(^|/)(test_[^/]*|[^/]*([._-](test|spec)|Tests?|IT))\.[^/.]+$")
DOWN_PATH = re.compile(r"(^|[/._-])(down|undo|rollback|revert)([/._-]|$)|(^|/)U\d[\w.]*__", re.I)
DOWN_MARK = re.compile(r"^[ \t]*--[ \t]*(\+goose[ \t]+Down|\+migrate[ \t]+Down|migrate:down)\b.*$", re.I | re.M)
CODE = {".java", ".kt", ".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".go", ".cs", ".php", ".rb", ".scala", ".groovy"}
MAX_FILES = 20000
MAX_BYTES = 512 * 1024
MAX_SQL_BYTES = 8 * 1024 * 1024
BOOKKEEPING = {"flyway_schema_history", "schema_migrations", "schema_version", "alembic_version", "django_migrations",
               "databasechangelog", "databasechangeloglock", "_prisma_migrations", "knex_migrations", "migrations"}
IDENT = r'(?:"[^"\n]+"|`[^`\n]+`|\[[^\]\n]+\]|[A-Za-z_][\w$#]*)'
QNAME = IDENT + r"(?:\s*\.\s*" + IDENT + r"){0,2}"
ALIAS_STOP = set("""where join inner left right full cross natural on using group order having limit offset union except
    intersect set values select window for fetch returning as lateral partition when then and or tablesample pivot start
    connect minus do default outer straight_join not null into from with is in exists case end between like""".split())
NOT_TABLES = {"select", "lateral", "unnest", "dual", "table", "values", "only", "set", "the", "a", "an", "this", "that",
              "your", "my", "our", "list", "here", "there", "it", "all", "each", "one", "to", "of", "where", "json_table"}
SQLISH = re.compile(r"\b(?:select\b[\s\S]{1,2000}?\bfrom|insert\s+(?:ignore\s+)?into|update\s+[\w.\"`\[\]]+\s+(?:\w+\s+)?set"
                    r"|delete\s+from|merge\s+into)\b", re.I)
STRONG = re.compile(r"[=*?(,]|:\w|\bvalues\b", re.I)
LITERAL = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|`[^`]*`|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'')
SNAKE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
PARENS = r"\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)"


def plain(name):
    """`"Sales"."Order Items"` -> `Order Items`: last dotted part, unquoted."""
    parts = re.findall(IDENT, name or "")
    return parts[-1].strip('"`[]') if parts else ""


def key(name):
    return plain(name).casefold()


def snake(name):
    return SNAKE.sub("_", name).casefold()


def line_of(text, offset):
    return text.count("\n", 0, offset) + 1


def columns_in(text):
    """`(a, "b" DESC, c(10))` -> ['a', 'b', 'c']"""
    inner = text.strip()
    if inner.startswith("("):
        inner = inner[1:inner.rfind(")")] if ")" in inner else inner[1:]
    found = []
    for piece in split_top(inner):
        match = re.match(r"\s*(" + IDENT + ")", piece[1])
        if match:
            found.append(plain(match.group(1)))
    return found


def split_top(text, separator=","):
    """Split at depth 0. Returns [(offset, piece)]."""
    pieces, depth, start = [], 0, 0
    for index, char in enumerate(text):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        elif char == separator and depth == 0:
            pieces.append((start, text[start:index]))
            start = index + 1
    pieces.append((start, text[start:]))
    return pieces


def closing(text, opening):
    depth = 0
    for index in range(opening, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    return len(text)


def quiet_sql(text):
    """Blank comments and the inside of string literals; keep every newline and offset."""
    out, index, size = list(text), 0, len(text)

    def blank(start, end):
        for position in range(start, min(end, size)):
            if out[position] != "\n":
                out[position] = " "

    while index < size:
        char = text[index]
        if char == "-" and text.startswith("--", index):
            end = text.find("\n", index)
            end = size if end < 0 else end
            blank(index, end)
            index = end
        elif char == "/" and text.startswith("/*", index):
            end = text.find("*/", index + 2)
            end = size if end < 0 else end + 2
            blank(index, end)
            index = end
        elif char == "'":
            end = index + 1
            while end < size:
                if text[end] == "'":
                    if text.startswith("''", end):
                        end += 2
                        continue
                    break
                end += 1
            blank(index + 1, end)
            index = end + 1
        elif char == "$":
            tag = re.match(r"\$[A-Za-z_]*\$", text[index:])
            end = text.find(tag.group(0), index + len(tag.group(0))) if tag else -1
            if tag and end > 0:
                blank(index, end + len(tag.group(0)))
                index = end + len(tag.group(0))
            else:
                index += 1
        elif char in '"`':
            end = text.find(char, index + 1)
            index = size if end < 0 else end + 1
        else:
            index += 1
    return "".join(out)


class Model:
    def __init__(self):
        self.tables = {}
        self.raw = []          # relation evidence before merging
        self.joins = []
        self.usage = {}
        self.notes = []
        self.entities = {}     # class or model name -> table key
        self.fields = {}       # (table key, field name) -> column name
        self.variables = {}    # Python name of a SQLAlchemy Table(...) -> table key
        self.files = {"schema": set(), "model": set(), "query": set()}
        self.skipped = 0

    def note(self, text):
        if text not in self.notes and len(self.notes) < 40:
            self.notes.append(text)

    def table(self, name, kind=None, file=None, line=0):
        ident = key(name)
        table = self.tables.setdefault(ident, {"name": plain(name), "columns": {}, "primary_key": [], "uniques": [],
                                               "indexes": [], "sources": []})
        if kind and not any(item["kind"] == kind and item["file"] == file for item in table["sources"]):
            if len(table["sources"]) < 6:
                table["sources"].append({"kind": kind, "file": file, "line": line})
        return table

    def column(self, table, name, type_=None, nullable=None, primary=False, unique=False):
        column = table["columns"].setdefault(name.casefold(), {"name": name, "type": None, "nullable": None,
                                                              "primary_key": False, "unique": False})
        if type_ and not column["type"]:
            column["type"] = type_
        if nullable is not None and column["nullable"] is None:
            column["nullable"] = nullable
        if primary:
            column["primary_key"], column["nullable"] = True, False
            if column["name"].casefold() not in [item.casefold() for item in table["primary_key"]]:
                table["primary_key"].append(column["name"])
        if unique:
            column["unique"] = True
        return column

    def relate(self, kind, file, line, source, columns, target, target_columns=(), **extra):
        self.raw.append(dict(kind=kind, file=file, line=line, source=key(source), columns=list(columns),
                             target=target, target_columns=list(target_columns or ()), **extra))

    def use(self, table, access, file, line, known_only):
        item = self.usage.setdefault((key(table), access, file), {"table": key(table), "access": access, "file": file,
                                                                 "line": line, "count": 0, "known_only": known_only})
        item["count"] += 1
        item["known_only"] = item["known_only"] and known_only


# ---------------------------------------------------------------- SQL DDL

TYPE_END = re.compile(r"\b(not|null|default|primary|unique|references|check|constraint|generated|collate|auto_increment"
                      r"|autoincrement|comment|on|identity|encode|visible|invisible|storage|compress|as)\b", re.I)


def read_column(model, table, text, file, line):
    match = re.match(r"\s*(" + IDENT + r")\s*([\s\S]*)", text)
    if not match:
        return
    name, rest = plain(match.group(1)), match.group(2)
    end = TYPE_END.search(rest)
    type_ = re.sub(r"\s+", " ", rest[:end.start()] if end else rest).strip() or None
    primary = bool(re.search(r"\bprimary\s+key\b", rest, re.I))
    not_null = bool(re.search(r"\bnot\s+null\b", rest, re.I))
    model.column(table, name, type_, nullable=not (not_null or primary), primary=primary,
                 unique=bool(re.search(r"\bunique\b", rest, re.I)))
    reference = re.search(r"\breferences\s+(" + QNAME + r")\s*(\([^)]*\))?", rest, re.I)
    if reference:
        model.relate("constraint", file, line, table["name"], [name], key(reference.group(1)),
                     columns_in(reference.group(2)) if reference.group(2) else [])


def read_table_item(model, table, text, file, line):
    """One comma-separated item of a CREATE TABLE body or an ALTER TABLE ADD."""
    item = text.strip()
    constraint = re.match(r"constraint\s+(" + IDENT + r")\s+", item, re.I)
    name = plain(constraint.group(1)) if constraint else None
    body = item[constraint.end():] if constraint else item
    foreign = re.match(r"foreign\s+key\s*(?:" + IDENT + r"\s*)?(\([^)]*\))\s*references\s+(" + QNAME + r")\s*(\([^)]*\))?", body, re.I)
    if foreign:
        model.relate("constraint", file, line, table["name"], columns_in(foreign.group(1)), key(foreign.group(2)),
                     columns_in(foreign.group(3)) if foreign.group(3) else [], name=name)
        return True
    primary = re.match(r"primary\s+key\s*(?:clustered\s*|nonclustered\s*)?(\([^)]*\))", body, re.I)
    if primary:
        for column in columns_in(primary.group(1)):
            model.column(table, column, primary=True)
        return True
    unique = re.match(r"unique\s*(?:key\s*|index\s*)?(?:" + IDENT + r"\s*)?(\([\s\S]*\))", body, re.I)
    if unique:
        table["uniques"].append(columns_in(unique.group(1)))
        return True
    index = re.match(r"(?:fulltext\s+|spatial\s+)?(?:key|index)\s*(?:" + IDENT + r"\s*)?(\([\s\S]*\))", body, re.I)
    if index:
        table["indexes"].append(columns_in(index.group(1)))
        return True
    return bool(re.match(r"(check|exclude|like|period|partition)\b", body, re.I)) or bool(constraint)


def drop_relations(model, keep):
    model.raw = [item for item in model.raw if item["kind"] != "constraint" or keep(item)]


def rename_table(model, old, new):
    table = model.tables.pop(key(old), None)
    if table is None:
        return
    table["name"] = plain(new)
    known = model.tables.get(key(new))
    if known:  # a model or an earlier file already named the table by its new name: keep what both said
        for ident, column in known["columns"].items():
            mine = table["columns"].setdefault(ident, column)
            for field in ("type", "nullable"):
                if mine[field] is None:
                    mine[field] = column[field]
            mine["primary_key"], mine["unique"] = mine["primary_key"] or column["primary_key"], mine["unique"] or column["unique"]
        for field in ("primary_key", "uniques", "indexes", "sources"):
            table[field].extend(item for item in known[field] if item not in table[field])
    model.tables[key(new)] = table
    for item in model.raw:
        if item["source"] == key(old):
            item["source"] = key(new)
        if item["target"] == key(old):
            item["target"] = key(new)


def read_alter(model, table_name, actions, file, text, offset):
    table = model.table(table_name, "ddl", file, line_of(text, offset))
    ident = key(table_name)
    for start, action in split_top(actions):
        line = line_of(text, offset + start)
        body = action.strip()
        add = re.match(r"add\s+(?:column\s+)?(?:if\s+not\s+exists\s+)?", body, re.I)
        if add:
            rest = body[add.end():]
            if rest.startswith("("):
                for inner_start, inner in split_top(rest[1:closing(rest, 0)]):
                    if not read_table_item(model, table, inner, file, line):
                        read_column(model, table, inner, file, line)
            elif not read_table_item(model, table, rest, file, line):
                read_column(model, table, rest, file, line)
            continue
        dropped = re.match(r"drop\s+(?:constraint|foreign\s+key)\s+(?:if\s+exists\s+)?(" + IDENT + ")", body, re.I)
        if dropped:
            gone = plain(dropped.group(1)).casefold()
            drop_relations(model, lambda item: not (item["source"] == ident and (item.get("name") or "").casefold() == gone))
            continue
        dropped = re.match(r"drop\s+(?:column\s+)?(?:if\s+exists\s+)?(" + IDENT + r")\s*(?:cascade|restrict)?\s*$", body, re.I)
        if dropped and not re.match(r"drop\s+(primary|index|key|partition|default|not)\b", body, re.I):
            gone = plain(dropped.group(1)).casefold()
            table["columns"].pop(gone, None)
            table["primary_key"] = [item for item in table["primary_key"] if item.casefold() != gone]
            drop_relations(model, lambda item: not (item["source"] == ident and gone in [c.casefold() for c in item["columns"]]))
            continue
        renamed = re.match(r"rename\s+(?:column\s+)?(" + IDENT + r")\s+to\s+(" + IDENT + ")", body, re.I)
        if renamed:
            old, new = plain(renamed.group(1)), plain(renamed.group(2))
            column = table["columns"].pop(old.casefold(), None)
            if column:
                column["name"] = new
                table["columns"][new.casefold()] = column
                table["primary_key"] = [new if item.casefold() == old.casefold() else item for item in table["primary_key"]]
            for item in model.raw:
                if item["source"] == ident:
                    item["columns"] = [new if c.casefold() == old.casefold() else c for c in item["columns"]]
                if item["target"] == ident:
                    item["target_columns"] = [new if c.casefold() == old.casefold() else c for c in item["target_columns"]]
            continue
        renamed = re.match(r"rename\s+to\s+(" + QNAME + ")", body, re.I)
        if renamed:
            rename_table(model, table_name, renamed.group(1))
            table_name, ident = renamed.group(1), key(renamed.group(1))
            continue
        nullable = re.match(r"alter\s+(?:column\s+)?(" + IDENT + r")\s+(set|drop)\s+not\s+null", body, re.I)
        if nullable and plain(nullable.group(1)).casefold() in table["columns"]:
            table["columns"][plain(nullable.group(1)).casefold()]["nullable"] = nullable.group(2).casefold() == "drop"


def read_ddl(model, file, text):
    """Returns the statements that are not schema changes, for the query reader."""
    marker = DOWN_MARK.search(text)
    if marker:
        text = text[:marker.start()]
    quiet = quiet_sql(text)
    queries, schema = [], False
    for offset, statement in split_top(quiet, ";"):
        lead = len(statement) - len(statement.lstrip())
        start, body = offset + lead, statement.strip()
        if not body:
            continue
        line = line_of(text, start)
        create = re.match(r"create\s+(?:(?:global\s+|local\s+)?(?:temporary|temp)\s+|unlogged\s+|or\s+replace\s+|foreign\s+)*table\s+"
                          r"(?:if\s+not\s+exists\s+)?(" + QNAME + r")\s*", body, re.I)
        if create:
            schema = True
            table = model.table(create.group(1), "ddl", file, line)
            rest = body[create.end():]
            if rest.startswith("(") and not re.match(r"\(\s*like\b", rest, re.I):
                end = closing(rest, 0)
                for item_start, item in split_top(rest[1:end]):
                    item_line = line_of(text, start + create.end() + 1 + item_start + len(item) - len(item.lstrip()))
                    if item.strip() and not read_table_item(model, table, item, file, item_line):
                        read_column(model, table, item, file, item_line)
            elif re.match(r"as\b", rest, re.I):
                queries.append((line, rest))
            continue
        alter = re.match(r"alter\s+table\s+(?:only\s+)?(?:if\s+exists\s+)?(" + QNAME + r")\s+([\s\S]+)", body, re.I)
        if alter:
            schema = True
            read_alter(model, alter.group(1), alter.group(2), file, text, start + alter.start(2))
            continue
        index = re.match(r"create\s+(unique\s+)?(?:clustered\s+|nonclustered\s+)?index\s+(?:concurrently\s+)?(?:if\s+not\s+exists\s+)?"
                         r"(?:" + QNAME + r"\s+)?on\s+(?:only\s+)?(" + QNAME + r")\s*(?:using\s+\w+\s*)?(\([\s\S]*\))", body, re.I)
        if index:
            schema = True
            table = model.table(index.group(2), "ddl", file, line)
            columns = columns_in(index.group(3)[:closing(index.group(3), 0) + 1])
            table["uniques" if index.group(1) else "indexes"].append(columns)
            continue
        drop = re.match(r"drop\s+table\s+(?:if\s+exists\s+)?([\s\S]+?)(?:\s+cascade(?:\s+constraints)?|\s+restrict|\s+purge)?\s*$", body, re.I)
        if drop:
            schema = True
            for start_, name in split_top(drop.group(1)):
                gone = key(name)
                model.tables.pop(gone, None)
                drop_relations(model, lambda item: gone not in (item["source"], item["target"]))
            continue
        rename = re.match(r"rename\s+table\s+(" + QNAME + r")\s+to\s+(" + QNAME + ")", body, re.I)
        if rename:
            schema = True
            rename_table(model, rename.group(1), rename.group(2))
            continue
        if re.match(r"(create|alter|drop|comment|grant|revoke|set|use|begin|commit|start|lock|unlock)\b", body, re.I) \
                and not re.match(r"create\s+(?:or\s+replace\s+)?(?:materialized\s+)?view\b", body, re.I):
            continue
        queries.append((line, body))
    if schema:
        model.files["schema"].add(file)
    return queries


# ---------------------------------------------------------------- SQL queries

FUNCTION_FROM = re.compile(r"\b(extract|trim|substring|overlay|position)\s*\([^()]*\)|\bdistinct\s+from\b", re.I)
ALIAS = r"(?:\s+(?:as\s+)?(?!(?:" + "|".join(sorted(ALIAS_STOP)) + r")\b)([A-Za-z_]\w*))?"
TABLE_REF = re.compile(r"\b(from|join|update|into)\s+(?:only\s+)?(" + QNAME + r")(?![\w$#.])" + ALIAS, re.I)
MORE_TABLES = re.compile(r"\s*,\s*(" + QNAME + r")(?![\w$#.])(?!\s*\()" + ALIAS, re.I)
EQUALITY = re.compile(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*(?:\(\+\))?\s*=\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b")


def read_query(model, file, line, sql, origin):
    text = FUNCTION_FROM.sub(lambda match: " " * len(match.group(0)), sql.replace('"', "").replace("`", ""))
    ctes = {name.casefold() for name in re.findall(r"(?:\bwith\s+(?:recursive\s+)?|,\s*)([A-Za-z_]\w*)\s+as\s*\(", text, re.I)}
    aliases, order = {}, []

    def add(name, alias, access, offset):
        ident = key(name)
        if not ident or ident in NOT_TABLES or ident in ctes or ident in ALIAS_STOP:
            return
        if alias and alias.casefold() not in ALIAS_STOP:
            aliases[alias.casefold()] = ident
        aliases.setdefault(ident, ident)
        order.append((ident, access, line + text.count("\n", 0, offset)))

    for match in TABLE_REF.finditer(text):
        verb, before = match.group(1).casefold(), text[max(0, match.start() - 24):match.start()]
        if verb == "into" and not re.search(r"\b(insert(\s+ignore)?|merge|replace)\s+$", before, re.I):
            continue
        if verb == "update" and not re.match(r"\s+set\b", text[match.end():], re.I):
            continue
        if verb in ("from", "join") and re.match(r"\s*\(", text[match.end(2):]):
            continue    # a function that returns rows, not a table
        write = verb in ("update", "into") or (verb == "from" and re.search(r"\bdelete\s+$", before, re.I))
        add(match.group(2), match.group(3), "write" if write else "read", match.start())
        end = match.end()
        while verb == "from":
            more = MORE_TABLES.match(text, end)
            if not more:
                break
            add(more.group(1), more.group(2), "read", more.start())
            end = more.end()
    for match in re.finditer(r"\btruncate\s+(?:table\s+)?(" + QNAME + ")", text, re.I):
        add(match.group(1), None, "write", match.start())
    if not order:
        return
    strong = origin != "code" or bool(STRONG.search(text))
    for ident, access, at in order:
        model.use(ident, access, file, at, known_only=not strong)
    model.files["query"].add(file)
    for match in EQUALITY.finditer(text):
        left, right = aliases.get(match.group(1).casefold()), aliases.get(match.group(3).casefold())
        if left and right and (left != right or match.group(1).casefold() != match.group(3).casefold()):
            model.joins.append({"file": file, "line": line + text.count("\n", 0, match.start()), "left": left,
                                "left_column": match.group(2), "right": right, "right_column": match.group(4)})
    using = re.search(r"\bjoin\s+" + QNAME + r"(?:\s+(?:as\s+)?[A-Za-z_]\w*)?\s+using\s*\(\s*([A-Za-z_]\w*)\s*\)", text, re.I)
    tables = list(dict.fromkeys(ident for ident, access, at in order))
    if using and len(tables) == 2:
        model.joins.append({"file": file, "line": line + text.count("\n", 0, using.start()), "left": tables[0],
                            "left_column": using.group(1), "right": tables[1], "right_column": using.group(1)})


def read_mapper_xml(model, file, text):
    if not re.search(r"<(mapper|sqlMap|select|insert|update|delete)\b", text):
        return
    for match in re.finditer(r"<(select|insert|update|delete|sql)\b[^>]*>([\s\S]*?)</\1>", text):
        body = re.sub(r"<!\[CDATA\[|\]\]>", " ", match.group(2))
        body = re.sub(r"<[^>]*>", lambda tag: re.sub(r"[^\n]", " ", tag.group(0)), body)
        body = body.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
        read_query(model, file, line_of(text, match.start(2)), re.sub(r"[#$]\{[^}]*\}", "?", body), "mapper")


def read_code_sql(model, file, text):
    if not re.search(r"select\s|insert\s+into|update\s|delete\s+from|\sjoin\s", text, re.I):
        return
    group, last_end, start = [], None, 0
    for match in LITERAL.finditer(text):
        raw = match.group(0)
        quote = 3 if raw[:3] in ('"""', "'''") else 1
        if last_end is not None and re.fullmatch(r"[\s+.\\]*", text[last_end:match.start()]):
            group.append(raw[quote:-quote])
        else:
            flush_literal(model, file, text, start, group)
            group, start = [raw[quote:-quote]], match.start()
        last_end = match.end()
    flush_literal(model, file, text, start, group)


def flush_literal(model, file, text, start, group):
    sql = " ".join(group)
    if group and SQLISH.search(sql):
        sql = re.sub(r"\\[nrt]", " ", sql).replace('\\"', '"').replace("\\'", "'")
        read_query(model, file, line_of(text, start), sql, "code")


# ---------------------------------------------------------------- Prisma

PRISMA_SCALARS = {"String", "Boolean", "Int", "BigInt", "Float", "Decimal", "DateTime", "Json", "Bytes"}


def read_prisma(model, files):
    blocks, enums = [], set()
    for file, text in files:
        clean = re.sub(r"//[^\n]*", "", text)
        if re.search(r'relationMode\s*=\s*"prisma"', clean):
            model.note("{}: relationMode = \"prisma\", so the database has no foreign keys by design".format(file))
        enums.update(re.findall(r"^\s*enum\s+(\w+)\s*\{", clean, re.M))
        for match in re.finditer(r"^\s*model\s+(\w+)\s*\{([\s\S]*?)^\s*\}", clean, re.M):
            blocks.append((file, text, match))
    names = {match.group(1) for file, text, match in blocks}
    lists = {}
    for file, text, match in blocks:
        name, body = match.group(1), match.group(2)
        mapped = re.search(r'@@map\(\s*"([^"]+)"', body)
        table = model.table(mapped.group(1) if mapped else name, "model", file, line_of(text, match.start(1)))
        model.entities[name] = key(table["name"])
        model.files["model"].add(file)
        relations = []
        for offset, row in [(m.start(), m.group(0)) for m in re.finditer(r"[^\n]+", body)]:
            field = re.match(r"\s*(\w+)\s+(\w+)(\[\]|\?)?(.*)", row)
            line = line_of(text, match.start(2) + offset)
            if not field or row.strip().startswith("@@"):
                for kind, target in (("@@id", "primary"), ("@@unique", "uniques"), ("@@index", "indexes")):
                    block = re.match(r"\s*" + kind + r"\(\s*(?:fields:\s*)?\[([^\]]*)\]", row)
                    if block:
                        relations.append((target, [item.strip() for item in block.group(1).split(",") if item.strip()], line))
                continue
            field_name, type_, modifier, attributes = field.group(1), field.group(2), field.group(3), field.group(4)
            if type_ in names:
                declared = re.search(r"@relation\(([^)]*)\)", attributes)
                fields = re.search(r"fields:\s*\[([^\]]*)\]", declared.group(1)) if declared else None
                references = re.search(r"references:\s*\[([^\]]*)\]", declared.group(1)) if declared else None
                label = re.search(r'(?:name:\s*)?"([^"]+)"', declared.group(1)) if declared else None
                if fields:
                    relations.append(("relation", ([item.strip() for item in fields.group(1).split(",")], type_,
                                                   [item.strip() for item in references.group(1).split(",")] if references else []), line))
                elif modifier == "[]":
                    lists.setdefault((name, type_, label.group(1) if label else ""), []).append((file, line))
                continue
            column = re.search(r'@map\(\s*"([^"]+)"', attributes)
            column = column.group(1) if column else field_name
            model.fields[(key(table["name"]), field_name)] = column
            if type_ in PRISMA_SCALARS or type_ in enums or type_ == "Unsupported":
                model.column(table, column, type_, nullable=modifier == "?", primary="@id" in attributes.split(),
                             unique="@unique" in re.sub(r"\(.*?\)", "", attributes).split())
        for kind, value, line in relations:
            lookup = lambda item: model.fields.get((key(table["name"]), item), item)
            if kind == "relation":
                model.relate("mapping", file, line, table["name"], [lookup(item) for item in value[0]],
                             None, value[2], entity=value[1], entity_fields=True)
            elif kind == "primary":
                for item in value:
                    model.column(table, lookup(item), primary=True)
            else:
                table[kind].append([lookup(item) for item in value])
    for (left, right, label), places in sorted(lists.items()):
        file, line = places[0]
        if (left < right and (right, left, label) in lists) or (left == right and len(places) == 2):
            via = "_" + label if label else "_{}To{}".format(*sorted((left, right)))
            model.relate("mapping", file, line, model.entities[left], [], None, [], entity=right, many=True, via=via)


# ---------------------------------------------------------------- Python: Django and SQLAlchemy

def dotted(node):
    if isinstance(node, ast.Call):
        node = node.func
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def constant(node, default=None):
    return node.value if isinstance(node, ast.Constant) else default


def keywords(call):
    return {item.arg: item.value for item in call.keywords if item.arg}


def assignments(body):
    for node in body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            yield node.targets[0].id, node.value, None, node.lineno
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            yield node.target.id, node.value, node.annotation, node.lineno


def read_python(model, file, text):
    if not re.search(r"\bmodels\.|\bColumn\(|\bmapped_column\(|\bForeignKey\b", text):
        return
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        model.note("{}: not parsed as Python 3; models in it were not read".format(file))
        return
    for name, value, annotation, line in assignments(tree.body):
        if isinstance(value, ast.Call) and dotted(value).split(".")[-1] == "Table" and value.args and isinstance(constant(value.args[0]), str):
            table = model.table(constant(value.args[0]), "model", file, line)
            model.variables[name] = key(table["name"])
            model.files["model"].add(file)
            for item in value.args[1:]:
                if isinstance(item, ast.Call):
                    alchemy_item(model, table, None, item, None, file, item.lineno)
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        names = dict((name, value) for name, value, annotation, line in assignments(node.body))
        if isinstance(constant(names.get("__tablename__")), str):
            read_alchemy(model, node, constant(names["__tablename__"]), file)
        elif any(isinstance(value, ast.Call) and django_field(value, node)
                 for name, value, annotation, line in assignments(node.body)):
            read_django(model, node, file)


DJANGO_RELATIONS = {"ForeignKey", "OneToOneField", "ManyToManyField"}


def django_field(call, node):
    """`models.CharField(...)`, or a bare field class inside a class that extends a `...Model`."""
    name = dotted(call)
    kind = name.split(".")[-1]
    if not (kind.endswith("Field") or kind in DJANGO_RELATIONS):
        return False
    return name.startswith("models.") or any(dotted(base).split(".")[-1].endswith("Model") for base in node.bases)


def django_target(node, class_name):
    if isinstance(node, ast.Name):
        return node.id
    value = constant(node)
    if isinstance(value, str):
        return class_name if value == "self" else value
    return None


def read_django(model, node, file):
    meta = next((item for item in node.body if isinstance(item, ast.ClassDef) and item.name == "Meta"), None)
    options = dict((name, value) for name, value, annotation, line in assignments(meta.body)) if meta else {}
    if constant(options.get("abstract")) is True:
        return
    folder = Path(file).parent
    app = (folder.parent if folder.name == "models" else folder).name or "app"
    table_name = constant(options.get("db_table")) or "{}_{}".format(app, node.name.casefold())
    table = model.table(table_name, "model", file, node.lineno)
    model.entities[node.name] = model.entities["{}.{}".format(app, node.name)] = key(table_name)
    model.files["model"].add(file)
    primary = False
    for name, value, annotation, line in assignments(node.body):
        if not isinstance(value, ast.Call) or not django_field(value, node):
            continue
        kind, options = dotted(value).split(".")[-1], keywords(value)
        if kind in ("ForeignKey", "OneToOneField"):
            target = django_target(value.args[0] if value.args else options.get("to"), node.name)
            column = constant(options.get("db_column")) or name + "_id"
            model.fields[(key(table_name), name)] = column
            model.column(table, column, kind, nullable=constant(options.get("null")) is True,
                         primary=constant(options.get("primary_key")) is True,
                         unique=kind == "OneToOneField" or constant(options.get("unique")) is True)
            primary = primary or constant(options.get("primary_key")) is True
            if target is None:
                model.note("{}:{}: target of {} is not a literal; relation not read".format(file, line, name))
                continue
            to_field = constant(options.get("to_field"))
            model.relate("mapping", file, line, table_name, [column], None, [to_field] if to_field else [], entity=target,
                         detail="db_constraint=False" if constant(options.get("db_constraint")) is False else None)
        elif kind == "ManyToManyField":
            target = django_target(value.args[0] if value.args else options.get("to"), node.name)
            through = django_target(options.get("through"), node.name) if options.get("through") is not None else None
            via = constant(options.get("db_table")) or "{}_{}".format(table_name, name)
            if target is not None:
                model.relate("mapping", file, line, table_name, [], None, [], entity=target, many=True,
                             via=via, via_entity=through)
        else:
            column = constant(options.get("db_column")) or name
            model.fields[(key(table_name), name)] = column
            model.column(table, column, kind, nullable=constant(options.get("null")) is True,
                         primary=constant(options.get("primary_key")) is True, unique=constant(options.get("unique")) is True)
            primary = primary or constant(options.get("primary_key")) is True
    if not primary:
        model.column(table, "id", "AutoField (implicit)", primary=True)


def alchemy_item(model, table, attribute, call, annotation, file, line):
    kind = dotted(call).split(".")[-1]
    options = keywords(call)
    if kind in ("Column", "mapped_column"):
        args = list(call.args)
        name = attribute
        if args and isinstance(constant(args[0]), str):
            name = constant(args.pop(0))
        if not name:
            return
        type_ = next((dotted(item).split(".")[-1] for item in args if dotted(item) and dotted(item).split(".")[-1] != "ForeignKey"), None)
        optional = None
        if annotation is not None:
            source = ast.dump(annotation)
            optional = True if ("Optional" in source or "None" in source) else False
            if not type_:
                inner = annotation.slice if isinstance(annotation, ast.Subscript) else annotation
                type_ = dotted(inner) or (dotted(inner.slice) if isinstance(inner, ast.Subscript) else None)
        nullable = constant(options.get("nullable"), optional)
        primary = constant(options.get("primary_key")) is True
        if attribute:
            model.fields[(key(table["name"]), attribute)] = name
        model.column(table, name, type_, nullable=nullable, primary=primary, unique=constant(options.get("unique")) is True)
        for item in args:
            if isinstance(item, ast.Call) and dotted(item).split(".")[-1] == "ForeignKey" and item.args:
                target = item.args[0]
                if isinstance(constant(target), str):
                    parts = constant(target).split(".")
                    model.relate("mapping", file, line, table["name"], [name], key(parts[-2]) if len(parts) > 1 else None,
                                 [parts[-1]], entity=None if len(parts) > 1 else parts[0])
                elif isinstance(target, ast.Attribute):
                    model.relate("mapping", file, line, table["name"], [name], None, [target.attr],
                                 entity=dotted(target.value).split(".")[-1], entity_fields=True)
    elif kind == "ForeignKeyConstraint" and len(call.args) >= 2:
        local = [constant(item) for item in getattr(call.args[0], "elts", [])]
        remote = [constant(item) for item in getattr(call.args[1], "elts", [])]
        if local and all(isinstance(item, str) for item in local + remote) and remote:
            model.relate("mapping", file, line, table["name"], local, key(remote[0].split(".")[-2]) if "." in remote[0] else None,
                         [item.split(".")[-1] for item in remote])
    elif kind in ("UniqueConstraint", "Index", "PrimaryKeyConstraint"):
        columns = [constant(item) for item in call.args if isinstance(constant(item), str)]
        if kind == "Index":
            columns = columns[1:]
            (table["uniques"] if constant(options.get("unique")) is True else table["indexes"]).append(columns)
        elif kind == "UniqueConstraint":
            table["uniques"].append(columns)
        else:
            for column in columns:
                model.column(table, column, primary=True)


def annotated_target(annotation):
    """`Mapped[list["Tag"]]` -> Tag"""
    names = [item.value if isinstance(item, ast.Constant) else item.id for item in ast.walk(annotation)
             if (isinstance(item, ast.Constant) and isinstance(item.value, str)) or isinstance(item, ast.Name)]
    names = [item for item in names if item not in ("Mapped", "list", "List", "set", "Set", "Optional", "Sequence", "Collection")]
    return names[-1] if names else None


def read_alchemy(model, node, table_name, file):
    table = model.table(table_name, "model", file, node.lineno)
    model.entities[node.name] = key(table_name)
    model.files["model"].add(file)
    for name, value, annotation, line in assignments(node.body):
        if name == "__table_args__":
            for item in getattr(value, "elts", []):
                if isinstance(item, ast.Call):
                    alchemy_item(model, table, None, item, None, file, item.lineno)
        elif isinstance(value, ast.Call):
            kind = dotted(value).split(".")[-1]
            if kind == "relationship":
                options = keywords(value)
                secondary = options.get("secondary")
                target = value.args[0] if value.args else options.get("argument")
                target = constant(target) or (dotted(target) if target is not None else None)
                if not target and annotation is not None:
                    target = annotated_target(annotation)
                via = (constant(secondary) or dotted(secondary)) if secondary is not None else None
                if secondary is not None and target and via:
                    model.relate("mapping", file, line, table_name, [], None, [], entity=str(target).split(".")[-1],
                                 many=True, via=str(via).split(".")[-1], via_variable=constant(secondary) is None)
            else:
                alchemy_item(model, table, name, value, annotation, file, line)


# ---------------------------------------------------------------- JPA / Hibernate (Java, Kotlin)

ANNOTATION = r"@[\w.]+(?:\s*" + PARENS + r")?"
JAVA_MEMBER = re.compile(r"((?:" + ANNOTATION + r"\s*)+)(?:(?:private|protected|public|static|final|transient|volatile|abstract)\s+)*"
                         r"([\w.]+(?:\s*<[^;=(){}]*>)?(?:\[\])?)\s+(\w+)\s*(=[^;]*;|;|\(\s*\))")
KOTLIN_MEMBER = re.compile(r"((?:" + ANNOTATION + r"\s*)+)(?:(?:private|protected|public|internal|open|override|lateinit)\s+)*"
                           r"(?:val|var)\s+(\w+)\s*:\s*([\w.]+(?:\s*<[^=(){}\n]*>)?\??)")


def strip_code_comments(text):
    def blank(match):
        value = match.group(0)
        return value if value[0] in "\"'" else re.sub(r"[^\n]", " ", value)
    return re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*[\s\S]*?\*/', blank, text)


def annotation_args(annotations, name):
    match = re.search(r"@(?:[\w.]+\.)?" + name + r"\b\s*(" + PARENS + r")?", annotations)
    if not match:
        return None
    return match.group(1)[1:-1] if match.group(1) else ""


def setting(args, name, default=None):
    match = re.search(r"\b" + name + r"\s*=\s*(?:\"([^\"]*)\"|(\w+))", args or "")
    if not match:
        bare = re.fullmatch(r"\s*\"([^\"]*)\"\s*", args or "") if name in ("name", "value") else None
        return bare.group(1) if bare else default
    return match.group(1) if match.group(1) is not None else match.group(2)


def read_jpa(model, file, text):
    if "@Entity" not in text:
        return
    code = strip_code_comments(text)
    kotlin = file.endswith(".kt")
    for match in re.finditer(r"((?:" + ANNOTATION + r"\s*)+)(?:(?:public|abstract|final|open|data|internal)\s+)*class\s+(\w+)", code):
        header, class_name = match.group(1), match.group(2)
        if annotation_args(header, "Entity") is None:
            continue
        following = re.search(r"\n(?:" + ANNOTATION + r"\s*)+(?:(?:public|abstract|final|open|data|internal)\s+)*class\s+\w+", code[match.end():])
        body = code[match.end():match.end() + following.start()] if following else code[match.end():]
        named = setting(annotation_args(header, "Table"), "name")
        table = model.table(named or snake(class_name), "model", file, line_of(code, match.start(2)))
        if not named:
            model.note("{}: table name of {} is not declared; assumed {} (snake_case default)".format(file, class_name, table["name"]))
        model.entities[class_name] = key(table["name"])
        model.files["model"].add(file)
        for member in (KOTLIN_MEMBER if kotlin else JAVA_MEMBER).finditer(body):
            annotations = member.group(1)
            if kotlin:
                field, type_ = member.group(2), member.group(3)
            else:
                type_, field = member.group(2), member.group(3)
                if member.group(4).startswith("("):
                    getter = re.match(r"(?:get|is)([A-Z]\w*)$", field)
                    if not getter:
                        continue
                    field = getter.group(1)[0].lower() + getter.group(1)[1:]
            line = line_of(code, match.end() + member.start(2 if kotlin else 3))
            if annotation_args(annotations, "Transient") is not None:
                continue
            inner = re.search(r"<\s*(?:[\w.?]+\s*,\s*)?([\w.]+)\s*>", type_)
            target = (inner.group(1) if inner else type_).rstrip("?").split(".")[-1]
            explicit = re.search(r"targetEntity\s*=\s*([\w.]+?)(?:\.class|::class)", annotations)
            target = explicit.group(1).split(".")[-1] if explicit else target
            join = annotation_args(annotations, "JoinColumn")
            to_one = annotation_args(annotations, "ManyToOne")
            one_one = annotation_args(annotations, "OneToOne")
            if to_one is not None or (one_one is not None and "mappedBy" not in one_one):
                column = setting(join, "name") or snake(field) + "_id"
                referenced = setting(join, "referencedColumnName")
                nullable = setting(join, "nullable")
                optional = setting(to_one if to_one is not None else one_one, "optional")
                model.fields[(key(table["name"]), field)] = column
                model.column(table, column, None, nullable=False if "false" in (nullable, optional) else None,
                             primary=annotation_args(annotations, "Id") is not None,
                             unique=one_one is not None or setting(join, "unique") == "true")
                model.relate("mapping", file, line, table["name"], [column], None, [referenced] if referenced else [], entity=target)
            elif annotation_args(annotations, "ManyToMany") is not None:
                join_table = annotation_args(annotations, "JoinTable")
                if "mappedBy" not in annotation_args(annotations, "ManyToMany") and join_table is not None:
                    via = setting(join_table, "name") or "{}_{}".format(table["name"], snake(field))
                    model.relate("mapping", file, line, table["name"], [], None, [], entity=target, many=True, via=via)
            elif annotation_args(annotations, "OneToMany") is not None:
                if "mappedBy" not in annotation_args(annotations, "OneToMany") and join is not None and setting(join, "name"):
                    model.relate("mapping", file, line, None, [setting(join, "name")], key(table["name"]), [],
                                 source_entity=target)
            elif annotation_args(annotations, "Embedded") is None and annotation_args(annotations, "ElementCollection") is None:
                declared = annotation_args(annotations, "Column")
                column = setting(declared, "name") or snake(field)
                model.fields[(key(table["name"]), field)] = column
                model.column(table, column, type_.strip(), nullable=False if setting(declared, "nullable") == "false" else None,
                             primary=annotation_args(annotations, "Id") is not None or annotation_args(annotations, "EmbeddedId") is not None,
                             unique=setting(declared, "unique") == "true")


# ---------------------------------------------------------------- discovery and assembly

def discover(root, scopes, include_tests):
    try:
        result = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                                capture_output=True, timeout=60)
        names = result.stdout.decode("utf-8", "replace").split("\0") if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        names = None
    if names is None:
        names = []
        for folder, dirs, files in os.walk(str(root)):
            dirs[:] = sorted(item for item in dirs if item not in SKIP_DIRS and not (Path(folder) / item).is_symlink())
            names.extend((Path(folder) / item).relative_to(root).as_posix() for item in sorted(files))
    kept = []
    for name in sorted(filter(None, names), key=natural):
        parts = name.split("/")
        if any(part in SKIP_DIRS for part in parts[:-1]) or (not include_tests and TEST_PATH.search(name)):
            continue
        if scopes and not any(name == scope or name.startswith(scope.rstrip("/") + "/") for scope in scopes):
            continue
        suffix = Path(name).suffix.casefold()
        if suffix in CODE or suffix in (".sql", ".ddl", ".prisma", ".xml"):
            kept.append(name)
    return kept[:MAX_FILES], len(kept) > MAX_FILES


def natural(name):
    return [int(piece) if piece.isdigit() else piece.casefold() for piece in re.split(r"(\d+)", name)]


def load(root, name):
    path = root / name
    try:
        if path.is_symlink() or not path.is_file():
            return None
        limit = MAX_SQL_BYTES if path.suffix.casefold() in (".sql", ".ddl") else MAX_BYTES
        if path.stat().st_size > limit:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def build(root, scopes=(), include_tests=False):
    model = Model()
    names, truncated = discover(root, scopes, include_tests)
    if truncated:
        model.note("more than {} candidate files; the rest were not read".format(MAX_FILES))
    prisma, later = [], []
    for name in names:
        text = load(root, name)
        if text is None:
            model.skipped += 1
            continue
        suffix = Path(name).suffix.casefold()
        if suffix in (".sql", ".ddl"):
            if DOWN_PATH.search(name):
                continue
            later.extend((name, line, sql, "sql") for line, sql in read_ddl(model, name, text))
        elif suffix == ".prisma":
            prisma.append((name, text))
        elif suffix == ".xml":
            later.append((name, text, None, "xml"))
        else:
            if suffix == ".py":
                read_python(model, name, text)
            elif suffix in (".java", ".kt"):
                read_jpa(model, name, text)
            later.append((name, text, None, "code"))
    read_prisma(model, prisma)
    for name, first, second, origin in later:
        if origin == "sql":
            read_query(model, name, first, second, "sql")
        elif origin == "xml":
            read_mapper_xml(model, name, first)
        else:
            read_code_sql(model, name, first)
    return finish(model)


def unique_columns(table, columns):
    wanted = sorted(item.casefold() for item in columns)
    if not wanted:
        return False
    if sorted(item.casefold() for item in table["primary_key"]) == wanted:
        return True
    if any(sorted(item.casefold() for item in group) == wanted for group in table["uniques"]):
        return True
    return len(wanted) == 1 and table["columns"].get(wanted[0], {}).get("unique", False)


def indexed(table, columns):
    wanted = [item.casefold() for item in columns]
    groups = [table["primary_key"]] + table["uniques"] + table["indexes"]
    if any(sorted(item.casefold() for item in group[:len(wanted)]) == sorted(wanted) for group in groups if len(group) >= len(wanted)):
        return True
    return len(wanted) == 1 and table["columns"].get(wanted[0], {}).get("unique", False)


def finish(model):
    known = lambda ident: any(item["kind"] in ("ddl", "model") for item in model.tables.get(ident, {}).get("sources", []))
    relations = {}

    def resolve_entity(name):
        return model.entities.get(name) or model.entities.get(name.split(".")[-1]) or (
            "_".join(name.casefold().split(".")) if "." in name else None)

    def merge(source, columns, target, target_columns, evidence, **flags):
        if flags.get("many"):
            ident = ("many",) + tuple(sorted((source, target))) + (key(flags.get("via") or ""),)
        else:
            ident = (source, tuple(item.casefold() for item in columns), target, tuple(item.casefold() for item in target_columns))
        relation = relations.setdefault(ident, {"from": {"table": source, "columns": list(columns)},
                                                "to": {"table": target, "columns": list(target_columns)},
                                                "evidence": [], "via": flags.get("via"), "many": bool(flags.get("many")),
                                                "direction": flags.get("direction", "declared")})
        if evidence not in relation["evidence"]:
            relation["evidence"].append(evidence)
        return relation

    for item in model.raw:
        source, target = item["source"], item["target"]
        if item.get("source_entity"):
            source = resolve_entity(item["source_entity"])
        if item.get("entity"):
            target = resolve_entity(item["entity"])
        if not source or not target:
            model.note("{}:{}: {} is not a model that was read; relation skipped".format(
                item["file"], item["line"], item.get("entity") or item.get("source_entity")))
            continue
        via = item.get("via")
        if item.get("via_entity"):
            via = resolve_entity(item["via_entity"]) or via
        if item.get("via_variable"):
            if via not in model.variables:
                model.note("{}:{}: association table {} is not a Table(...) that was read; its name is assumed".format(
                    item["file"], item["line"], via))
            via = model.variables.get(via, via)
        target_columns = item["target_columns"]
        if item.get("entity_fields"):
            target_columns = [model.fields.get((target, column), column) for column in target_columns]
        parent = model.tables.get(target)
        if not target_columns and parent and not item.get("many") and len(parent["primary_key"]) == len(item["columns"]):
            target_columns = list(parent["primary_key"])
        for ident, kind in ((source, "model" if item["kind"] == "mapping" else "ddl"), (target, None)):
            if ident not in model.tables:
                model.table(ident, kind if kind == "model" else None, item["file"], item["line"])
        if not item.get("many"):
            for column in item["columns"]:
                model.column(model.tables[source], column)
        evidence = {"kind": item["kind"], "file": item["file"], "line": item["line"]}
        if item.get("name"):
            evidence["constraint"] = item["name"]
        if item.get("detail"):
            evidence["detail"] = item["detail"]
        merge(source, item["columns"], target, target_columns, evidence, many=item.get("many"), via=via)

    # a relation whose target column was not written merges with the one that names it
    for ident in [item for item in relations if item[0] != "many" and not item[3]]:
        twin = next((other for other in relations if other[0] != "many" and other[:3] == ident[:3] and other[3]), None)
        if twin:
            loose = relations.pop(ident)
            relations[twin]["evidence"].extend(item for item in loose["evidence"] if item not in relations[twin]["evidence"])

    for join in model.joins:
        left, right = (join["left"], join["left_column"]), (join["right"], join["right_column"])
        for ident in (left[0], right[0]):
            if ident not in model.tables:
                model.table(ident, "query", join["file"], join["line"])
        left = (left[0], model.fields.get((left[0], left[1]), left[1]))
        right = (right[0], model.fields.get((right[0], right[1]), right[1]))
        evidence = {"kind": "join", "file": join["file"], "line": join["line"]}
        match = None
        for relation in relations.values():
            if relation["many"]:
                continue
            a = (relation["from"]["table"], [c.casefold() for c in relation["from"]["columns"]])
            b = (relation["to"]["table"], [c.casefold() for c in relation["to"]["columns"]])
            for one, two in ((left, right), (right, left)):
                if a[0] != one[0] or b[0] != two[0] or one[1].casefold() not in a[1]:
                    continue
                if not b[1] and len(a[1]) == 1:
                    match = relation
                elif len(a[1]) == len(b[1]) and (one[1].casefold(), two[1].casefold()) in zip(a[1], b[1]):
                    match = relation    # one column pair of a composite key
        if match:
            if not any(item["kind"] == "join" for item in match["evidence"]) or len(match["evidence"]) < 6:
                if evidence not in match["evidence"]:
                    match["evidence"].append(evidence)
            continue
        left_key = unique_columns(model.tables[left[0]], [left[1]])
        right_key = unique_columns(model.tables[right[0]], [right[1]])
        direction = "unknown"
        if left_key != right_key:
            child, parent, direction = (right, left, "key") if left_key else (left, right, "key")
        elif not left_key and (left[1].casefold() == "id") != (right[1].casefold() == "id"):
            child, parent, direction = (right, left, "naming") if left[1].casefold() == "id" else (left, right, "naming")
        else:
            child, parent = sorted((left, right))
        merge(child[0], [child[1]], parent[0], [parent[1]], evidence, direction=direction)

    for relation in relations.values():
        # a many-to-many whose association table has relations to both sides is carried by them
        relation["through"] = False
        if not relation["many"] or not relation["via"]:
            continue
        via = key(relation["via"])
        if via not in model.tables:
            first = relation["evidence"][0]
            model.table(relation["via"], "model", first["file"], first["line"])
        ends = sorted((relation["from"]["table"], relation["to"]["table"]))
        legs = [other for other in relations.values() if not other["many"] and other["from"]["table"] == via]
        if sorted(leg["to"]["table"] for leg in legs if leg["to"]["table"] in ends)[:2] == ends or (
                ends[0] == ends[1] and sum(1 for leg in legs if leg["to"]["table"] == ends[0]) >= 2):
            relation["through"] = True
            for leg in legs:
                if leg["to"]["table"] in ends:
                    relation["evidence"].extend(item for item in leg["evidence"]
                                                if item["kind"] != "mapping" and item not in relation["evidence"])

    result = []
    for relation in relations.values():
        kinds = {item["kind"] for item in relation["evidence"]}
        relation["status"] = "enforced" if "constraint" in kinds else "declared" if "mapping" in kinds else "inferred"
        child, columns = model.tables[relation["from"]["table"]], relation["from"]["columns"]
        nullable = [child["columns"].get(item.casefold(), {}).get("nullable") for item in columns]
        relation["optional"] = True if any(item is True for item in nullable) else False if nullable and all(item is False for item in nullable) else None
        if relation["many"]:
            relation["cardinality"] = "many-to-many"
        elif relation["direction"] == "unknown":
            relation["cardinality"] = "unknown"
        else:
            relation["cardinality"] = "one-to-one" if unique_columns(child, columns) else "many-to-one"
        relation["cardinality_basis"] = {"declared": "declared", "key": "key or unique column", "naming": "column named id",
                                         "unknown": "none"}[relation["direction"]]
        relation["evidence"].sort(key=lambda item: (["constraint", "mapping", "join"].index(item["kind"]), item["file"], item["line"]))
        joins = [item for item in relation["evidence"] if item["kind"] == "join"]
        relation["join_count"] = len(joins)
        relation["evidence"] = [item for item in relation["evidence"] if item["kind"] != "join"] + joins[:3]
        result.append(relation)
    result.sort(key=lambda item: (item["from"]["table"], item["from"]["columns"], item["to"]["table"], item["via"] or ""))

    vias = {key(item["via"]) for item in result if item["via"]}
    schema_read, models_read = bool(model.files["schema"]), bool(model.files["model"])
    differences = []
    for relation in result:
        source = model.tables[relation["from"]["table"]]
        in_schema = any(item["kind"] == "ddl" for item in source["sources"])
        label = describe(relation)
        if relation["status"] != "enforced" and not relation["many"] and in_schema:
            differences.append({"kind": "relation_without_constraint", "relation": label, "evidence": relation["evidence"][0],
                                "detail": "the schema files define {} but no foreign key for this relation".format(source["name"])})
        via = model.tables.get(key(relation["via"] or ""))
        if relation["many"] and relation["status"] != "enforced" and via and any(item["kind"] == "ddl" for item in via["sources"]):
            differences.append({"kind": "relation_without_constraint", "relation": label, "evidence": relation["evidence"][0],
                                "detail": "the schema files define {} without foreign keys to both sides".format(via["name"])})
        if not relation["many"] and in_schema and relation["direction"] != "unknown" and not indexed(source, relation["from"]["columns"]):
            differences.append({"kind": "relation_column_without_index", "relation": label, "evidence": relation["evidence"][0],
                                "detail": "no index, primary key, or unique constraint starts with these columns in the schema files read; "
                                          "MySQL creates one for a foreign key by itself, PostgreSQL and Oracle do not"})
        if relation["status"] == "enforced" and models_read and not any(item["kind"] == "mapping" for item in relation["evidence"]):
            ends = [model.tables[relation[side]["table"]] for side in ("from", "to")]
            if all(any(item["kind"] == "model" for item in end["sources"]) for end in ends):
                differences.append({"kind": "constraint_without_mapping", "relation": label, "evidence": relation["evidence"][0],
                                    "detail": "both tables have models, and no model declares this relation"})
    for ident, table in sorted(model.tables.items()):
        kinds = {item["kind"] for item in table["sources"]}
        if ident in BOOKKEEPING or ident in vias:
            continue
        if "ddl" in kinds and "model" not in kinds and models_read:
            differences.append({"kind": "table_without_model", "table": table["name"],
                                "evidence": next(item for item in table["sources"] if item["kind"] == "ddl"),
                                "detail": "defined in the schema files; no model that was read maps to it"})
        if "model" in kinds and "ddl" not in kinds and schema_read:
            differences.append({"kind": "model_without_table", "table": table["name"],
                                "evidence": next(item for item in table["sources"] if item["kind"] == "model"),
                                "detail": "mapped in code; no schema file that was read creates it"})
    if not schema_read:
        model.note("no schema files (SQL DDL or migrations) were read, so nothing here says what the database enforces")
    usage = []
    for item in sorted(model.usage.values(), key=lambda item: (item["table"], item["file"], item["access"])):
        if item.pop("known_only") and not known(item["table"]):
            continue
        if item["table"] not in model.tables:
            model.table(item["table"], "query", item["file"], item["line"])
        usage.append(item)
    tables = []
    for ident, table in sorted(model.tables.items()):
        table["key"] = ident
        table["columns"] = list(table["columns"].values())
        table["evidence_kinds"] = sorted({item["kind"] for item in table["sources"]})
        tables.append(table)
    counts = {"tables": len(tables), "relations": len(result)}
    for status in ("enforced", "declared", "inferred"):
        counts[status] = sum(1 for item in result if item["status"] == status)
    return {"tables": tables, "relations": result, "differences": differences, "usage": usage, "notes": model.notes,
            "files": {name: sorted(items) for name, items in model.files.items()}, "skipped_files": model.skipped,
            "counts": counts}


def describe(relation):
    if relation["many"]:
        return "{} <-> {} via {}".format(relation["from"]["table"], relation["to"]["table"], relation["via"] or "an association table")
    left = "{}.{}".format(relation["from"]["table"], ",".join(relation["from"]["columns"]))
    right = relation["to"]["table"] + ("." + ",".join(relation["to"]["columns"]) if relation["to"]["columns"] else "")
    return "{} {} {}".format(left, "--" if relation["direction"] == "unknown" else "->", right)


# ---------------------------------------------------------------- output

def cite(evidence):
    text = "{} {}:{}".format(evidence["kind"], evidence["file"], evidence["line"])
    return text + (" ({})".format(evidence["detail"]) if evidence.get("detail") else "")


def render_text(report):
    counts = report["counts"]
    lines = ["data model: {} tables, {} relations ({} with a foreign key, {} declared in code only, {} seen in joins only)".format(
        counts["tables"], counts["relations"], counts["enforced"], counts["declared"], counts["inferred"]),
        "read: {} schema files, {} model files, {} files with SQL".format(*(len(report["files"][name]) for name in ("schema", "model", "query")))]
    if report["relations"]:
        lines.append("\nrelations")
    for relation in report["relations"]:
        optional = {True: ", optional", False: ", required", None: ""}[relation["optional"]]
        extra = " (+{} more joins)".format(relation["join_count"] - 3) if relation["join_count"] > 3 else ""
        lines.append("  {}  [{}{}; {}]  {}{}".format(describe(relation), relation["cardinality"], optional, relation["status"],
                                                   "; ".join(cite(item) for item in relation["evidence"]), extra))
    if report["differences"]:
        lines.append("\ndifferences")
    for item in report["differences"]:
        lines.append("  {}: {}  [{}]  {}".format(item["kind"].replace("_", " "), item.get("relation") or item.get("table"),
                                                 cite(item["evidence"]), item["detail"]))
    if report["notes"]:
        lines.append("\nnotes")
        lines.extend("  " + note for note in report["notes"])
    return "\n".join(lines)


def safe(name):
    return re.sub(r"[^A-Za-z0-9_]", "_", name) or "unnamed"


def render_mermaid(report, columns="key", only=(), limit=40):
    wanted = {key(item) for item in only}
    relations = [item for item in report["relations"]
                 if not wanted or item["from"]["table"] in wanted or item["to"]["table"] in wanted]
    linked = {item[side]["table"] for item in relations for side in ("from", "to")}
    # an association table known only by name is the label of its many-to-many line, not a box
    named_only = {key(item["via"]) for item in report["relations"] if item["many"] and item["via"] and not item["through"]}
    tables = [item for item in report["tables"] if ((item["key"] in wanted or item["key"] in linked) or not wanted)
              and not (item["key"] in named_only and not item["columns"])]
    tables.sort(key=lambda item: (item["key"] not in linked, item["key"]))
    omitted = max(0, len(tables) - limit)
    tables = tables[:limit]
    shown = {item["key"] for item in tables}
    names = {item["key"]: safe(item["name"]) for item in report["tables"]}
    foreign = {}
    for relation in report["relations"]:
        if not relation["many"]:
            foreign.setdefault(relation["from"]["table"], set()).update(item.casefold() for item in relation["from"]["columns"])
    lines = ["erDiagram",
             "    %% solid line: foreign key in the schema files. dashed line: declared in code or seen in joins only."]
    if omitted:
        lines.append("    %% {} more tables are not shown; pass --tables or raise --max-tables.".format(omitted))
    for table in tables:
        rows = []
        for column in table["columns"]:
            marks = [mark for mark, on in (("PK", column["primary_key"]), ("FK", column["name"].casefold() in foreign.get(table["key"], ())),
                                           ("UK", column["unique"] and not column["primary_key"])) if on]
            if columns == "all" or (columns == "key" and marks):
                type_ = safe(re.sub(r"\(.*", "", column["type"] or "unknown").strip()) or "unknown"
                rows.append("        {} {}{}".format(type_, safe(column["name"]), " " + ", ".join(marks) if marks else ""))
        if rows and columns != "none":
            lines.append("    {} {{".format(names[table["key"]]))
            lines.extend(rows)
            lines.append("    }")
        else:
            lines.append("    {}".format(names[table["key"]]))
    for relation in relations:
        if relation["from"]["table"] not in shown or relation["to"]["table"] not in shown:
            continue
        if relation["through"] and key(relation["via"]) in shown:
            continue    # drawn as the association table and its two relations
        line = "--" if relation["status"] == "enforced" else ".."
        why = {"enforced": "", "declared": " (code only)", "inferred": " (join only)"}[relation["status"]]
        if relation["many"]:
            left, right, label = "}o", "o{", "via {}".format(relation["via"] or "association table")
        elif relation["cardinality"] == "unknown":
            left, right, label = "}o", "o{", "{} = {}, cardinality unknown".format(
                ",".join(relation["to"]["columns"]), ",".join(relation["from"]["columns"]))
        else:
            left = "||" if relation["optional"] is False else "|o"
            right = "o|" if relation["cardinality"] == "one-to-one" else "o{"
            label = ",".join(relation["from"]["columns"])
        lines.append('    {} {}{}{} {} : "{}{}"'.format(names[relation["to"]["table"]], left, line, right,
                                                         names[relation["from"]["table"]], label.replace('"', "'"), why))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--path", action="append", default=[], help="limit to a file or folder under the root; repeatable")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--mermaid", action="store_true", help="print a Mermaid ER diagram")
    parser.add_argument("--tables", default="", help="comma-separated tables to draw with their neighbours")
    parser.add_argument("--columns", choices=("key", "all", "none"), default="key")
    parser.add_argument("--max-tables", type=int, default=40)
    parser.add_argument("--include-tests", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not root.is_dir():
        print("not a directory: {}".format(args.root), file=sys.stderr)
        return 2
    report = build(root, [item.strip("/") for item in args.path], args.include_tests)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif args.mermaid:
        print(render_mermaid(report, args.columns, [item for item in args.tables.split(",") if item.strip()], args.max_tables))
    else:
        print(render_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
