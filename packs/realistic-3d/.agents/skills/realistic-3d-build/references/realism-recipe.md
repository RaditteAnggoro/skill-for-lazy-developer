# The recipe behind every output

A photo, a video, a maquette, and a web scene of the same subject share these six layers. The
numbers are starting values that worked in the example house; the kit is `scripts/realism_kit.py`.

## Run it

| What you have | How to run a build script |
| --- | --- |
| Blender 5 | `blender --background --python example_house.py -- photo house.png` |
| Python 3.13, no Blender | `pip install bpy==5.3.1` (255 MB, GPL), then `python example_house.py photo house.png` |

Copy `realism_kit.py` next to your own script and call it `kit`. The first render on a new machine
can take minutes, because the graphics driver compiles its programs once.

## Six layers

| Layer | Technique | Starting values | In the kit |
| --- | --- | --- | --- |
| 1 Form | Closed volumes with real thickness; single planks and slabs with open joints; a rounded edge that catches a line of light | Edge 4 mm, joint 4 to 9 mm, height error under 1 mm, wall 15 to 30 cm | `box`, `pieces`, `around`, `turned`, `pipe`, `cushion` |
| 2 Light | One physical sky for sun, sky light, and reflections, low and from the side | Sun 8 to 15° high, 40 to 70° beside the viewing direction | `sky` |
| 3 Glass and water | One flat pane with something to see behind it and something to mirror in front; water as one flat sheet with long, weak ripples over coloured tiles; see [glass-and-water.md](glass-and-water.md) | IOR 1.5 and 1.333, slope of the ripples 0.012, water 11 cm below the edge | `glass`, `water`, `lamp` |
| 4 Surfaces | Colour, gloss, and height that vary; each piece a little different; grain along the board; cloth, leaves, and grass that let light through; dirt where water splashes | Gloss as a range such as 0.55 to 0.85, never one value; relief 0.3 to 1.2 mm; curtain `through=0.6` | `surface`, `photo_surface`, `foliage` |
| 5 Surroundings | Trees, shrubs, grass, ordinary things, something behind the subject | Three variants per plant, random turn, size 0.7 to 1.3 | `tree`, `tuft`, `scatter` |
| 6 Camera and colour | Level camera with shifted lens; exposure measured, not guessed; one colour curve | Eye height 1.6 m, 24 to 35 mm, average at 0.16 to 0.18, AgX Medium High Contrast | `camera`, `expose`, `picture` |

`python example_house.py steps folder/` renders the six pictures with one camera.

## Why these techniques work

- **A low sun from the side** gives every joint and every edge its own shadow. The same model under a
  noon sun looks flat. The measured sky is also blue in the shadows and warm in the sun, which no
  single lamp does.
- **Measured exposure.** `expose` renders a small picture, averages the light, and sets the exposure.
  Every view of a series then has the same brightness, and nobody has to guess a number.
- **One curve.** AgX keeps the colour of bright areas instead of cutting them to white. Write it down
  once and use it for photo, video, and web.
- **A level camera.** Tilting the camera makes a house fall backwards. `camera` stays level and shifts
  the lens, as an architecture photographer does.
- **Bounced light.** Six diffuse bounces fill a room from one window. With fewer, corners go black.
- **Light that goes through.** A curtain in front of a lit room glows, and so does a leaf in front of
  the sun. As solid sheets they are black, and that is the first thing one notices at dusk.

## Judge before going on

1. Render at 25% size and 48 samples after every layer. That took 9 to 11 seconds per picture on a
   laptop from 2020 with 8 GB of memory.
2. Put the new picture next to the previous one, and next to a photograph of a similar place.
3. The grey picture of layer 2 decides. If it does not look like a photo of a grey model, change form
   or light. No texture repairs it.
4. Render the final size only when nothing changes any more: 100% and 256 samples or more.

## Common mistakes

| Mistake | What it looks like | Instead |
| --- | --- | --- |
| Object scaled in edit steps, wrong unit | Light and texture sizes are off everywhere | Metres in the script; a door is about 2.1 m |
| A lamp added because a corner is dark | Two suns, two shadows | Raise the exposure, or let more sky in |
| Colours near pure white or black | Chalk and holes | White paint 0.7 to 0.8, black metal 0.03 to 0.04 |
| Strong relief to make it "visible" | Orange peel | Real depth in metres, light from the side |
| Look set in an image editor per picture | Series does not fit together | Set it in the scene, for all outputs |

**Evidence.** Run for this guide with Blender 5.3.1 on an Apple M1: all six layers, and two checks
with a known answer. An open white floor under an even sky of strength 1 received 0.9986. A pole of
1 m threw a shadow of 1.81 m with the sun at 30° in the haze of the sky, against 1.73 m for a point
sun. Not tested: other graphics cards, Windows, and Blender 4.
