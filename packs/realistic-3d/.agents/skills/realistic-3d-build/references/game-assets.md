# Assets that stay detailed in a game

A clean model with flat colours looks cheap the moment a game shows it. The detail has to travel in
the pictures of the asset, not in its triangles. Read this before exporting vehicles, riders,
helmets, or props to a game or a web scene. If the project already has a finished library, start with
[asset-library.md](asset-library.md).

## How small teams make many models

Three published projects from 2026 describe the same route:

1. One concept picture per object on a plain background, from four sides.
2. A paid picture-to-3D service turns it into a dense mesh. One project reports 87 models for about
   70 dollars. This needs an account and spends money, so ask first.
3. Blender scripts fix scale and pivot, delete faces nobody can see, and lower the triangle count.
4. The dense mesh is baked onto the light one: relief, colour, cavity shadow, roughness, metal.
5. Anything that opens, turns, or is walked through is rebuilt from code.
6. Levels of detail, compressed textures, compressed geometry.

Step 4 is the one that makes the difference, whatever produced the dense mesh.

## The same result from numbers

Use this for things that move, must fit a rider, or exist in many versions.

1. **Study photographs of the class**, not of one product: wheelbase, seat height, fork angle, lamp
   position, panel lines. Write proportions down. Never copy one maker's design or badge.
2. **Describe the body with few control points** and mark the creases. Add guide points on both sides
   of every crease, or the highlight along it looks jagged.
3. **Fill in the small parts**: levers, cables, bolts, tyre tread, seat seams, radiator fins.
4. **Judge it on a street**, in a panorama with one sun, at eye height. A studio hides faults.
5. **Take the near level from the dense model** (see below): car bodies, motorcycles, helmets. For
   cabins, car wheels, drilled discs, cables, and every far level, **build a light version from the same
   numbers** with a lower density setting. Thin it out by the
   shape error you accept, 1 to 6 mm, never by keeping every third ring: that rule once shrank a
   7 m tank by 6 cm, and the bake missed a quarter of it.

## Baking checklist

| Do | Because |
| --- | --- |
| Point every face outwards first: closed shells by their volume, open sheets by the nearest face of the light model | Reversed faces bake relief and cavity shadow from the inside. Mirror heads, rims, and one side of a truck bed came out black |
| Keep the two sides of a sheet a few millimetres apart | Where they coincide the baker picks one at random, and a tarpaulin becomes a black chequerboard |
| Delete triangles that no ray can leave towards a possible camera | 8 to 24 percent of the light model disappeared without a visible change |
| Bake at twice the final size, then average down | A baker may store one point per pixel, so panel and sticker edges turn into saw teeth |
| Bake the middle and far levels from the finished near level | They look the same as when baked from the dense model, in a fraction of the time |
| Move wheels, handlebar, and stands far apart for colour and relief | Rays otherwise hit the neighbouring part |
| Put everything back for cavity shadow, and test its misses on their own | The shadow under the seat needs the seat. Its rays travel in another arrangement than the colour rays, and a miss that nobody checks stays black |
| Give each level of detail its own layout and pictures | One shared layout shows wrong colours after simplification |
| Rebuild tyres as clean rings, and far rims as two painted discs with dark gaps | A simplifier spends the smooth tyre first and leaves shards of spokes |
| Give each material its own error limit: body 4 to 5 mm, trim and grille 6 mm, rims 13 mm, cabin 4 cm for the middle level | One limit for all destroys the grille first, while lamp bowls and wheel nuts eat the budget |
| On motorcycles, thin every shell with one limit (8 mm middle, 17 mm far) that never exceeds the radius of a tube. Swap coil springs for their hull | A share of triangles per part erases mirror stalks first. Mirrors, levers, and boxes then hang in the air as black triangles |
| Put a dark block of about 80 triangles inside the body of the middle and far levels, up to the window line; in a truck only inside the cab | Wheel arches, grille, and panel gaps would show the street behind the car. Behind a cab the frame is open and the block itself would show |
| Bake paint separately, once per moving part, with rays that start 4 to 5 cm outside on a car and about 1 cm on a motorcycle, and fill misses with paint | A light surface is coarser and lies below the real one in tight curves; a short ray reads the rubber or lining under it |
| Delete stickers, colour bands, and badges, and let the bake print them on the paint | Overlays that thin cross the paint after simplification |
| Remove the cabin from the far level | Its glass is opaque there |
| Drop islands smaller than a few centimetres before the far levels | Spokes and bolts eat the budget and flicker |
| Store the paint mask in the colour picture's alpha, from 0.5 to 1 | Fully transparent pixels lose their colour when the picture is resized |
| Keep glass, lamps, and plate as separate named materials | Code switches them on and changes the number |
| Remove one of two-state parts from the far level | A stand that is both up and down, or two wiper positions, shows as a mistake |

Measured with Blender 5.3 on two CPU cores: a motorcycle went from 282,000 to 436,000 triangles down to
43,000 near, 13,000 middle, and 5,000 far; a car to 65,000, 14,000, and 5,400. All three levels together
took two to five minutes per vehicle. Rays that found no surface averaged 4 percent, mostly on hidden
undersides, and were filled from the paint next to them; far above that, look for holes first.

Before release, render one sheet with every level of every model, from the front and from behind. The
worst faults showed only in the middle level and only from the back, and a riding game looks at the back
of vehicles most of the time. Then put the near level beside its dense source, about 450 pixels each:
black specks, dead lamps, and lost lettering do not show on a sheet of small pictures.

## Compare the levels before a player does

A level of detail may lose shape, never colour or light. At the distance where two levels change places,
render both from the same camera and compare them. A person looking at a sheet of models misses this: in the
library this guide comes from, orange headlamps and a dark tail lamp had passed the eye.

1. **Flat light.** An even dome without a sun. Highlights move with every triangle and drown the real faults.
2. **Four directions, by day and with the lamps on.** The camera stands at the switching distance.
3. **Average first**, over about 5 x 5 pixels, so jagged edges do not count as colour.
4. **Three numbers.** The largest difference in hue (a and b of OKLab), limit 0.075. The share of the object
   whose lightness changed by more than 0.12, limit 16 percent. The total light of the lamps from the front
   and from behind, summed before tone mapping, limit a factor of 2.5.
5. **Look at everything above a limit**, both levels side by side. Some of it is harmless, such as another
   crown of a tree.

The project's `alat/banding-lod.mjs` does this in a browser without a screen. For a single asset, two
screenshots and `frames.py compare` are enough.

| What it found | Cause | Repair |
| --- | --- | --- |
| Headlamps orange, tail lamps dark in the middle level | All lenses merged under the first one's colour | Keep each lens colour in the vertices |
| Headlamps grow brighter with distance, up to 30 times | Near, only the bulb glowed; far, the whole lens | Let the lens glow at every level while its lamp is on |
| A striped awning turns red, a striped tarpaulin blue, slats become plaster | The maker's far level drops parts of another colour | Use the finest level that still fits the budget, then add the lost parts from the nearer one |
| Yellow stripe of a fire engine, reflectors of a truck gone | Plates as thin as paper sank behind the panel | Copy those triangles as plain colour, 5 to 10 mm outside the panel |
| Shop window glows white in the middle level | Glass renamed while merging, so it got the car-glass rule | Same material name and rule at every level |
| Tree crown changes its outline | Other leaf cards per level | Same cards at every level; only the trunk loses triangles |

## Painted bodies up close

Paint is a mirror, so a car shows faults that a wall hides. Look at every body in the target engine
from two metres, once in white and once in black. A Blender picture hides all of the following.

1. **Derive the near level from the dense model** with an error limit: 0.6 mm for car paint, 0.3 mm for
   motorcycle paint, 0.25 mm for helmet shells, 0.4 mm for glass, 1 mm for trim and lamps. The light car
   had 5,000 to 9,000 paint triangles and sagged up to 4 cm in the middle of a bus roof. A motorcycle
   stayed near 43,000 triangles this way, a car went from 47,000 to 65,000. Give a sheet that lies 0.6 mm
   above the paint a quarter of that distance as its limit, or the paint cuts through it.
2. **Weld points by position before the picture layout.** Points that differ only in direction count as
   borders, and the layout cuts a hood into thousands of ribbons whose seams look like scratches.
   Lay out areas of different sharpness as separate meshes.
3. **Copy surface directions from the dense model**, averaged over a radius as wide as its faces, then
   once more over 4 cm using only faces within 8 degrees. Reflections stop wobbling. Then join the
   corners that meet in a point only where they differ by less than 12 degrees. A joined crease fades
   over the width of the next triangle, and the highlight along it turns into a saw.
4. **Flatten the baked relief on car paint.** The directions already carry the curve, and what is left of
   the relief reads as dents. Keep relief on tyres, seats, cloth, and rough plastic.
5. **Write MikkTSpace tangents into the file.** The baker used them; an engine that guesses its own
   draws scratches along the triangles.
6. **Paint the walls of panel gaps dark** where two walls face each other within about 7 mm, and let the
   majority within 6 cm decide, so the line does not break up. No shadow map resolves such a gap.
7. **Separate the two sides of a double sheet** before simplifying, or a wheel well gets holes.
8. **Let glass keep its whole reflection.** Ordinary blending fades the reflection with the tint. Add the
   reflection in full and blend only what lies behind; raise the opacity at flat angles.
9. **Put a skyline into the reflection map only.** Paint and glass under an empty sky look like plastic.

People are built apart from vehicles, so measure both while packaging: headroom above each seat, and
sitting height. At run time shrink a person by at most 7 percent, lower them by at most 7 cm, and test
that no head passes the roof.

## One file, every colour and age

Bake the paint white and store in the mask how much of the pixel's light comes from it (m, linear, not
the share of its area). In the shader: colour = picture - m + m x paint colour. An edge pixel mixes white
paint with rubber, a stripe, or a letter, and this is exact for every mixture and in every smaller copy.
Multiplying by the mask instead draws dashed white and dark lines around each panel and letter. Where the
pixel is all paint, use picture x paint colour, or eight-bit steps show on black cars. Next to dark or
coloured parts m is simply the smallest of the three colour channels, so old pictures can be repaired
without baking again. Add four numbers per vehicle: paint colour,
age (paler and duller paint), dust (collects in cavities and low down, read from the cavity
picture), and wetness. One file then covers new, old, clean, dirty, and wet.

## Memory and loading

- A 2048-pixel picture stored as PNG, JPEG, or WebP is unpacked in graphics memory: about 22 MB with
  its smaller copies, however small the file was. GPU-compressed KTX2 stays at about a quarter. One
  scooter with rider and helmet went from 60 MB to 15 MB and looked the same; the download of all
  three levels grew from 3.2 MB to 5.7 MB. Use UASTC for relief, ETC1S for the rest, and keep palettes of a few pixels as PNG,
  because a 4 x 4 block mixes their colours.
- Show the middle and far levels first. Fetch the near level afterwards, one model at a time, only for
  what stands close to the camera, and never on the weakest devices.
- Release the near level once the thing is far away again, at a longer distance than the one that fetched
  it, and cap how many different models keep it. Memory follows the number of models, not of vehicles.
  Free a picture only after its last user has left.
- Share a picture that every vehicle carries, such as a number-plate atlas. Loaded once per model it cost
  7 MB each time.
- When the near level arrives late, copy paint, age, lamps, steering, and stand from the levels already
  shown. Test it: the usual fault is a red car that turns white when you walk up to it.
- Apply a pose in the same step that seats a rider, not at the first frame of the animation. Until then
  the skeleton stands in its starting pose, folded on the asphalt.
- Materials drawn from both sides shade themselves in brown specks. Let the back faces cast the shadow
  (`shadowSide = BackSide` in three.js).

## Trees

A scanned tree has 0.7 to 1.2 million triangles; the game version needs 3,000 to 6,000.

1. Photograph the four densest leaf clusters straight on, transparent and without light. Spread the leaf
   colour past the transparent edge, or the small copies get dark rims.
2. Group the leaves into 430 to 480 clusters and put two crossed cards on each. A card may be at most
   1.25 times as large as the photographed cluster; 240 larger cards gave leaves the size of plates.
3. Point the card normals outwards like a ball around the crown, and darken the inside with vertex colour.
4. Do not flip the light on the back of a card, and let some sun through from behind. Cards cast
   shadows but receive none: the straight shadow of one card on another reads as one giant leaf.
5. The far level is two crossed pictures of the whole tree: four triangles.

## Hair, leaves, and other cut-outs

- Spread the colour past the transparent edge before shrinking the picture, shrink colour and alpha
  separately, and save WebP with `exact`. Otherwise the encoder invents colours under the transparent
  pixels and they return as specks along every strand.
- Use a cut-out threshold with alpha-to-coverage instead of blending. Nothing has to be sorted, and
  multisampling softens the edge.
- Alpha-to-coverage writes alpha below 1 at those edges. On a web canvas the page behind it then shines
  through as a white outline: give the canvas a black background.
- Strands cast no shadow: the shadow map is too coarse for a scalp a few millimetres below.

## Nobody twice

Players notice twins before they notice triangles. Split a rider into parts chosen separately:
face, helmet, clothes, motorcycle.

- Change the bones of the face within a small range, then repaint skin, brows, moustache, age, and
  moles. A new texture on the same skull still reads as the same person.
- Give helmets different moulds, not only colours: open face, retro, full face, modular, off-road.
- Choose a helmet after looking at the riders nearby, and test that neighbours never match.

## Fit the rider to the machine

Export the grip, seat, and foot-peg points with each vehicle. Solve arms and legs back from those
points for every type of motorcycle. One pose for all types leaves hands in the air.
[vehicles-and-street.md](vehicles-and-street.md) has the table of what a rider does when.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Judging the model in a studio picture | The target engine, from two metres, in white and in black paint |
| Exporting flat colours and adding triangles | Bake the detail, then add triangles only where the outline shows it |
| One error limit for paint, grille, and tyres | One limit per material |
| New colours for the same helmet and face | Another mould, another skull |
| Loading the near level for everything | Middle and far first, near only for what stands close |
| Trusting the levels a maker supplies | Compare them like your own |
| Counting the download only | Texture memory, by number of models |

**Evidence.** Run for this guide with Blender 5.3.1 and three.js 0.188.0: 43 motorcycles, cars, buses, and
trucks and 21 helmets, all baked from dense models, each opened in a browser at three levels; 25 riders
with separate helmets on 7 types of motorcycle; three scanned trees. The level comparison ran on 45 vehicles
and 30 street assets, 240 changes: 62 were over a limit at first and 10 after the repairs, none of those
striking to the eye. Every bake reported the share of
rays that found no surface. KTX2 was run for a few assets, not for the whole library. NOT RUN: frame rate
on a real phone, WebGPU, Unity, Unreal, Godot, and the paid picture-to-3D service.
