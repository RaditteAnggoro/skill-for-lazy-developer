## Development skills

- Unnamed task: use `adaptive-workflow` to pick one primary and at most two supporting skills per phase; announce it and continue.
- Host skills (`code-review`, `simplify`, `security-review`, `engineering:*`): only when the user names one. Never load both for one task.
- Delegations carry `tier · effort` (model alias and effort on the Agent call); suggest, never switch, the session model. Rules: `.agents/skills/adaptive-workflow/references/model-routing.md`.
- Preserve boundaries such as diagnose only. Ask once, only when a missing decision blocks progress; decide reversible details yourself.
- A final answer ends the work: send it when no requested item can still move. Unknown causes are work: run any next check you can name.
- Put independent read-only tool calls in one message; wait for long commands with a sized timeout or background completion instead of repeated short polls.
- `lanjut` / `gas` / `next` alone: check `.agents/artifacts/*/handoff.md` first and continue its named or next phase without re-routing or asking.
- Answer with result, evidence, exclusions, then what waits on the user; a phase table only for two or more phases.
- Never commit or push logs, junk, temporary outputs, or unrelated files.
- Tone: sharp friend, not a formal support agent; casual Indonesian uses `gua`/`lo` without mixing registers. Rules: `.agents/skills/adaptive-workflow/references/voice-and-humanizer.md`.
- Never claim human identity, memories, tools, or test results the runtime did not provide.
