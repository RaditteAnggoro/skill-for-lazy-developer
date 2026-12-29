# Creating assets

Make what the brief's views show, in the cheapest way that survives the viewer's distance. Enter
every file that you did not make yourself in the asset register at once.

## Which technique for which asset

| Asset | Technique | With the kit | Check |
| --- | --- | --- | --- |
| Wall, slab, frame, furniture | Boxes with thickness and a rounded edge | `box(name, low, high, material, bevel)` | Grey close view: a line of light on every edge |
| Floor, cladding, paving, fence | Single pieces with open joints and tiny height errors; planks never end in one line | `pieces(name, low, high, size, gap)`, with `laid="planks"` for boards and `"bricks"` for masonry | Low sun: each joint has a shadow |
| Wall with a window, lawn with a pool | Four boxes around the opening instead of a cut | `around(name, low, high, hole)` | No thin triangles, closed volume |
| Pot, cup, bottle, lamp, column, bowl | Draw half the outline and turn it around the axis | `turned(name, outline)` | Look along the rim: no corners; a cup has a 3 mm rim |
| Pipe, handle, ladder, chair frame | A tube along a few points, with round bends | `pipe(name, points, radius, bend=0.05)` | The radius of a bend is two to three times the tube |
| Cushion, mattress | A rounded grid that is fuller in the middle, a little different each time | `cushion(name, low, high, crown=0.025, edge=0.04)` | Gap of 1 to 2 cm to the next one |
| Curtain, flag | A sheet with a sine wave and 3 mm thickness, from cloth that lets light through | `sheet` in `example_house.py`, `surface(..., through=0.6)` | Folds differ in depth; at dusk it glows |
| Blanket, tablecloth | Cloth simulation, applied to the mesh | Blender | It rests on something |
| Lamp | A glowing body, plus one invisible soft light for the room | `lamp`, area light | The room is lit, the bulb is not a white blob |
| Tree, shrub | Tapered branches; leaf cards on the outer twigs only | `tree(..., levels=3)` for a shrub | Sky shows through the crown |
| Lawn | Tufts of 11 to 22 bent blades that let light through, repeated 10,000 to 70,000 times | `tuft`, `scatter`, `surface(..., through=0.45)` | Height 4 to 7 cm, uneven colour, green against the sun |
| Distant city, hills | Boxes or real height data with one small texture and haze | `box`, map data | No pattern repeats |
| Person, car, detailed furniture | Licensed model or scan | Import | Register entry, true size |
| Existing object | Photogrammetry: 60 to 150 photos, soft light, fixed exposure, 70% overlap | COLMAP, Meshroom | Measure one known length |

## Surfaces

Three ways, in the order in which to try them:

1. **Procedural**, for plaster, wood, stone, concrete, metal, cloth. `surface()` varies colour, gloss,
   and relief without a repeat. It exists only in Blender.
2. **Photo textures**, for brick, terrazzo, patterned tiles, bark. `photo_surface(name, colour, roughness,
   normal)` and `uv_metres(item, width)`, where `width` is how many metres the picture shows. Write
   that number into the file name: `brick_0.60m_colour.webp`.
3. **Your own photo.** Shoot straight on, in shade, with a ruler in the first picture. Even out the
   light, crop to a repeat, shift by half and repair the seam. Colour alone is not enough: make a
   roughness picture (dark = glossy) and take relief from the joints.

A colour texture is sRGB. Roughness and normal maps are data: mark them as Non-Color, or the surface
gets too glossy. Three.js and glTF expect normal maps whose green channel points up (OpenGL).

## Leaves

Leaves decide whether a garden looks real. The first version for this guide failed: 26 leaves of 10
to 15 cm on a card looked like a cartoon. What worked:

- 60 or more separate leaves of about 6 cm on a card of 0.5 m, with a quarter of the picture filled.
- Cards only at the outermost twigs, bent in the middle, two per twig for a photo and five for the web.
- The leaf mirrors about a tenth of the green light and lets another tenth through (`through=0.5`), with
  little gloss. When everything is mirrored, the shaded side of a crown is black.
- **Face and normal look to the same side.** Normals that are bent outwards make many flat cards look
  like one round crown. But where the face of a card looks inwards, the bent normal ends up behind it,
  and Cycles renders the leaf black: under an even sky 0.00 instead of 1.00, from both sides. In the
  first version that was half of all leaves, and it only looked like "dark trees". `tree` turns such a
  card around before it bends the normals. `rounded=0.5` bends them for a photo, 0.7 for the web.
- Another picture for each kind of plant: broad and yellowish for a tree, slim and bluish for a shrub.
  `leaf_picture` has `long`, `wide`, and `colour` for it.
- The colour under the transparent area is green, not white, or every edge gets a bright line.

`leaf_picture(path)` paints such a branch in code, so it needs no license. A scanned twig looks
better in a close view.

## From Blender to the web or a game

A GLB file carries shape, UV maps, vertex colours, picture textures, and constant values. It does not
carry procedural surfaces, Blender's sky, or lamps' look. So:

1. Join what gets its light in the same way: `joined(items, name)`.
2. Store light and painted colours in pictures: [light-bake.md](light-bake.md).
3. Replace the procedural surfaces by constant ones with the same average colour and gloss.
4. `export_web(path, items)`, then compress as described in [web-scene.md](web-scene.md).

For another engine, export the same GLB file, check scale and forward direction with a 1 m cube, and
let the engine make its own levels of detail.

## Before an asset enters the scene

- Size in metres, origin on the floor, front towards −Y in Blender.
- No inner faces, no doubled faces, normals pointing outwards.
- Triangles fit the distance: a chair that is 40 pixels high does not need 80,000.
- License recorded, name understandable: `chair_oak_01`, not `Object.043`.

**Evidence.** Run for this guide: every row with a function of the kit, trees, shrubs, grass, painted
leaves, procedural surfaces, a self-made brick texture at true size (a 2.5 m wall with a 0.60 m
picture gave 4.17 repeats), and export to GLB. Checked against a known answer: closed shapes, the
volume of a pipe and of a wall with a window, planks whose joints never meet, a sheet of colour 0.8 with
`through=0.6`, which let 0.49 of the light through instead of 0.48, and leaves whose normals lie on the
side of their face. General practice, not run
here: cloth simulation, photogrammetry, own photo textures, imported people and cars.
