---
name: source-checked-docs
description: "Write or update a README, guide, decision record, or changelog so each checkable statement is traced to source, and find documentation that has gone stale. Use when documentation must match the project; not for spelling or style fixes, inline comments, generated API reference, or marketing copy."
---

# Source-Checked Docs

Documentation is checked against the project, not against memory. A documentation request
does not authorize code changes: when the document is right and the code is wrong, report
the difference and leave both as they are.

## Set the scope

Confirm which documents are in scope and what triggered the work: a new document, a code
change, or a general review. Follow the project's existing structure, voice, and language.
Leave generated reference, vendored text, and release history alone unless they are named.

## Check what a program can check

Run this skill's checker, giving it the project to read:

`python3 <this skill>/scripts/check_docs.py --root <project> [PATH ...] [--changed REV] [--json]`

It reports, with file and line: relative links and heading links that do not resolve, paths
in code that no longer exist, `make` targets and package scripts that are not defined,
modules given to `python -m` that are missing, and sub-commands or `--flags` of the project's
own commands that the source no longer defines. With `--changed REV` it also lists where the
documentation still mentions a name that the change removed; those lines are for review, not
automatically wrong. Exit code 1 means at least one error.

The checker does not read counts, defaults, versions, behaviour, prose, or external links,
and it does not run any documented command. A clean result covers only what it checked.

## Check what needs a reader

For every remaining checkable statement, find the line that makes it true: a constant, a
manifest field, a configuration default, a route, a test. This covers numbers ("supports 12
formats"), defaults, version requirements, environment variables, option lists, file layouts,
and described behaviour. Count from the source instead of trusting a number in another
document. Treat a statement with no source as unverified and say so; do not rewrite it from
general knowledge.

After a code change, start from the diff: renamed or removed commands, flags, files,
settings, and outputs, then search the documents for each.

## Edit narrowly

- Change only statements that are untrue or missing. A true statement stays, even when it
  looks suspicious. A list is untrue only when the document presents it as complete.
- When an untrue statement has no true replacement in the source, remove it and name the
  removal in the report. Do not invent a replacement.
- Report a stale statement found outside the requested documents; do not edit it.
- Never add a command, flag, path, count, or version that the source does not show.
- Run a documented command only when it is read-only and local; otherwise verify it by
  reading its definition.
- For a changelog entry, describe the user-visible change shown by the diff, not the intent.
- Keep examples runnable: a snippet that names a file or option must match the project.

## Report

List each statement changed with its evidence as `file:line`, the statements left unverified
and why, and what the checker did not cover. Rerun the checker after editing and include its
result. Do not describe the documentation as complete or correct beyond what was checked.
