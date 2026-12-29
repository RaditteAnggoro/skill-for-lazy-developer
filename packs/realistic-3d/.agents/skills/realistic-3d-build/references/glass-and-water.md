# Glass and water

Both show two pictures at once: what they mirror, and what lies behind. How much of each depends only
on the angle at which you look. Get that share right, give both pictures something to show, and the
material is believable without any texture.

| You look | Water mirrors | A window pane mirrors |
| --- | --- | --- |
| Straight at it | 2% | 8% |
| 45° to the side | 3% | 10% |
| 60° | 6% | 16% |
| 70° | 13% | 29% |
| 80°, almost along it | 35% | 56% |
| 85° | 58% | 76% |

So a visitor who stands at a pool sees the tiles near their feet and the house in the far half. A pool
that is equally blue or equally shiny everywhere looks painted.

## Glass

1. **One flat sheet** per pane with `glass()`, not a box. Two faces with air between them mirror
   twice and darken the room.
2. **Set it back** 5 to 10 cm behind the front of the frame, so that the frame throws a shadow on it.
3. **Something behind it.** A floor, a wall, a lamp that is on, curtains with folds of 4 to 6 cm, one of
   them not fully open. Rooms that are not needed can be simple, but not empty.
4. **Something in front of it.** The pane mirrors what stands behind the camera. A plain sky gives a
   grey sheet; trees and a horizon give a window.
5. **No tint** beyond 0.93 / 0.97 / 0.95, unless the real building has one.

## Water

The values of the pool in the example:

| Part | How | Value |
| --- | --- | --- |
| Hole in the lawn | `around(name, low, high, hole)`: four closed boxes instead of a cut | 20 cm larger than the basin |
| Basin | Closed shell, then single tiles from `pieces` | Tile 30 cm, joint 4 mm |
| Depth | Build three quarters of it: the sheet does not bend light, and real water looks that much shallower | 1.1 m stands for 1.5 m |
| Colour | Paint it into the tiles; the sheet itself is clear | 0.30 / 0.55 / 0.54 |
| Edge | Single stones that stand out over the tiles | 35 cm wide, 70 cm long, joint 6 mm, 2 cm over the edge |
| Water level | Below the stones, so that a dry strip of tiles stays visible | 11 cm below their top |
| Surface | One flat sheet with `water(slope=0.012)` | 0.012 without wind, 0.05 in a light breeze |
| Something that goes through it | Ladder, steps, a leaf | Tube 38 mm, bends of 12 cm |

- The ripples are four long waves in the direction of the surface, not in its shape. They bend the
  mirrored roof edge into soft curves. Stronger ripples than 0.02 on a small pool look like a storm.
- The waves move with the frames of a clip, at the speed that real waves of their length have.
- A lake or the sea needs waves in the shape as well, and foam. That is a different job.

`python example_house.py pool pool.png` renders it.

## In the browser

| | Call | What it costs |
| --- | --- | --- |
| Panes | `glass(around, probe, room)` | One lookup in a panorama; nothing is drawn twice |
| Water | `water(sheet, { size: 1024, hide: [lawn] })` | The scene is drawn a second time |

- `sheet` is the flat object from the GLB file. Hide it, and add what `water` returns.
- One mirror per scene, at most. On a phone use `size: 512`, but keep the 4 `samples` for each pixel:
  without them the edge of a mirrored roof looks like a saw.
- `hide` keeps grass and the things inside rooms out of the second drawing. In the view of the whole
  house this saves 151,000 triangles and 77 draw calls, and nobody misses them.
- Ripples and mirrored share are the same formulas as in Blender, so the photo and the page match. Set
  `material.uniforms.time` in seconds to let the water move, and leave it alone in a still view.
- The mirror also shows panes, lamps, and sky, because it is a real second picture.

For a polished floor use the same function with `slope: 0`; for wet stone and lacquer the panorama
with a low gloss value is enough.

## Check

| What | Known answer |
| --- | --- |
| Black floor under water, even white sky, seen from above | 0.0204 of the sky; at 45° 0.0279; at 70° 0.1335 |
| The house in the water | Stands on its head, the same size, corners below corners |
| Ladder or post | Goes on below the surface without a jump |
| Pane at night, lamps on | The room is clear; by day the sky wins |

## Common mistakes

| Mistake | What it looks like | Instead |
| --- | --- | --- |
| Blue, half transparent material | Plastic foil | Clear sheet, coloured tiles |
| A cube of glass for the water | Dark basin, long render | One sheet, basin at three quarters of its depth |
| Ripples from a noise picture | Hammered metal | Few long waves |
| Water level at the top of the stones | A sheet of glass on the lawn | 8 to 12 cm lower |
| Same mirror share everywhere | Chrome or paint | Share by angle; the kit does it |
| Mirror of three.js without changes | A bathroom mirror in the garden | `water` in the kit |

**Evidence.** Run for this guide with Blender 5.3.1 and three.js 0.187.0: the mirrored share against
the formula at three angles in Blender (0.0204, 0.0279, and 0.1336 against 0.0204, 0.0279, and 0.1335),
the clock of the waves, and the pool in both programs, which differ by 9 of 255 on average in the
area of the water. NOT RUN: a polished floor, a lake, and any phone.
