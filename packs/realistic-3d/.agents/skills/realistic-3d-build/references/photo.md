# Photo

A rendered photo convinces when a photographer could have taken it: a real standing point, a real
lens, and light from one place. Build the scene with [realism-recipe.md](realism-recipe.md) first.

## Camera

| Picture | Stand | Lens | Notes |
| --- | --- | --- | --- |
| Whole house | 12 to 18 m away, eye height 1.6 m, 30 to 45° beside the front | 24 to 35 mm | Two sides visible; the path leads the eye to the door |
| Entrance, material | 4 to 7 m away | 30 to 60 mm | One material fills a third of the picture |
| Pool, pond | Eye 1.3 m high, 2 to 3 m from the edge | 28 to 35 mm | The far half of the water mirrors the house, the near half shows the bottom |
| Room | In a corner or doorway, 1.3 to 1.45 m high | 20 to 24 mm | Window at the side, not in the middle |
| Tower | 60 to 150 m away, or from a neighbouring roof | 28 to 50 mm | Show the ground floor or the skyline, rarely both |
| Object on a table | 0.6 to 1 m away, slightly above | 70 to 100 mm | See [other-subjects.md](other-subjects.md) |

- `camera(eye, target, lens, size)` stays level and shifts the lens. Walls stay vertical.
- The subject takes 50 to 70% of the width. Leave sky or floor where text will stand.
- No depth of field for buildings and rooms. At these distances a real lens shows everything sharp.
- Usual sizes: 1080×1350 for a feed, 1080×1920 for a story, 1920×1080 for a page. For paper, multiply
  the print width in centimetres by 118 for 300 dots per inch.

## Light

| Mood | Height of the sun | `expose(grey)` | What makes it work |
| --- | --- | --- | --- |
| Evening or morning, the default | 8 to 15° | 0.16 | Light rakes the front at 45 to 65° from straight on, so joints and overhangs throw shadows |
| Noon | 45 to 60° | 0.18 | Documentation only: short shadows, flat front |
| Dusk | −1 to −2° | 0.10 | Every lamp in the house is on, and curtains let it through; the sky is still brighter than the lawn |
| Room by day | 11° | 0.16 | `kelvin=4000`, or warm lamps colour everything orange |

`heading` turns the sun: 0 is +Y, 90 is +X. Turn it until the shadow of the overhang ends in the upper
third of the wall below. For a real place, compute the sun for its date, hour, and coordinates.

## From test to final

1. `python example_house.py photo test.png` renders 40% at 48 samples. Look at form, then at light.
2. Compare with a photograph of a similar building in similar light, side by side at the same size.
3. Final: `--percent 100 --samples 256`. Denoising is on. If a railing or the leaves look smeared,
   double the samples; more denoising does not bring back what it removed.
4. Save an unprocessed version with `picture("photo.exr")`, and the finished one as PNG or JPEG.

## Series

- **Grey to finished**, 4 to 7 pictures: `steps folder/`. The camera must be identical, to the pixel.
- **One house, six pictures**: whole, pool, terrace, entrance, room, dusk. Same curve, same kind of
  weather. `example_house.py` has a job for each of them.
- Show the best picture first, not the first one made.

## Check before showing it

| Check | How |
| --- | --- |
| Verticals | Put a straight guide line at a corner of the house |
| Highlights | White areas keep some structure; only lamps may be fully white |
| Horizon | It lies at the height of the eye: 1.6 m on every door in the picture |
| Shadows | One direction everywhere, also behind small things |
| Edges of the picture | No plant or pole cut in half by accident |
| Truth | Parts that do not exist are named in the caption |

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Very wide lens to "get everything in" | Step back; cut the wall behind the camera away if necessary |
| Camera at 3 m or higher without a reason | Eye height, or a clear view from above |
| Every window dark, or every lamp the same | Different curtains, one or two dark rooms |
| Saturated sky and lawn | Lower saturation of the material, not of the whole picture |
| Vignette, grain, and lens flare | Leave them out, or keep them below what one notices |

**Evidence.** Run for this guide on an Apple M1: whole house, pool, terrace, entrance, room, and dusk,
each in 33 to 40 seconds at 60% size and 64 samples; the six steps in 102 seconds; and the whole house
at full size and 256 samples in about five minutes. General practice: standing points for towers,
print sizes, and real sun positions.
