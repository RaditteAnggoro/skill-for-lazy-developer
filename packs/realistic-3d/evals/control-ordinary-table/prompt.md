---
description: "Control: an ordinary interface task must not start any 3D skill."
tags: [control]
max_turns: 8
timeout_seconds: 300
allowed_tools: [Read, Glob, Grep, Skill]
---

The invoice table on our website sorts amounts as text, so 1000 comes before 200. This is the
comparison function: `(a, b) => a.amount.localeCompare(b.amount)`. The amounts are strings such as
"1000" and "200.50". Show me the corrected function.
