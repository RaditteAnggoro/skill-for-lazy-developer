# 12 — Top and trending scan (2026-12-20)

Question: what would make the pack easier to use and more useful in **every** project, across
skills, plugins, MCP, and retrieval?

## Method

- **Top 20:** GitHub search by stars over the topics `agent-skills`, `claude-code`, `codex`,
  `mcp-server`, `context-engineering`, and `rag` (30 results each, duplicates removed).
- **Trending 20:** the daily, weekly, and monthly trending pages, plus weekly Python and
  TypeScript.
- Both lists keep developer skills, plugins, MCP servers, and retrieval. Offensive-security
  tools, media generators, consumer apps, and chat clients were left out, so these are the
  leading *relevant* repositories, not the raw first twenty. Repositories in both lists appear once.
- Links pin the revision. Evidence is repository metadata, file lists, READMEs, and a few
  manifests and design notes. Nothing was cloned, installed, or run, and upstream benchmark
  claims were not reproduced. Stars and licenses are as GitHub reported them that day.

## Top 20

| Repository | Stars | License | Mechanism observed | Decision |
| --- | ---: | --- | --- | --- |
| [affaan-m/ECC](https://github.com/affaan-m/ECC/tree/794513ac4b188d2bca645a9e44e258c89c8ba92e) | 325,205 | MIT | Skills, memory, hooks, and security packaged for several harnesses; warns against stacking a plugin on a manual install. | **Applied:** the doctor reports duplicate user-wide copies. |
| [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent/tree/d5cef077f57c2c7be7f30e7e710d281fbdc19e09) | 274,628 | Custom terms | Standalone agent that writes and revises its own skills; FTS5 session search. | Keep reviewed learning proposals. Self-editing skills stay out. |
| [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail/tree/c01848810e995f356b91dfcf5d1d24fa8c5dda67) | 216,719 | MIT | Minimal-code skill with a published with/without comparison. | Already covered by `lean-senior-engineering`. |
| [anthropics/skills](https://github.com/anthropics/skills/tree/c82f95bc9d46711013adb11f692bcd915f559ce0) | 209,937 | None at root | Reference skills and the skill-creator evaluation format. | Keep the existing structure; no file copied (per-skill terms). |
| [Graphify-Labs/graphify](https://github.com/Graphify-Labs/graphify/tree/05849b4d4fca94a4cba8b70501346720246106ed) | 162,886 | Apache-2.0 | Tree-sitter knowledge graph that labels edges extracted or inferred. | Optional. Adds an indexer; revisit for dynamic call graphs. |
| [garrytan/gstack](https://github.com/garrytan/gstack/tree/1c3e56613e1361e57a1c253bab0b2258739b7db9) | 145,026 | MIT | Review, QA, and a destructive-command guard, with results published against the same model without it. | Watch. A guard hook needs its own false-positive evaluation first. |
| [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman/tree/c5fea1e0b4f1a619f1c92f0ca5faa78d746bff97) | 127,683 | Apache-2.0 | Shorter agent output plus a local compression proxy. | Rejected: a proxy sits between the user and the provider. |
| [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills/tree/6d9652ef3c1d10676d2bd61284e66c86cd3c6b41) | 125,812 | MIT | Three evaluation tiers; the second ranks prompts against skill descriptions and checks collisions without a model. | **Applied:** independent trigger and collision check in CI. |
| [thedotmack/claude-mem](https://github.com/thedotmack/claude-mem/tree/f35ad775613dc1542c16f733a1a755729af40b56) | 123,486 | Apache-2.0 | Automatic capture of session activity into a searchable store. | Keep opt-in Engram; automatic capture widens the privacy boundary. |
| [infiniflow/ragflow](https://github.com/infiniflow/ragflow/tree/99b71423cfb31fbd251592837c3c4bc8c7ff2cbb) | 95,707 | Apache-2.0 | Document RAG engine with agentic retrieval; a deployed service. | Rejected as a default: a server per machine is disproportionate. |
| [rtk-ai/rtk](https://github.com/rtk-ai/rtk/tree/a73d9bb7546d175c1fcf2cf3bc9a0dd3e1bd6caa) | 90,423 | Apache-2.0 | Command-output compression by shell interception. | Keep native output flags and test reports. |
| [headroomlabs-ai/headroom](https://github.com/headroomlabs-ai/headroom/tree/3d871e2ffcff849fa793fd9d14c41035b58bf27e) | 82,341 | Apache-2.0 | Compresses tool output, logs, and RAG chunks; reports little gain on prose. | Watch. Same boundary as rtk. |
| [Fission-AI/OpenSpec](https://github.com/Fission-AI/OpenSpec/tree/b63cc4fb9a9c57b3685d2189113107eefca8ffcb) | 77,441 | MIT | Change folders with proposal, specs, design, and tasks. | Covered by `feature-discovery` and `research-plan-implement`. |
| [upstash/context7](https://github.com/upstash/context7/tree/c06841ef69327d3007203e249266ce7597d96f79) | 66,694 | MIT | Current library documentation through MCP and a plugin. | Already the named documentation capability. |
| [ChromeDevTools/chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp/tree/a14ac44b81cbfbdd98be13913bcfa86859a15a2c) | 63,971 | BSD-3-Clause | Browser debugging MCP, pinned to an exact version in its plugin manifest. | Already the named browser capability; pinning noted for any future MCP. |
| [alibaba/open-code-review](https://github.com/alibaba/open-code-review/tree/0ec4f613d66e1d291b7d424f154235bebafc58bb) | 59,681 | Apache-2.0 | CLI review that sends changed files to a configured model. | Not adopted: private source would leave the host's own boundary. |
| [DeusData/codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp/tree/4adccdca5e0a9d03a48aeadff3a3fbf48b5232ff) | 50,180 | MIT | Persistent local code graph with 17 MCP tools. | Optional. Compare on a real large repository before recommending. |
| [VectifyAI/PageIndex](https://github.com/VectifyAI/PageIndex/tree/75804be856f44098d955f677d2b6ac83e8a5a4dd) | 41,399 | MIT | Vectorless retrieval over a document's own structure instead of fixed chunks. | **Applied in principle:** ranges follow declarations and headings; no model builds the index. |
| [HKUDS/LightRAG](https://github.com/HKUDS/LightRAG/tree/bd10f215a9dc760402d5e006e0769d254ff1970a) | 41,236 | MIT | Graph plus vector RAG with selectable chunking and evaluation. | Rejected as a default: needs a model and storage backends. |
| [github/github-mcp-server](https://github.com/github/github-mcp-server/tree/d1b59730fbb38f0cc81be3f811afe882b23e8e55) | 35,413 | MIT | Official GitHub MCP server. | Already the named remote-repository capability. |

## Trending 20

| Repository | Stars | License | Mechanism observed | Decision |
| --- | ---: | --- | --- | --- |
| [mattpocock/skills](https://github.com/mattpocock/skills/tree/6634aff3416b6cd9cc6ac825ab68349096ff35eb) | 353,155 | MIT | Small composable skills; install as a plugin or copied files, not both. | **Applied:** plugin install, and the duplicate warning. |
| [obra/superpowers](https://github.com/obra/superpowers/tree/522986dabe61efd8bee711a6ffe30df679cf6195) | 340,946 | MIT | Skill methodology shipped with Claude and Codex plugin manifests and marketplaces. | **Applied:** a Claude marketplace beside the existing Codex one. |
| [openai/plugins](https://github.com/openai/plugins/tree/9eb71b6f05d57134d5f7ec35875f9e6bf0338eb4) | 12,298 | None at root | Official Codex plugin layout with a repository marketplace file. | Already matched by `.agents/plugins/marketplace.json`; now documented and packaged. |
| [openai/skills](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431) | 30,511 | None at root | Deprecated in favour of `openai/plugins`. | **Applied:** ship a plugin rather than target this catalog. |
| [cursor/plugins](https://github.com/cursor/plugins/tree/37a77f767cd0a409a746e00bff005f6a9166d218) | 26,455 | None at root | Official Cursor plugins, one manifest per directory. | Watch. No Cursor adapter is verified here. |
| [google-gemini/gemini-skills](https://github.com/google-gemini/gemini-skills/tree/f4f25e3c8b55af599231b0a00f97dfd56d031cb2) | 7,161 | Apache-2.0 | Six skills that correct outdated API knowledge, with measured results. | Keep documentation lookups; no provider-specific skill added. |
| [mksglu/context-mode](https://github.com/mksglu/context-mode/tree/4828c99570a183d6e07fb4920e71aeb6eecb040d) | 42,944 | Custom terms | Keeps tool output in a local index; a read-only doctor prints cause and fix per check. | **Applied:** the doctor's row format. The runtime stays out (Elastic-2.0). |
| [shanraisshan/claude-code-best-practice](https://github.com/shanraisshan/claude-code-best-practice/tree/4df52cd5e3bfa0a11144e66ee1e5b2bc5717121a) | 74,123 | MIT | Catalog of Claude Code features and examples. | Reference only. |
| [sickn33/agentic-awesome-skills](https://github.com/sickn33/agentic-awesome-skills/tree/8d8669e867541f05c3f4de63ccd7d3a15f497452) | 52,221 | MIT | Catalog of thousands of skills with local discovery. | Rejected: catalog size works against small, distinct skills. |
| [HiveForensics-AI/knolo-core](https://github.com/HiveForensics-AI/knolo-core/tree/cda32d907bec0c2aeff241d3acb77141915fbc38) | 498 | Apache-2.0 | Portable knowledge files pinned by digest, with retrieval receipts. | Watch. Current-source reads already avoid stale evidence. |
| [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything/tree/34f519533bc175d2fe287ab8316b0dd99bb9cc43) | 74,804 | Apache-2.0 | Generates command-line harnesses for desktop software. | Out of scope. |
| [hindsightai/hindsight](https://github.com/hindsightai/hindsight/tree/8fab6bae82c5f10056434c5b014df2dbd7fc7b5c) | 75,135 | MIT | Agent memory server with retain, recall, and reflect operations. | Keep Engram; revisit in the memory comparison. |
| [NousResearch/hermes-agent-self-evolution](https://github.com/NousResearch/hermes-agent-self-evolution/tree/d5e0fc6c2f11f0aa9b6be5f9315b1992e3272e35) | 6,021 | MIT | Evolves skills and prompts with DSPy and GEPA, then opens a pull request. | Watch. Needs paid model calls and a holdout set. |
| [RinDig/icm-architect](https://github.com/RinDig/icm-architect/tree/8bc2f5610d3843b3ffa31a142effe6b6337fef3c) | 13,744 | MIT | Folder structure as workflow state; a fresh agent must orient from files alone. | Covered by the handoff record. |
| [future-agi/future-agi](https://github.com/future-agi/future-agi/tree/b3bd5403426b21f808efee6eaf65b8e034c4b75a) | 3,418 | Apache-2.0 | Tracing, evaluation, and simulation platform. | Rejected as a default: a hosted or self-hosted platform. |
| [wshobson/agents](https://github.com/wshobson/agents/tree/ec7a90c03fcb6a453bf79e14de611b23d04c1c53) | 43,962 | MIT | One source format with adapters that map models and permissions per harness. | Same approach as `render_agent_adapters.py`. |
| [forcedotcom/sf-skills](https://github.com/forcedotcom/sf-skills/tree/fab973be4785b7f18d776479b74636c62490bb04) | 1,781 | Apache-2.0 | Vendor skill library for Salesforce. | Out of scope. |
| [google-labs-code/stitch-skills](https://github.com/google-labs-code/stitch-skills/tree/10b1e077b1f59054af29a3bce87988741f4784e3) | 18,511 | Apache-2.0 | Design skills that require the Stitch MCP server and an API key. | Not adopted: requires an external account. |
| [stablyai/orca](https://github.com/stablyai/orca/tree/242f0b4382c4cd7b0c9353bcb8b360134a9e74af) | 196,982 | MIT | Desktop environment that runs many agents in separate workspaces. | Out of scope: a host application. |
| [anomalyco/models.dev](https://github.com/anomalyco/models.dev/tree/a4b144185638e2bbad1f2793835948f3e109303f) | 8,005 | MIT | Community database of model capabilities, available through an API. | Watch. `model_catalog.py` already reads the host's own catalog offline. |

## Gaps found here and what changed

| Gap | Evidence | Change |
| --- | --- | --- |
| Installing in every project meant copying folders | Most scanned skill repositories ship plugin manifests for both hosts; this one had only a Codex plugin, and its marketplace was undocumented | Claude Code plugin and marketplace; install commands for both hosts |
| Local retrieval did not travel with the skill | `scripts/context_intelligence.py` is outside the skill folder, needs every path listed, and stops at 128 files | `project_search.py` ships inside `adaptive-workflow` |
| Old or duplicate copies went unnoticed | The first doctor run on the maintainer's machine found an enabled Codex plugin cached on 2026-11-05 that lacked a skill | `doctor.py`, read-only |
| Nothing guarded skill descriptions | Routing evaluation needs a live model | Deterministic trigger and collision check |

All four are original, standard-library implementations (the trigger check also uses the
repository's existing PyYAML development dependency). No upstream code, prompt, or fixture was
copied, and no MCP server, hook, or proxy was added.

## Retrieval results

`python scripts/evaluate_project_search.py` compares declaration-sized ranges with fixed
60-line windows under the same ranking.

| Query set | Ranges | Right file first | Right file in top 3 | Right definition first | Right definition in top 3 |
| --- | --- | ---: | ---: | ---: | ---: |
| This repository, 400 files (12, development set) | declarations | 12 | 12 | 8 | 10 |
| | 60-line windows | 12 | 12 | 7 | 11 |
| Java/Spring fixture (5) | declarations | 5 | 5 | 5 | 5 |
| | 60-line windows | 5 | 5 | 5 | 5 |
| urllib3 and PyYAML, 53 files (12, holdout) | declarations | 10 | 11 | 5 | 10 |
| | 60-line windows | 8 | 9 | 4 | 6 |

Declaration ranges win clearly on the holdout and are level with windows elsewhere (one more
miss in the top three here). On the 400-file snapshot a first search took 0.7 s and a repeat
0.05 s on the local Mac.

- The repository queries were fixed before the code existed, but the first run
  (definition in the top three: 7/12, against 9/12 for windows) exposed two ranking faults:
  tests outranked the code they test, and file headers borrowed a symbol from prose. Both were
  fixed, so that row is a development set.
- The holdout queries target urllib3 and PyYAML, were written before those fixes were scored, and the ranking has not changed since.
- The sets are small, English, and favour queries that share words with the code. There is no
  semantic matching, and the effect on live agent tokens or correctness was not measured.

## Plugin checks

- `claude plugin validate --strict` passes (Claude Code 2.1.322).
- Installed from a local snapshot into a temporary home, a headless Claude Code session listed
  all 17 skills and 10 agents. `claude plugin details` reports zero agents because it counts
  only a root `agents/` folder. No model call was made.
- Codex CLI 0.167.0 added the marketplace and installed the plugin in a temporary home. Codex
  plugins do not carry the TOML tier agents, so those are still copied once.
- After publication, both hosts installed the plugin from GitHub with the README commands, in
  temporary homes: 17 skills each.

## Next candidates

1. Measure agent tokens and correctness with and without `project_search.py` on matched tasks.
2. Evaluate a destructive-command guard for false positives before offering it as an opt-in hook.
3. Compare one local code graph with `project_search.py` on a large repository the user authorizes.
