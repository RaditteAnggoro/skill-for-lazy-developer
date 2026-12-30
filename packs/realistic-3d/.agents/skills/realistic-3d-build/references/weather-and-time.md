# Weather and time of day

One scene can serve every condition when light is set in real units and wetness is a switch that
the materials read. The rows below were rendered from the same street without changing the model.
Numbers marked *source* come from the links at the end; the rest were chosen inside those ranges.

## Work in real light units

1. Give every light its real strength: sky and sun in lux, street lamps and room lamps in lumen,
   screens and windows in candela per square metre.
2. Divide all of them by one number, the exposure of the picture (lux per scene unit).
3. Change only that number when the picture is too dark or too bright.

The balance between sky, sun, street lamps, and windows then stays right at noon and at night. A
lamp that is invisible at noon and blinding at dusk needs no separate setting.

| Condition | Sky, lux | Sun, lux | Sun height | Visibility | Rain, mm/h | Wet / puddles | Lamps |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Morning commute | 12,500 | 58,000 | 26° | 6.5 km | 0 | 0 / 0 | off |
| Hot noon | 19,000 | 98,000 | 72° | 11 km | 0 | 0 / 0 | off |
| Late afternoon | 4,600 | 38,000 | 10° | 5 km | 0 | 0 / 0 | off |
| Drizzle, day | 9,000 | none | - | 4 km | 1.5 | 0.8 / 0.4 | half |
| Heavy rain | 2,200 | none | - | 0.7 km | 60 | 1 / 0.8 | on |
| Thunderstorm | 260 | none | - | 0.5 km | 110 | 1 / 1 | on |
| After the rain | 9,500 | 42,000 | 21° | 26 km | 0 | 0.7 / 0.5 | off |
| Drizzle at dusk | 9 | none | below horizon | 3.6 km | 1.8 | 0.9 / 0.5 | on |
| Night | 0.35 | none | - | 6.5 km | 0 | 0 / 0 | on, 20 to 30 lux on the road |
| Before dawn | 0.4 | none | - | 0.9 km, low mist | 0 | 0.25 / 0.1 | on |

The sun height belongs to Jakarta in late December. Calculate it for the real place and date; the
shadow length follows from it.

## What each condition needs besides light

- **Morning commute:** sun from the side at head height, so faces, visors, and paint read clearly. It
  is the best hour to judge people. Towers easily block a sun this low: trace the ray back from the
  subject before choosing the hour.
- **Hot noon:** short hard shadows, pale sky near the horizon, shimmer above asphalt, and a mirror
  strip on the far road. People look for shade.
- **Late afternoon:** long shadows, warm light on one side only, warm haze towards the sun.
- **Drizzle:** drops near 1 mm, thin short streaks, rings in puddles that do not touch each other,
  umbrellas and raincoats, wipers, brake lights stretched on the road.
- **Heavy rain:** grey curtain that hides the third building, spray at tyre height, crowded rings,
  water along the kerb, few people.
- **Thunderstorm:** slanted streaks, leaning trees, lightning behind the buildings that also lights
  the clouds, empty pavement.
- **After the rain:** the clearest air of the day, wet road under a returning sun, drops still on
  paint and glass.
- **Night:** brown sky from the city, pools of light under lamps, dark gaps between them, fewer lit
  floors after office hours.
- **Before dawn:** deep blue, mist that stays low, a nearly empty road, wet from dew.

## Wet surfaces

Water does three things: it darkens porous material, it fills small bumps, and it adds a mirror on
top. Drive all materials with two scene values, wetness and puddle level:

- colour times 0.4 to 0.6 for asphalt, concrete, and cloth; 0.85 to 1 for paint, metal, and glass;
- roughness down to about 0.25 for wet asphalt and 0.02 for a puddle;
- normal strength falls to zero inside a puddle, then rings are added on top;
- puddles sit where the road is low: along the kerb, in wheel tracks, around drains;
- surfaces under a roof stay dry.

## Rain in the picture

Draw streaks after rendering, from the depth of every pixel, so a drop never appears in front of
something nearer than itself.

| Quantity | Rule |
| --- | --- |
| Number of drops by size | `N = 8000 · exp(−4.1 · R^−0.21 · D)` per m³ and mm, D in mm, R in mm/h *source* |
| Fall speed | `v = 9.65 − 10.3 · exp(−0.6 · D)` m/s: 1 mm falls at 4.0, 2 mm at 6.6, 5 mm at 9.1 *source* |
| Streak length | speed times shutter time: about 4 to 7 cm at 1/100 s |
| Slant | sideways wind divided by fall speed; small drops slant more |
| Light lost with distance | `0.16 · R^0.74` per km for light rain, `0.12 · R^0.81` above 10 mm/h; visibility is 3 divided by that *source* |
| Brightness | the average of the surroundings, brighter near lamps |

Correct rain is almost invisible: a drop covers a pixel for 2 to 4 percent of the shutter time.
Multiply the brightness and write the factor down as an artistic choice. The test used 6 to 7
for drizzle and about 2.5 for heavy rain.

Test the camera model of this step against the depth picture before trusting it. In the test the
splashes were missing because the lens was read against the height of the picture instead of its
width.

## Check

- Count the shadows: with a cloudy sky there is no sun shadow at all.
- Lamps, headlights, and windows are on when the sky is below about 100 lux.
- The road mirrors the lamps that are in the picture, in the right place.
- The far buildings fade in the order of their distance.

Sources: light levels, <https://en.wikipedia.org/wiki/Daylight>; fall speed (Atlas 1973),
<https://par.nsf.gov/servlets/purl/10413442>; drop sizes (Marshall and Palmer),
<https://arxiv.org/pdf/2502.16421>; rain and visibility (Shipley 1974 and newer measurements),
<https://scielo.org.mx/j/atm/a/PgTvDyPxczk3vbRSX37fkSq/?lang=en>; look of a drop,
<https://www.cs.columbia.edu/CAVE/publications/pdfs/Garg_TR04.pdf>.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Rain added to a dry scene | Wet ground, umbrellas, wipers, and lamps first; streaks last |
| A sun shadow under a rain cloud | No sun lamp when the table says none |
| Lamps tuned by eye for each picture | Real strengths and one exposure |
| Every surface equally shiny when wet | Porous material darkens, paint hardly changes, puddles only in low places |
| Night as a dark blue day | Pools of light with dark gaps between them |

**Evidence.** Run for this guide: the ten conditions of the table on one street in Blender. In a browser: a
dry morning and rain in the afternoon, with wet road and lamps that follow the hour; seven more settings
are prepared there but were not judged one by one. NOT RUN: comparison with a light meter on a real street.
