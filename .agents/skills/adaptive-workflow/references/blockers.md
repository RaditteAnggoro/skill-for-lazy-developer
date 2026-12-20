# Blockers: confirm, contain, continue

Load this when a step cannot proceed. A blocker pauses the steps that need it, not the task.

1. **Confirm it.** Read the actual output, exit status, or configuration, and repeat the failing check once
   when that is safe. An earlier message, a summary, or another agent's report is a lead, not
   evidence. If the blocker does not hold, correct the record and carry on.
2. **Contain it.** Mark only the steps that depend on it as paused, and note what would release them.
3. **Use a safe way around.** Use an authorized fallback, wait for a known reset with the host's wait, or
   retry a transient error at most twice. Never bypass a permission, credential, sandbox, approval,
   or failing test, and never invent the missing value or result.
4. **Continue.** Finish every authorized step that does not depend on it.
5. **Report at the end.** Give the evidence, the paused steps, and the one thing the user can do. Never
   describe a paused step as done.

**Wrong findings.** When evidence shows that an earlier claim, fix, or test was wrong, say so, correct it,
recheck whatever relied on it, and continue. It is not a reason to abandon the remaining work.

**Stop everything only when** each remaining step depends on the blocker, when continuing could harm data,
money, security, or privacy, or when the next step needs a decision or permission that only the
user can give.
