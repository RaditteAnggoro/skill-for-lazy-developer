# Failures of streets, vehicles, people, weather, and game assets

Same use as [failure-catalogue.md](failure-catalogue.md): find the symptom, test the first cause, change only
that. All of these happened in one project, a street in Jakarta built for pictures and for a riding game.
Move a row to the main catalogue when it happens in a second one. The fixes are described in the guides
`game-assets.md`, `vehicles-and-street.md`, `people-and-buildings.md`, and `weather-and-time.md` of
`realistic-3d-build`.

## Vehicles and paint

| Symptom | Probable cause | Fix | Confirm with |
| --- | --- | --- | --- |
| Good model looks cheap in the game | The export carried flat colours only | Bake relief, cavity shadow, and roughness from the dense model | Same view in Blender and in the engine |
| Body looks melted | Modelled from boxes and smoothed | Build the curved surface first, then cut and project the panels onto it | Reflection of straight lines |
| Panel gaps cannot be seen | The bevel filled the gap | Shrink each panel by half the gap plus the bevel, dark surface behind it | Close view, light from the side |
| Hood gap grows into a wedge | Gap measured on a flat map where the surface is nearly level | Shift the edge by the slope of the surface | Measure the gap at both ends |
| Highlight along a crease or arch lip is jagged | Mesh points do not follow the crease, or only on its inner side | Guide points on both sides of it | Wireframe over the highlight |
| The same, but only in the engine | Directions at the crease were averaged | Keep separate directions on both sides of creases above 12° | Show the normals as colours |
| Roof is wavy with black rings, hood shows corners | The near level came from the light model, which sags between its few points | Derive the near body from the dense model with a 0.6 mm limit | Distance between both models |
| Reflections on a door wobble although its shape is right | Directions came from single thin triangles of the dense model | Average over a radius as wide as its faces, then over 4 cm among faces within 8° | Black paint, camera moving past |
| Dents and scratches on paint, only in the engine | The baked relief carries what is left over, or the engine guessed other tangents | Flatten relief on paint; write MikkTSpace tangents into the file | Remove the normal map |
| Glass seems to be missing | Blending fades the reflection with the tint | Add the reflection in full, blend only what lies behind | Glass in front of a dark wall |
| Paint and glass look like plastic | The reflection map holds only an empty sky | Simple skyline in the reflection map, not in the visible sky | Mirror ball next to the vehicle |
| Letters or a chrome plate sink into the tank | Layers 0.6 mm apart on facets that bulge 0.5 mm | Space layers at least twice the bulge, simplify them with a quarter of that spacing | View along the surface |
| Dashed white and dark lines around panels and letters after repainting | The mask holds the share of paint and multiplies the stripe as well | Store the light that comes from the white paint: picture - m + m x paint | Paint it black, then white |
| Dust looks like mould | Its noise is coarse and strong | Finer and weaker noise; cavities and height decide the amount | Black paint, dust at 0.5 |
| Lamps are white blobs by day | The lamp material is white when off | Dark glass projector, only the thin running light glows | Same lamp lit and unlit, from one metre |
| Letters are mirrored | Axes were swapped instead of rotated | Turn the model with a rotation | Read the number plate |
| Drivers' heads stick out of the roof | People and vehicles were built apart | Measure headroom per seat and sitting height, then shrink and lower within small limits | A test over every seat |

## Baking and levels of detail

| Symptom | Probable cause | Fix | Confirm with |
| --- | --- | --- | --- |
| Mirror heads, rims, or one side of a truck bed are black | Those shells are built inside out | Point all faces outwards before the bake: closed shells by volume, open sheets by the nearest light face | Show back faces in red |
| Black saw teeth on doors | Faces were flipped one by one | Decide the direction per connected island | The same |
| Grey or black blotches on a roof | The light surface lies below the dense one, so the ray starts under the paint | Bake paint alone with a longer ray; fill misses with paint | Share of missed rays |
| Black dots in rows on a hood | The light surface lies deeper than the bake offset in the middle of each polygon | Start the rays further outside | The same |
| Large smooth body gets black streaks | The light version kept every third ring and shrank out of reach | Thin rings by allowed shape error; test the misses of cavity shadow on their own | Measure the diameter |
| Tarpaulin looks like a black chequerboard | Two sides of the sheet lie in the same place | Keep them a few millimetres apart | Hide one side |
| Fine scratches and blurry lettering | The layout tool cut the body wherever points were doubled for another direction | Weld points by position before the layout | Count the islands |
| Letters vanish in the middle of a large flat wall | Nearness was measured to corner points | Measure to the surface | Letters near a corner stay |
| Half of a stripe is torn off | Overlays were removed triangle by triangle | Decide each stripe as a whole, only when paint lies behind it | Show the removed faces |
| Far version shows random colours | It was simplified across the borders of the picture layout | Bake every level separately | Same picture on the near level |
| One car falls apart at 15 m, others are fine | A ratio-based simplifier spent the large panels first, because the wheels held half the triangles | Error-bounded simplifier, wheels handled apart | One sheet with every level of every model |
| Black triangles float above a motorcycle | Mirror stalks were spent first | One limit for every shell, never above the radius of a tube | The same sheet, seen from behind |
| Hollow grille and see-through wheel arches | One limit for every material; dark linings dropped | Limit per material, plus a dark block inside the body up to the window line | White ground behind the car |
| Headlamps turn orange, tail lamps go dark, only at the middle level | All glass was merged into one material that kept the colour of the first piece | Still one draw call, but store the colour of each lens in its points | Front and rear of one vehicle at every level |
| Lamps cannot be lit beyond the middle level, and are white by day | An opaque lens covers the lamp behind it | Make lens and lamp one material that can glow; keep brake brighter than tail lamp | The same view at night, lamps on |
| Black patches on fenders and hand guards, only at the middle level | The dark inner sheet lies 2 to 3 mm below the paint and was simplified on its own | Compare with the near level from both sides; push the dark triangles down or remove them where paint lies behind | Count dark hits where the near level shows paint |
| Black box behind a truck cab | That block was made as long as the vehicle | Keep it inside the cab | View from behind |
| Wheel wells have holes | Both sides of a double sheet shared their points | Give the second side its own points | Show back faces in red |
| Paint colour vanishes in the small copies | Mask stored as zero alpha | Store the mask from 0.5 to 1 | Open the smallest copy |
| Specks on plastic and paint in sunlight | A two-sided material shades itself | Let the back faces cast the shadow | Switch shadows off |

## Riders and people

| Symptom | Probable cause | Fix | Confirm with |
| --- | --- | --- | --- |
| Everyone is the same person in the same helmet | One face and one mould with new colours | Vary skull, skin, and mould separately; test neighbours | Ten riders side by side |
| Stand is down while riding | The stand is part of the body mesh | Separate node, switched with the parked state | Simulation of a whole signal cycle |
| Hands hover near the handlebar | One pose for every motorcycle | Solve the arms back from grip points stored per vehicle | Distance from palm to grip |
| Rider lies folded on the asphalt | The pose is applied only when the animation runs | Apply it in the step that seats the rider | First frame after loading |
| Raincoats in dry weather | Clothes were chosen once | Choose clothes from the weather setting | Same scene, dry and wet |
| People walk with their arms spread | Body and movement files start from different poses | Copy each bone's direction, not its difference from the starting pose | One clip on a plain figure |
| Dead eyes, plastic face | Eyeball and skin from one texture | Separate cornea, wet line, strand lashes, light under the skin, uneven shine | Portrait with one window |
| Hair is half black, half brown | Recolouring picked pixels by darkness | Pick by hue and by place on the head picture | The person from behind |
| Hair stands up, a scarf crosses the eyes | Strands follow the surface direction; cloth starts inside the head | Lay strands along the scalp; start the cloth outside and let it fall | Side view |

## Street, buildings, and weather

| Symptom | Probable cause | Fix | Confirm with |
| --- | --- | --- | --- |
| The building stands alone in an empty field | Work stopped at the plot line | Street, neighbours, traffic, and people before more façade detail | Hide the building |
| Skyline is blank up close | Boxes with a window picture | Rooms computed in the material, plus real fins, balconies, and roof equipment | Move the camera sideways |
| Windows at dusk are white rectangles | Room light at its real value against a dim sky | Hold it back until ceilings and blinds can be read | Share of burnt pixels |
| Rain cannot be seen although the numbers are right | A drop covers a pixel for 2 to 4 percent of the shutter time | Multiply the brightness and write the factor down; add wet ground, umbrellas, lamps | Dark background behind the rain |
| Splashes or streaks sit in the wrong place | The lens of the 2D step does not match the renderer's | Compare three known ground points with the depth picture | The same three points |
| A white patch lies alone on the wet road | Mirror streak of a hidden headlight, seen through the gap between two cars | Hide the lamp object from reflections; the lens still reflects | Switch that lamp off |
| Street lamps look switched off from the side | The light panel is flat and faces down | Shallow glowing lens below the housing | View from 50 m |
| The road turns pure white | Its material was deleted and rebuilt, so the mesh lost its slot | Rename the old material and move its users to the new one | List objects without a material |
| Sky is black after its file was edited | The `.hdr` written by OpenCV read as nearly zero in Blender | Save as EXR and read back its brightest value | That value |

## Web game

| Symptom | Probable cause | Fix | Confirm with |
| --- | --- | --- | --- |
| Red car turns white when you walk up to it | The near level arrived late and kept its own colour | Copy paint, age, lamps, steering, and stand from the levels already shown | A test that loads the near level last |
| The picture is pale although the scene is rich in Blender | AgX in three.js has no look | Add contrast inside its curve, before the output matrix | Grey steps in both |
| Shadows on the road are deep blue | The sky colour of the dome also lights the shadows | Fade it about 60 percent towards grey, in the reflection map only | A white ball in the shade |
| Leaves have white outlines | Alpha-to-coverage writes alpha below 1 and the page shines through | Black background behind the canvas | Make the page red |
| Leaves the size of plates | Leaf cards are larger than the photographed cluster and shade each other | At most 1.25 times the photographed size, more cards, no shadow received | One tree from 5 m |
| Coloured specks along strands or leaves | WebP replaced the colour under transparent pixels | Spread the colour past the edge and save with `exact` | Open the picture without alpha |
| The phone reloads the page | Texture memory | KTX2, smaller pictures, fewer different models near the camera | `glb_budget.py`, then the real phone |
| Colour or light jumps when something comes closer | A level of detail lost a coloured part or a lamp | Compare neighbouring levels at the distance where they change; repair the farther one | Flat light, four directions, day and night |
| Headlamps grow brighter with distance | Near, only the small bulb glows; far, the whole lens | Let the lens glow at every level while its lamp is on | Sum of the lamp light per level, before tone mapping |
| Trucks and old motorcycles have no light beam at night | The code looks for one lamp name, older lamps have another | List every lamp material as a fallback | Lamp positions of each vehicle |
| Shop window or car glass turns white | The full reflection is added after tone mapping, on a bright interior | Ordinary blending for shop glass; or tone-map once, at the end | The same view without the glass |
| Memory grows with every asset library | Each brings its own copy of the same materials | Merge copies by name and content after loading | Count materials before and after |

## Rendering

| Symptom | Probable cause | Fix | Confirm with |
| --- | --- | --- | --- |
| Out of memory after haze is added | Haze that glows makes every mesh count as a lamp | Switch off light sampling for those materials | Memory with and without haze |
| The render is killed at the very end | Cleaning noise needs memory on top of the scene | Save the noisy passes in strips, clean them in a separate process | Peak memory of both steps |
| The second camera of a batch is killed | The first picture's data is still in memory | One process per camera | The same |
| Smooth heads eat all memory | Subdivision with the limit surface option | Switch the option off | Memory per head |
