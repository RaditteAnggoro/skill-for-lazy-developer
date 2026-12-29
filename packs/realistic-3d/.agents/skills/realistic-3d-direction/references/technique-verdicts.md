# Technique verdicts per output

Take the column of the main output. **Use** is worth the work by default. **Limited** needs a
reason in the brief and a boundary, such as one surface or one shot. **Drop** costs more than it
gives, or works against realism. A dash means that the output gets the effect another way.

The subject behind these verdicts is architecture, interiors, products, and vehicles. A film or an
action game can reasonably choose differently.

**Where the verdicts come from.** The web column of the 24 techniques marked ● is the maintainer's
decision after building a house and a tower for the web in December 2026. All other cells are
engineering judgement written for this pack. None of them is a measured comparison.

| Technique | Photo | Video | Maquette | Web | Game | Reason or boundary |
| --- | --- | --- | --- | --- | --- | --- |
| **Form** | | | | | | |
| Grey render before any texture ● | Use | Use | Use | Use | Use | Shows form and light problems while they are cheap to fix |
| Form detail: thickness, bevels, joints ● | Use | Use | Use | Use | Limited | Only what the chosen views show; in a game only near the route |
| Real surface relief (displacement) | Limited | Limited | Limited | Drop | Drop | Close-ups only; a normal map is enough elsewhere |
| Several levels of detail | – | – | – | Limited | Use | Worth it only when the camera distance changes a lot |
| **Light** | | | | | | |
| One sky for background, reflections, and sun; golden hour ● | Use | Use | Drop | Use | Use | A maquette stands in a room: use studio lights |
| Path tracing | Use | Limited | Use | Drop | Drop | Minutes per video frame without a strong graphics card |
| Light baking ● | – | Limited | – | Use | Use | Video only when it is recorded from the web scene |
| Shadows computed live | – | – | – | Limited | Limited | One light, for objects that move |
| Rim light ● | Limited | Limited | Limited | Drop | Limited | Product on a dark background; outdoors it has no source |
| Light shafts ● | Limited | Limited | Drop | Drop | Drop | Needs dust or haze that the scene explains |
| Light through leaves and curtains ● | Use | Use | Drop | Limited | Limited | Only near the camera |
| Caustics ● | Limited | Limited | Drop | Limited | Limited | One pool or glass table, baked into a texture |
| Bloom ● | Limited | Limited | Drop | Limited | Limited | Only on visible light sources; never over the whole picture |
| **Glass and water** | | | | | | |
| Fresnel glass ● | Use | Use | Use | Use | Use | Reflects more at a flat angle, less when seen straight on |
| Something visible behind the glass | Use | Use | Limited | Use | Limited | Curtains, lamps, and different rooms; an empty window looks painted |
| Flat mirror reflection ● | – | – | – | Limited | Limited | One pool or lobby floor, because the scene is drawn again |
| Waves ● | Limited | Limited | Drop | Drop | Drop | A small ripple in the normal map is enough for a pool |
| Foam ● | Drop | Drop | Drop | Drop | Drop | Only for a scene about the sea |
| **Surfaces** | | | | | | |
| Photo textures at true size ● | Use | Use | Limited | Use | Use | A maquette looks better in plain card, wood, or plaster |
| Normal maps ● | Use | Use | Limited | Use | Use | Often half of the texture memory: make them smaller first |
| Varied roughness ● | Use | Use | Use | Use | Use | An even gloss is the quickest way to look like plastic |
| Dirt and wear near the ground and edges | Use | Use | Drop | Limited | Limited | Stains must follow water and hands |
| Textures compressed for the graphics card (KTX2) | – | – | – | Use | Use | Less memory than WebP; check fine normal maps for blocks |
| **Environment** | | | | | | |
| Instanced plants ● | Use | Use | Limited | Use | Use | Three or four variants with random turn and size |
| Thin fog and distance haze ● | Use | Use | Drop | Use | Use | Starts far away; the subject itself stays clear |
| Volumetric clouds ● | Drop | Drop | Drop | Drop | Drop | A photographed sky is better and nearly free |
| Real map and height data | Use | Use | Use | Use | Use | When the place is real; read the data license first |
| People and vehicles | Limited | Limited | Limited | Limited | Use | Far from the camera, with a recorded license |
| Particles: dust, leaves, rain ● | Drop | Drop | Drop | Drop | Limited | Only when they carry information for the player |
| **Camera and final colour** | | | | | | |
| Eye height and straight verticals | Use | Use | Drop | Use | – | A maquette is seen from above with a long lens |
| Depth of field ● | Limited | Limited | Use | Limited | Drop | Close details only; on a whole building it looks like a toy |
| Tone mapping and one colour curve ● | Use | Use | Use | Use | Use | The same curve in every output, applied once |
| Grain, vignette, lens distortion | Limited | Limited | Drop | Drop | Limited | Barely visible, or not at all |
| Motion blur ● | Drop | Limited | Drop | Drop | Drop | A short shutter in rendered video only |
| Skeletal animation ● | Drop | Limited | Drop | Drop | Limited | One main character, never a crowd |
| Camera shake | – | Drop | – | Drop | Drop | One calm move per shot at walking speed |

## When the budget is short

One trial switched single factors off in a tower scene and measured how much the picture changed,
on a scale from 0 to 255: facade detail and glass 50.2, light 36.1, texture 10.8 from close by and
8.6 from far away. The numbers say how much the picture changes, not how good it looks. They
support the order used in this pack: form, light, glass, surfaces, environment, camera. The scene
is not part of this repository, so the numbers cannot be repeated from here.
