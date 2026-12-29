# Detailing

Detail is what tells the eye how large and how old something is. It costs time, so first compute what
the camera can see, then add it in this order: form, joints, edges, differences, dirt, traces of use.

## How small is worth it

`size of one pixel on the subject = distance × 36 ÷ (lens in mm × longer picture side in pixels)`

| View in the example | Distance | Lens | One pixel covers |
| --- | --- | --- | --- |
| Whole house | 14.8 m | 27 mm | 15 mm |
| Pool | 10.9 m | 30 mm | 9.7 mm |
| Terrace | 7.2 m | 28 mm | 6.8 mm |
| Living room | 5.6 m | 24 mm | 6.2 mm |
| Entrance | 4.6 m | 30 mm | 4.1 mm |

- **Larger than 3 pixels:** model it.
- **1 to 3 pixels:** model it when light catches it, such as joints, railings, and edges. Otherwise
  put it into the relief of the surface.
- **Smaller than 1 pixel:** leave it out. It only causes flicker in a video.

Compute it for the nearest thing in the picture, too. In the pool view the first stones are 2 m away,
where one pixel covers less than 2 mm.

## What to add, part by part

**Building**

| Part | Detail | Size |
| --- | --- | --- |
| Every visible edge | Rounded, two segments | 3 to 5 mm |
| Wall | Plinth, reveal at the opening, cap at the top | Reveal 5 to 20 cm, cap 2 to 5 cm |
| Cladding, terrace | Single pieces, open joints, uneven height | Joint 4 to 6 mm, height ±0.8 mm |
| Window | Frame, pane set back, a lit lamp in the room, a curtain that lets light through | Frame 5 to 7 cm, `through=0.6` |
| Door | Frame with a gap, bow handle, mat | Gap 3 mm; handle 70 cm tall, tube 24 mm, 7 cm off the door |
| Roof, terrace edge | Thin profile, underside with single boards | Profile 4 cm, boards 12 cm |
| Railing | Thin bars at the true distance, thicker hand rail | Bar 12 mm every 10 cm, rail 4 to 5 cm |
| Foot and side of the wall | Down-pipe with a bend, wall lamp, soil line | Pipe 76 mm, lamp 9 cm wide and 17 cm tall |
| Metal | Screws, welds, brackets only in close views | From 5 mm |

**Garden and pool**

| Part | Detail | Size |
| --- | --- | --- |
| Pool | Tiles, single edge stones, water below the edge, ladder | [glass-and-water.md](glass-and-water.md) |
| Stepping stones | Each at its own height; grass grows in the gaps | ±3 mm, gap 9 cm, `footprints(items)` for `avoid` |
| Bed | Soil with bark chips, a thin steel edge against the lawn | Edge 6 mm, 3.5 cm above the ground |
| Grass | Three lengths mixed, dense near the camera, blades that let light through | 4.5, 5.5, and 7.5 cm, `through=0.45` |
| Shrubs | Another leaf shape and another green than the trees, in front of a corner | Leaf 2.5 to 4 cm, slim |
| Terrace | Boards that never end in one line | 14 cm × 3.3 m, joint 6 mm, `laid="planks"` |
| Furniture outside | Two chairs of bent tube with single slats, one turned away; table, two cups, a book | Tube 22 mm, slat 5 cm |

**Room**

| Part | Detail | Size |
| --- | --- | --- |
| Floor | Single planks that never end in one line, skirting at the wall | Plank 16 cm × 1.9 m, joint 3 mm, skirting 8 cm |
| Sofa | Single cushions with a gap, fuller in the middle | Gap 1.5 cm, `crown` 2 to 3.5 cm, `edge` 4.5 to 6 cm |
| Pillows | Leaning, turned, not two alike | 44 cm, turned by 17 to 20° |
| Shelf | Books in groups that differ, gaps, a few round things | 14 to 42 mm thick, 17 to 27 cm tall, 2 cm in and out |
| Table | Thin top, a stack that does not line up, bowl, cup | Top 3 cm, rim of a cup 3 mm |
| Wall | Picture with frame and mount, art of your own | Frame 2.5 cm |
| Lamp | Rose, cord, body | Cord 8 mm |

## Differences between equal pieces

Nothing real is equal twice. `pieces` and `surface` do this from a fixed seed, so every run gives the
same picture:

- lightness per plank or slab: 30 to 35% for wood, 15 to 20% for stone, 5% for plaster
- gloss as a range, following hands and feet: worn places are smoother
- turn and size of plants: any angle, 0.7 to 1.3 times the size
- where a row begins: `laid="planks"` for wood, `"bricks"` for a wall, `"grid"` for tiles and large slabs
- one or two mistakes that a person would leave, not twenty

**Wood has a direction.** The grain runs along the longest side of a board, never across it. The
example has three wood paints, for upright boards and for those along X and Y. A table top with the
paint of the upright slats looked like cork.

## Dirt and age

Dirt has a cause. Put it where water, feet, and hands go:

- a splash zone of 35 to 60 cm above the ground (`dirt=0.5` in `surface`)
- dark streaks below window sills and roof edges, brighter worn edges on steps
- dust on horizontal surfaces, none on vertical glass

Stop when it is noticed. A new building needs only the first line.

## In a browser: the last two centimetres

Light and colour maps of a whole house have pixels of 1 to 3 cm. From two metres away such a surface
looks like plastic, although the camera could show 2 mm. Larger maps do not solve this: ten times finer
means a hundred times the memory.

`grain(material, { vary, stretch })` in `web_kit.js` lays one small noise picture over the surface, in
metres and along the faces, down to 1 mm. `vary` and `stretch` are the values of `surface`, so wood
keeps its direction. The example writes them to `scene.json` for every paint. It costs two lookups for
each pixel and less than 0.1 MB of memory. With `gaps` it also puts shade between the blades of a lawn,
see [web-scene.md](web-scene.md).

**Relief needs the direction of the sun.** A light map holds light, but not where it came from. So a stone
with bumps of 1 mm looks like paper in the evening, just when the sun shows every bump. `grain` with
`relief: [size, depth]`, `sun`, and `shade` brings them back: what is brighter than the sky alone comes
from the sun, and two looks at the same noise picture tell how steep the surface is towards it. Size and
depth are `grain` and `bump` of `surface`. Nothing happens in the shade or in a room without sun, because
there nobody knows where the light came from.

How much the light differs on level paving with bumps of 8 mm that are 1.2 mm deep:

| One pixel covers | 1 mm | 2 mm | 4 mm | 8 mm | 16 mm |
| --- | --- | --- | --- | --- | --- |
| Sun at 45°, Blender | 9% | 8% | 6% | 3% | 1% |
| Sun at 45°, browser | 8% | 8% | 6% | 2% | 1% |
| Sun at 11°, Blender | 35% | 31% | 23% | 11% | 4% |
| Sun at 11°, browser | 34% | 35% | 25% | 11% | 5% |

So relief is worth its time near the camera and where the sun grazes a surface: level ground in the
evening, a wall at noon. From 16 mm per pixel on, nobody sees it. Where relief is on, the kit halves the
unevenness of the colour, because both together were 1.45 times too strong.

**Edges and joints carry the evening light.** The rounded edges of 3 to 6 mm in the first table are what one
sees of a slab from 5 m away: a bright line where they face the sun, a dark one where they look away. No
map holds them. `light_map(..., sun=direction)` and `drop_hidden` keep them, see details 13 and 14 in
[light-bake.md](light-bake.md). On the plank floor of the example the darkest hundredth of the pixels is now at
58 of 255, against 60 in the render. With the sides of the joints deleted it was at 43: black lines.

Compare the unevenness with the render before you trust your eye. At the size of one
pixel, the first version was more than three times as strong as in Blender. It looked "detailed" only
until both pictures lay side by side.

## Prove that it helped

Render the same view before and after, then let the tool say where and how much the picture changed:

```sh
python frames.py compare before.png after.png --difference what-changed.png
```

It prints the average difference from 0 to 255 and a table of areas, each with the change in
brightness. The picture is black where nothing changed. In the example, plain boxes and the finished
details under the same light differ by:

| View | All of the picture | The area that changed most |
| --- | --- | --- |
| Whole house | 4.1 | 14.9, edge stones and ladder of the pool |
| Pool | 11.6 | 37.1, the edge stones in front |
| Terrace | 4.9 | 10.7, the step with a shadow on it |
| Entrance | 6.6 | 14.1, the edge of the roof |
| Living room | 6.9 | 27.1, the picture on the wall; 26.0, the shelf with its books |

For comparison, in the view of the whole house glass and water changed 2.4, plants and things 16.6,
and surfaces 42.2, which includes the exposure: it is measured again once the lawn is dark. Such
numbers show where the effort is visible. Whether it looks better is a judgement by eye.

## Keep what you find

Detailing is never finished, and a finding without its number is lost. Keep one table in the Markdown
file of the scene, one line per attempt, also for those that failed:

| Part | View, mm per pixel | Technique | Value | Difference | Kept |
| --- | --- | --- | --- | --- | --- |
| Shelf | Room, 6.2 | Single books in groups, with gaps | 14 to 42 mm thick | 26.0 in its area | Yes |
| Cushions | Room, 6.2 | Bevel on a box | 45 mm | Creases at the corners | No, `cushion` instead |

What worked in two different scenes belongs in the tables of this guide.

## Common mistakes

| Mistake | Result | Instead |
| --- | --- | --- |
| Detail everywhere | Slow, restless, no main thing | Detail at the entrance and near the camera |
| Edges rounded by 2 cm | Looks like soap or a toy | 3 to 5 mm |
| Joints drawn in a texture | Flat as wallpaper under a low sun | Real joints near the camera |
| All planks end in one line | Printed floor | `laid="planks"` |
| Grain across the board | Cork or cardboard | One paint per direction |
| The same scratch on every plank | The copy is obvious | Differences per piece |
| One shape of leaf for every plant | A plastic hedge | A leaf picture per kind, each with its own green |
| Two materials that just meet | Looks like a carpet edge | An edge, a gap, or a shadow line |
| Dirt everywhere | Ruin | Only where it has a cause |

**Evidence.** Run for this guide: all sizes in the tables, on the example house in Blender; the
comparison of plain and detailed views; and grain, relief, edges, and joints in the browser beside the
render. General practice, not run here: streaks, screws, and worn edges.
