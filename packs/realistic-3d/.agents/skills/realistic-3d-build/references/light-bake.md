# Light baking for web scenes and games

A phone cannot compute bounced light sixty times a second. So Blender computes it once, stores it in
pictures, and the browser only shows it. No lamp and no shadow is calculated while the page runs.

## Which part gets its light how

| Part | Where the light is stored | Kit in Blender | Kit in the browser |
| --- | --- | --- | --- |
| Walls, slabs, pool, everything large and flat | Light map on a second UV map; rounded edges get shares of it | `light_map(item, path, size, sun=direction)` | `lightMap`, `bake`, `grain` |
| A room | A light map of its own, with finer pixels | `split(item, boxes, name)`, then `light_map` | `lightMap`, `bake` |
| Lawn | Light map as a view from above, so that grass can read it too | `light_map(..., area=(x1, x2, y1, y2), above=0.04)` | `lightMap`, `grass` |
| Colours of single planks and slabs | Colour map on the same UV map | `colour_map(item, path, size)` | `colourMap`, third argument of `bake` |
| Railings, slats, curtains, chairs, plants | One colour in each corner of the mesh | `corner_light(item, scale)` | `cornerLit`, `leaves` |
| Reflections, sky | Panoramas: the garden with and without the house, and one taken in each room | `panorama`, `web_light` | `panorama`, `glass`, `mirrors` |
| Anything that moves | Not baked: a soft dark spot below it | | |

`python example_house.py web data/` runs all of it.

**Map or corners?** A shadow that falls on the thing needs a map, because corners can only blend from
one to the next. A rug, a table top, and a picture are small, but they carry the shadow of a sofa or a
cup: with light in the corners, one cup darkens half of the table.

## Plan before unwrapping

`pixel on the surface = √(area of the surface ÷ used area of the map)`; `light_map` returns it.

| Map in the example | Size | One pixel covers |
| --- | --- | --- |
| House, terrace, path, pool | 2048 | 1.7 cm |
| Rooms | 2048 | 1.2 cm |
| Lawn, 28 by 26 m | 1024 | 2.7 cm |

- 2 to 5 cm per pixel shows the shadow of a railing or a window.
- More than 10 cm loses window shadows. One map for a complete tower came to 23 cm in a trial. Bake
  one typical floor and repeat it, and give the ground floor its own map.
- `joined` puts everything that shares a map into one object first: `joined(items, "building")`.
- **Throw away what nobody can see.** `drop_hidden(item)` deletes faces that lie on another one: the
  underside of a plank, the back of a tile. In the house that was 5,295 of 13,872 faces, and one pixel
  went from 2.2 to 1.7 cm without a larger file.
- Finer than the map is the job of `grain`, see [detailing.md](detailing.md).

## A room needs its own map

People stand much closer to the walls of a room than to the house. And by day a room has about a seventh
of the light in the garden; the page shows it that much brighter, with every fault of its map. In the
example a map of its own gives the room pixels of 1.2 cm instead of 1.7 cm.

1. `split(item, boxes, name)` cuts out all faces whose middle lies in one of the boxes.
2. The room gets its own `light_map`, but the same `scale` as the garden. It is tempting to take a small one
   for a dark room. With the curve below that gains nothing in the dark, and with 3 instead of 6 the patch
   of sun on the floor lost 8% of its red.
3. Four times the samples for `corner_light`. A room gets its light from bounces, and bounces are noisy.
4. What shines in a room mirrors the room. `panorama(path, place)` from its middle, at 1.4 m, and
   `mirrors(material, around)` for steel, glaze, and polished floors. With the garden in the mirror, black
   table legs were holes. Matte walls stay out: the window near the camera would lay blue over the farthest wall.

## Fourteen details that decide whether it works

1. **The light map is the second UV map.** An object without any UV map would export it as the first,
   and the browser then reads the wrong one. `light_map` adds an empty first map.
2. **Bake light without colour:** pass filter `DIRECT` and `INDIRECT`, not `COLOR`. Then the colour
   can be sharp and the light small. A bake is never denoised by itself; `clean` does it.
3. **Store light on a curve with equal steps.** A picture has only 256 of them. `web_light` writes the
   logarithm, log(1 + 1000 × light × 2^exposure ÷ scale) ÷ log(1001), so that each step is about 3%
   brighter than the one before, in a dark corner as in the sun. The browser calculates it back. Light in
   corners, which has 8 bits in a GLB file, too, is stored on the same curve.
   - **Scale:** about twice the brightest light, so 6 for the example and 16 for its sky and lamps.
     `web_light` returns how far up the curve the light reaches. At 1, bright and warm places are cut off.
   - **Tint:** WebP keeps colour at half the size, so a grey stone gets pink and green patches. `web_light`
     stores the difference to green twice as large, and the browser takes half of it. See the comparison
     below.
4. **Multiply by π.** A bake without colour already contains the division by π of a matte surface, and
   three.js divides again. Without the factor everything is three times too dark.
5. **Do not add the sky twice.** The baked light contains the sky. three.js would add the light of
   the environment map again, so `web_kit.js` switches that part off for surfaces with baked light
   and dims reflections in dark corners.
6. **Put corners where the light changes.** A slat with corners only at its ends cannot show a shadow
   in the middle. `corner_light` cuts edges to 40 cm, and `turned` puts a ring every 10 cm. A pot with
   corners only at its foot and its rim was black in between: one stood on the floor, the other under
   the leaves.
7. **Corners that meet on a smooth surface share their light.** Each corner is baked on its own, with
   its own noise, and a round cushion looks spotted. `corner_light` averages them: half the noise, and
   a file a tenth smaller.
8. **Steel and glaze also need their surroundings.** Baked light has no reflections. `cornerLit` adds
   the panorama for metal and for gloss below 0.35, and leaves the rest cheap. Metal has no matte light
   of its own, so a bake stores it as black; the kit bakes it as if it were painted.
9. **Tell the sun from the sky again.** A bake adds the two up, and the panorama cannot hold the sun,
   which is thousands of times brighter than the sky. But `panorama` knows what the sky alone gives to
   open ground, `userData.shade`. Whatever is brighter comes from the sun, and its direction is known.
   Compare brightness, not each colour: the light of a warm lamp has more red than the sky, and with the
   relief of that "sun" a grey rug got pink and green spots.
   `cornerLit(material, scale, { sun, shade })` makes the glint from that: a bright line along a steel
   tube, and nothing in the shade. A lawn uses the same trick, see [web-scene.md](web-scene.md), and so does
   the relief of stone, see [detailing.md](detailing.md).
10. **A corner inside another thing receives nothing.** The foot of a trunk below the ground, or the end
    of a bar inside a rail, darkens its face as far as the next corner. In the example that was one in
    eight corners of the thin parts. `corner_light` gives them the light of their neighbours, for the
    same reason for which a light map has a margin.
11. **Mix light, not logarithms.** Halfway between a black corner and a bright one lies half of the
    light. Halfway on the stored curve lie 3 to 6%, and a face with one dark corner looks nearly
    black. `web_kit.js` turns the light back in the corners, before the graphics card mixes them.
12. **Take the light of a lawn where its blades are.** In the evening a stone of 3.5 cm throws a shadow of
    18 cm on the ground, but blades of 6 cm look over it. With the light of the ground, the grass beside a
    path and in its joints was black. `above=0.04` lifts the ground by 4 cm for the bake: just behind the
    stone, the light rose from 0.27 to 1.0 of that on open ground.
13. **A rounded edge needs its own share of the sun.** At 4 mm it is a fifth of a pixel of the map. But
    where it faces a low sun it is the brightest line of a stone: with the sun at 11° it gets 4.3 times the
    sunlight of the level top. With `sun`, the direction to it, `light_map` takes all faces narrower than
    8 mm out of the map. They borrow the light of the wide face beside them, and a vertex colour says how
    much of the sun and of the sky they get. `bake` and `grain` read it.
14. **A joint needs its sides.** `drop_hidden` once deleted them as well. Seen at an angle, the joint then
    was a hole with the dark under the stones behind it: a black line where the render has a bright one.
    Now the rounded edge stays, and a strip 7 mm deep below it, wherever a joint of 2 mm or more opens into
    the air. The rest of the side goes, even if it faces two planks of the next row and neither covers it
    alone. The strips cost a few thousand triangles; leaving out edges of 1 mm on a ceiling saved as many.

**Why not the usual square root?** It looks fine in the sun, but a dark ceiling gets steps of 6%, and
the compression turns them into red and green bands. Measured against the bake of the example:

| Map | Curve, WebP quality | File | Average error in dark parts | In the sun |
| --- | --- | --- | --- | --- |
| House | Square root, 90 | 128 KB | 10.8% | 3.3% |
| House | Logarithm, 90 | 196 KB | 4.9% | 4.1% |
| Sky | Square root, 100 | 13 KB | 4.0% | 0.5% |
| Sky | Logarithm, 100 | 20 KB | 1.0% | 0.7% |

How strongly should the difference to green be stored? The map of the house at quality 90, and dark corners
of the room, where warm lamps give little blue:

| Difference to green | File | Red, blue typically off | Blue in dark corners |
| --- | --- | --- | --- |
| As it is | 196 KB | 2.4%, 2.5% | Right |
| As it is, quality 95 | 307 KB | 2.3%, 2.4% | Right |
| **Twice** | 226 KB | 1.2%, 1.4% | Right |
| Three times | 254 KB | 0.9%, 1.0% | 28% too much: it fell off the lower end of the curve |

Strips of 2 or 3 pixels, such as the front of a slab, stay the weak point: there blue is off by about 10%
either way.

Leaves need two more steps, both in the kit. The corners of a leaf card lie in the transparent part
of the picture, where Cycles finds no surface and stores black. And a mask that is made smaller for
distant trees closes the gaps between the leaves, so `leaves` smooths the edge instead.

## Compress without breaking it

```sh
npx @gltf-transform/cli@4.5.1 optimize raw.glb house.glb --compress meshopt --texture-compress webp \
  --texture-size 512 --prune-attributes false --simplify false --palette false --join false --flatten false
```

The default options remove the second UV map, because no material in the file uses it, join objects
that need different light maps, and renumber the UV maps when they collect colours in a palette. All
three happen without a warning. The model of the example shrank from 15 to 3 MB.

Look at the order of sizes before you lower the quality: in the example the plants were the largest
part. Leaves bent for soft shading carry their own normals. Nobody needs them after baking, and they
were a sixth of the file.

## Check

1. Bake a white floor under an even sky first. It has to read 1.0; the kit gave 0.9986.
2. Compare `poster.jpg` with the page in the same size and view, as described in
   [web-scene.md](web-scene.md). Differences sit in one part? Then look at that part's light, not at
   the colours.
3. Look at the light alone: replace the colours by white. Seams and blotches become visible.

| Symptom | Probable cause | Fix |
| --- | --- | --- |
| Whole object black or striped | Light map is not the second UV map, or compression removed it | Detail 1; the options above |
| Scene three times too dark | Factor π missing | `lightMapIntensity = Math.PI * scale` |
| Shadows grey, everything flat | Sky light added twice | Detail 5 |
| Sunny walls have no structure | Light cut off above the scale | Larger scale |
| Red and green bands on a dark ceiling | Too few steps in the dark, then lossy compression | Detail 3: the logarithmic curve |
| Coloured blocks in a room | It shares a map with the garden | A map of its own |
| Patch of sun in a room pale or yellow | Cut off at the top of the curve | Larger `scale`, until `web_light` returns less than 1 |
| Pink and green patches on grey stone | Compression keeps colour at half the size | Detail 3: the difference to green, twice |
| Pink and green spots on a rug under a lamp | Warm light taken for the sun, because it has more red than the sky | Detail 9: compare brightness |
| Black metal in a room | It mirrors the garden, or fades like a corner of the garden | `mirrors` with a panorama of the room |
| Joints are black lines, edges have no light | Sides of the joints deleted, edges smaller than a pixel | Details 13 and 14 |
| Room lies under a blue veil | Haze of the garden, brightened with the room | No haze indoors |
| Spots on cushions and pots | Noise of single corners | Detail 7, more samples |
| Steel looks like grey paint, or black | No reflections, no glint, or metal baked as metal | Details 8 and 9 |
| Grass beside a stone and in the joints black | Light of the ground, which lies in the shadow of the stone | Detail 12: `above` |
| Foot of a trunk or a post black, half of a pot black | Corners below the ground, too few corners, or logarithms mixed | Details 6, 10, and 11 |
| Ground black under a terrace or deck | In a view from above, a lower face was written last | `light_map` sorts the faces |
| Sides of steps too dark | They are in the map seen from above | Give steps and terraces the map of the house |
| Trees black in Blender, too, once joined | The UV map of the leaves is no longer the active one | `joined` marks it |
| All planks have one colour in the browser | Their tone came from the object, and joining made one object | `add` stores the tone in the mesh |
| Dark lines at edges | Too little space between UV islands | `margin=8`, or a larger map |
| Light leaks where wall meets floor | Surfaces only touch, or have no thickness | Overlap them by 1 cm |
| White and black dots on thin parts | Smoothed edges read light outside the face | `centroid`, in the kit |
| Trees black | Bake hit the transparent part of the leaf card | `corner_light` fills it |
| Blocks in the sky | Lossy compression | Quality 100 for the sky |
| Small download, phone still crashes | Pictures are unpacked in memory | Smaller maps; measure with `glb_budget.py` |

## Without the kit

Save the bake as HDR and let three.js read it directly. It is simpler and about ten times larger:

```js
const light = await new HDRLoader().loadAsync('lightmap.hdr');
Object.assign(light, { channel: 1, flipY: false }); // second UV map, orientation of a GLB file
material.lightMap = light;
material.lightMapIntensity = Math.PI;
renderer.toneMapping = THREE.AgXToneMapping;
renderer.toneMappingExposure = 2 ** exposure; // the exposure of the photo
```

Leave `scene.environment` empty, because its light is already in the map, and set `envMap` only on
glass, metal, and polished floors.

**Evidence.** Run for this guide with Blender 5.3.1, three.js 0.187.0, and glTF Transform 4.5.1: all
steps of the kit, every symptom in the table except the last and the leak, and the compression with
both the default and the safe options. From a separate trial by the maintainer: the tower. NOT RUN: the
version without the kit, and any phone.
