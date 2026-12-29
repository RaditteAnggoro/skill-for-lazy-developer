# Portable adapter layer

Use the portable pack when the target host can discover `.agents/skills/` and read the
shared `AGENTS.snippet.md`:

```sh
python scripts/package_skill_pack.py export --output dist/skill-pack.zip
python scripts/package_skill_pack.py import dist/skill-pack.zip --target /path/to/project
```

The archive contains instructions and skill metadata only. `import --apply` then also installs the
[companion tools](../companions/README.md) for Claude Code and Codex; `--without-companions` leaves
them out and says what is lost. Host-specific hooks, memory, and other user-level settings remain in
the Codex, Claude, and DSH adapters. See [docs/PORTABLE_PACK.md](../../docs/PORTABLE_PACK.md) for
verification, backup, and rollback commands.
