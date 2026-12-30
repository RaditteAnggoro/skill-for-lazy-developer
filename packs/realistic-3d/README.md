# Realistic 3D

A separate skill pack for lifelike 3D: pictures, videos, maquettes, web scenes, and small games of
buildings, rooms, products, and vehicles. It does not change the core skills or their router, and
it works with Claude Code and Codex.

| Skill | Use it when | Result |
| --- | --- | --- |
| `realistic-3d-direction` | The look, the shot, or the output is still open | A one-page brief: camera, light, techniques used and dropped, assets, limits |
| `realistic-3d-build` | The brief is approved | A scene built in layers, then exported as photo, video, maquette, web scene, or game |
| `realistic-3d-verification` | The result looks fake, is too heavy, or is about to be published | At most five findings per round, sizes against limits, and a PASS, FAIL, NOT RUN, or BLOCKED status per gate |

Describe the task normally, for example "Our living room render looks fake and I cannot say why."

![One small house in three rows: rendered photos of the front, the pool, the terrace, and the living room; the same four views in a browser; six steps from a grey model to the finished picture, then dusk and a cut maquette](images/example-house.jpg)

- **First row:** rendered with Blender: the front, the pool, the terrace, and the living room.
- **Second row:** the same four views, live in a browser.
- **Third row:** grey form, light, glass, surfaces, surroundings, and final colour, then the house at
  dusk and as a cut maquette.

The script `example_house.py` in this pack makes all of them, without downloaded models or textures.

![The entrance built from plain boxes, the same view with joints, boards, rounded edges, and small things, and a picture that is bright where the two differ](images/detailing.jpg)

What detailing adds: the entrance as plain boxes, then with the sizes from the
[detailing guide](.agents/skills/realistic-3d-build/references/detailing.md), then the difference
between them, found by the comparison tool of this pack.

## Install

**Claude Code**

```sh
claude plugin marketplace add RaditteAnggoro/skill-for-lazy-developer
claude plugin install realistic-3d@lazy-developer
```

**Codex**

```sh
codex plugin marketplace add RaditteAnggoro/skill-for-lazy-developer
codex plugin add realistic-3d@skills-lazy-local
```

If the marketplace is already registered, update it first: `claude plugin marketplace update
lazy-developer`, or `codex plugin marketplace upgrade skills-lazy-local`. Then open a new session.

## Techniques, guide by guide

Each guide names the technique, the values to start with, a check, common mistakes, and what was
really run. The agent reads only those that fit the task; you can read them, too.

| You want | Techniques | Guide |
| --- | --- | --- |
| Any realistic picture | Six layers: true thickness, one physical sky, thin glass, varied surfaces, real surroundings, level camera with measured exposure | [Recipe](.agents/skills/realistic-3d-build/references/realism-recipe.md) |
| Photo | Standing point, lens, height of the sun, white balance, series | [Photo](.agents/skills/realistic-3d-build/references/photo.md) |
| Video | One calm move, frame by frame, turntable, grey-to-finished wipe, check for flicker | [Video](.agents/skills/realistic-3d-build/references/video.md) |
| Maquette, on screen or printed | Dark cut, card and wood, narrow focus, thickness at the printed scale | [Maquette](.agents/skills/realistic-3d-build/references/maquette.md) |
| Web scene | Light computed once in Blender, the photo's colour table, a map of its own for rooms, relief and edges that follow the sun, lawn, leaves, a phone version | [Web scene](.agents/skills/realistic-3d-build/references/web-scene.md), [Light baking](.agents/skills/realistic-3d-build/references/light-bake.md) |
| Small game | Grey blocks first, simple collision boxes, one table for the feeling of movement, a bot that plays to the end | [Small game](.agents/skills/realistic-3d-build/references/small-game.md) |
| Models, plants, textures, scans | Which technique for which asset, leaf cards, photo textures at true size, export | [Assets](.agents/skills/realistic-3d-build/references/asset-creation.md) |
| Fine detail | How small is worth it, sizes for building, garden, pool, and room, differences between equal pieces, wood grain, dirt with a cause, rounds with a before-and-after comparison | [Detailing](.agents/skills/realistic-3d-build/references/detailing.md) |
| Windows, a pool, polished floors | The share that is mirrored at each angle, water level and edge stones, slow ripples, one mirror per scene | [Glass and water](.agents/skills/realistic-3d-build/references/glass-and-water.md) |
| Product, room, shop, vehicle, tower, street | What changes with the distance | [Other subjects](.agents/skills/realistic-3d-build/references/other-subjects.md) |
| A street full of vehicles | The mix of classes and years, body shape from profiles, switches for age, dust, and rain, what a rider does when | [Vehicles and street](.agents/skills/realistic-3d-build/references/vehicles-and-street.md) |
| People and far buildings | Five changes per person, layers of a close face, rooms computed in the material | [People and buildings](.agents/skills/realistic-3d-build/references/people-and-buildings.md) |
| Another hour or weather | Ten conditions in real light units, wet surfaces, rain that can be seen | [Weather and time](.agents/skills/realistic-3d-build/references/weather-and-time.md) |
| Models that stay detailed in a game | Baking checklist, near level from the dense model, one file for every colour and age, memory | [Game assets](.agents/skills/realistic-3d-build/references/game-assets.md) |
| Find assets elsewhere | Order of search, checked sources with their limits, entry check for one asset | [Outside assets](.agents/skills/realistic-3d-direction/references/outside-assets.md) |
| Work with a finished library | Data file, keys, choice by situation, loader; the library itself is not in this pack | [Asset library](.agents/skills/realistic-3d-build/references/asset-library.md) |
| Explain a project before it is built | Six views: construction, layers, floors, services, sun, section | [Live property model](.agents/skills/realistic-3d-build/references/property-live-model.md) |

## Try it

The techniques are also code: a kit for Blender, a kit for three.js, walking and collisions for a
game, and a tool that joins and checks video frames. With Blender 5 installed, from this folder:

```sh
cd .agents/skills/realistic-3d-build/scripts
blender --background --python example_house.py -- photo ~/house.png
```

The other jobs are `pool`, `terrace`, `detail`, `room`, `dusk`, `steps`, `clip`, `maquette`,
`turntable`, and `web`. With `--percent 25`, a picture took about 10 seconds on a laptop from 2020; the
first one takes longer. Without Blender, use Python 3.13 with `pip install bpy==5.3.1` and leave out
`blender --background --python` and the `--`.

## Companion tools

Three MCP servers start with the plugin. Blender and FFmpeg are programs, which a plugin cannot
install. From a clone of this repository, one command installs what is missing and starts every
tool once to prove that it works:

```sh
python3 adapters/companions/companions.py install --pack realistic-3d
```

Add `--dry-run` to see the plan first. [What the installer does](https://github.com/RaditteAnggoro/skill-for-lazy-developer/blob/main/adapters/companions/README.md)

## What you lose without a companion

The skills still run without these tools, but with less evidence. An agent must then report the
affected check as NOT RUN or BLOCKED.

| Companion | Gives | Without it |
| --- | --- | --- |
| Blender | Modelling, path-traced pictures, light baking, export | No picture, light bake, or model can be produced; only the brief, the scripts, and the file checks remain |
| FFmpeg | Recorded frames joined into a video | Frames can be recorded, but not joined into a video file |
| Playwright | Opens the scene, takes screenshots, captures frames | The running scene is not opened, so look, loading, and controls stay unchecked |
| Chrome DevTools | Console, network, memory, and frame-time evidence | Speed and memory problems must be measured by hand |
| Context7 | Current Blender and three.js documentation | Renamed options are easier to miss |

Context7 receives library names and the question text. The other tools run on your machine.
[Tools and servers that were considered](.agents/skills/realistic-3d-direction/references/tools-and-mcp.md)

## Three file checks

All need Python 3.9 or newer, read files only, and use no network.

```sh
# Download, triangles, draw calls, and texture memory against limits
python3 .agents/skills/realistic-3d-verification/scripts/glb_budget.py house.glb lightmap.webp --max-mb 5

# Media files without a recorded origin or license, and the credit lines
python3 .agents/skills/realistic-3d-direction/scripts/asset_register.py check register.json --assets assets/
python3 .agents/skills/realistic-3d-direction/scripts/asset_register.py credits register.json

# A library of models against the data file that lists it
python3 .agents/skills/realistic-3d-verification/scripts/library_check.py check data-aset.json --assets aset-glb/
```

Draw calls and texture memory are estimates from the files; the running scene can need more. The
license check compares recorded facts with a list and is not legal advice.

## Model tiers

The pack is not part of the core tier policy. When you delegate, name the agent yourself:
`ld-tier-senior` for direction, `ld-tier-standard` for build, and `ld-tier-visual` for verification.

## Evidence

- **Tested automatically:** structure, the three file checks, server pins, the frame server and the clip
  check, and that every function named in a guide exists.
- **Tested with Blender and three.js installed:** 27 checks of the Blender kit with a known answer, such
  as a white floor that must receive exactly the light of an even sky, and 30 of the browser kits.
  Set `BPY_PYTHON` and `THREE_MODULES` as described in `tests/test_realistic_3d_kit.py`.
- **Run by hand on one Apple M1:** every job of the example, the web page on a computer, and the game
  with keyboard and bot. Not run: a real phone, Windows, Linux, a slicer, and a 3D printer. Each guide
  ends with its own list.
- **Not measured:** whether the skills improve results. Ten evaluation cases are ready in `evals/`:
  three for direction, four for build, two for verification, and one ordinary task that must not start
  a 3D skill. They have not been run, because each run uses paid or limited model calls:

  ```sh
  claude plugin eval packs/realistic-3d --runs 5 --max-cost-usd 5
  ```

- **Numbers of "the example"** can be repeated with `example_house.py`. **Numbers marked "trial"** come
  from another house and a tower that the maintainer built in December 2026. Those scenes are not in
  this repository.
- **The street, vehicle, people, weather, and game guides** come from one project: a street in Jakarta
  with 45 vehicles, built with Blender 5.3.1 on Linux and shown with three.js 0.188.0 in Chrome without a
  graphics card. Its models and scripts are not in this repository. Speed on a real phone was not run.
