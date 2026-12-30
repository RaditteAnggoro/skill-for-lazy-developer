# Faces, people, and far buildings

## People at a distance

From 10 m, posture and clothes decide. Licensed characters are enough when five things are changed:

- **Pose:** combine clips. Legs from a walking clip and one arm from a clip that holds an umbrella
  give a person walking in the rain. Copy bone directions, not differences from the starting pose.
- **Skin and hair:** shift the skin to the range of the place and darken grey or blond hair where it
  would be rare.
- **Clothes:** recolour by region of the texture and keep the folds. A uniform needs the right
  colours, a vest, and a cap; leave out real badges.
- **Reason:** everyone goes somewhere, waits for something, or works. Three people under a bus
  shelter say more than ten on an empty pavement.
- **Difference:** two people next to each other must not share a face. Move the face bones a little,
  repaint the skin, and choose hair, beard, glasses, and headgear separately.

Riders need hands on the bars. Solve the arm as two segments between shoulder and grip, elbow
pointing down and out. The states of a rider are in [vehicles-and-street.md](vehicles-and-street.md).

To show a group, stand in front of it with a lens of 85 mm or longer, raise the camera to about 2.2 m,
and aim slightly down. Heads behind then appear between the heads in front. Pictures from behind hide
the two things people check first, faces and helmets.

## Faces up close

A scanned or sculpted head with one texture falls apart within two metres. These layers held up in a
portrait at 640 x 800, listed by how much they gave:

1. **Eyes:** a white with veins, a sunken iris, a separate clear cornea that bulges, a thin wet line
   on the lower lid, and shadow from the upper lid. One round window or lamp mirrored in it.
2. **Real strands** for lashes, brows, scalp, and the fine down on cheek and jaw.
3. **Light under the skin**, stronger in ears and nose, with a radius in millimetres.
4. **Pores and lines** as fine relief that changes by region: forehead, nose, cheek, lips.
5. **Uneven shine:** forehead and nose oily, cheeks duller, lips moist.
6. **Cloth by simulation** for collars and headscarves, with a seam and real thickness.

Light the face from one large window at 45 degrees and place it one stop brighter than the
background. A flat frontal light undoes the work.

Use heads made or scanned with consent. Do not rebuild a real person.

## Far buildings that are not blank

A box with a window picture reads as a box. Two things fix it cheaply:

- **Rooms computed inside the material.** The shader follows the view ray into an imaginary room
  behind each pane, so ceilings, lamps, blinds, and furniture shift correctly when the camera moves.
  No triangles are added. Vary per room, per floor, and per tenant block, because offices go dark by
  floor and not at random.
- **Real relief on the outside:** fins, balconies, air conditioners, slab edges, a crown, cooling
  towers, tanks, a crane. Relief gives the shadow line that a picture cannot.

Fourteen towers of 1,200 to 23,000 triangles filled a skyline in the test. At dusk, hold back the
windows: when a quarter of the picture is burnt white, lower the room light before the sky.

## A named building

1. Collect the facts with a source: height, floors, year, architects.
2. Study at least five photos: whole tower, corner at street level, entrance, terrace, night.
3. Note the rhythm in numbers: fins per floor, floors per band, height of the base, setbacks.
4. Model the base in detail and the shaft as repeated floors.
5. Replace tenant signs with invented ones and mark every size that was read from a photo as an
   estimate.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Two people with one face side by side | Separate skull, skin, hair, beard, glasses, and headgear |
| Everyone walks | Some wait, some work, some talk |
| More triangles for a face that looks dead | Eyes, strands, light under the skin |
| A real person rebuilt from photos | Heads made or scanned with consent |
| Lit windows spread at random | Whole floors and tenants go dark together |

**Evidence.** Run for this guide: 25 riders and 40 standing, walking, and seated people, a portrait at 640
by 800 pixels, 14 far towers, and one named tower of 40 floors rebuilt from published photos. Known limit: the
riders' faces in the game version look flat from less than one metre. NOT RUN: cloth or facial animation.
