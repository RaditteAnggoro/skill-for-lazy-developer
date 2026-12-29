# Third-party adoption register

Inventory for the enhancement specification, recorded 2026-11-12. These are
references for evaluation, not installed dependencies or approved integrations.
Commit identifiers pin inspected repository metadata; they do not mean every file,
dependency, license term, or data flow has been reviewed. A complete security and
license review is required before adapting material or adopting a tool. Keep any
required notices and attribution with the resulting material.

| Reference | Pinned revision or documentation | Current status |
| --- | --- | --- |
| [Anti-slop](https://github.com/miqdadbadjuber/anti-slop/tree/4520786d3dff09eb295a2c563c7fab50063f00fb) | `4520786d3dff09eb295a2c563c7fab50063f00fb` | Deferred; repository metadata indicates MIT, actual material and terms still require review. |
| [Unslop](https://github.com/heydamir/unslop/tree/97daa3eb365670ea3f87ed85356cbfcee18105a5) | `97daa3eb365670ea3f87ed85356cbfcee18105a5` | Deferred; repository metadata indicates CC BY 4.0. Confirm attribution and terms before adaptation. |
| [Codegraph](https://github.com/lzehrung/codegraph/tree/2c7e668ca4b62441648e5f09f85d4ad128c5f427) | `2c7e668ca4b62441648e5f09f85d4ad128c5f427` | Deferred; repository metadata indicates MIT. CLI behavior, coverage, local index, privacy and security remain unverified. No automatic installation. |
| [Graphify](https://github.com/Graphify-Labs/graphify/tree/91f4d120b630ee35c79bf3c75ccd186870a808f9) | `91f4d120b630ee35c79bf3c75ccd186870a808f9` | Deferred; license details and data flows require review. Do not send private material to a semantic backend. |
| [Humanizer](https://github.com/hannsxpeter/humanizer/tree/e8f1248a7d4919689c1f942e356ed95b102d9f07) | `e8f1248a7d4919689c1f942e356ed95b102d9f07` | Deferred; license and instructions have not been fully reviewed. |
| [Ponytail](https://github.com/DietrichGebert/ponytail/tree/96608e078b2d5ea607c5c3b8b5a54d1c1fba6846) | `96608e078b2d5ea607c5c3b8b5a54d1c1fba6846` | Existing attribution remains in [SOURCES.md](SOURCES.md); new adaptation and license details need review. |
| [Impeccable](https://github.com/pbakaus/impeccable/tree/b4bff1626c344067788c2679f048a20057c7cc5a) | `b4bff1626c344067788c2679f048a20057c7cc5a` | Deferred; its [CLI contract](https://github.com/pbakaus/impeccable/blob/b4bff1626c344067788c2679f048a20057c7cc5a/docs/CLI-CONTRACT.md) describes conditional signed-in sync of design and critique data. Hooks, settings, permissions, license and data flow need complete review before any adoption. |
| [Embla Carousel](https://www.embla-carousel.com/docs/get-started/react) | Documentation reference, no version selected | Optional consumer-project component only when needed; no dependency added here. Review version, license and accessibility if selected. |

This inventory is not a security approval. No upstream installers, hooks or binaries
were run, and no upstream content was copied into skills as part of this inventory.

## Companion tools installed by default

Reviewed on 2026-12-28. Unlike the references above, [companions.py](../adapters/companions/companions.py)
installs these tools, and both plugins start the four servers. Each server and package is pinned to one
version that was at least two weeks old on that day.

| Tool | Version, released | License | Decision |
| --- | --- | --- | --- |
| [Context7](https://github.com/upstash/context7) | `@upstash/context7-mcp` 4.9.9, 2026-12-10 | MIT | Adopted. The question text leaves the machine; the texts shown to the user say so. No API key is configured. |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | `@playwright/mcp` 0.0.87, 2026-12-10 | Apache-2.0 | Adopted with `--isolated`, so that no browser profile is kept. |
| [Chrome DevTools MCP](https://github.com/ChromeDevTools/chrome-devtools-mcp) | `chrome-devtools-mcp` 1.16.0, 2026-12-09 | Apache-2.0 | Adopted with `--isolated`, usage statistics off, and field-data lookups off. |
| [Serena](https://github.com/oraios/serena) | `serena-agent` 2.1.0, 2026-10-19 | GPL-3.0-or-later | Adopted as a separate program. `--agent-interface tools` keeps its general code-execution tool out, no project is opened at the start, and the dashboard is off. |
| [ast-grep](https://github.com/ast-grep/ast-grep) | 0.51.4, 2026-12-12 | MIT | Adopted. |
| [Mermaid CLI](https://github.com/mermaid-js/mermaid-cli) | `@mermaid-js/mermaid-cli` 12.2.0, 2026-11-02 | MIT | Adopted. Only the install script of Puppeteer is allowed to run; it downloads a browser. |
| [Poppler](https://poppler.freedesktop.org/) | From the package manager, not pinned | GPL-2.0-only OR GPL-3.0-only | Adopted for `pdftotext`. |
| [Blender](https://www.blender.org/) and [FFmpeg](https://ffmpeg.org/) | From the package manager, not pinned | GPL-3.0-or-later | Only with the [realistic-3d pack](../packs/realistic-3d/README.md). The FFmpeg license depends on the build. |
| [DBHub](https://github.com/bytebase/dbhub) and the [GitHub MCP server](https://github.com/github/github-mcp-server) | Not installed | MIT | Named to the user, who has to supply the database or the account. |

What was checked: package names against the official repositories, licenses and release dates in the
npm and PyPI registries, start commands and their options, the list of tools that each server offers,
and `npm audit` for the npm packages (no known vulnerability in 495 packages). The versions that
package managers choose, transitive Python packages, and the source code line by line were not
reviewed. Pinning protects against a later release, not against a fault in the pinned one.
