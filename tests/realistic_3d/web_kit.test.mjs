// The parts of web_kit.js that need no screen. tests/test_realistic_3d_kit.py runs it next to a copy.
// Importing it is a test of its own: it stops when the installed three.js has other shaders.
import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import * as kit from './web_kit.mjs';

const seen = (camera, spot) => {
  camera.updateMatrixWorld();
  return new THREE.Vector3(...spot).project(camera);
};

test('the shaders of three.js are changed once and in the right place', () => {
  const { lights_fragment_maps: light, color_fragment: colour, color_vertex: corner, fog_fragment: fog, uv_pars_fragment: uv } = THREE.ShaderChunk;
  const real = (stored) => `( ( exp( 6.908755 * ${stored} ) - 1.0 ) * 0.001 )`;
  assert.ok(light.includes(`${real('mix( lightMapTexel.ggg, lightMapTexel.rgb, 0.5 )')} * lightMapIntensity`), 'pictures hold the difference to green twice');
  // Light in corners is turned back in the corners: between dark and bright lies half of the light, not half of its logarithm
  assert.ok(corner.indexOf('vColor *= color;') < corner.indexOf(`vColor.rgb = ${real('vColor.rgb')};`));
  assert.ok(light.includes('vec3 lightMapIrradiance = vColor.rgb * CORNER_LIGHT * PI;') && colour.includes('diffuseColor.rgb *= vColor.rgb;'));
  assert.match(light, /#if ! defined\( USE_LIGHTMAP \) && ! defined\( CORNER_LIGHT \)\s+iblIrradiance \+= getIBLIrradiance/);
  assert.match(colour, /#elif ! defined\( CORNER_LIGHT \) && ! defined\( EDGES \)\s+diffuseColor \*= vColor;/, 'ordinary vertex colours still work');
  assert.match(fog, /- fogDensity \* vFogDepth/);
  assert.equal(uv.match(/centroid varying vec2 vLightMapUv/g).length, 1);
});

test('the camera shows the target in the middle and keeps verticals vertical', () => {
  for (const size of [[1080, 1350], [1920, 1080]]) {
    const camera = kit.photoCamera({ eye: [-7.2, 1.6, 12.6], target: [0.4, 3, 0], lens: 27, size });
    const middle = seen(camera, [0.4, 3, 0]), foot = seen(camera, [3, 0, 1]), head = seen(camera, [3, 6, 1]);
    assert.ok(Math.hypot(middle.x, middle.y) < 1e-6, `${size}: ${middle.toArray()}`);
    assert.ok(Math.abs(foot.x - head.x) < 1e-6);
  }
});

test('a view from above tilts instead of shifting, and keeps its target', () => {
  const camera = kit.photoCamera({ eye: [0, 1.6, 10], target: [0, 0, 0], lens: 28, size: [1080, 1350] });
  for (const height of [2, 4, 6, 9, 14, 30]) {
    kit.aim(camera, [0, height, 10], [0, 0, 0]);
    const middle = seen(camera, [0, 0, 0]), down = camera.getWorldDirection(new THREE.Vector3()).y;
    assert.ok(Math.hypot(middle.x, middle.y) < 1e-6, `${height} m: ${middle.toArray()}`);
    if (height === 2) assert.ok(Math.abs(down) < 1e-9, 'level up to 12 degrees');
    if (height >= 9) assert.ok(Math.abs(down + height / Math.hypot(height, 10)) < 1e-9, 'fully tilted from 35 degrees');
  }
});

test('the lens is that of Blender: 36 mm along the longer side', () => {
  const camera = kit.photoCamera({ eye: [0, 0, 0], target: [0, 0, -1], lens: 36, size: [1080, 1350] });
  assert.ok(Math.abs(seen(camera, [0, 0.5, -1]).y - 1) < 1e-6);
  assert.ok(Math.abs(seen(camera, [0.4, 0, -1]).x - 1) < 1e-6);
});

test('baked light is multiplied by pi, on a copy of the material', () => {
  const shared = new THREE.MeshStandardMaterial({ color: 0x336699 }), light = new THREE.Texture(), colours = new THREE.Texture();
  light.userData.scale = 6;
  const lit = kit.bake(shared, light, colours);
  assert.notEqual(lit, shared);
  assert.equal(shared.lightMap, null);
  assert.ok(Math.abs(lit.lightMapIntensity - 6 * Math.PI) < 1e-9);
  assert.equal(lit.map, colours);
  assert.equal(lit.color.getHex(), 0xffffff);
});

test('steel gets the glint of the sun back, paint does not', () => {
  const steel = new THREE.MeshStandardMaterial({ metalness: 1, roughness: 0.2 }), sun = [-0.8, 0.2, 0.56], shade = [0.1, 0.2, 0.3], shiny = kit.cornerLit(steel, 6, { sun, shade });
  assert.deepEqual(shiny.defines, { STANDARD: '', CORNER_LIGHT: '6.0000', SUN: 'vec3( -0.8000, 0.2000, 0.5600 )', SHADE: 'vec3( 0.1000, 0.2000, 0.3000 )' });
  assert.equal(kit.cornerLit(steel, 6).defines.SUN, undefined);
  assert.equal(kit.cornerLit(new THREE.MeshStandardMaterial({ roughness: 0.8 }), 6, { sun, shade }).defines.SUN, undefined);
  assert.equal(steel.defines.SUN, undefined, 'the material of the file stays as it was');
  // What the added lines rely on
  assert.match(THREE.ShaderChunk.lights_physical_pars_fragment, /vec3 BRDF_GGX\( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in PhysicalMaterial material \)/);
  assert.match(THREE.ShaderChunk.lights_fragment_begin, /vec3 geometryNormal = normal;/);
});

test('the light of the sky alone is known, and a lawn tells it from the sun', () => {
  const [width, height] = [64, 32], even = new Uint16Array(4 * width * height).fill(THREE.DataUtils.toHalfFloat(1)), zenith = even.slice();
  for (const value of kit.open(even, width, height)) assert.ok(Math.abs(value - 1) < 2e-3, `an even sky of 1 gives ${value}`);
  zenith.fill(0, 0, 4 * width * 24); // rows run from the ground up: only what stands higher than 45 degrees
  assert.ok(Math.abs(kit.open(zenith, width, height)[1] - 0.5) < 2e-3);
  const map = new THREE.Texture(), shade = [0.1, 0.2, 0.3], sun = [0, 0.2, 0.98];
  map.userData.scale = 6;
  const { uniforms, vertexShader } = kit.grass({ area: [0, 3, 0, 3], map, dense: 5, shade, sun }).children[0].material;
  assert.deepEqual([uniforms.shade.value.toArray(), uniforms.sun.value.toArray()], [shade, sun]);
  assert.match(vertexShader, /light = upright\( .* \* scale, shade, sun, at\.xz - cameraPosition\.xz \)/);
  const ground = kit.grain(new THREE.MeshStandardMaterial(), { gaps: 0.85, shade, sun }), wall = kit.grain(new THREE.MeshStandardMaterial(), { shade, sun });
  assert.equal(ground.defines.BLADES, 'vec3( 0.1000, 0.2000, 0.3000 )', 'far away, the ground stands for the blades');
  assert.equal(wall.defines.BLADES, undefined);
});

test('a lamp gives more red than the sky, but it is not the sun', () => {
  const { common, lights_fragment_maps: light } = THREE.ShaderChunk, map = Object.assign(new THREE.Texture(), { userData: { scale: 6 } });
  const [{ material: { vertexShader } }] = kit.grass({ area: [0, 3, 0, 3], map, dense: 5 }).children;
  for (const text of [common, vertexShader]) {
    assert.equal(text.match(/vec3 sunlight\( vec3 light, vec3 shade \) \{/g).length, 1);
    assert.match(text, /return more \* clamp\( dot\( light - shade, bright \) \/ max\( dot\( more, bright \), 0\.0001 \), 0\.0, 1\.0 \);/, 'brighter as a whole, not in one colour');
  }
  assert.equal(light.match(/sunlight\( lightMapIrradiance, /g).length, 2, 'relief and glint');
  assert.match(vertexShader, /vec3 sunny = sunlight\( light, shade \);/);
});

test('what shines in a room mirrors the room', () => {
  const around = Object.assign(new THREE.Texture(), { userData: { shade: [0.09, 0.06, 0.03] } }), steel = new THREE.MeshStandardMaterial({ metalness: 1, roughness: 0.2 }), leaf = new THREE.MeshBasicMaterial();
  const leg = kit.mirrors(kit.cornerLit(steel, 6), around);
  assert.deepEqual([leg.envMap, leg.defines.ROOM, leg.defines.CORNER_LIGHT, steel.envMap, steel.defines.ROOM], [around, '0.0600', '6.0000', null, undefined]);
  assert.match(THREE.ShaderChunk.lights_fragment_maps, /#ifdef ROOM\s+iblRadiance \*= max\( min\( lit \/ ROOM, 2\.0 \), metalnessFactor \);\s+#else/);
  for (const matte of [leaf, new THREE.MeshStandardMaterial({ roughness: 0.85 })]) assert.equal(kit.mirrors(matte, around).envMap, null);
});

test('grass stays out of the house, and no blade comes through the edge of a stone', () => {
  const map = new THREE.Texture();
  map.userData.scale = 6;
  const area = [-10, 10, -20, 0], house = [-5, 5, -8, 0], lawn = kit.grass({ area, avoid: [house], map, dense: 40, blades: 11, spread: 0.1 }), spot = new THREE.Vector3();
  let all = 0;
  for (const { geometry } of lawn.children) {
    const { position, root, tuft } = geometry.attributes;
    assert.equal(position.count, 33, 'one triangle for each blade');
    for (let index = 0; index < 33; index += 1) assert.ok(Math.hypot(root.getX(index), root.getY(index)) <= 0.1);
    for (let index = 0; index < tuft.count; index += 1) {
      const [x, y, reach] = [tuft.getX(index), -tuft.getY(index), tuft.getZ(index)], away = Math.max(house[0] - x, x - house[1], house[2] - y, y - house[3]);
      assert.ok(x >= area[0] && x <= area[1] && y >= area[2] && y <= area[3]);
      assert.ok(reach > 0 && reach <= 1 && reach * 0.1 * 1.3 <= away + 1e-5, `${away} m from the wall, but ${reach} wide`);
      assert.ok(geometry.boundingSphere.containsPoint(spot.set(x, 0, -y)), 'would vanish at the edge of the picture');
    }
    all += tuft.count;
  }
  assert.ok(Math.abs(all / (320 * 40) - 1) < 0.05, `${all} tufts on 320 square metres`);
});

test('grass is dense around the camera, wherever that is, and thins out with the distance', () => {
  const map = new THREE.Texture(), camera = new THREE.PerspectiveCamera(67.4, 1);  // a lens of 27 mm
  map.userData.scale = 6;
  const lawn = kit.grass({ area: [-12, 12, -12, 12], map, dense: 20 });
  for (const [x, z] of [[-10, 10], [10, -10], [0, 0]]) {
    camera.position.set(x, 1.6, z);
    camera.updateMatrixWorld();
    for (const patch of lawn.children) {
      patch.onBeforeRender(null, null, camera);
      const { center } = patch.geometry.boundingSphere, away = Math.hypot(center.x - x, center.z - z), share = patch.geometry.instanceCount / patch.geometry.attributes.tuft.count;
      if (away < 2) assert.equal(share, 1);
      if (away > 14) assert.ok(share < 0.2, `${share} of the tufts ${away} m away`);
    }
  }
  const planted = (fov, aspect = 1) => {
    const view = new THREE.PerspectiveCamera(fov, aspect);
    view.position.set(0, 1.6, 0);
    view.updateMatrixWorld();
    return lawn.children.reduce((sum, patch) => { patch.onBeforeRender(null, null, view); return sum + patch.geometry.instanceCount; }, 0);
  };
  assert.ok(planted(95) < 0.7 * planted(67.4), 'a wide view shows each blade smaller and more of the lawn');
  assert.equal(planted(2 * Math.atan(9 / 16) * 180 / Math.PI, 16 / 9), planted(90), 'the longer side of the picture counts');
});

test('leaves keep soft edges, thin parts read their corner colours', () => {
  const card = new THREE.MeshStandardMaterial({ map: new THREE.Texture(), alphaTest: 0.5 });
  const leaf = kit.leaves(card, 6), part = kit.cornerLit(new THREE.MeshStandardMaterial({ color: 0x808080 }), 6);
  assert.deepEqual([leaf.alphaToCoverage, leaf.vertexColors, leaf.side], [true, true, THREE.DoubleSide]);
  assert.ok(part.vertexColors && Math.abs(part.color.r / new THREE.Color(0x808080).r - 6) < 1e-6);
});

test('what shines mirrors its surroundings, the rest stays cheap', () => {
  const steel = new THREE.MeshStandardMaterial({ metalness: 1, roughness: 0.2 }), cup = new THREE.MeshStandardMaterial({ roughness: 0.2 }), wood = new THREE.MeshStandardMaterial({ roughness: 0.6 });
  for (const material of [steel, cup]) {
    const part = kit.cornerLit(material, 1.5);
    assert.ok(part.isMeshStandardMaterial && part !== material && part.vertexColors);
    assert.equal(part.defines.CORNER_LIGHT, '1.5000');
    assert.equal(material.defines.CORNER_LIGHT, undefined);
  }
  assert.ok(kit.cornerLit(wood, 6).isMeshBasicMaterial);
});

test('grain follows the plank and repeats without a seam', () => {
  for (const [name, material] of [['physical', new THREE.MeshStandardMaterial()], ['basic', new THREE.MeshBasicMaterial()]]) {
    const { vertexShader, fragmentShader } = THREE.ShaderLib[name], shader = { uniforms: {}, vertexShader, fragmentShader };
    kit.grain(material, { vary: 0.3, stretch: [0.04, 1, 0.5] }).onBeforeCompile(shader);
    assert.match(shader.vertexShader, /spot = \( modelMatrix/);
    assert.match(shader.fragmentShader, /#else\s+float uneven = stretch\.w;\s+#endif\s+diffuseColor\.rgb \*= 1\.0 \+ uneven/);
    const [x, y, z] = shader.uniforms.stretch.value.toArray();
    assert.deepEqual([x, y, z], [0.04, 0.5, 1], "Blender's Z is the Y of three.js");
    const { data, width } = shader.uniforms.dust.value.image, wide = 4, blocks = width / wide; // blocks, because single pixels differ anyway
    const block = (x, y) => { let sum = 0; for (let index = 0; index < wide * wide; index += 1) sum += data[(y * wide + Math.floor(index / wide)) * width + x * wide + (index % wide)]; return sum / wide / wide; };
    const step = (x) => { let sum = 0; for (let y = 0; y < blocks; y += 1) sum += Math.abs(block(x, y) - block((x + 1) % blocks, y)); return sum / blocks; };
    let inner = 0;
    for (let x = 0; x < blocks - 1; x += 1) inner += step(x) / (blocks - 1);
    assert.ok(Math.abs(data.reduce((sum, value) => sum + value, 0) / data.length - 127) < 4, 'as often lighter as darker');
    assert.ok(step(blocks - 1) < 1.3 * inner, `a seam would show on every wall: ${step(blocks - 1)} beside ${inner}`);
  }
});

test('the sun shows the relief of a stone as unevenly as in Blender', () => {
  const light = Object.assign(new THREE.Texture(), { userData: { scale: 6 } }), wall = () => kit.bake(new THREE.MeshStandardMaterial(), light);
  const stone = { relief: [0.008, 0.0012], sun: [0.7, 0.7, 0], shade: [0.1, 0.2, 0.3] }, material = kit.grain(wall(), stone), shader = { uniforms: {}, ...THREE.ShaderLib.physical };
  assert.equal(material.defines.RELIEF, 'vec3( 0.1000, 0.2000, 0.3000 )');
  for (const plain of [kit.grain(wall(), { ...stone, relief: [0.008, 0] }), kit.grain(wall(), { ...stone, sun: undefined }), kit.grain(wall(), { ...stone, gaps: 0.85 }), kit.grain(new THREE.MeshStandardMaterial(), stone)]) assert.equal(plain.defines.RELIEF, undefined);
  material.onBeforeCompile(shader);
  assert.match(shader.fragmentShader, /float bumps = 1\.0 - relief\.y/);
  assert.match(shader.fragmentShader, /#ifdef RELIEF\s+float uneven = 0\.5 \* stretch\.w;/, 'light and colour together are as uneven as the colour alone was');
  const [, steep] = shader.uniforms.relief.value.toArray(), { data, width } = shader.uniforms.dust.value.image;
  const at = (x, y) => data[(y % width) * width + (x % width)] / 255, look = (x, y) => { // as a graphics card does, between four pixels
    const [a, b] = [Math.floor(x), Math.floor(y)], [p, q] = [x - a, y - b];
    return (at(a, b) * (1 - p) + at(a + 1, b) * p) * (1 - q) + (at(a, b + 1) * (1 - p) + at(a + 1, b + 1) * p) * q;
  };
  let power = 0;
  for (let index = 0; index < 20000; index += 1) power += (steep * (look(index * 0.377 + 1.5, index * 0.0191) - look(index * 0.377 + 0.5, index * 0.0191))) ** 2 / 20000;
  assert.ok(Math.abs(Math.sqrt(power) - 0.08) < 0.008, `the light differs by ${Math.sqrt(power)}; in Blender by 0.080 when a pixel covers 2 mm`);
});

test('vertex colours of a surface with a light map are the sun on its edges, not a colour', () => {
  const light = Object.assign(new THREE.Texture(), { userData: { scale: 6 } }), file = new THREE.MeshStandardMaterial({ vertexColors: true });
  const edged = kit.grain(kit.bake(file, light), { relief: [0.008, 0], sun: [0.7, 0.7, 0], shade: [0.1, 0.2, 0.3] }), shader = { uniforms: {}, ...THREE.ShaderLib.physical };
  assert.deepEqual([edged.defines.EDGES, edged.defines.RELIEF, file.defines.EDGES], ['', 'vec3( 0.1000, 0.2000, 0.3000 )', undefined]);
  edged.onBeforeCompile(shader);
  assert.ok(Math.abs(32 / 255 * Number(shader.fragmentShader.match(/#ifdef EDGES\s+bumps = max\( bumps, 0\.0 \) \* vColor\.r \* (\S+);/)[1]) - 1) < 1e-6, '32 of 255 changes nothing');
  assert.match(THREE.ShaderChunk.color_pars_fragment, /varying vec4 vColor/, 'the added line reads its red part');
  assert.equal(kit.bake(new THREE.MeshStandardMaterial(), light).defines.EDGES, undefined);
});

test('water lies where its sheet lies and mirrors all but the grass', () => {
  const sheet = new THREE.Mesh(new THREE.PlaneGeometry(4, 2).rotateX(-Math.PI / 2)), grass = new THREE.Object3D(), gone = new THREE.Object3D(), holder = new THREE.Group();
  holder.position.set(-6, -0.075, 5);
  holder.scale.setScalar(1.5);
  holder.add(sheet);
  gone.visible = false;
  const pool = kit.water(sheet, { size: 64, samples: 0, hide: [grass, gone] }), box = new THREE.Box3().setFromObject(pool);
  for (const [corner, wanted] of [[box.min, [-9, -0.075, 3.5]], [box.max, [-3, -0.075, 6.5]]]) assert.ok(corner.distanceTo(new THREE.Vector3(...wanted)) < 1e-6, corner.toArray().join());
  assert.ok(new THREE.Vector3(0, 0, 1).transformDirection(pool.matrixWorld).y > 0.999999, 'the mirror looks up');
  const drawn = [], buffers = { depth: { setMask() {} } };
  const renderer = { xr: {}, shadowMap: {}, autoClear: true, state: { buffers, viewport() {} }, getRenderTarget: () => null, setRenderTarget() {}, clear() {}, render(_, from) { drawn.push([grass.visible, gone.visible, from.clone()]); } };
  const camera = kit.photoCamera({ eye: [-7, 1.6, 12], target: [-6, 1, 0], lens: 28, size: [1080, 1350] });
  camera.updateMatrixWorld();
  pool.onBeforeRender(renderer, new THREE.Scene(), camera);
  const [[grassSeen, goneSeen, below]] = drawn, spot = new THREE.Vector3(-6, 2.4, 1);
  assert.deepEqual([grassSeen, goneSeen, grass.visible, gone.visible], [false, false, true, false]);
  assert.ok(new THREE.Vector3().setFromMatrixPosition(below.matrixWorld).distanceTo(new THREE.Vector3(-7, -1.75, 12)) < 1e-6, 'the second camera is as far below the water as the first is above');
  const found = new THREE.Vector4(...spot.toArray(), 1).applyMatrix4(pool.material.uniforms.mirror.value), wanted = spot.clone().project(below);
  assert.ok(Math.hypot(found.x / found.w - (wanted.x + 1) / 2, found.y / found.w - (wanted.y + 1) / 2) < 1e-5, 'a thing is looked up where the second camera saw it');
});

test('download tells the true share and stops at a missing file', async (t) => {
  const files = { 'a.glb': [new Uint8Array(100), {}], 'b.webp': [new Uint8Array(300), {}], 'c.json': [new Uint8Array(600), { 'content-encoding': 'br', 'content-length': '90' }] };
  t.mock.method(globalThis, 'fetch', async (url) => {
    if (!files[url]) return new Response('', { status: 404 });
    const [bytes, more] = files[url], half = bytes.length / 2;
    const body = new ReadableStream({ async start(flow) { flow.enqueue(bytes.slice(0, half)); await new Promise((done) => setTimeout(done, 5)); flow.enqueue(bytes.slice(half)); flow.close(); } });
    return new Response(body, { headers: { 'content-length': bytes.length, 'content-type': 'image/webp', ...more } });
  });
  const told = [], places = await kit.download(Object.keys(files), (share) => told.push(share), { 'c.json': 600 });
  assert.ok(told.length > 1 && told.every((share, index) => share <= 1 && share >= (told[index - 1] ?? 0)), told.join());
  assert.deepEqual(told.filter((share) => share === 1).length, 1, `a file that the server compressed counts in full: ${told.join()}`);
  assert.equal(told.at(-1), 1);
  assert.ok(places.every((place) => place.startsWith('blob:')) && new Set(places).size === 3);
  places.forEach((place) => URL.revokeObjectURL(place));
  await assert.rejects(kit.download(['gone.glb']), /gone\.glb: 404/);
});

test('haze leaves about a third at its distance', () => {
  const scene = new THREE.Scene();
  kit.haze(scene, new THREE.Color(0.5, 0.6, 0.7), 1100);
  assert.ok(Math.abs(Math.exp(-scene.fog.density * 1100) - 1 / Math.E) < 1e-9);
});
