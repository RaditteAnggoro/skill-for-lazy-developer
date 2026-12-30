---
name: realistic-3d-verification
description: "Check a realistic 3D result with evidence: why a render or 3D scene looks fake, whether it exceeds its size or speed limits, and whether it is ready to publish. Use for a finished or half-finished 3D photo, video, maquette, web scene, or game. Not for ordinary web pages, and not for choosing a look."
---

# Realistic 3D Verification

Open the pictures or the running scene at the brief's cameras before judging. If they cannot be
viewed in this session, report the visual checks as BLOCKED and continue with the measurable ones.

## Find why it looks fake

Go through the layers in order: form, light, glass and water, surfaces, environment, camera. The
first layer that fails usually explains later symptoms, so start the report there. Read
[failure-catalogue.md](references/failure-catalogue.md) for symptoms, causes, and fixes. Streets,
vehicles, people, weather, and game assets have a table of their own:
[failures-street-and-game.md](references/failures-street-and-game.md).

Judge a model that players come close to in the engine that shows it, not in the tool that made it: from
two metres, in white and in black paint, from the front and from behind, at every level of detail.
Paint is a mirror and shows faults that a studio picture hides.

Report at most five findings per round, most damaging first. Give each one a place in the
picture, the symptom, the probable cause, the fix, and how to confirm it. To confirm a cause,
change that one factor and render the same camera again. Keep taste apart: a finding needs a
visible defect or a broken line of the brief.

## Measure

Compare the files with the limits:

`python3 <this skill>/scripts/glb_budget.py scene.glb lightmap.webp sky.webp --max-mb 5 --max-triangles 600000 --max-draws 200 --max-texture-mb 128`

Read the texture memory line even when the download passes: WebP, JPEG, and PNG are unpacked to
four bytes per pixel. Draw calls are an estimate from the files. For the running scene, read
`renderer.info.render.calls` and `.triangles`, which also count shadow, reflection, and
transmission passes.

Measure speed on a named real device. An emulated phone or a machine without a graphics card
shows whether the scene works, never how fast it is; report speed as NOT RUN in that case.

## Check a library

A game or a site that draws from a folder of models has a data file. Compare the two before every release:

`python3 <this skill>/scripts/library_check.py check data-aset.json --assets aset-glb/`

It reports missing and changed files, levels that lost a lamp or a number plate, oversized pictures, and
missing licenses. It reads names and numbers only. Whether the colour survives from level to level needs
pictures: use the comparison in `game-assets.md` of `realistic-3d-build`, and report it as NOT RUN otherwise.

## Check rights

`python3 <realistic-3d-direction skill>/scripts/asset_register.py check register.json --assets assets/`
finds media without a recorded origin or license, and `credits register.json` prints the credit
lines. A missing or unknown license fails the publishing gate, even for a small prop.

## Decide

Go through [gates.md](references/gates.md) and give every gate one status with its evidence: PASS,
FAIL, NOT RUN, or BLOCKED. "Ready to publish" needs PASS on every gate that applies. Publishing
itself, and any paid step, needs the user's approval.

When a fix is requested, change one layer at a time with `realistic-3d-build` and check the same
camera again.
