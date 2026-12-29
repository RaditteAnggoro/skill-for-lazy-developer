# Web scene

The visitor gets the light of the rendered photo, but can move. That works because the browser
calculates almost nothing: light, sky, and colours were computed in Blender. The kit is
`scripts/web_kit.js`, and `scripts/example_page.html` is a complete page with four views.

## Run the example

```sh
python example_house.py web page/data --percent 100   # photo, light maps, sky, colour tables, model
cp example_page.html web_kit.js walk_kit.js page/
mv page/data/house.glb raw.glb                        # then compress, see light-bake.md
npx @gltf-transform/cli@4.5.1 optimize raw.glb page/data/house.glb --compress meshopt --texture-compress webp --texture-size 512 --prune-attributes false --simplify false --palette false --join false --flatten false
npm install --prefix page three@0.187.0
python frames.py serve page/                          # http://127.0.0.1:8360/example_page.html
```

Opening the file directly does not work: browsers load modules and models only from a server.

## What each part of the page does

| Technique | How | Why |
| --- | --- | --- |
| Baked light | `bake`, `cornerLit`; see [light-bake.md](light-bake.md) | Bounced light on a phone |
| Same colours as the photo | `finish` draws in full light range and applies the table of `colour_table` | One curve for photo, video, and web |
| Fine grain and relief | `grain(material, { vary, stretch, relief, sun, shade })`; see [detailing.md](detailing.md) | Wood, stone, and plaster also hold from 2 m away |
| Rounded edges, open joints | Vertex colours that `light_map(..., sun=direction)` writes; `bake` and `grain` read them | The bright line along a stone in the evening |
| Glass, water | `glass`, `water`; see [glass-and-water.md](glass-and-water.md) | Reads as glass; the pool shows the house |
| Sky and horizon | `panorama(url, scale, true)` continues the horizon downwards; `haze` takes its colour from there | No dark edge where the ground ends |
| Lawn | `grass`: tufts of 10 one-triangle blades in squares of 2.4 m, lit by the ground's light map | Shadows of the house fall on it, and it is dense wherever the camera stands |
| Trees, shrubs | `leaves`: cut-out cards with softened edges, lit in their corners | No flicker, no holes |
| Lamps | `glow(material, exposure)` | As bright as in the photo |
| Camera | `photoCamera` has the lens of the photo and stays level | The first view equals the poster |
| Smooth edges | 4 samples per pixel, pixel ratio at most 2 | Railings and slats do not crawl |
| Still picture costs nothing | `onDemand(draw)` draws only after a change | Phone stays cool |

### A lawn that holds from 1 to 20 m

A garden full of dense grass is too much for a phone, and grass in one place only looks bald as soon as
the visitor turns. `grass` solves it with one lawn and five rules:

1. **Squares of 2.4 m.** What lies outside the picture is not drawn at all.
2. **Fewer where blades look small.** Up to 4 m from a lens of 27 mm there are `dense` tufts on a square
   metre, then ever fewer: at 8 m about a quarter. The last ones shrink before they go, so nothing pops
   up while the camera moves, and the blades get up to twice as wide. From 28 m on there are none, and an
   empty square costs nothing. A walking visitor has a wider view, which shows more lawn with smaller
   blades, so there it starts at 2.6 m. Without that rule, walking needed 23,400 tufts instead of 13,300.
3. **Ground in the colour of the blades.** Seen from afar, the lawn of the example looks like a plain
   ground of 0.11 / 0.13 / 0.04. Dark earth makes it look bald.
4. **Dark gaps close by.** `grain(ground, { gaps: 0.85 })` puts shade between the blades near the
   camera. Without it, single tufts stand on a painted board. The spread of brightness in the foreground
   was 23 of 255 in Blender, 16 without the gaps, and 24 with them.
5. **Lit like a lawn, not like a floor.** Upright blades catch more of a low sun than the ground below
   them. Who looks away from the sun sees no shadows between them; who looks towards it sees them glow.
   Pass `sun` and `shade` to `grass` and `grain`, and both follow the measurement below.

The sun's part of the light on the lawn of the example, beside flat ground of the colour 0.11 / 0.13 /
0.04, rendered in Blender from eye height and 10 m away:

| Height of the sun | Looking away from it | Across | Towards it |
| --- | --- | --- | --- |
| 6° | 2.9 | 1.5 | 1.9 |
| 11° | 2.4 | 1.2 | 1.6 |
| 20° | 1.6 | 0.9 | 1.1 |
| 35° | 1.0 | 0.6 | 0.7 |
| 55° | 0.6 | 0.4 | 0.4 |

The sky's part stays between 0.7 and 0.9 whatever the direction.

Tufts beside a stone get narrow, or blades would come through its edge. `avoid` takes one rectangle for
each stone, not one for the whole path, so that grass grows in the joints.

## Moving around

- Three to five fixed views with names, moved to in about a second. People understand buttons sooner
  than free flight.
- From each view the visitor may turn, within limits. Nobody should see the back of the scene, the
  edge of the ground, or the inside of a wall:

  | View | Nearest and farthest | To each side |
  | --- | --- | --- |
  | Whole house | 8 to 20 m | 55° |
  | Pool | 6 to 20 m | 60° |
  | Terrace | 2.5 to 12 m | 50° |
  | Room | 0.6 to 6 m | All round |
  | A tower, from the maintainer's trial | 14 to 150 m | 125° |

  A box around the garden and one inside the room stop the camera at walls and hedges.
- Turning by hand keeps verticals straight, too: `aim` shifts the lens while the view is up to 12° off
  level, and tilts only from 35° on.
- Upright screen: compute the field of view from the width, or the subject is cut off. `photoCamera`
  does this from the size it gets.
- Reduced motion: jump instead of gliding. Keyboard: every button works, the focus is visible.

## From the garden into a room

The room of the example is 2.8 stops darker than the garden, and its lamps are warmer. A photographer
changes the camera settings at the door, and so does the page:

| What changes | How |
| --- | --- |
| Exposure | `composer.look({ table, stops })`; `stops` is measured by `expose` for every view |
| White balance | A second colour table, made at 4000 K |
| Light | The room has a map of its own, see [light-bake.md](light-bake.md) |
| Haze | Off. It has the light of the garden and lies over a room as a blue veil |
| Steel and glaze | `mirrors(material, around)` with a panorama taken in the room, or a handle mirrors a sky that is not there |
| The way there | A cut with a fade of 0.2 s. A flight goes through the wall |

## Two sizes of everything

| | Computer | Phone |
| --- | --- | --- |
| Light maps | 2048 | 1024 |
| Grass near the camera | 210 tufts on a square metre | 105 |
| Mirror of the water | 1024 | 512 |
| Pixel ratio | up to 2 | up to 1.5 |

`isPhone()` decides by touch screen and the shorter side. Allow `?quality=low` in the address, so
that both can be tested on one machine. The example switches everything but the maps by itself; for
smaller maps, export a second folder with `--map 1024`.

## Loading and failing

1. Show the rendered photo at once. It has the same view as the first picture of the scene.
2. `download(urls, tell, sizes)` fetches side by side and reports the true share of bytes for a
   `<progress>` bar. A bar that counts files stands still at the largest one.
3. Fade from the photo to the scene when everything is there, not part by part.
4. No WebGL, a lost context, or an error: the photo stays, with one sentence that says so.
5. Test inside the browsers of chat and social apps, because shared links open there.

## Compare with the photo

Set the size of the poster and save the picture from the console, then let the tool compare them:

```js
example.view('front').size(1080, 1350).toBlob((picture) => open(URL.createObjectURL(picture)));
```

```sh
python frames.py compare page/data/poster.jpg front.png --areas 4x5 --difference where.png
```

What the four views of the example gave:

| View | Pixels differ by | Brightness of an area differs by at most |
| --- | --- | --- |
| Whole house | 8.1 of 255 | 7 |
| Pool | 11.7 | 23, where the page leaves out a tree |
| Terrace | 15.9 | 39, for the same reason |
| Room | 4.3 | 4 |

Grass and leaves differ in every blade, so compare the brightness of an area there, and single pixels
on walls and sky. In the room thin black steel is still half as bright as in the render, and a rug
shows its colour, but not its weave.

## Measure

```sh
python <realistic-3d-verification>/scripts/glb_budget.py page/data/house.glb page/data/*.webp --max-mb 5
```

`example.measure()` in the console returns milliseconds per picture, triangles, and draw calls. Add
`?speed` to the address, and the page shows a button that turns the camera for three seconds and says
how many pictures per second this device manages. Use it on a real phone, after five minutes.

The example on an Apple M1, a computer from 2020. One picture took 5 to 12 ms:

| | Triangles | Draw calls |
| --- | --- | --- |
| Whole house, 1080×1350 | 520,000 | 161 |
| Pool | 513,000 | 153 |
| Terrace | 292,000 | 84 |
| Room | 243,000 | 60 |
| Worst place a visitor can reach, 1920×1080 | 589,000 | 188 |
| Whole house, phone version | 330,000 | 141 |
| Limit | 600,000 | 200 |

The download is 4.0 MB, of which the model takes 3.0 MB and all light maps 0.4 MB. The pictures need
74 MB of graphics memory.

Water draws the whole scene a second time. Look there first when a page is too slow: `hide` whatever
nobody misses in the mirror.

three.js and the kits add 2.5 MB of code, 0.5 MB with gzip. Before publishing, let a bundler such as
Vite remove what is not used, and check that the web server compresses `.js` and `.glb` files.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Live sun with shadow maps "to be flexible" | Baked light; one live light only for something that moves |
| Bloom, vignette, and depth of field to hide problems | Repair form and light |
| Tone mapping in three.js and again in the page | One colour table, applied once |
| One exposure for garden and room | One per view |
| Drawing 60 times per second while nothing moves | `onDemand` |
| Judging speed on a computer, or in an emulated phone | A named, real phone, after five minutes |
| New three.js version without a look | `web_kit.js` changes three.js shaders and stops with a message when they changed |

**Evidence.** Run for this guide with three.js 0.187.0 on an Apple M1, in the Chromium browser of a desktop
app: the four views beside the renders, 1,242 camera positions within the limits, the phone version in the size
of a phone, the walk, a lost graphics context, and a browser without WebGL. NOT RUN: a real phone, Safari and
Firefox, the browsers of chat and social apps, and smoothness over minutes, because the test window was hidden.
From a separate trial by the maintainer: the limits of the tower.
