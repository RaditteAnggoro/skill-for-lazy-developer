# Live property model

One page where a buyer plays the construction, lifts floors, follows a water pipe, moves the sun,
and cuts the building open. A public example from December 2026 showed two concept towers with six
tabs: Build, Layers, Floors, Services, Sunlight, and Section. Its makers did not publish their
workflow, so the methods below are general practice.

Use it when a project is sold before it exists, or when owner, contractor, and authority must look
at the same thing. A single house usually needs good pictures instead.

## Name the parts first

The panel is only as good as the names in the model. Give every part five values and store them in
the glTF `extras`:

```text
layer: structure | facade | interior | services | landscape | neighbour
tower, level, unit, room
system: cooling | fresh-air | cold-water | hot-water | drainage | fire | power | data | lift
start, finish: month numbers from the schedule
source: drawing number, or "illustrative"
```

Build the buttons from these values. A new floor or system then appears without new page code.

## The six views

| View | Visitor does | Needs | Built by |
| --- | --- | --- | --- |
| Build | drags through the months or presses play | a schedule per part | show a part from its start month, let it rise until its finish month, move the crane with the top floor |
| Layers | hides façade, interior, planting | the `layer` value | visibility per group |
| Floors | picks tower and level, lifts what is above, steps into a room | one group per level, elevations, room names | move upper groups up along one slider; one saved camera per room; a "back outside" button that never disappears |
| Services | isolates one system from plant room to home | engineer's routes, or a marked sketch | tubes along lines, one colour per system, the building as thin lines on a dark ground |
| Sunlight | moves the hour, picks 21 March, June, or December | coordinates, true north, neighbours' heights | sun position by formula, one lamp with shadows, lights in the windows after sunset |
| Section | slides a cut through the building | closed volumes | clipping plane plus a filled cut face |

Local additions worth more than a seventh effect: rain and flood level, traffic access and parking,
and the view from each floor.

## Keep it light

- Typical floors are one model repeated. Only the ground floor, amenity floor, and penthouse differ.
- Neighbours are plain blocks with the right height. They matter for shadow and view, not for detail.
- Load services and interiors when their tab opens.
- The sun view needs moving shadows, so it cannot use baked light. Switch to simple materials there
  and return to the baked look elsewhere.
- Put the whole state in the address, for example `#floors/a/17`, so an agent can send one view.

## Say what is real

Buyers rely on what they see. Write "illustrative programme" next to a schedule that is not
approved, and "schematic" next to pipes that do not come from the engineer. Areas, prices, and
availability come from the sales system with a date, never from the model.

## Order of work and checks

1. Names and data. 2. Floors and section. 3. Sunlight. 4. Build. 5. Services. 6. Guided tour.

- Every level's elevation equals the drawing.
- The first and last month equal the schedule, and nothing floats in between.
- The sun's height matches a published calculator within half a degree on the three dates.
- Every view opens from its own link, works with a keyboard, and has the same facts as text.
- Frame rate and download are measured on a real phone, one tab at a time.

Source of the example: <https://www.instagram.com/reel/DhSruQWgLiP/>. The Layers and Section tabs
were named in it but not visible.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Six tabs at once | Floors and section first; they answer most questions |
| Buttons typed by hand | Buttons made from the values in the model |
| Pipes that look exact but were invented | "Schematic" next to them, in the picture |
| Prices inside the model | Read from the sales system, with a date |
| Baked light under a moving sun | Simple materials in that tab |

**Evidence.** Run for this guide: nothing yet. NOT RUN: all six views. The list of views comes from one public
example, in which Layers and Section were named but not visible.
