---
name: realistic-3d-build
description: "Build a realistic 3D scene in layers from an agreed brief and export it as a photo, video, maquette, web scene, or small game. Use when output, camera, and light are settled and the work is modelling, lighting, baking, materials, game assets, or export with tools such as Blender or three.js. Not for deciding the look, and not for judging a finished result."
---

# Realistic 3D Build

Work from the brief. If output, main camera, light, or limits are missing, name what is missing
and settle it with `realistic-3d-direction` before modelling.

## Read the guide for the output

Read [realism-recipe.md](references/realism-recipe.md) first, then only the rows that apply. Each
guide has concrete settings, a check, common mistakes, and a line that says what was really run.

| Working on | Read |
| --- | --- |
| Photo, still picture, series | [photo.md](references/photo.md) |
| Video, turntable, grey-to-finished clip | [video.md](references/video.md) |
| Maquette on screen or printed | [maquette.md](references/maquette.md) |
| Web scene | [web-scene.md](references/web-scene.md), then [light-bake.md](references/light-bake.md) before unwrapping |
| Small game | [small-game.md](references/small-game.md), on top of the web scene |
| Models, plants, textures, scans | [asset-creation.md](references/asset-creation.md) |
| Fine detail: edges, joints, wood grain, dirt, what is too small to matter | [detailing.md](references/detailing.md) |
| Windows, pool, polished floor | [glass-and-water.md](references/glass-and-water.md) |
| Product, room, shop, vehicle, tower, street | [other-subjects.md](references/other-subjects.md) |
| Many vehicles, riders, street parts, a whole street | [vehicles-and-street.md](references/vehicles-and-street.md) |
| People, faces, far buildings, one named tower | [people-and-buildings.md](references/people-and-buildings.md) |
| Rain, night, or another hour of the day | [weather-and-time.md](references/weather-and-time.md) |
| A model that must keep its detail in a game | [game-assets.md](references/game-assets.md) |
| A finished asset library with a data file | [asset-library.md](references/asset-library.md) |
| A page where buyers open floors, pipes, and the sun | [property-live-model.md](references/property-live-model.md) |

## Start from the kit

The `scripts/` folder holds the techniques as code. Copy what is needed into the project and change
it there:

| File | Holds |
| --- | --- |
| `realism_kit.py` | Blender: sky, camera, exposure, shapes, surfaces, glass, water, plants, grass, maquette, print, light baking, export |
| `web_kit.js` | three.js: loading with progress, baked light, photo colours, fine grain, glass, water, leaves, lawn, haze, frame recording |
| `walk_kit.js` | Walking, collisions, controls for keyboard, mouse, and touch, and a bot that plays to the end |
| `frames.py` | Local server, frames to MP4, check for flashes, frozen frames, and jumps, comparison of two pictures area by area |
| `example_house.py`, `example_page.html` | A small house that uses all of it: photo, pool, terrace, close view, room, dusk, six steps, clip, maquette, turntable, web scene, and game |

On a new machine run `example_house.py photo test.png` once. It proves that the tools work before
the real scene is built.

## Check the tools

Find out what can run here: `blender --version` or `python -c "import bpy"`, `ffmpeg -version`,
`node --version`. State what is missing and which step it blocks. A script that was written but not
executed is NOT RUN, and no picture may be described that was not rendered and opened.

Blender and three.js rename options between releases. The kit was run with Blender 5.3.1 and
three.js 0.187.0. For another version look up its documentation instead of relying on memory.

## Build with a script

Create the scene from a script with the dimensions in metres at the top, so a changed size is one
edit and a rerun. Keep one Markdown file per scene with the brief, the sizes, and each failure
and its fix, and search it first when a question comes back.

Work in this order and render the brief's main camera after every layer. Compare with the
previous picture before continuing:

1. **Form, in grey.** Real thickness, edges with a small bevel, every object touching what
   carries it. One grey material and the chosen sky.
2. **Light.** The brief's sky for background, reflections, and sun.
3. **Glass and water.** Something to reflect and something visible behind it.
4. **Surfaces.** True size, with varied colour and gloss.
5. **Environment.** Plants, everyday objects, distance haze, the real surroundings.
6. **Camera and final colour.** Straight verticals and one tone curve for every output.

Stop at the end of layer 2 and judge the grey picture. If it does not convince, repair form or
light; layers 3 to 6 will not rescue it. Show that picture when the user wants a say in the look.

Record every added file in the asset register in the same step. The checker is
`scripts/asset_register.py` in the `realistic-3d-direction` skill.

## Detail in rounds

When the six layers stand, detail decides between good and real. One round, for one view:

1. Compute what one pixel covers there, see [detailing.md](references/detailing.md). List what a
   photograph of the same thing shows and the picture does not, and take the largest difference.
2. Change only that. Render the same view again with the same light and samples.
3. `python frames.py compare before.png after.png` says where and how much the picture changed. Open
   both and judge.
4. Keep it or take it back. Either way, write one line with the value into the scene's Markdown file.

Stop when a round changes nothing that a viewer notices at the real size.

## Hand over

Return the files, the picture of each layer, the measured sizes against the limits, and a list of
what was not done. Use `realistic-3d-verification` before anything is published.
