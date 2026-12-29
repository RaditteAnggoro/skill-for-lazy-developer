---
name: setup
description: Finish installing the companion tools of Lazy Developer and show what is lost without them.
disable-model-invocation: true
---

# Finish the setup

The skills work without their companion tools, but with less evidence. Bring this machine to the
full quality level, or tell the user plainly what they give up.

1. Look at the plan for the host you are running in. The script is in the folder above this skill
   and needs Python 3.9 or newer:

   ```sh
   python3 <this skill>/../companions.py install --host claude --dry-run
   ```

   Use `--host codex` in Codex, and add `--pack realistic-3d` when that pack is installed. The
   script cannot see connectors or plugins that the Claude desktop app manages. When your own tool
   list already has the tools of a companion marked MISSING, add `--have NAME` so that it is not
   installed twice.
2. Show the plan in a few lines: what gets installed, under which license, and what leaves the
   machine. The user started this setup, so continue without asking again. Use `--skip NAME` for
   anything they do not want.
3. Run the same command without `--dry-run`. It installs only what is missing, then starts each
   tool once. The first start downloads the servers, so allow a few minutes.
4. Report the quality level it printed. For everything that is not READY, give the "You lose" line
   and the fix in the user's language. Do not soften the loss, and do not promise a measured gain.
5. Leave GitHub sign-in, database accounts, and session memory to the user. Never ask for a
   password, token, or connection string.
6. Ask the user to open a new session, because a host loads new servers only at the start.

If a step fails, report its message and the quality level that remains. Do not use administrator
rights, and do not change servers that the user configured.
