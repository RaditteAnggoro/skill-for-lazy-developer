# Maquette

A maquette shows an idea, not a place: few materials, soft light, and a clear cut. It can stay on the
screen or be printed. Both start from the same model; the print has stricter rules.

## On screen

| Step | Technique | Values in the example |
| --- | --- | --- |
| Cut | Take the building apart above the floor that matters; close every cut wall with a dark top, so that the plan can be read | `cut_above(items, 2.0, cap)`; 1.2 to 2.0 m above the floor |
| Remove | Glass, hanging lamps, plants, sky, and all that would stand beside the base, such as the pool | Only what explains the plan stays |
| Material | One light card for walls, one wood for floors, one dark for cuts | Card 0.82 / 0.80 / 0.76, gloss 0.9 |
| Base | A board with visible thickness, 1 to 1.5 m wider than the house on each side | 0.5 m thick at full size, which is 1 cm at 1:50 |
| Light | One large soft lamp from the side, one weak lamp opposite, seamless paper | `studio(centre, width)` |
| Camera | Long lens from above, not level | 85 mm, 35 to 40° down, `level=False` |
| Focus | Narrow, as with a small object | `f_stop = 8 ÷ scale`, so 0.16 at 1:50 |

The narrow focus is what makes the model look small. The same blur spoils a photo of a real house.

`python example_house.py maquette maquette.png` renders this picture and writes `maquette.stl`.

**Turntable.** `python example_house.py turntable frames/ --seconds 8` turns the model once, while
camera, lamps, and paper stand still, as on a real turntable. Constant speed, 8 to 12 seconds. The
clip can repeat without a jump. Join the frames with `frames.py`, see [video.md](video.md).

## Printed

`printed thickness in mm = real thickness in mm ÷ scale`

| Part | Real size | 1:50 | 1:100 | 1:200 |
| --- | --- | --- | --- | --- |
| Outer wall | 30 cm | 6.0 | 3.0 | 1.5 |
| Inner wall, plinth | 15 cm | 3.0 | 1.5 | 0.75 |
| Window frame | 5 cm | 1.0 | 0.5 | 0.25 |
| Railing bar | 1.2 cm | 0.24 | 0.12 | 0.06 |

1. Read the smallest wall and the smallest free-standing pin from the data sheet of the printer and
   its material. About 1 mm is a common starting value for plastic wire.
2. `print_report(items, scale, thinnest)` lists open meshes and parts that are too thin. In the
   example all 13 parts pass at 1:50. At 1:100 the five window frames are 0.5 mm and are refused.
3. Make thin parts thicker, or replace them: a railing becomes a closed panel, glass is left open.
   Do not scale the whole model for the sake of one bar.
4. Every volume is closed, and everything stands on something. Let parts overlap by 0.2 mm instead of
   only touching.
5. Print each floor separately, with pins or a rim, so that the inside can be cleaned and shown. Leave
   0.2 to 0.3 mm of play between parts that fit together.
6. `export_print(path, items, scale)` writes STL in millimetres. Check one length in the slicer.
7. In the slicer: size, walls, overhangs above 45°, support, time, material. Print one corner first.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Photo textures on the walls | Plain card or wood; the shape should speak |
| Hard sun | Large soft lamp |
| Cut at the ceiling, so nobody sees the rooms | Cut at 1.2 to 2.0 m |
| White cuts on white walls | Dark cap |
| Printing at 1:200 with the details of 1:50 | Draw less; combine small parts |

**Evidence.** Run for this guide: the screen maquette (11 seconds), the cut with closed tops, the
thickness report at 1:50 and 1:100, the STL file, and one turn on the turntable in low quality. NOT
RUN: a slicer and a printer.
