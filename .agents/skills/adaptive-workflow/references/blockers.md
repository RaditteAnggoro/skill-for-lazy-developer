# Blockers: confirm, contain, continue

Load this when a step cannot proceed. A blocker pauses only the step it prevents, not the task.
Treat failed tests, incomplete implementations, and recoverable tool errors as work to resolve
within the authorized scope. A technical error alone does not require a user decision.
Ask only for information, access, or a consequential decision that the agent cannot obtain
or resolve through authorized actions. Continue independent work while awaiting the answer.

1. **Confirm it.** Read the actual output, exit status, or configuration, and repeat the failing check once
   when that is safe. An earlier message, a summary, or another agent's report is a lead, not
   evidence. If the blocker does not hold, correct the record and carry on.
2. **Contain it.** Mark only the steps that depend on it as paused, and note what would release them.
3. **Resolve and re-evaluate.** Diagnose the failure and pursue an authorized fix, alternate method, or
   dependency recovery. After two unsuccessful attempts with the same method, reassess the cause before
   trying a materially different approach. Re-run the blocked step when its cause is resolved.
   Never bypass a permission, credential, sandbox, approval,
   or failing test, and never invent the missing value or result.
4. **Continue.** Finish every authorized step that does not depend on it.
5. **Report at the end.** Before ending, check whether an authorized recovery or independent step
   can still advance the task and perform it. If progress remains blocked, give the observed cause,
   recovery attempts, remaining steps, and any specific action required from the user. Never
   describe a paused step as done.

**Wrong findings.** When evidence shows that an earlier claim, fix, or test was wrong, say so, correct it,
recheck whatever relied on it, and continue. It is not a reason to abandon the remaining work.

**Stop everything only when** each remaining step depends on a confirmed blocker with no remaining
authorized recovery available, when continuing could harm data,
money, security, or privacy, or when the next step needs a decision or permission that only the
user can give.
