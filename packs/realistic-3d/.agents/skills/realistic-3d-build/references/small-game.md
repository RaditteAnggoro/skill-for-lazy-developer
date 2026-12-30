# Small game

The scene of [web-scene.md](web-scene.md) becomes a game when a body can walk in it, something is to
be done, and a script proves that it can be finished. The kit is `scripts/walk_kit.js`; the button
**Walk** in `example_page.html` is the smallest complete game: find five lights in the garden.

## Order

1. **One sentence:** who does what, where, and how does it end? "Find five lights around the house."
2. **Grey blocks.** Build the place from boxes and play it. If it is no fun in grey, it stays no fun.
3. **Movement**, then the task, then the bot that plays it to the end.
4. **Only now** the finished surfaces and baked light over the same boxes.
5. **Sound and texts** last.

One street, one floor, or one garden. Finish it before adding a second.

## Bodies and obstacles

- Collide with simple closed boxes, never with the visible model. The example uses 11 boxes for a
  model of 231,000 triangles. `solid(group)` turns them into a search tree.
- Every stair gets a ramp. Steps of 17 cm in a stair shake the camera and stop the body.
- Walls are at least 10 cm thick and 20 cm higher than a jump. The floor is one large box.
- Put an invisible wall where the world ends, in a place where a visible one makes sense, too, and one
  around water, unless swimming is part of the game.
- The player is a capsule 1.75 m tall and 56 cm wide, with the eye at 1.65 m. A door needs 90 cm.

## Movement in one table

All numbers that change the feeling stand in `FEEL`, in metres and seconds:

| Number | Value | Higher means |
| --- | --- | --- |
| `walk`, `run` | 1.6, 4.2 m/s | Faster; a real walk is 1.4 |
| `grip` | 10 | Starts and stops harder; 4 feels like ice |
| `air` | 2 | More control during a jump |
| `gravity` | 18 m/s² | Heavier; 9.8 feels like the moon in a game |
| `jump` | 0.55 m | Higher; 0 switches it off |
| `look` | 0.0023 rad per pixel | Faster turning |

`Walker` always calculates in steps of 1/120 s. The speed is then the same on a slow phone and a fast
computer, and nobody falls through a floor after a pause.

```js
const walker = new Walker(solid(blocks), [-2, 0, 13]);  // where the player starts
const keys = controls(canvas, walker);                  // keyboard, mouse, and touch
renderer.setAnimationLoop((time) => { walker.move((time - last) / 1000, keys()); last = time; walker.see(camera); draw(); });
```

## Controls and comfort

- Keys by their place on the keyboard (`KeyW`, not "w"), plus arrows. A French keyboard works too.
- Phone: the left half of the screen walks, the right half looks. Buttons are at least 44 pixels.
- Losing the window stops the body. Escape gives the mouse back.
- No bobbing head and no forced camera moves; some players get sick. Field of view 60° on a wide
  screen and 75° on a tall one.
- Say in one line what to do and which keys to use. Text stays readable for eight seconds or more.
- Sound is off until the player asks for it. Browsers block it before the first click anyway.

## A bot that plays to the end

`playthrough` walks a route of points like a player and reports what happened. Run it after every
change, in the page or in Node:

```js
const result = playthrough(new Walker(world, start), route);
// { ok: true, reached: 9, of: 9, seconds: 43.7, falls: 0, stuckAt: null }
```

`stuckAt` names the place where it could not go on. In the example the bot found a mistake in its own
route, which led through the corner of the house. Add a second test that must fail: close the door,
and expect `ok: false`. A bot that always wins proves nothing.

It does not prove that the game is clear or fun. Let three people who have never seen it play, say
nothing, and note where they stop.

## Limits for a phone

| | Aim for |
| --- | --- |
| Pictures per second | 30 or more after five minutes, when the phone is warm |
| Download before the first step | 5 MB |
| Triangles, draw calls | 600,000 and 200; the example needs 330,000 and 141 in its phone version |
| Light | All baked; one soft spot under each moving figure |

Vehicles, riders, and props that keep their detail are described in [game-assets.md](game-assets.md), and
a finished library in [asset-library.md](asset-library.md). Figures that walk need a skeleton animation. Take a licensed character with a walk of its own, and
move it at the speed for which the walk was made, or its feet slide.

## When it grows

Use an engine such as Godot, Unity, or Unreal when you need several levels, many moving figures,
physics between things, saved progress, or a store release. The boxes, `FEEL`, the baked light, and
the GLB files move with you. Decide the age rating early if something violent happens.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Finished graphics before the first test | Grey blocks |
| Speed multiplied by the time of one picture only | Fixed small steps |
| Collision with the detailed model | Boxes |
| Numbers for speed and jump in five files | `FEEL` |
| Tested only with a keyboard | A real phone, held by someone else |

**Evidence.** Run for this guide: eleven tests of the body in Node (same speed at 30, 60, and 144
pictures per second, jump height, sliding along walls, thin walls, ledges of 12 and 30 cm, a ramp,
falling, an open and a closed door), and the bot in the browser: 9 of 9 points in 43.7 seconds
without a fall. NOT RUN: touch on a real phone, sound, animated figures, and a test with players.
