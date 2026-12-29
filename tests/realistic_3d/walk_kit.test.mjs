// Walking, checked against numbers. tests/test_realistic_3d_kit.py runs it next to a copy of walk_kit.js.
import assert from 'node:assert/strict';
import test from 'node:test';
import { BoxGeometry, Group, Mesh } from 'three';
import { FEEL, Walker, playthrough, solid } from './walk_kit.mjs';

function box(low, high, turn = 0) {
  const mesh = new Mesh(new BoxGeometry(...high.map((value, axis) => value - low[axis])));
  mesh.position.set(...high.map((value, axis) => (value + low[axis]) / 2));
  mesh.rotation.x = turn;
  return mesh;
}

function world(...parts) {
  const group = new Group();
  group.add(...parts);
  return solid(group);
}

function go(walker, seconds, keys, fps = 60) {
  for (let frame = 0; frame < Math.round(seconds * fps); frame += 1) walker.move(1 / fps, keys);
  return walker;
}

const floor = box([-20, -1, -20], [20, 0, 20]);
const start = (place, heading = 0) => go(new Walker(place, [0, 0, 0], heading), 0.5, {}); // stands on the floor

test('walks at the speed in the table, at any frame rate', () => {
  const expected = 4 * FEEL.walk - FEEL.walk / FEEL.grip;
  for (const fps of [30, 60, 144]) {
    const far = -go(start(world(floor)), 4, { ahead: 1 }, fps).feet.z;
    assert.ok(Math.abs(far - expected) < 0.05, `${fps} pictures per second: ${far}, expected ${expected}`);
  }
});

test('walking diagonally is not faster', () => {
  const { speed } = go(start(world(floor)), 3, { ahead: 1, side: 1 });
  assert.ok(Math.hypot(speed.x, speed.z) < FEEL.walk + 0.01);
});

test('ahead follows the heading', () => {
  const { feet } = go(start(world(floor), Math.PI / 2), 2, { ahead: 1 });
  assert.ok(feet.x < -2.5 && Math.abs(feet.z) < 0.01, `${feet.toArray()}`);
});

test('jumps as high as the table says and lands', () => {
  const walker = start(world(floor));
  let top = 0;
  walker.move(1 / 60, { jump: true });
  for (let step = 0; step < 120; step += 1) {
    walker.move(1 / 120, {});
    top = Math.max(top, walker.feet.y);
  }
  assert.ok(Math.abs(top - FEEL.jump) < 0.03, `${top}`);
  assert.ok(walker.onFloor);
});

test('a wall stops the body and lets it slide along', () => {
  const { feet } = go(start(world(floor, box([-20, 0, -2.2], [20, 3, -2])), -Math.PI / 4), 4, { ahead: 1 });
  assert.ok(Math.abs(feet.z - (-2 + FEEL.wide)) < 0.03, `z ${feet.z}`);
  assert.ok(feet.x > 3, `x ${feet.x}`);
  assert.ok(Math.abs(feet.y) < 0.02, `y ${feet.y}`);
});

test('does not pass a thin wall while running', () => {
  const { feet } = go(start(world(floor, box([-5, 0, -3.02], [5, 3, -3]))), 5, { ahead: 1, run: true });
  assert.ok(feet.z > -2.8, `${feet.z}`);
});

test('steps over a ledge of 12 cm, not of 30 cm', () => {
  const meet = (high) => go(start(world(floor, box([-5, 0, -6], [5, high, -2]))), 3, { ahead: 1 }).feet;
  const low = meet(0.12), high = meet(0.3);
  assert.ok(Math.abs(low.y - 0.12) < 0.02 && low.z < -3, `${low.toArray()}`);
  assert.ok(high.z > -1.9, `${high.toArray()}`);
});

test('walks up and down a ramp without leaving the floor, and stands still on it', () => {
  const walker = start(world(floor, box([-3, -0.5, -9], [3, 0, -1], Math.PI / 6)));
  let air = 0;
  for (let frame = 0; frame < 540 && walker.feet.y < 1.2; frame += 1) {
    walker.move(1 / 60, { ahead: 1 });
    air += !walker.onFloor;
  }
  assert.ok(walker.feet.y >= 1.2, `reached ${walker.feet.y}`);
  assert.equal(air, 0, 'left the floor on the way up');
  go(walker, 0.6, {});
  const before = walker.feet;
  go(walker, 5, {});
  assert.ok(before.distanceTo(walker.feet) < 0.005, `slides ${before.distanceTo(walker.feet)}`);
  for (let frame = 0; frame < 180 && walker.feet.y > 0.05; frame += 1) {
    walker.move(1 / 60, { ahead: -1 });
    air += !walker.onFloor;
  }
  assert.equal(air, 0, 'left the floor on the way down');
});

test('whoever falls out starts again', () => {
  assert.ok(go(start(world(box([-2, -1, -2], [2, 0, 2]))), 6, { ahead: 1 }).falls >= 1);
});

const room = (door) => world(floor, box([-5, 0, -4.1], [-0.5, 3, -4]), box([0.5, 0, -4.1], [5, 3, -4]), ...(door ? [box([-0.5, 0, -4.1], [0.5, 2.1, -4])] : []));
const route = [[0, 0, -3], [0, 0, -5], [3, 0, -6]];

test('the player without hands finishes an open level', () => {
  const report = playthrough(new Walker(room(false), [0, 0, 0]), route);
  assert.deepEqual([report.ok, report.reached, report.of, report.falls], [true, 3, 3, 0], JSON.stringify(report));
});

test('and names the place where a closed door stops it', () => {
  const report = playthrough(new Walker(room(true), [0, 0, 0]), route);
  assert.deepEqual([report.ok, report.reached], [false, 1]);
  assert.ok(Math.abs(report.stuckAt[2] + 3.72) < 0.05, JSON.stringify(report));
});
