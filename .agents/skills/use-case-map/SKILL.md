---
name: use-case-map
description: "List the use cases of an existing system from its code: who or what triggers each one, its main, alternative, and error flows, and the database tables it uses. Use to document what a system does for analysts and new team members, not to follow a single request or to specify a new feature."
---

# Use-Case Map

Describe what the system does for whom, from code. Keep what the code shows apart from what
is inferred about business intent.

## Inventory the entry points

Run this skill's lister, giving it the project to read:

`python3 <this skill>/scripts/list_entry_points.py --root <project> [--path DIR] [--kind http|job|listener|command] [--json]`

It finds HTTP routes, scheduled and queued jobs, message listeners, and commands by pattern
matching, and prints kind, framework, method, route, handler, file, and line. It is a
starting inventory, not a use-case list:

- `route_joined: true` means the route includes a prefix the lister could resolve. Otherwise
  the route is as written in that file, and a mount in another file may add a prefix. Read
  the listed `notes` and the mount before stating a full path.
- A route built at run time, a framework it does not know, or generated code is not listed.
  Search for those by hand and say which parts were found that way.
- Test paths are left out unless `--include-tests` is given.

## Group into use cases

A use case is a goal of an actor, named with a verb and an object in the domain's own words
("Renew a loan"). Several entries can serve one use case, and an entry with several modes can
serve more than one: split it by goal. List a health check, a server start, or another
operational entry as an entry point and mark it operational; it is not a business use case. Take actors from authorization checks, route groups, or job schedules
when the code shows them; otherwise write the actor as unknown. Use the terms from
`domain-modeling` when the project has them.

## Trace the flows

For each use case in scope, read the handler and what it calls:

- **Main flow:** the ordered steps of the successful path, each with `file:line`.
- **Alternative flows:** branches that still succeed, such as an optional step or a different
  state of the record.
- **Error flows:** validation failures, missing records, permission failures, conflicts, and
  failures of an external call, with the response or outcome the code produces.
- **Side effects:** events published, messages sent, files written, and outbound calls.

Write a step only when a line of code shows it. When a branch depends on configuration or
data that the code does not fix, state the condition and leave the outcome open.

For a large system, inventory every entry point, then trace the use cases that were asked
for or a stated sample. Say which were traced and which were only listed.

## Connect to data

List the tables each use case reads or writes. The `usage` section of the `data-model-map`
skill's `scripts/extract_data_model.py --json` gives reads and writes per table with file
and line, for SQL statements only. Reads and writes made through an ORM or repository call
come from the traced flow. Build a use-case by table matrix with `R` and
`W`. Mark a cell only when a cited statement or mapped call supports it.

## Present

Give a table first: use case, actor, entry (method and route, schedule, queue, or command),
reads, writes, and evidence. Then the flows per use case. For a diagram, follow
`architecture-map` and check it with that skill's `scripts/check_diagrams.py <file>`.

State the coverage: entry points found, use cases traced, and what stayed unresolved.
Do not present inferred intent, an untraced flow, or an unverified full path as fact.
