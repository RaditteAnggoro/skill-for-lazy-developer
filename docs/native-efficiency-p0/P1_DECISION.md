# Native efficiency P0: P1 decision

## agy-fast: reject for now

No agy-fast code was installed, downloaded, or run. Against the decision gate:

| Gate | Status |
| --- | --- |
| A significant bottleneck remains after native-first changes | **Not shown.** The largest measured overhead, polling, has a native fix (sized waits, blocking waits, completion notices), and its after-effect has not been measured yet. |
| agy-fast provides a capability the hosts lack | **No.** Both hosts already batch: Codex code mode ran 2–3 commands in 208 calls, and Claude Code accepts several tool calls per message. |
| Benefit justifies the runtime overhead | Unknown; no measurement on Codex or Claude Code. |
| Source-level security review, workspace boundaries, read-only tool exposure | Not performed. |
| Version, license, provenance | Not verified. |

Revisit only if the live paired rerun shows a significant bottleneck that native guidance
does not remove. Even then, a pilot must be read-only, without `apply_edits`, generic
`run_checks`, or auto-updates, and must pass `skill-security-guard` review first.

## P1 recommendation: method-aware Java chunking

The synthetic evaluation showed a meaningful retrieval benefit (complete method at k=1:
22.9% → 95.8%). Recommended P1 scope, using only the standard library:

1. Add Java member boundaries to `source_chunks` in `scripts/context_intelligence.py`:
   brace depth outside strings and comments, boundaries moved up over annotations and
   Javadoc, and a cap that splits very long members.
2. Handle multi-line signatures and multi-line annotation arguments, the prototype's
   known weak spots.
3. Measure on real Spring repositories the user authorizes, not only synthetic fixtures,
   and keep the 26-line windows as the fallback when parsing is uncertain.

No JavaParser, tree-sitter, or Serena dependency is needed for this step.

## Serena: small follow-up, not a blocker

Serena is installed and its handshake works in both Codex and Claude Code. Symbol
retrieval has not been verified, and this project enables only the Python language server.
Next safe step, with the user's consent: activate the project once in one host, call a
read-only symbol lookup, and decide per Java repository whether to enable `java`.

## Other follow-ups

- Rerun the paired harness after the Codex limit resets (2026-12-01 08:22).
- Re-sync the user-level Claude skill copy (`~/.claude/skills`) after review; this P0 did
  not touch user-level files.
