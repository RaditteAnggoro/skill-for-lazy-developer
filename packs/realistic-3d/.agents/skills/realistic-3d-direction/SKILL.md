---
name: realistic-3d-direction
description: "Decide the look of a realistic 3D result before anything is built: output, camera, light, which effects to use or drop, assets and their licenses, and size limits. Use when a lifelike render, video, maquette, web scene, or small game of a building, room, product, or vehicle is wanted and its look, shot, or output is still open. Not for ordinary interface design, and not when a brief is already approved."
---

# Realistic 3D Direction

Turn "make it look real" into one page that somebody can build from.

## Settle the output first

Name one main output: photo, video, on-screen maquette, printed maquette, web scene, or small
game. If it is unknown, ask that one question. For everything else choose a default and mark it
as an assumption in the brief.

## Decide in this order

1. **Distance and camera.** State how close the viewer gets. Five metres needs textures and
   garden; sixty metres needs facade, glass, and city. Pick one main view and at most three
   details, with eye height, lens, and direction for each.
2. **Light.** One sky for background, reflections, and sun direction. Name the hour and which
   side of the subject is lit.
3. **Form.** List the parts that the chosen views show. Everything else stays unmodelled.
4. **Techniques.** Read [technique-verdicts.md](references/technique-verdicts.md) and take the
   column of the main output. List what is used and what is dropped, with a reason for each drop.
5. **Assets.** Read [asset-rights.md](references/asset-rights.md), and
   [outside-assets.md](references/outside-assets.md) when something has to be found: where to search, in
   which order, and the entry check. List each asset as own, free, bought, or generated, and start the
   register now, not at the end.
6. **Limits.** Write numbers. For a web scene start with 5 MB download, 600,000 triangles, 200
   draw calls, 128 MB texture memory, and 30 frames per second on a named phone.

## Keep it true

Work from drawings, photos, or map data of the real subject. Mark every invented dimension,
view, or neighbour as an assumption. When the picture will sell or rent something, the brief must
say which parts do not exist yet, so the caption can say so too.

Read [tools-and-mcp.md](references/tools-and-mcp.md) before proposing a server, a paid service,
or a generated asset. Spending money and uploading pictures need the user's approval first.

## Return the brief

Fill in [brief-template.md](references/brief-template.md) and keep it to one page. If the user
asked for the finished result, show the brief and continue with `realistic-3d-build`. If they
asked for direction only, stop there and name the one decision that would change the most.
