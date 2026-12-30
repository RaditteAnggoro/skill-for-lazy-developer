# Other subjects

The recipe stays the same: form, light, glass, surfaces, surroundings, camera. What changes is the
distance, and with it the light and the detail. Compute the pixel size of [detailing.md](detailing.md)
first.

| Subject | Light | Camera | What convinces |
| --- | --- | --- | --- |
| Product | Large soft lamp, dark or light paper | 70 to 100 mm, 0.6 to 1 m away | Rounded edges, gaps between parts, clean reflections |
| Room | Sky through the window, lamps on | 20 to 24 mm, 1.3 to 1.45 m high | Bounced light, cloth with folds, things that are used |
| Shop, office, restaurant | Lamps in their real grid, plus windows | 24 to 28 mm along the main axis | Different brightness per zone, repeated furniture turned by a few degrees |
| Vehicle | One long soft lamp above, or an evening sky | 50 to 85 mm, headlight height | One unbroken line of light along the body |
| Tower | Evening sun on one side | 28 to 50 mm, 60 to 150 m away | Glass that differs per floor, haze, real neighbours |
| Street, city | One sky, haze from 300 m on | 35 mm, or a clear view from above | Ground floors, trees, traffic signs; not more towers |

## Product

1. Build it in true size, down to the gaps: 0.2 to 0.5 mm between two parts, edges rounded by 0.5 to 2 mm,
   at large radii with 8 segments (`item.modifiers["edge"].segments = 8`).
2. `studio((0, 0, 0), 0.26)` for an object 21 cm wide: seamless paper, one soft lamp, one weak lamp.
3. `camera((0.34, -0.72, 0.30), (0, 0, 0.055), 85, size, level=False, f_stop=11)` and `expose(0.24)`.
4. Metal has no colour of its own; it shows the room. Move the lamp until its reflection follows the
   shape. For a dark object put a second narrow lamp behind it, so that its edge separates.
5. Relief of cloth, leather, and brushed metal has a grain below 1 mm: `grain=0.0009`.
6. Labels and logos: only with permission, and as sharp vector artwork.

## Room

- Close the room completely, also behind the camera. Light that escapes makes it grey.
- Every lamp is a glowing body plus an invisible soft lamp of the same colour. 90 to 130 W in Blender
  light a room of 9 by 6 m in the evening.
- `expose(0.16, kelvin=4000)`. Without it warm lamps colour the whole picture orange.
- Cloth decides: sofa edges rounded by 5 cm, curtains 4 to 6 cm deep, a blanket that is not straight.
- Five traces of life: a book, a cup, a pushed chair, a cable, a plant.

## Vehicle

- The surface must be smooth: look at the reflection of straight lines, not at the grey model.
- Lacquer has two layers: colour below, clear coat above (`Coat Weight` 1, `Coat Roughness` 0.03).
- Tyres are flattened by 1 to 2 cm at the ground, lamps have depth, windows show seats.
- Take a licensed model unless the vehicle itself is the product.
- For many vehicles, riders, or a whole street, read [vehicles-and-street.md](vehicles-and-street.md).

## Tower and city

- Model one floor with everything that catches light: mullions 5 to 8 cm deep, slab edges, blinds.
  Repeat it, and give each floor and room its own blinds, lamps, and curtains.
- The ground floor and the top are different from the rest. That is where people look.
- Glass reflects neighbours and sky. Place simple boxes of the true neighbours, from map data.
- Haze: at 1,100 m about a third of the contrast is left (`haze(scene, colour, 1100)` in the web).
- One light map for the whole tower is too coarse; see [light-bake.md](light-bake.md).
- Rooms behind the glass without extra triangles: [people-and-buildings.md](people-and-buildings.md).

## Anything else

1. Write down what the viewer sees at the chosen distance, in the order in which they notice it.
2. Find three photographs of the same kind of thing in the same light. Note the direction of light,
   the darkest and brightest area, and the smallest visible detail.
3. Build the first three things of the list and compare. Continue only with what is missing most.

**Evidence.** Run for this guide: a small speaker as a product (85 mm, f/11), a living room, and the
haze in the browser. From a separate trial by the author of the brief: a 24-storey tower for the web.
General practice, not run here: shops, vehicles, and streets.
