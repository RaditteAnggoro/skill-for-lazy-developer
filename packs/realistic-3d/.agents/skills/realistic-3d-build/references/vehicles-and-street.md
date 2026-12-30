# Vehicles and street kit

A street is judged by its ordinary parts: which cars, how old, how dirty, and whether lamps, signs,
and kerbs match the country. Build them once as a kit and reuse them in every picture, clip, and game.

## Choose the mix before the models

- List what drives there today by class, not by brand: family van, hatchback, sedan, SUV, electric
  car, old van, pickup, taxi, city bus, coach, minibus with an open door, three-wheeler, scooter,
  underbone, classic, police, ambulance, fire engine, box truck, tipper, container.
- Give every class a year. Lamps, bumper colour, wheel size, window line, and mirrors date a car
  more than its outline does.
- Mix ages and states. A street of new, clean cars looks like a showroom.

## Body shape

Box modelling gave bodies that looked melted. This order gave believable ones:

1. Draw the side profile and the width along the length in metres. Round one into the other, so
   the shoulder of the car is a real curved surface.
2. Draw doors, glass, lamps, and bumpers as flat outlines with rounded corners.
3. Project the outlines onto the curved body. Every part then follows the body exactly.
4. Leave 4 to 6 mm between parts, roll the edges inwards, and put something dark behind the gap.
5. Add what sits behind the glass: seats, steering wheel, dashboard, driver.
6. Build a lamp from its parts: housing, reflector, light source, clear cover.

Keep one table of numbers per vehicle and one program that builds them all. A fix then reaches
twenty cars at once.

A smooth shell with cut-outs still has a face like an egg. Carve the shell before cutting it: a sloped
frame around the grille, a pocket for the fog lamp, a crease along the bumper, a raised lip around the
wheel arch, a sill. Eight to twenty-five millimetres are enough. Make the gap even on the surface; a
gap measured on a flat map grows wide where the surface lies nearly level. Headlamp projectors are
dark glass when they are off. In daylight only the thin running light glows.

## States instead of copies

Give materials switches and keep one mesh per vehicle:

| Switch | What it changes |
| --- | --- |
| age | dull clear coat, paler paint on top faces, yellow lamp covers, chalky plastic |
| dust, mud | dust on faces that look up and on the lower body, mud behind the wheels |
| rust | starts at panel edges and low on the body |
| wet | drops on faces that look up, runs on the sides, dark tyres, shiny plastic |
| lamps, brake, signal, siren, cabin, destination sign | light strength of the matching part |
| window film, plate number, paint | tint, picture offset, colour |

Test each switch alone at 0, 0.5, and 1 before combining them.

## What a rider does when

| State | Stand | Feet | Hands | Lamps |
| --- | --- | --- | --- | --- |
| Parked | down, bike leans, bar turned | no rider | none | off |
| Waiting at a red light | up | left foot on the road, sometimes both | on the grips | headlamp and brake |
| Creeping | up | down below 0.8 m/s, up above 1.4 m/s | on the grips | headlamp |
| Riding | up | both on the pegs | on the grips, elbows bent | headlamp, in daylight too where the law asks for it |

Two speeds for the foot keep it from flickering in a queue. Raincoats appear with rain and leave with
it; on a dry day riders wear jackets, hoodies, or shirts, and a few ride without a helmet. Put these
rules into a module without graphics and test them with a simulation, because a picture shows only one
moment.

## Street parts

Lamps (double arm, single arm, old sodium, cast iron, park, stadium, bollard), traffic signals with
countdown, pedestrian signals, warning flashers, zebra, raised crossing, footbridge with lift, signs,
direction boards, cones, concrete and water barriers, guard rail, steel bollards, camera pole, bus
stop, hydrant, control box, bins, police post, bench, speed bump, parking gate.

- Signals face the drivers who must obey them. Signs face traffic on their own side.
- Worn paint, patched asphalt, dirty kerbs, and a drain every 14 m or so carry the realism.
- Emergency colours differ by country. In Indonesia blue belongs to the police, red to ambulance and
  fire services, yellow to others (Law 22 of 2009, article 59).

## Brands, plates, and emblems

- Invent names, badges, and grilles. A real logo with one letter changed in the same colours is
  still recognisable, so it protects nobody.
- Give invented tenants, operators, and brands their own name, mark, and colour, and search the name
  before commercial use.
- Use plate numbers that are never issued, such as one with a leading zero.
- The red cross is a protected emblem in many countries. Use a green cross or the word itself.

## For games

Export with the material names kept (paint, lamp, brake, siren, plate, glass), so code can repaint
a car or switch a lamp. Make three levels of detail from the same mesh and check each at the
distance where it appears. Merge parts that share a material; twenty small parts cost twenty draw
calls. [game-assets.md](game-assets.md) has the baking steps, the error limits, and the measured sizes.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Twenty new white cars | Mixed classes, years, dust, and colours |
| Stand down while riding, both feet up at a red light | The table of what a rider does when, tested by a simulation |
| Raincoats on a dry evening | Clothes follow the weather setting |
| One pose for every motorcycle | Grip, seat, and peg points per model |
| A real badge with one letter changed | An invented name, mark, and colour |
| Checking vehicles from the front only | From behind as well: that is what a rider sees |

**Evidence.** Run for this guide: 45 vehicles with their states, 47 street parts, and one street with 72
vehicles rendered in Blender and with up to 40 in a browser. The riding rules ran for 1.1 million
simulated steps without a wrong pose, and six of seven faults planted on purpose were caught. NOT RUN: a search of the
invented brand names in a trademark database, and a count of the real traffic mix.
