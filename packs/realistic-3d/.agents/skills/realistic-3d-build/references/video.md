# Video

A clip needs the scene of the photo, one calm camera move, and frames that are computed one by one.
Real-time screen recording drops frames and is not used here.

## Plan the shots

| Shot | Move | Seconds |
| --- | --- | --- |
| Whole subject | 2 to 4 m towards it, slightly to one side, eye height | 6 to 8 |
| Detail | 0.5 to 1 m along a wall, the light side in front | 3 to 5 |
| Room | Through a door, or sideways past a column | 5 to 7 |
| Object, maquette | One turn on a turntable | 8 to 12 |
| Grey to finished | Any of these, twice with the same path, then a wipe | 6 to 8 |

- One move per shot. Never pan, zoom, and rise together.
- Speed: up to 1 m/s outside, 0.5 m/s in a room. Three metres in eight seconds looks calm.
- Start and end slowly: `kit.ease(share)` does it. Only a turntable runs at constant speed.
- Something near the camera, such as a plant or a door frame, shows the depth of the move.
- A story is 1080×1920, 24 frames per second, 7 to 15 seconds. Keep titles out of the top 14% and the
  bottom 20%, where apps put their buttons.

## Two ways to make the frames

| | Blender | Browser |
| --- | --- | --- |
| Light, reflections, soft shadows | Exact | From the baked maps of [web-scene.md](web-scene.md) |
| Time for one frame, measured | 2.9 s at 216×384 and 24 samples | 0.19 s at 1080×1920 |
| Eight seconds in 1080×1920 | Hours, estimated | 36 s, measured |
| Use it for | Rooms, glass close up, the final film | Long moves, many versions, previews |

**Blender.** Give a path as a function of `share`, from 0 at the first frame to 1 at the last:

```python
def path(share):
    done = kit.ease(share)
    return (-8.4 + 2.4 * done, -13.4 + 1.8 * done, 1.6), (0.2 + 0.4 * done, 0, 2.7)  # eye, target

kit.clip("frames", path, seconds=8, fps=24, percent=50, samples=64)
```

`clip` adds motion blur of half a frame, as a film camera has. It skips frames that exist, so an
interrupted render continues. Delete the folder after changing the scene.

**Browser.** `record` draws a frame, sends it to `frames.py`, and waits until it is saved:

```sh
python frames.py serve page/ --frames shots/
```

```js
await example.clip({ seconds: 8, fps: 24 }); // in the console of example_page.html
```

Everything that moves must be computed from the time that `record` passes on. A clock such as
`performance.now()` makes leaves and water jump. Stop every other animation first: in the example a
half-finished move to another view once took the camera away after the first frame, and `check` found it.

## From frames to a clip

```sh
python frames.py encode shots/ shot1.mp4 --fps 24
python frames.py check shot1.mp4 --seconds 8 --size 1080x1920 --fps 24
```

`encode` writes H.264 with standard colours and refuses a folder with a missing frame. `check` finds
flashes, frozen frames, and jumps, and compares length, size, and speed. Check each shot before
joining them, because a cut counts as a jump.

**Grey to finished.** Render the same path twice, once in grey, and let the finished picture push in
from the left during the second second. Both stay in step:

```sh
ffmpeg -framerate 24 -i grey/%04d.png -framerate 24 -i finished/%04d.png -filter_complex \
  "[0]format=gbrp[a];[1]format=gbrp[b];[a][b]blend=all_expr='if(lt(X,W*clip(T-1,0,1)),B,A)',format=yuv420p" \
  -c:v libx264 -crf 16 -movflags +faststart reveal.mp4
```

The filter `xfade` is made for two different shots. It starts the second one late, so a shared camera
move would jump.

**Joining and sound.** Cut hard between shots of the same light. Fade only for a change of time. Add
music last, with a license in the asset register, and export a version that also works without sound.

## Look at it before publishing

1. Once at normal speed, once at quarter speed, once on a phone.
2. Railings, distant windows, leaves, and roof tiles: do they crawl? Then use more samples or remove
   detail below one pixel, see [detailing.md](detailing.md).
3. The edge of the ground and the back of the scene stay out of sight during the whole move.
4. The first frame works as a still, because feeds show it.
5. No frame looks like a photo of something that does not exist, without saying so.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Constant speed from the first frame | `ease` |
| 60 different noise patterns per second | Denoise, more samples, or browser frames |
| Exposure measured again for each frame | Measure once, then keep it |
| Fast turn in a room | Slower, or cut |
| Only the finished film is stored | Keep the frames until the film is accepted |

**Evidence.** Run for this guide: 36 frames with Blender, eight seconds in 1080×1920 with the browser, and
one turn of the maquette, all encoded and checked, and four clips broken on purpose (flash, frozen frame,
jump, missing frame) that were all found. The wipe ran with 72 frames. NOT RUN: a full film with Blender,
sound, and upload to an app.
