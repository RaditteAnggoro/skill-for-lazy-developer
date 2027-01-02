# Changelog

## Unreleased

- **Codex keeps working past blockers and stops asking twice.** The blocker rules now name the only three
  blockers (a decision only the user can give, missing access, harm), treat unknown causes and failing
  tests as work, and say that a progress report or handoff file is not a finish. Reversible and delegated
  choices are decided without a second question. The rules are in every always-loaded file, and the new
  [`AGENTS.global.md`](adapters/codex/AGENTS.global.md) brings them to Codex versions that list skills by
  name only.
- **Model routing costs less for light and everyday work.** In Codex, `routine` moves to GPT-6 Luna and
  `standard` to GPT-6.2 Sol; GPT-6.3 Astra starts at `senior`. Documentation, requirements, domain terms,
  UI direction, specification checks, and plans start one tier lower. Risk floors stay. User-level copies
  of the `ld-tier-*` agents need to be copied again.
  [Prices and decision](docs/ADAPTIVE_MODEL_ROUTING_EXECUTION.md)

- Isolate companion installer fixtures from applications already installed on the host.

- Clarify one-shot blocker recovery: diagnose and fix recoverable failures, try materially different approaches after reassessment, and revisit blocked steps before ending the task.

- **Companion tools are installed by default.** Both plugins start four pinned MCP servers (Context7,
  Playwright, Chrome DevTools, and Serena). `/lazy-developer:setup`, the Codex setup, or
  [`companions.py install`](adapters/companions/README.md) adds ast-grep, the Mermaid CLI, and
  `pdftotext`, starts each tool once, and prints the quality level: FULL or REDUCED. The README, the
  setup preview, and the installer say what is lost without each tool.
  `package_skill_pack.py import --apply` installs them, too; `--without-companions` leaves them out.
  Servers that you configured stay as they are, and `companions.py remove` undoes the rest.
- **New separate pack: [realistic 3D](packs/realistic-3d/README.md).** Three skills for direction, build,
  and verification, with eleven technique guides: photo, video, maquette, web scene, light baking,
  small game, assets, detailing, glass and water, other subjects, and the recipe behind all of them. The
  techniques are also code: kits for Blender and three.js, one example house that uses them, and
  checks for model size, asset rights, and clips. The core skills and the router are unchanged.
- The realistic 3D pack covers streets and riding games: guides for vehicles and riders, people and far
  buildings, weather and hour, game assets that keep their detail, a finished asset library, and a live
  property model, a table of 71 failures with causes and proofs, and five more evaluation cases. A guide
  on outside assets says where to search and which sites forbid filling a library. `library_check.py`
  compares a model library with its data file, and the game guide compares levels of detail as pictures.
- Add three skills, each with a script and a blind fixture: `source-checked-docs` (documentation
  traced to source, with a checker for links, paths, make targets, package scripts, and flags),
  `data-model-map` (an ER diagram from migrations, model mappings, and SQL joins, with evidence per
  relation), and `use-case-map` (use cases, flows, and table usage from entry points). The pack now
  has 20 skills. User-level copies of the skills need to be copied again.
- `skill-security-guard` and `scripts/scan_skill_security.py` now review MCP server and plugin
  configuration in JSON and TOML: unpinned packages, secrets in files, shell launchers, broad
  folders, instructions in tool text, auto-approval, and hook commands. Secret values are never
  printed.
- Add `check_diagrams.py` to `architecture-map`: a Mermaid lint that reports blocks that will not
  parse, with an optional pass through an installed `mmdc`.
- Add an optional destructive-command guard for Claude Code
  (`scripts/install_claude_adapter.py install-guard`). It asks before a recursive delete, forced
  push, hard reset, or table drop, never allows or blocks by itself, and is off until installed.
- `project_search.py` accepts `--docs`, `--docs-only`, and `--glossary`. On held-out queries the
  glossary gave no gain, and a small agent trial showed no token saving, so the flags are opt-in.
- `ui-implementation` states what a screenshot or mockup shows and what it cannot, and
  `ui-quality-verification` gains `compare_screens.py` to report where two pictures differ.
- Record [what was measured for roadmap items 1 to 8](docs/ROADMAP_EVIDENCE.md), including first-run
  numbers, the limits of each tool, and what was not run.
- Add a [roadmap](docs/ROADMAP.md) of proposed skills and tools for general use.
- Add a `risk` suite to the routing evaluation: three harder financial, security, and migration tasks
  and a decision rule for the Codex risk floor, set before any run. `low` was correct
  in 8 of 9 runs and `high` in 15 of 15, so the floor stays at `high`. `xhigh` was not run.
- Lower the Codex risk floor and `architect` tier from `xhigh` to `high`, after an evaluation in which
  `xhigh` used 1.7 times the tokens without better results. `critical` and Claude Code keep `xhigh`.
- Warn when a Codex session at `low` or `medium` effort handles financial, security, data-integrity, or
  migration work. No warning appeared before.
- Show Opus 5.6 and Sonnet 5.6 in routing output and the README. The Claude Code tiers use the
  `opus` and `sonnet` aliases, which already run those versions, so tiers and effort are unchanged.
- `claude plugin update` now fetches new commits. The Claude Code plugin manifest no longer has a
  fixed version, so each commit counts as a new version; existing 0.1.0 installs update as well.
  `claude plugin validate --strict` reports the missing version as a warning.
- A blocker now pauses only the steps that need it. The router, the tier agents, and
  `model_routing.py escalate` confirm it from actual output, continue independent work, correct
  earlier wrong findings, and report at the end, without bypassing permissions or failing tests.
- Codex `routine`, `standard`, `senior`, `architect`, and `critical` now use GPT-6.3 Astra at `low`,
  `medium`, `high`, `high`, and `xhigh`. Astra and Sol generations before 6.3 are never used, even as
  a fallback. `standard` moves to GPT-6.3 Sol when the Codex catalog offers it, and GPT-6 Luna
  remains the fallback for `routine`. A cached catalog is discarded as soon as the
  policy changes. User-level copies of the skills and agents need to be copied again.
- Extend the routing evaluation with a hard suite: six tasks (durations, money, scheduler,
  repayments, migration, uploads) scored by hidden tests, arms that share identical runs, a
  stop at the usage limit, and the plan's decision rule. The
  [paired evaluation](docs/adaptive-model-routing/EVALUATION.md) is complete: all 81 runs were correct,
  but the default tiers used more tokens than fixed `high`, which led to the lower Codex floor. A migration
  check that rejected correct code was fixed.
- **Plugins for every project.** Add a Claude Code plugin and marketplace (17 skills and 10
  agents), and document the existing Codex marketplace for use from GitHub. No hook is included. Plugin agents carry the
  `lazy-developer:` prefix.
- Add `project_search.py` inside `adaptive-workflow`: setup-free, local, lexical search that
  returns whole functions, methods, classes, or Markdown sections in any project. The index
  stays in the user cache and holds search terms, not source text
  (`LAZY_DEV_SEARCH_CACHE=off` keeps it in memory; `--clear` deletes it).
- Add `doctor.py`, a read-only check for missing, outdated, or duplicate installs and for tier
  agents that no longer match the policy.
- Check in CI that skill descriptions stay distinct and reachable (`evaluate_skill_triggers.py`).
- Record a [scan of 20 top and 20 trending repositories](docs/upstream-benchmark/12_TOP_AND_TRENDING_SCAN.md)
  with adopted, deferred, and rejected ideas.
- **Six routing tiers with automatic model and effort.** `light`/`balanced`/`deep` become
  `routine`, `visual`, `standard`, `senior`, `architect`, and `critical`, each with a model and
  effort per host taken from the user's GPT and Claude references (for example `senior` is
  GPT-6.2 Sol · XHigh on Codex and Opus 5.5 · High on Claude Code). `standard` stays at medium
  effort, as the WP0.3 baseline supports. New `ld-tier-<tier>` agents for both hosts assign the
  model and effort by agent type, which is the only way Codex can set them per delegation. The
  risk floor rises to `architect · xhigh`, escalation climbs up to three tiers per task, and
  `max`, `ultra`, and Fable 5.2 still need the user's approval. The Claude Code hook now fills
  the effort as well as the model, and cached catalogs refresh when the tier list changes.
- Add `scripts/run_model_routing_eval.py`, a paired Codex evaluation on a synthetic
  Java/Spring workspace (fixed-high, host-default, and tiered arms; isolated `CODEX_HOME`;
  resumable). The stage 0 baseline: both arms 21/21 correct; the host default (`low`) used 15%
  fewer total tokens than fixed `high`. The live routing evaluation passed 8 of 10 tier cases.
- `measure_agent_usage.py` now splits Claude Code usage by model and effort
  (`claude-opus-5-5 · high`) when the transcript records the effort, as Codex usage already was.
- Record live host checks: Claude Code applies an agent file's `model` and `effort`; Codex
  CLI 0.167 applies a role wrapper's `model` and `model_reasoning_effort` to a spawned child,
  while a spawn without a role inherits the session and a `PreToolUse` rewrite cannot change
  it. No Codex routing hook ships; the routing reference now says to name a role on Codex.
- Activate the escalation table: `model_routing.py escalate` classifies the latest failure in a
  log or a Claude Code/Codex transcript as an environment blocker (usage limit, credential,
  permission, dependency, service) or a reasoning failure, and returns one action (stop,
  report the blocker, add risk, independent review, escalate once, or ask). It prints only the
  class and action, never log text.
- Add opt-in routing shadow mode (`routing_shadow.py`): after `enable`, the router records the
  `tier · effort` it would choose next to the model and effort that ran, without switching
  anything or storing prompt text; `report --markdown` gives agreement, mismatches, and
  suspected under-tiering. No real tasks are recorded yet.
- Codex labels now match the Codex model picker (`GPT-6.2 Sol · Medium`). The earlier
  version-grouped form (`GPT-6.2 (GPT-6.2-Sol) · Medium`) followed a ChatGPT picker capture.
- Codex now gets a model and a thinking effort, like Claude Code: resolution names a model by
  default, role wrappers carry a pinned `model` with `model_reasoning_effort`, `model_catalog.py
  drift` flags pins that no longer match the daily catalog, and labels follow the pickers
  (`GPT-6.2 Sol · Medium`). `recommend --host` names the host model and effort.
- Show host picker names in routing output (`resolve --display`, for example `Sonnet 5.5 ·
  Medium` or `GPT-6.2 Sol · Medium`), ignore Codex catalog snapshots older than a week, treat
  retiring Codex models as legacy, and correct the earlier CLI-versus-Desktop catalog claim.
- Add an opt-in Claude Code `PreToolUse` hook that gives general-purpose subagents the
  default tier's model when none is named (explicit models and named subagents untouched),
  without a permission decision, fail-open, with a prompt-free local ledger and
  `install-routing`/`check-routing`/`uninstall-routing` commands. Codex stays without a hook
  until its payload is verified.
- Add `model_routing.py recommend`: one-sentence main-session advice only when the session is
  two tiers away, uses `max`/`ultra` for light work, or sits below a risk floor; never a
  switch. The Codex, Claude Code, and DSH snippets each gain one routing line.
- Give delegations a `tier · effort`: Claude Code passes the model alias and effort on the
  Agent call, Codex applies effort only, at most 6 delegations per task, and the routing
  concurrency cap now matches the existing delegation limit of 2.
- Give specialist roles a reasoning tier: Claude Code wrappers carry the model alias and
  effort, Codex wrappers carry `model_reasoning_effort` only (model mapping is an explicit,
  user-local render option), and financial or security roles cannot drop below `deep · high`.
- Document adaptive model routing in the README and the host compatibility matrix,
  including what each host supports today.
- Score `tier` and `effort` in the routing evaluation: the result schema requires them,
  eleven cases declare expectations checked against the policy, and a `--small` flag keeps
  small edits at `light · low` without lowering risk floors.
- Add the daily model availability catalog (`model_catalog.py`): one cross-project cache
  checked at most once per 24 hours, read-only Codex catalogs per client and hashed account,
  Claude Code aliases with plan declarations, immediate unavailability records, fail-closed
  `inherit`, and effort-only Codex resolution unless model mapping is enabled.
- Add the model routing policy: shared English vocabulary for Claude Code and Codex
  (`light`/`balanced`/`deep` tiers, `low`–`max` effort, `economy`/`standard`/`quality`
  postures), risk floors, one-step escalation, and a deterministic `model_routing.py choose`
  command. The router loads it only when delegating or on a clear model mismatch.
- Add `scripts/measure_agent_usage.py`: project-scoped, aggregate-only token and tool usage
  from Claude Code and Codex transcripts, with subagents counted separately and tokens split
  per model and effort.
- Add native-first execution guidance for Claude Code and Codex: group independent
  read-only tool calls, read large sources in steps (with Java/Spring context), wait on
  long commands instead of short polls, keep Maven/Gradle output readable, and avoid
  competing builds. Record the transcript baseline, Java chunking evaluation, and P1
  decision in `docs/native-efficiency-p0/`.
- Use a phase trace table only for work with two or more phases; single-phase answers
  close with one evidence sentence. Order the handoff as result, evidence, excluded
  items, then anything waiting on the user as the last line.
- Move phase orchestration into `adaptive-workflow/references/phase-orchestration.md`
  and keep the router shorter. Update the handoff at every phase boundary so a
  compacted session can resume, and resume `lanjut`/`gas`/`next` from an active
  handoff without re-routing or asking.
- Defer to a host skill only when the user names it; never load a host skill and a
  pack skill for the same task.
- Make `voice-and-humanizer.md` the single source for tone. Casual Indonesian now uses
  `gua`/`lo` and never mixes pronoun registers in one reply.
- Add a short Claude Code snippet (`adapters/claude/CLAUDE.snippet.md`) and put the
  resume rule with the handoff location in both snippets, after a live trial showed the
  model could skip the skill and ask “which p4?”.
- Add eleven casual Indonesian routing cases, including two resume cases that ship a
  handoff file into the evaluation workspace. Add scorer checks for mixed pronoun
  registers, forbidden tables, final-answer shape, and declared `accepted_supporting`
  alternatives. Record the live trial in `docs/VALIDATION.md`.
- Update the V4 workflow diagram and document scoped context, MCP routing, and
  financial engineering in the README.
- Require agents to keep logs, junk, and unrelated files out of commits and pushes
  and report what was excluded.
- Add project-scoped source retrieval with incremental SQLite indexing, revision
  checks, and budget-aware source expansion.
- Add reversible context compaction, task-focused memory recall, and on-demand MCP
  catalog selection with a native fallback.
- Benchmark evidence retention, local retrieval, and reported Codex input tokens
  using matched synthetic cases.
- Add targeted financial references for Spring Batch, staging, replay, ledger
  reconciliation, database changes, and auditability within existing skills.
- Add source-anchored Java and SQL review, a matched financial routing-context
  benchmark, and opt-in Spring Batch/PostgreSQL failure-injection fixtures.
- Add an isolated Codex role dispatch canary and a local structural-navigation
  benchmark that measures exact caller anchors under aliases and shadowing.
- Reconcile delivered P0/P1 evidence and separate follow-up validation in the roadmap.
- Isolate companion memory in root-bound Engram projects, verify same-turn Codex
  command completion and limit confirmed deletion to previewed observation IDs.
- Resume a synthetic phase receipt across GitHub Actions jobs. Add inventory receipt
  browser coverage and reconcile SQLite batch postings after an interrupted worker.
- Record phase checks from explicit commands and validate linked execution evidence
  when resuming work or reviewing a skill-learning proposal.
- Bind memory trust to matching typed command outcomes and scope new memories to
  their project roots. Preserve reviewed learning proposal revisions.
- Recover interrupted portable imports without overwriting later edits. Build clean
  source archives from committed files, excluding ignored workspace content.
- Exercise approval error recovery and keyboard rejection in Chrome, score exact
  source edges, and compare isolated repayment repairs with hidden concurrency and
  rollback checks.
- Add pinned upstream comparison reports and a local phase receipt verifier for
  declared inputs, check evidence, and dependency status during continuation.
- Redact skill scanner findings, flag unscannable files within scope, and label
  routing comparisons that lack paired coverage for one or more cases.
- Add assertion-level requirement verification from JUnit reports while preserving
  the existing reference-only lint.
- Update the synthetic Next.js and React fixture lockfiles to resolve dependency
  audit findings observed during the capability review.

- Pin the CI toolchain for the Java fixture and stop the Next.js fixture cleanly so
  browser checks can finish after their assertions pass.

- Add Hermes-inspired quality enhancements without new skills: exploratory UI QA,
  risk-weighted TDD, review/simplification, API-layer debugging, spikes, grounded
  evidence, document actions, and optional AST structural search.
- Add four provider-neutral read-only role contracts, strict role validation, and
  deterministic Codex/Claude project wrappers. No user-home installation.
- Add selective delegation policy, bounded decision cases, and host/DSH fallback rules.
- Add evidence-gated skill-learning proposals with local staging, privacy/security
  scanning, deduplication, and no automatic active-skill modification.
- Extend the portable pack with opt-in role contracts while preserving default behavior.
- Make browser journeys explicit phases in the UI orchestration examples and preserve
  separate verification and visual-audit phases.
- Add provider-neutral, native-first tool selection with safe fallback and explicit
  browser, database, remote repository, privacy, and authorization boundaries.
- Add an isolated, read-only routing A/B runner and an enhancement evidence schema;
  record the selected baseline and preserve unknown measurements as unknown.
- Add browser journey testing and connect meaningful UI changes to real-browser checks,
  design expectations, and explicit reporting of untested paths.

- Harden phase-plan validation: reject the router as support, require explicit
  dependencies, reject dependencies on later phases, require final verification to
  depend on all work, and return readable errors for malformed phases.
- Align the browser-failure orchestration fixture with the documented routing:
  `browser-diagnostics` primary, `systematic-debugging` support.
- Separate static plan/mock-trace evidence from live behaviour; record that live agent
  execution and runtime enforcement are not tested.
- Add single-agent phase orchestration: `research-plan-implement` emits a phase plan,
  `adaptive-workflow` re-routes at boundaries and records a skill trace, and final reports
  name the skill and evidence per phase.
- Add a four-case mixed backend/UI orchestration corpus and a phase-plan validator that
  rejects unknown skills, cycles, excess support, and a missing final verification.
- Keep the per-phase skill budget at one primary plus two support skills; do not load the
  whole pack or ask after an already-authorized phase.
- Preserve unrelated files during skill-pack rollback and block unsafe legacy rollback.
- Honor DeepSeek project memory opt-out within the current session before recall and handoff.
- Add a Codex compatibility manifest; clarify token-optimizer runtime limitations.

- Complete Phase 7 with a portable skill pack: deterministic export, manifest and
  checksum verification, previewable import, backup, and rollback.
- Reject tampered archives, duplicate members, and path traversal; preserve unrelated
  skills while updating managed skill directories and `AGENTS.snippet.md`.
- Add portable-pack documentation, adapter compatibility coverage, and a reviewed
  development/test license inventory.
- Fix stale Phase 3 documentation and gate wording: handoffs are conditional, forget is
  confirmed, and Claude live verification is deferred rather than a required live check.
- Harden the skill-security scanner against a negation false positive while retaining
  rejection of unsafe install instructions.
- Add Phase 6 engineering intelligence and safety: `domain-modeling`,
  `spec-to-code-verification`, `skill-security-guard`, and optional
  `transaction-safe-engineering`.
- Add deterministic domain, specification-traceability, security-scanning, and
  transaction-safety checkers with eight positive/negative cases.
- Keep third-party skill adoption review-only; the security guard never installs a
  candidate and the optional transaction skill is not implicitly invoked.
- Add Phase 5 UI/UX intelligence: `ui-design-intelligence`, `ui-implementation`, and
  `ui-quality-verification`, with enterprise profiles for tables, filters, approvals,
  long forms, reconciliation, and dense financial data.
- Add plain-web, React/Vite, and Next.js fixtures with six screenshot baselines and
  keyboard, responsive, empty/loading/error, filter, selection, and bulk-approval checks.
- Extend `browser-diagnostics` with an explicit boundary: investigate unexplained
  failures, but hand planned quality audits to `ui-quality-verification`.
- Complete Phase 4 with a context optimizer and token benchmark: 63.17% median context
  reduction across eight cases, all required facts retained, critical constraints copied
  verbatim, and full raw tool/source evidence recoverable.
- Add `tiktoken` measurement with a lexical fallback, a project-scoped selection policy,
  and a repeatable before/after benchmark runner.
- Close Phase 3 with `verified-with-deferred-claude`: Codex has live transcript-backed
  verified handoff and confirmed forget; DSH has live lifecycle and confirmed forget;
  Claude's hook contract is tested and live verification is deferred for credentials.
- Promote handoffs to `verified` only when a verification command and success marker
  are linked to the session transcript; otherwise retain `unverified` at confidence 0.6.
- Replace advisory forget with a two-step, confirmation-gated deletion flow across the
  shared runtime and DSH Host plugin.
- Open Phase 4 as in-progress with explicit token-reduction, correctness,
  critical-constraint, and raw-evidence gates; no optimization result is claimed yet.
- Extend Phase 3 to DSH lifecycle hooks: `agent/created` recall, `agent/pre-step`
  controls, and `agent/turn-stopping` unverified handoff in the companion-memory
  bundle, with fail-open behavior and a Node lifecycle test.
- Add the Claude Code adapter: user-level `settings.json` hook merge, shared memory
  runtime, ordinary-language controls, unverified handoff, fail-open behavior,
  backups, idempotence, uninstall, and rollback.
- Fix DSH recall injection: add a complete message identity and inject during the
  pre-step with the real prompt. Live DSH recall, remember, handoff, opt-out, fail-open,
  and uninstall now pass. Record that Claude has no live binary/auth rather than claiming
  unobserved delivery.
- Open Version 2 Phase 3 with a Codex-first vertical slice: `SessionStart` recall,
  ordinary-language remember/opt-out controls, a bounded `Stop` handoff, fail-open
  behavior, and a reversible user-level hook installer.
- Record a real Codex end-to-end run with Engram: recall, remember, handoff, missing
  provider, opt-out, privacy skip, installer idempotence, rollback, and uninstall all
  passed.
- Keep the Codex handoff explicitly unverified and keep DSH/Claude lifecycle adapters
  as later Phase 3 increments.
- Add a DeepSeek Harness (DSH) adapter: project skill discovery uses the native
  `.agents/skills` roots, the shared instructions are merged with a DSH-specific
  routing calibration, and the installer is idempotent, backed up, checkable, and
  reversible.
- Add a DSH/DeepSeek routing evaluation runner and run the full 24-case corpus,
  including read-only, ambiguity, browser, release, and interaction boundaries.
- Add a DSH memory bundle that connects Engram through `dsh-mcp-client`, exposes the
  Engram tools, fails open when Engram is unavailable, and adds a Host guard that
  blocks sensitive writes before they reach the provider.
- Record standard DSH verification: nine skills, full-corpus routing, memory
  save/search/context/restart/delete, cross-project isolation, a privacy canary,
  provider-failure startup, and bundle install/uninstall.
- Complete Version 2 Phase 2 with a provider-neutral memory record and portable bundle
  contract, lifecycle and supersession checks, evidence-backed provenance, repository
  anchor demotion, and pre-storage rejection of secrets or customer data.
- Add a repeatable local-only memory provider bake-off using disposable data and home
  directories, contract filtering, stale/isolation probes, privacy scans, deletion,
  restart, and portable import checks.
- Record measured ai-memory 3.4.0 and Engram 3.6.2 trials: both met the hard gates;
  Engram is selected for the first Phase 3 runtime adapter because it had lower observed
  setup and query overhead and supports portable import.
- Keep Phase 3 blocked: no lifecycle hook, automatic capture, MCP integration, or
  user-facing memory command is implemented or claimed.
- Complete Version 2 Phase 1 with an approachable, non-corporate companion contract
  that matches conversational register, welcomes basic questions, and remains honest
  about identity, memory, tools, and evidence.
- Add interaction-quality grading for redundant questions, canned/formal language,
  concise continuation, Indonesian conversation, missing context, and safe pushback
  against removing duplicate-payment protection.
- Expand the routing corpus from 20 to 24 cases, avoid redundant debugging and
  implementation chains, and keep targetless requests at the adaptive router.
- Bound the always-on companion policy to 200 words and the complete consuming
  snippet to 640 words while leaving detailed workflows progressively loaded.
- Complete the Version 2 Phase 0 capability baseline without opening Phase 1.
- Add an evidence-gated Version 2 development plan and capability matrix that keep
  memory, context budgeting, tool-output filtering, continuous learning, and agent
  evaluation out of the user-facing skill list.
- Expand the natural-language routing corpus from 13 to 20 direct, contextual, and
  negative-control cases covering every installed workflow as a primary route.
- Add machine-checked phase dependencies, capability ownership, overlap decisions,
  and a reusable ephemeral read-only routing evaluation runner.
- Record a final 20/20 structured routing trial and the fixture corrections that
  preceded it; all later phases remain blocked.
- Add an implicitly invoked adaptive workflow that selects and sequences focused
  skills from natural-language tasks.
- Replace skill-name-first examples and UI prompts with automatic routing,
  outcome-based choices, and a normal-language quick start.
- Add a routing policy, 13-case prompt corpus, policy tests, and an updated automatic
  workflow illustration.
- Add project, third-party, inspiration, and citation notices to the source and
  release archive.
- Add a visual README tour with a workflow illustration, task-routing diagram and expandable prompt walkthroughs.
- Add passive author and project provenance metadata to the README source and distributed documentation.

## 0.1.0 — 2026-10-28

- Eight focused skills covering implementation, debugging, verification, discovery, staged work, architecture, release readiness, and browser diagnostics.
- Optional references for test design, reviews/debt, handoffs, and release checks.
- Consuming-project instruction snippet and trial prompts.
- Source acknowledgements and documented capability limits.
- Structure/link validation, tooling tests, GitHub Actions workflow, and release archive builder.
- Repository maintenance, contribution, security, and publishing documentation.
