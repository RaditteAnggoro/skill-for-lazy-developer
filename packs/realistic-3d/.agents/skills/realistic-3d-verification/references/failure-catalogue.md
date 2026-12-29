# Failure catalogue

Find the symptom, test the first cause, and stop at the first layer that explains the picture. The
last column names the test that proves the cause: change only that, and render the same camera.
How to do each fix is in the guides of `realistic-3d-build`; faults of baked light have their own
table in its `light-bake.md`.

| Symptom | Probable cause | Fix | Confirm with |
| --- | --- | --- | --- |
| **Form** | | | |
| Looks like a drawing or a toy | Edges sharp as a razor, walls without thickness | Bevel visible edges; model real thickness | Grey render, close view |
| Objects seem to float | Small gap, or no contact shadow | Let objects touch or sink slightly; add contact shadow | Light from the side |
| Size is hard to judge | Nothing of known size | Door, chair, step, or person at true size | Measure a door: about 2 metres |
| Everything is too perfect | Exact repetition | Vary turn, spacing, and size by a few percent | View along the row |
| **Light** | | | |
| Flat, no depth | Light from everywhere, no main direction | One sun direction; shadow side clearly darker | Grey render |
| Sun and shadow disagree | Background picture and light come from different skies | One sky for background, reflection, and sun | Mirror ball next to the subject |
| Rooms are black at daytime | No bounced light | Bake or trace several bounces; open the exposure for interiors | Grey render of the room |
| Room is orange | Warm lamps, camera set to daylight | White balance of about 4,000 K in the exposure step | A white wall next to a lamp |
| Burnt white areas | Exposure or tone curve | Lower the exposure; use one tone curve that keeps highlights | Histogram |
| Curtains black at dusk, crowns black in front of the sun | The sheet lets no light through | `through=0.6` for cloth and 0.5 for leaves in `realism_kit.py` | Switch the lamp behind it on and off |
| **Glass and water** | | | |
| Windows look painted | Nothing behind them, nothing to reflect | Curtains, lamps, room depth; sky and neighbours to reflect | Move the camera sideways |
| Lamp is a flat white disc | Lamp is the only light in the room, so it is far too strong | Weak glowing body plus an invisible soft lamp | Hide the glowing body |
| Glass looks like plastic | Same reflection at every angle | Fresnel reflection; thin real thickness | View at a flat angle |
| Pool looks solid | No visible bottom | Bottom and tiles visible, small ripple in the normal map | View from above |
| Water looks like foil | Coloured, half transparent sheet | Clear sheet over coloured tiles, level 8 to 12 cm below the edge | Take the sheet away |
| **Surfaces** | | | |
| Bricks or planks look wrong | Texture has the wrong size | Set the true size in metres | Compare with a door |
| Wood looks like cork or cardboard | Grain runs across the board | Stretch the pattern along the longest side; one paint per direction | Turn the pattern by 90° |
| Floor looks printed | All boards end in one line, no open joints | Single boards, each row begins with another length | View along the floor |
| Pattern repeats visibly | One small texture on a large area | Larger texture, second texture mixed in, turned copies | View from far away |
| Everything looks like plastic | One gloss value | Roughness map; differences between used and unused areas | Light at a flat angle |
| Surface looks embossed | Normal map too strong or inverted | Lower the strength; check the direction of green | Light from one side |
| **Environment** | | | |
| Subject stands in nothing | No neighbours, no horizon | Real surroundings in simple form; haze in the distance | Hide the subject |
| Leaves look like a cartoon | A few large leaves per card | 60 or more leaves of about 6 cm on a card of 0.5 m | One tree close up |
| Crowns and shrubs are dark, with black leaves even in the sun | The bent normal lies behind the face of the card | Turn the card, as `tree` does | One leaf under an even sky: 1.0 from both sides |
| Trees look like solid balls | Leaves inside the crown, or a picture without gaps | Cards on the outer twigs only; sky visible through the crown | Tree in front of the sky |
| Lawn looks unmown, or like a carpet | Blades above 10 cm, or all of one height | 4 to 7 cm, three heights, uneven colour | A shoe next to it |
| Lawn is black when one looks towards the sun | The blades let no light through | `through=0.45`, and nearly twice the colour, because half of it goes to the other side | Turn the camera by 180° |
| Lawn looks bald from afar | Dark earth between too few tufts | Paint the ground in the colour of the blades | View from the main camera |
| Plants look copied | One model, one direction | Three variants, random turn and size | View from above |
| Nobody lives there | No everyday objects | A few ordinary things in believable places | Ask what happened here an hour ago |
| **Camera and final colour** | | | |
| House looks like a model | Shallow focus, or camera too high | Focus everywhere; eye height | Same view without blur |
| Building falls backwards | Camera tilted | Level camera, shifted lens | Vertical guide line |
| Clip flickers | Noise that changes per frame, or detail below one pixel | More samples; remove the detail | `frames.py check`, then slow motion |
| Camera jumps in a clip | Movement taken from a clock, a missing frame, or a wrong cut | Compute every position from the frame number | `frames.py check` |
| Photo and web look different | Different tone curves | One curve everywhere, applied once | Grey card in both |
| **Web and game** | | | |
| Black and white dots on thin parts | Light read just outside the face when edges are smoothed | `centroid` for the light, as in `web_kit.js` | Switch edge smoothing off |
| Trees darker than in the photo | Baked into the transparent corner of the card | Fill the cut-outs while baking, as `corner_light` does | Replace the leaf colour by grey |
| Foot of a trunk or half of a pot is black | Its corners lie in the ground or under a rim, and there are none in between | Take the light of the neighbours; a ring every 10 cm | Look at the light alone |
| Good from afar, plastic from close by | One pixel of the light and colour map covers 1 to 3 cm | A fine grain in metres on top, as `grain` in `web_kit.js` | Stand 2 m in front of a wall |
| Stone looks like paper in the evening sun | A light map does not know where the light came from | `relief`, `sun`, and `shade` in `grain` | The same stone from 2 m away in Blender |
| Joints of paving are black lines, and no edge catches the sun | The sides of the joints were deleted as hidden, and a rounded edge is smaller than a pixel of the light map | `drop_hidden` keeps the edges of open joints; `sun` in `light_map` gives them their share | One joint side by side with the render, enlarged eight times |
| Steel tubes look like grey plastic | Baked light without mirror image and without glint of the sun | Pass `sun` and `shade` to `cornerLit`; bake metal as paint, as the kit does | Turn the camera: the bright line has to move along the tube |
| Red and green bands on a dark ceiling | Light stored as a square root has too few steps in the dark | The logarithmic curve of `web_light`; quality 90 is then enough | The light map alone, made brighter |
| Pink and green patches on grey stone | WebP and JPEG keep colour at half the size and with large steps | Store the difference to green twice as large, as `web_light` does | Red ÷ green in the file and in the original |
| Pink and green spots on a rug under a warm lamp | Whatever is brighter than the sky counts as sun, and lamp light is brighter in red only | Compare brightness, not each colour, as `sunlight` in `web_kit.js` does | Switch `relief` off |
| Black metal or dull glaze in a room | It mirrors the garden | `mirrors` with a panorama taken in the room | The same handle in the render |
| Grass in the joints of a path is black in the evening | Its light was taken on the ground, in the shadow of the stone | Take it at the height of the blades: `above=0.04` in `light_map` | The same view with a high sun |
| Lawn is a painted board with single tufts | Ground without shade between the blades; tufts spent where nobody looks | `gaps` in `grain`; one lawn in squares that follows the camera | Hide the grass, then the ground |
| Blades come through stones | Tufts reach over the edge | Narrow tufts beside each rectangle in `avoid` | View along the edge |
| Mirrored edges in the water look like a saw | Mirror without edge smoothing | `samples: 4`, on a phone, too | A straight roof edge in the water |
| Room full of coloured blocks, or under a blue veil | It shares light map or haze with the garden | Its own map and exposure; no haze indoors | Look at the light alone |
| Player stops or falls at the same place | Gap or step in the obstacles | Simple boxes that overlap; a ramp for each stair | The bot reports `stuckAt` |
| Phone reloads or crashes | Texture memory | Smaller normal maps, KTX2, fewer maps | `glb_budget.py`, then the real phone |
| Stutters | Too many draw calls, or live reflection | Join meshes, instance copies, remove the reflection | `renderer.info.render.calls` |
| Slow first picture | Download, or decoding on the main thread | Smaller files; load the main view first | Network recording |
| Flickering surfaces | Two surfaces in the same place | Move one; raise the near distance of the camera | Move the camera slowly |

When a symptom is missing here, add it to the scene's Markdown file with cause, fix, and proof. Move
it into this table after it has happened in a second scene.
