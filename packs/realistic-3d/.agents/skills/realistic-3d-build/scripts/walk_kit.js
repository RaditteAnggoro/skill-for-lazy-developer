// Walking through a scene: a body that collides, controls for keyboard, mouse, and touch, and a
// player without hands that proves that a route can be finished. Works in a page and in Node.
import { Euler, Vector3 } from 'three';
import { Capsule } from 'three/addons/math/Capsule.js';
import { Octree } from 'three/addons/math/Octree.js';

/** Every number that changes how walking feels, in metres and seconds. Tune here and nowhere else. */
export const FEEL = {
  walk: 1.6, run: 4.2, // speed
  grip: 10, air: 2, // how fast the speed follows the keys on the floor and in the air
  gravity: 18, jump: 0.55, // `jump` is the height of a jump
  eye: 1.65, tall: 1.75, wide: 0.28, // the body; `wide` is its radius
  floor: 0.5, // flattest normal that is still floor: walks up 60 degrees and over a ledge of 14 cm
  look: 0.0023, tilt: 1.35, // radians per pixel, and the limit up and down
  below: -10, // whoever falls below this height starts again
};

const STEP = 1 / 120, SNAP = 0.04;

/** What the body bumps into: simple closed boxes, and a ramp for every stair. Not the detailed model. */
export function solid(object) {
  object.updateWorldMatrix(true, true);
  return new Octree().fromGraphNode(object);
}

/**
 * The body. Call `move(seconds, keys)` once per picture. It always computes in steps of 1/120 s, so
 * that a slow phone and a fast computer walk the same way. `keys` = { ahead, side, run, jump }.
 */
export class Walker {
  constructor(world, start, heading = 0, feel = FEEL) {
    Object.assign(this, { world, feel, heading, tilt: 0, onFloor: false, falls: 0, left: 0 });
    this.start = new Vector3(...start);
    this.speed = new Vector3();
    this.body = new Capsule(new Vector3(), new Vector3(), feel.wide);
    this.reset();
  }

  reset() {
    const { body, feel, start } = this;
    this.speed.set(0, 0, 0);
    body.start.copy(start).y += feel.wide;
    body.end.copy(start).y += feel.tall - feel.wide;
  }

  /** The point on the floor between the feet. */
  get feet() {
    const { x, y, z } = this.body.start;
    return new Vector3(x, y - this.feel.wide, z);
  }

  move(seconds, keys) {
    this.left = Math.min(this.left + seconds, 0.1); // after a pause: go on, do not catch up
    for (; this.left >= STEP; this.left -= STEP) this.tick(keys);
  }

  tick({ ahead = 0, side = 0, run = false, jump = false }) {
    const { feel, speed, body } = this, stood = this.onFloor;
    const pace = (run ? feel.run : feel.walk) / Math.max(1, Math.hypot(ahead, side));
    const sin = Math.sin(this.heading), cos = Math.cos(this.heading);
    const follow = 1 - Math.exp(-(stood ? feel.grip : feel.air) * STEP);
    speed.x += ((cos * side - sin * ahead) * pace - speed.x) * follow;
    speed.z += ((-sin * side - cos * ahead) * pace - speed.z) * follow;
    if (stood) speed.y = jump ? Math.sqrt(2 * feel.gravity * feel.jump) : 0;
    else speed.y -= feel.gravity * STEP;
    const snap = stood && !jump ? SNAP : 0; // stay on the floor on the way down a ramp
    body.translate(speed.clone().multiplyScalar(STEP).setY(speed.y * STEP - snap));
    this.onFloor = false;
    for (let round = 0; round < 4; round += 1) { // leaving one wall can mean entering another
      const hit = this.world.capsuleIntersect(body);
      if (!hit || hit.depth < 1e-6) break;
      if (hit.normal.y >= feel.floor) { // straight up, or the body would slide down every slope
        this.onFloor = speed.y <= 0;
        speed.y = Math.max(speed.y, 0);
        body.translate(new Vector3(0, hit.depth / hit.normal.y, 0));
      } else {
        speed.addScaledVector(hit.normal, -Math.min(0, hit.normal.dot(speed)));
        body.translate(hit.normal.multiplyScalar(hit.depth));
      }
    }
    if (snap && !this.onFloor) body.translate(new Vector3(0, snap, 0)); // walked over an edge
    if (this.feet.y < feel.below) {
      this.falls += 1;
      this.reset();
    }
  }

  /** Put a camera where the eyes are. */
  see(camera) {
    camera.position.copy(this.feet).y += this.feel.eye;
    camera.quaternion.setFromEuler(new Euler(this.tilt, this.heading, 0, 'YXZ'));
  }
}

/**
 * A player without hands: walks to the points of `route` one after another. Run it after every change
 * of the level. `ok` is false when it stops coming closer for `patience` seconds or falls out.
 */
export function playthrough(walker, route, { near = 0.3, patience = 3, run = false } = {}) {
  const keys = { ahead: 1, run }, report = { ok: true, reached: 0, of: route.length, seconds: 0, falls: 0, stuckAt: null };
  for (const point of route) {
    for (let best = Infinity, waited = 0; ;) {
      const x = point[0] - walker.feet.x, z = point[2] - walker.feet.z, far = Math.hypot(x, z);
      if (far < near && Math.abs(point[1] - walker.feet.y) < 0.5) break;
      waited = far < best - 0.02 ? 0 : waited + 1 / 60;
      best = Math.min(best, far);
      if (waited > patience || walker.falls) {
        const stuckAt = walker.feet.toArray().map((value) => Number(value.toFixed(2)));
        return { ...report, ok: false, falls: walker.falls, stuckAt, seconds: Number(report.seconds.toFixed(1)) };
      }
      walker.heading = Math.atan2(-x, -z);
      walker.move(1 / 60, keys);
      report.seconds += 1 / 60;
    }
    report.reached += 1;
  }
  return { ...report, seconds: Number(report.seconds.toFixed(1)) };
}

const KEYS = {
  KeyW: ['ahead', 1], ArrowUp: ['ahead', 1], KeyS: ['ahead', -1], ArrowDown: ['ahead', -1],
  KeyD: ['side', 1], ArrowRight: ['side', 1], KeyA: ['side', -1], ArrowLeft: ['side', -1],
  ShiftLeft: ['run', true], ShiftRight: ['run', true], Space: ['jump', true],
};

/**
 * Returns a function that gives the `keys` for `move`. Keys by their place on the keyboard, so that
 * WASD also works on AZERTY. Mouse: click to look around, Escape to stop. Touch: the left half walks,
 * the right half looks, a short tap on the right jumps. Set `on` of that function to false while the
 * picture is used for something else.
 */
export function controls(canvas, walker) {
  const held = new Set(), fingers = new Map();
  let tapped = 0;
  const read = () => {
    const keys = { ahead: 0, side: 0, run: false, jump: tapped > 0 };
    tapped = Math.max(0, tapped - 1);
    for (const code of held) {
      const [name, value] = KEYS[code];
      keys[name] = typeof value === 'number' ? Math.max(-1, Math.min(1, keys[name] + value)) : value;
    }
    for (const { walks, x, y, nowX, nowY } of fingers.values()) {
      if (!walks) continue;
      const far = Math.hypot(nowX - x, nowY - y) || 1, much = Math.min(1, far / 60) / far;
      Object.assign(keys, { side: (nowX - x) * much, ahead: (y - nowY) * much, run: far > 110 });
    }
    return keys;
  };
  read.on = true;
  const look = (x, y) => {
    const { look: much, tilt } = walker.feel;
    walker.heading -= x * much;
    walker.tilt = Math.max(-tilt, Math.min(tilt, walker.tilt - y * much));
  };
  canvas.style.touchAction = 'none';
  addEventListener('keydown', (event) => {
    if (!read.on || !KEYS[event.code] || event.target.closest?.('input, textarea, select, button')) return;
    held.add(event.code);
    event.preventDefault();
  });
  addEventListener('keyup', (event) => held.delete(event.code));
  addEventListener('blur', () => { held.clear(); fingers.clear(); }); // or the body keeps walking
  canvas.addEventListener('pointerdown', (event) => {
    if (!read.on || document.pointerLockElement) return;
    canvas.setPointerCapture(event.pointerId);
    const touch = event.pointerType === 'touch', { clientX: x, clientY: y, timeStamp: time } = event;
    fingers.set(event.pointerId, { x, y, nowX: x, nowY: y, time, touch, walks: touch && x < innerWidth / 2 });
    if (!touch) canvas.requestPointerLock?.()?.catch?.(() => {}); // refused: dragging still works
  });
  canvas.addEventListener('pointermove', (event) => {
    const finger = fingers.get(event.pointerId);
    if (document.pointerLockElement === canvas) look(event.movementX, event.movementY);
    else if (finger) {
      if (!finger.walks) look((event.clientX - finger.nowX) * 2, (event.clientY - finger.nowY) * 2);
      Object.assign(finger, { nowX: event.clientX, nowY: event.clientY });
    }
  });
  for (const end of ['pointerup', 'pointercancel']) {
    canvas.addEventListener(end, (event) => {
      const finger = fingers.get(event.pointerId);
      if (finger?.touch && !finger.walks && event.timeStamp - finger.time < 200 && Math.hypot(finger.nowX - finger.x, finger.nowY - finger.y) < 10) tapped = 2;
      fingers.delete(event.pointerId);
    });
  }
  return read;
}
