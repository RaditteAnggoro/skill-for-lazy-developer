# Third-party software notices

Codex Developer Skills itself is **MIT © 2026 Raditte Anggoro and contributors**.
The distributed skills are plain instruction and metadata files with no required
runtime package.

## Development and fixture dependencies

These packages are not vendored into the release archive. They are installed only when
running the referenced development checks. The versions below match the pinned
development manifests; transitive dependencies are resolved by the package manager and
are not copied into the distributed skill instructions.

| Package | Pinned version | License | Purpose |
| --- | --- | --- | --- |
| [PyYAML](https://github.com/yaml/pyyaml) | 6.0.3 | MIT | Repository and fixture validation |
| [tiktoken](https://github.com/openai/tiktoken) | 0.12.0 | MIT | Optional token measurement |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | 4.25.1 | MIT | Enhancement evidence schema tests |
| [playwright-core](https://github.com/microsoft/playwright) | 1.56.0 | Apache-2.0 | UI fixture browser checks |
| [pngjs](https://github.com/pngjs/pngjs) | 7.0.0 | MIT | Screenshot decoding |
| [pixelmatch](https://github.com/mapbox/pixelmatch) | 6.0.0 | ISC | Screenshot comparison |
| [React](https://github.com/facebook/react) | 19.1.1 | MIT | React fixture |
| [Vite](https://github.com/vitejs/vite) | 7.3.8 | MIT | React fixture build |
| [Next.js](https://github.com/vercel/next.js) | 16.4.6 | MIT | Next.js fixture |
| [tomli](https://github.com/hukkin/tomli) | 2.0.1 | MIT | TOML role-wrapper validation on Python 3.9 |

`tiktoken` may install `requests`, `regex`, `certifi`, `idna`, `urllib3`, and
`charset-normalizer` as transitive development dependencies. `jsonschema` uses
`attrs`, `referencing`, `jsonschema-specifications`, `rpds-py`, and, on some Python
versions, `typing-extensions`. `next` may install
`sharp` as an optional image dependency. Review the installed package metadata and
license texts before redistributing a modified tool bundle.

## Companion tools

The [companion installer](adapters/companions/README.md) and both plugins fetch these tools from their
public registries onto the user's machine. Nothing of them is copied into this repository or its
release archive, and the skills run without them, with less evidence.

| Tool | Version | License |
| --- | --- | --- |
| [Context7 MCP server](https://github.com/upstash/context7) | 4.9.9 | MIT |
| [Playwright MCP server](https://github.com/microsoft/playwright-mcp) | 0.0.87 | Apache-2.0 |
| [Chrome DevTools MCP server](https://github.com/ChromeDevTools/chrome-devtools-mcp) | 1.16.0 | Apache-2.0 |
| [Serena](https://github.com/oraios/serena) | 2.1.0 | GPL-3.0-or-later |
| [ast-grep](https://github.com/ast-grep/ast-grep) | 0.51.4 | MIT |
| [Mermaid CLI](https://github.com/mermaid-js/mermaid-cli) | 12.2.0 | MIT |
| [Poppler](https://poppler.freedesktop.org/) | From the package manager | GPL-2.0-only OR GPL-3.0-only |
| [Blender](https://www.blender.org/), for the realistic-3d pack | From the package manager, or `bpy` 5.3.1 | GPL-3.0-or-later |
| [FFmpeg](https://ffmpeg.org/), for the realistic-3d pack | From the package manager | GPL or LGPL, depending on the build |

The example page of the realistic-3d pack also needs [three.js](https://github.com/mrdoob/three.js)
0.187.0 (MIT) and, to compress a model, [glTF Transform](https://github.com/donmccurdy/glTF-Transform)
4.5.1 (MIT). [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) 0.8.2 (BSD-2-Clause, with its own
FFmpeg build) can replace an installed FFmpeg. The user installs them; none is part of this repository.

## Python and CI

Python and its standard library retain the
[Python Software Foundation License](https://docs.python.org/3/license.html).
GitHub-hosted CI uses `actions/checkout` and `actions/setup-python`; those actions are
development services and are not included in the release archive.

This inventory is an attribution aid, not a substitute for upstream license text.
Projects credited as inspiration are listed separately in
[docs/SOURCES.md](docs/SOURCES.md); they are not dependencies or bundled source.
