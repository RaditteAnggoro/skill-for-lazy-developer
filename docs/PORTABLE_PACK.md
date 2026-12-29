# Portable skill pack

The portable pack moves the host-neutral skill layer between projects without copying
host lifecycle hooks or credentials. It is intended for Codex, DSH, Claude projects, and
plain repositories that can read `.agents/skills/`.

## What is included

- all `.agents/skills/*/SKILL.md` and UI metadata;
- `AGENTS.snippet.md`;
- adapter documentation and license notices;
- `VERSION` and a canonical `manifest.json`.

The manifest records every file hash, the pack format, and the skill names. A sibling
`.sha256` file records the archive digest. Role contracts are **optional**:

```sh
python scripts/package_skill_pack.py export --output dist/skill-pack.zip --with-roles
python scripts/package_skill_pack.py import dist/skill-pack.zip --target /path/to/project --with-roles
```

Without `--with-roles`, the default pack and import behave exactly as before.

## Preview first

```sh
python scripts/agent_setup_preview.py --target /path/to/project
python scripts/agent_setup_preview.py --target /path/to/project --with-roles --with-memory --with-ui
```

The preview lists conflicts, skipped host-specific files, required/optional apps and
plugins, missing companion tools with what is lost without them, and the fact that credentials are
never imported. It does not modify the target. See [SETUP_PREVIEW.md](SETUP_PREVIEW.md).

## Export

```sh
python scripts/package_skill_pack.py export --output dist/skill-pack.zip
python scripts/package_skill_pack.py verify dist/skill-pack.zip
```

The archive is deterministic for the same source tree: fixed timestamps, sorted entries,
and manifest hashes.

## Import

Preview first:

```sh
python scripts/package_skill_pack.py import dist/skill-pack.zip --target /path/to/project
```

Apply after reviewing the plan:

```sh
python scripts/package_skill_pack.py import dist/skill-pack.zip \
  --target /path/to/project --apply
```

Import installs each skill by name and updates `AGENTS.snippet.md`. It does not delete
unrelated skills and does not modify `AGENTS.md` or hooks. Existing
targets are copied to `.agents/backups/skill-pack-<timestamp>/` before replacement.

### Companion tools

The skills reach their full quality only with their [companion tools](../adapters/companions/README.md):
four MCP servers, three programs, and local search. After copying the skills, `--apply` therefore
installs what is missing. This step works outside the project:

- It adds pinned servers to the user configuration of Claude Code and Codex, through `claude mcp add`
  and `codex mcp add`, for every host it finds. Servers that you configured stay as they are.
- It installs missing programs with uv, npm, or your package manager.
- It starts each tool once and prints the quality level: FULL or REDUCED.

Without `--apply`, the same command shows this plan and changes nothing. To import the skills only:

```sh
python scripts/package_skill_pack.py import dist/skill-pack.zip \
  --target /path/to/project --apply --without-companions
```

It then prints what the skills lose. If a tool cannot be installed, the imported skills stay in
place, and the report names the tool, the reason, and the loss.

## Recovery

The apply result prints the backup directory. Roll back with:

```sh
python scripts/package_skill_pack.py rollback \
  --backup /path/to/project/.agents/backups/skill-pack-<timestamp> \
  --target /path/to/project
```

Rollback compares the current file digests with the installed and original contents.
It restores only paths the import changed and stops before restoring files if a user
edit conflicts. The prepared journal also supports recovery after an interrupted
import. Older journals without digests require manual recovery from the saved files.
Keep the backup until the project has been checked.

Rollback covers project files only. To undo the companion tools that the import added, run
`python adapters/companions/companions.py remove` from this repository.

## Safety boundaries

- The importer verifies the manifest hash for every member and rejects duplicate,
  absolute, or traversal paths.
- The archive holds no packages, hooks, or credentials, and importing it never runs or trusts a hook.
- The companion step installs pinned packages from npm and PyPI, and Poppler from your package
  manager, without administrator rights. What was reviewed is in the
  [adoption register](THIRD_PARTY_ADOPTION_REGISTER.md).
- Host lifecycle installers remain separate and require their own review/approval.
- A passing import proves file integrity, not skill quality or host behavior.
