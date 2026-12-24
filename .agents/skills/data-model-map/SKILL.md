---
name: data-model-map
description: "Draw an entity-relationship diagram of an existing database from migrations, model mappings, and SQL joins, with evidence for every relation between tables and a list of where code and schema differ. Use to understand or document tables and relations, not to design a new schema or run a migration."
---

# Data Model Map

Show how tables relate and how sure each relation is. Mapping a schema does not authorize
changing it.

## Collect the evidence

Run this skill's extractor, giving it the project to read:

`python3 <this skill>/scripts/extract_data_model.py --root <project> [--path DIR] [--json | --mermaid]`

It reads source text only: SQL DDL and migrations, Prisma schemas, Django models, SQLAlchemy
models and tables, JPA entities in Java or Kotlin, MyBatis mappers, and SQL written in code.
It never runs a migration and never connects to a database. Each relation carries one or more
kinds of evidence, with file and line:

- **constraint**: a foreign key in the schema files. Status `enforced`.
- **mapping**: a relation declared in a model. Without a constraint its status is `declared`.
- **join**: two tables joined on a column pair in SQL. Alone, its status is `inferred`.

Use `--tables a,b` to focus on an area, `--columns all|key|none` to size the boxes, and
`--max-tables` to split a large schema into several diagrams. Read `notes` and
`skipped_files` in the output: they say what could not be read. For a mapper or dialect the
extractor does not cover, read those files directly and say that they were read by hand.

For a live database, follow [live-database.md](references/live-database.md): catalog
metadata only, through a read-only account that the user supplies.

## Verify before drawing

Open the cited line of every relation that matters to the question. Keep the status the
evidence supports:

- An inferred relation is a hypothesis. Its direction comes from key or naming evidence and
  its cardinality stays `unknown` unless a unique or primary key shows it.
- A many-to-many relation names its association table when one is known.
- A relation the extractor missed is added only with a cited line, and marked as added by hand.

Do not infer a relation from similar column names alone, and do not turn a declared or
inferred relation into an enforced one in the diagram.

## Draw and compare

Draw a Mermaid `erDiagram`, or start from `--mermaid`. A solid line is a constraint; a dashed
line is a relation known only from code or joins, labelled as such. Keep a diagram readable:
one area per diagram for a large schema. Check the result with the `architecture-map`
skill's `scripts/check_diagrams.py <file>`.

Report the differences the extractor lists, each with its evidence: a relation without a
constraint, a relation column without an index, a constraint without a mapping, a table
without a model, and a model without a table. They are reported only for tables defined in
the schema files that were read, and a table without any model is listed once, not once per
constraint. These are findings. Whether a missing
constraint is deliberate is a question for the team, not a defect to fix here.

## Report

State what was read (schema files, model files, files with SQL), the number of relations by
status, the differences, and what could not be determined: dynamic table names, SQL built at
run time, conditional DDL, or a database that differs from its migration files. Give
`file:line` for every relation in the answer.
