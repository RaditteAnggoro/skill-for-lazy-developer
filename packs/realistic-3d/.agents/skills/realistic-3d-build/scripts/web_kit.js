// Building blocks for a web scene whose light was computed in Blender with realism_kit.py.
// Copy into your project next to three.js. Run with three.js 0.187 and its WebGLRenderer.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { Reflector } from 'three/addons/objects/Reflector.js';

// Light is stored as log( 1 + 1000 light / scale ) / log( 1001 ), and in a picture the difference to green twice
// as large, see `web_light` in realism_kit.py.
const STEEP = 6.908755;
const unpacked = (stored) => `( ( exp( ${STEEP} * ${stored} ) - 1.0 ) * 0.001 )`; // in a shader
const pictured = (texel) => unpacked(`mix( ${texel}.ggg, ${texel}.rgb, 0.5 )`);

// Baked light is the sum of sun and sky. What the sky alone gives to open ground is known (`shade`, see
// `panorama`), so the two can be told apart again: the sun is what is brighter. Brighter as a whole, not in one
// colour. A lamp gives more red than the sky and less of everything else, and is no sun.
const vector = (values) => `vec3( ${values.map((value) => value.toFixed(4)).join(', ')} )`;
const split = `
  vec3 sunlight( vec3 light, vec3 shade ) {
    vec3 more = max( light - shade, 0.0 ), bright = vec3( 0.2126, 0.7152, 0.0722 );
    return more * clamp( dot( light - shade, bright ) / max( dot( more, bright ), 0.0001 ), 0.0, 1.0 );
  }
`;
// A lawn needs that: upright blades catch more of a low sun than the flat ground below them. Away from the sun
// they hide their own shadows, and towards it they glow. Fitted to renders with the sun 6 to 55 degrees high,
// from seven directions; see web-scene.md.
const upright = `
  vec3 upright( vec3 light, vec3 shade, vec3 sun, vec2 eye ) {
    float away = - dot( normalize( eye ), sun.xz / max( length( sun.xz ), 0.001 ) );
    float glow = 1.0 + 0.2 * away * away + 0.5 * pow( max( away, 0.0 ), 4.0 );
    vec3 sunny = sunlight( light, shade );
    return 0.8 * ( light - sunny ) + 1.4 * glow / ( 0.8 + 2.1 * sun.y ) * sunny;
  }`;
// How large a lens shows things, beside one of 27 mm. A wide view shows each blade smaller and more of the lawn.
const LENS = 'min( projectionMatrix[ 0 ][ 0 ], projectionMatrix[ 1 ][ 1 ] ) / 1.5';  // along the longer side

// three.js keeps its shaders as text. A few small changes, applied once, before any material exists:
// stored light is turned back; a surface that has it, from a map or in its corners, must not add the
// light of the sky a second time, and its reflections fade where it is dark; haze grows with distance as
// real air does.
function change(name, before, after) {
  const text = THREE.ShaderChunk[name];
  if (!text.includes(before)) throw new Error(`three.js ${THREE.REVISION} changed ${name}; check web_kit.js`);
  THREE.ShaderChunk[name] = text.replace(before, after);
}
change('common', 'vec3 BRDF_Lambert(', `${split}vec3 BRDF_Lambert(`);
change('lights_fragment_maps', 'lightMapTexel.rgb * lightMapIntensity;', `${pictured('lightMapTexel')} * lightMapIntensity;
#ifdef BLADES
  lightMapIrradiance = upright( lightMapIrradiance, BLADES * PI, sun, spot.xz - cameraPosition.xz );
#endif
#ifdef RELIEF
  vec3 sunLight = sunlight( lightMapIrradiance, RELIEF * PI );
  lightMapIrradiance = ( lightMapIrradiance - sunLight ) * free + sunLight * max( 0.0, bumps );
#endif`);
change('lights_fragment_maps', '#ifdef USE_LIGHTMAP', `
#ifdef CORNER_LIGHT
  vec3 lightMapIrradiance = vColor.rgb * CORNER_LIGHT * PI;
  irradiance += lightMapIrradiance;
#endif
#ifdef USE_LIGHTMAP`);
// Light in corners is turned back there, not in each pixel. Halfway between a dark corner and a bright one
// lies half of the light; half of its logarithm would be nearly black.
change('color_vertex', '#ifdef USE_INSTANCING_COLOR', `
#if defined( CORNER_ONLY ) || defined( CORNER_LIGHT )
  vColor.rgb = ${unpacked('vColor.rgb')};
#endif
#ifdef USE_INSTANCING_COLOR`);
change('color_fragment', 'diffuseColor *= vColor;', `
#ifdef CORNER_ONLY
  diffuseColor.rgb *= vColor.rgb;
#elif ! defined( CORNER_LIGHT ) && ! defined( EDGES )
  diffuseColor *= vColor;
#endif`);
change('lights_fragment_maps', 'iblIrradiance += getIBLIrradiance( geometryNormal );', `
#if ! defined( USE_LIGHTMAP ) && ! defined( CORNER_LIGHT )
  iblIrradiance += getIBLIrradiance( geometryNormal );
#endif`);
change('lights_fragment_maps', 'radiance += iblRadiance;', `
#if defined( USE_LIGHTMAP ) || defined( CORNER_LIGHT )
  float lit = dot( lightMapIrradiance, vec3( 0.333 ) ) * RECIPROCAL_PI;
#ifdef ROOM
  iblRadiance *= max( min( lit / ROOM, 2.0 ), metalnessFactor );
#else
  iblRadiance *= max( smoothstep( 0.0, 0.35, lit ), 0.55 * metalnessFactor );
#endif
#ifdef SUN
  // The sun is missing in the panorama, but where it stands is known. With 0.45 the ladder of the example
  // is as bright as in the render: Blender softens a line of one pixel
  vec3 toSun = normalize( mat3( viewMatrix ) * SUN );
  vec3 sunny = sunlight( lightMapIrradiance, PI * SHADE ) * smoothstep( 0.0, 0.2, dot( geometryNormal, toSun ) );
  reflectedLight.directSpecular += 0.45 * sunny * BRDF_GGX( toSun, geometryViewDir, geometryNormal, material );
#endif
#endif
  radiance += iblRadiance;`);
change('fog_fragment', '- fogDensity * fogDensity * vFogDepth * vFogDepth', '- fogDensity * vFogDepth');
// With smoothed edges the baked light is otherwise read just outside narrow faces: black and white specks.
for (const side of ['vertex', 'fragment']) {
  change(`uv_pars_${side}`, 'varying vec2 vLightMapUv', 'centroid varying vec2 vLightMapUv');
  change(`color_pars_${side}`, 'varying vec4 vColor', 'centroid varying vec4 vColor');
}

const pictures = new THREE.ImageBitmapLoader();
pictures.setOptions({ premultiplyAlpha: 'none', colorSpaceConversion: 'none' });

/**
 * Fetch files side by side and tell the true share of bytes that have arrived, from 0 to 1. Returns an
 * address on this computer for each, ready for the loaders. A server that compresses a file does not say
 * how large it really is: give the bytes of such files in `sizes`.
 */
export async function download(urls, tell = () => {}, sizes = {}) {
  let read = 0, total = 0, known = 0;
  return Promise.all(urls.map(async (url) => {
    const answer = await fetch(url);
    if (!answer.ok) throw new Error(`${url}: ${answer.status}`);
    total += sizes[url] ?? (answer.headers.get('content-encoding') ? 0 : Number(answer.headers.get('content-length')));
    known += 1;
    const parts = [], stream = answer.body.getReader();
    for (let piece = await stream.read(); !piece.done; piece = await stream.read()) {
      parts.push(piece.value);
      read += piece.value.length;
      if (known === urls.length && total) tell(Math.min(1, read / total));  // before that, the total is a guess
    }
    return URL.createObjectURL(new Blob(parts, { type: answer.headers.get('content-type') ?? '' }));
  }));
}

/** A light map written by `web_light`. */
export async function lightMap(url, scale) {
  const map = new THREE.Texture(await pictures.loadAsync(url));
  Object.assign(map, { channel: 1, flipY: false, anisotropy: 4, needsUpdate: true, userData: { scale } });
  return map;
}

/** The colours of single planks and slabs, written by `colour_map` for the same UV map. */
export async function colourMap(url) {
  const map = new THREE.Texture(await pictures.loadAsync(url));
  Object.assign(map, { channel: 1, flipY: false, anisotropy: 4, needsUpdate: true, colorSpace: THREE.SRGBColorSpace });
  return map;
}

/**
 * Light a surface with its map. Baked light has to be multiplied by pi, see light-bake.md. Returns a
 * copy: the objects of a GLB file share their materials, but each has its own light. Vertex colours of such
 * a surface are the shares of sun and sky on its rounded edges, see `light_map`; `grain` uses them.
 */
export function bake(material, light, colours) {
  const lit = material.clone();
  lit.lightMap = light;
  lit.lightMapIntensity = Math.PI * light.userData.scale;
  if (material.vertexColors) lit.defines = { ...lit.defines, EDGES: '' };
  if (colours) {
    lit.map = colours;
    lit.color.set(1, 1, 1);
  }
  return lit;
}

let dust;
/** A picture of noise that repeats without a seam and is as uneven in the small as in the large. */
function noise(wide = 256) {
  if (dust) return dust;
  let state = 11, power = 0;
  const chance = () => { state = (state * 16807) % 2147483647; return state / 2147483647 - 0.5; }, sum = new Float32Array(wide * wide);
  for (let cells = 8; cells <= wide; cells *= 2) {
    const grid = Float32Array.from({ length: cells * cells }, chance), step = cells / wide;
    for (let index = 0; index < sum.length; index += 1) {
      const x = (index % wide) * step, y = Math.floor(index / wide) * step, [a, b] = [Math.floor(x), Math.floor(y)], [c, d] = [(a + 1) % cells, (b + 1) % cells];
      sum[index] += (grid[a + b * cells] * (1 - x + a) + grid[c + b * cells] * (x - a)) * (1 - y + b) + (grid[a + d * cells] * (1 - x + a) + grid[c + d * cells] * (x - a)) * (y - b);
    }
  }
  for (const value of sum) power += value * value / sum.length;
  dust = new THREE.DataTexture(Uint8Array.from(sum, (value) => Math.max(0, Math.min(255, 127.5 + 42 * value / Math.sqrt(power)))), wide, wide, THREE.RedFormat);
  Object.assign(dust, { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, magFilter: THREE.LinearFilter, minFilter: THREE.LinearMipmapLinearFilter, generateMipmaps: true, anisotropy: 8, needsUpdate: true });
  return dust;
}

/**
 * The last two centimetres. One pixel of a light or colour map covers 1 to 3 cm, and from close by such
 * a surface looks like plastic. This makes the colour uneven down to 1 mm, laid along the faces in
 * metres. `vary` is how much, as in `surface` of realism_kit.py, and so is `stretch`: [0.04, 1, 1]
 * draws the pattern out along Blender's X, like the grain of a plank.
 *
 * `sun` points to the sun, and `shade` is the light of the sky alone. With both, the sun also shows the
 * `relief` of a surface with a light map: [size, depth] in metres, the `grain` and `bump` of `surface`. It
 * makes the light uneven too, so the colour is then only half as uneven. And rounded edges catch the sun.
 *
 * `gaps` is for the ground under `grass`. Up to `near` metres from a lens of 27 mm it is dark between the
 * blades; farther away one sees only their tips.
 */
export function grain(material, { vary = 0.1, stretch = [1, 1, 1], relief: [size, depth] = [1, 0], gaps = 0, near = 4, sun, shade = [0, 0, 0] } = {}) {
  const [x, y, z] = stretch, before = material.onBeforeCompile;
  if (gaps) material.defines = { ...material.defines, BLADES: vector(shade) };
  else if (sun && material.lightMap && (depth || material.vertexColors)) material.defines = { ...material.defines, RELIEF: vector(shade) };
  material.onBeforeCompile = (shader, renderer) => {
    before.call(material, shader, renderer);
    Object.assign(shader.uniforms, { dust: { value: noise() }, stretch: { value: new THREE.Vector4(x, z, y, 2.4 * vary) }, gaps: { value: new THREE.Vector2(gaps, near) }, relief: { value: new THREE.Vector2(1 / 96 / size, 5.6 * depth / size) }, sun: { value: new THREE.Vector3(...sun ?? [0, 1, 0]) } });
    shader.vertexShader = shader.vertexShader.replace('void main() {', 'uniform vec2 gaps; varying vec3 spot, side; varying float dense;\nvoid main() {')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\n  spot = ( modelMatrix * vec4( position, 1.0 ) ).xyz; side = mat3( modelMatrix ) * normal; dense = gaps.y * ' + LENS + ';');
    shader.fragmentShader = shader.fragmentShader.replace('void main() {', `uniform sampler2D dust; uniform vec4 stretch; uniform vec2 gaps, relief; uniform vec3 sun; varying vec3 spot, side; varying float dense;${upright}\nvoid main() {`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        vec3 on = abs( side ), at = spot * stretch.xyz;
        vec2 flat_ = on.y > max( on.x, on.z ) ? at.xz : on.x > on.z ? at.zy : at.xy;
#ifdef RELIEF
        float uneven = 0.5 * stretch.w;
#else
        float uneven = stretch.w;
#endif
        diffuseColor.rgb *= 1.0 + uneven * ( texture2D( dust, flat_ ).r + 0.5 * texture2D( dust, flat_ * 5.3 ).r - 0.75 );
        if ( gaps.x > 0.0 ) diffuseColor.rgb *= mix( 1.8, 0.55 - 0.55 * gaps.x * smoothstep( 0.75, 0.35, texture2D( dust, flat_ * 2.3 ).r ), min( 1.0, dense / distance( cameraPosition, spot ) ) );
#ifdef RELIEF
        // How steep is it towards the sun? Two looks at the same picture tell. With 96, 5.6, and 0.04 the light is
        // as uneven as in Blender, for a sun at 11, 25, and 45 degrees; far away the picture itself gets smooth
        vec3 face = normalize( side ), slant = ( sun - dot( face, sun ) * face ) * stretch.xyz;
        vec2 way = on.y > max( on.x, on.z ) ? slant.xz : on.x > on.z ? slant.zy : slant.xy, near_ = way / max( length( way ), 0.0001 ) / 512.0;
        float bumps = 1.0 - relief.y * length( way ) * ( texture2D( dust, flat_ * relief.x + near_ ).r - texture2D( dust, flat_ * relief.x - near_ ).r ) / ( max( dot( face, sun ), 0.0 ) + 0.04 );
        float free = 1.0;  // the part of the sky that a narrow face sees
#ifdef EDGES
        bumps = max( bumps, 0.0 ) * vColor.r * 7.96875;  // 32 of 255 is as much sun as on the face beside it
        free = vColor.g;
#endif
#endif`);
  };
  material.customProgramCacheKey = () => `grain ${before}`;
  return material;
}

/** A lamp: as bright as in the photo. */
export function glow({ emissive, emissiveIntensity }, exposure) {
  return new THREE.MeshBasicMaterial({ color: emissive.clone().multiplyScalar(emissiveIntensity * 2 ** exposure) });
}

/**
 * Thin parts and plants: light from the corners of the mesh (`corner_light`). Only what shines, such as
 * a steel handle or a glazed cup, also mirrors its surroundings; the rest costs nothing more to compute.
 * `sun` points to the sun and adds its glint, which a bake cannot hold; `shade` is the light of the sky alone.
 */
export function cornerLit(material, scale, { sun, shade = [0, 0, 0] } = {}) {
  const { color, map, alphaTest, side, name, metalness = 0, roughness = 1 } = material;
  if (metalness > 0.5 || roughness < 0.35) {
    const shiny = material.clone();
    shiny.vertexColors = true;
    shiny.defines = { ...shiny.defines, CORNER_LIGHT: scale.toFixed(4), ...(sun && { SUN: vector(sun), SHADE: vector(shade) }) };
    return shiny;
  }
  const flat = new THREE.MeshBasicMaterial({ name, color: color.clone().multiplyScalar(scale), map, alphaTest, side, vertexColors: true });
  flat.defines = { CORNER_ONLY: '' };
  return flat;
}

/**
 * What shines in a room mirrors its windows and lamps, not the garden: `around` is a panorama taken there. A
 * place that gets less light than the one of the panorama sees less of the window, and so mirrors less of it.
 * Matte walls stay out: a panorama from the middle would lay the blue of the window over the farthest wall.
 */
export function mirrors(material, around) {
  if (!material.isMeshStandardMaterial || material.roughness > 0.7) return material;
  material.envMap = around;
  material.defines = { ...material.defines, ROOM: (around.userData.shade.reduce((sum, value) => sum + value) / 3).toFixed(4) };
  return material;
}

/**
 * Leaves from cut-out cards, lit in their corners. The edges are softened by the 4 samples per pixel
 * of `finish`. Pick a leaf picture that stays about as full when it is made smaller.
 */
export function leaves(material, scale) {
  return Object.assign(cornerLit(material, scale), { alphaTest: 0.3, alphaToCoverage: true, side: THREE.DoubleSide });
}

/** The light of the upper half of a panorama on flat ground: 1 under an even sky of 1. */
export function open(light, width, height) {
  const sum = [0, 0, 0];
  for (let i = 2 * width * height; i < light.length; i += 1) {
    const rise = ((Math.floor(i / width / 4) + 0.5) / height - 0.5) * Math.PI;
    if (i % 4 < 3) sum[i % 4] += THREE.DataUtils.fromHalfFloat(light[i]) * Math.sin(2 * rise) * Math.PI / height / width;
  }
  return sum;
}

/**
 * A panorama written by `panorama` and `web_light`, back as real light, for reflections and sky.
 * `horizon` continues the light of the horizon downwards, so that no dark edge shows where the ground
 * ends; the colour of the horizon is returned in `userData.horizon`, ready for the haze. `userData.shade`
 * is what this sky gives to open ground without the sun, whose tiny disc is cut off at `scale`.
 */
export async function panorama(url, scale, horizon = false) {
  const image = await pictures.loadAsync(url);
  const board = Object.assign(document.createElement('canvas'), { width: image.width, height: image.height });
  const pen = board.getContext('2d', { willReadFrequently: true, colorSpace: 'srgb' });
  pen.translate(0, image.height);
  pen.scale(1, -1);
  pen.drawImage(image, 0, 0);
  const bytes = pen.getImageData(0, 0, image.width, image.height).data;
  const light = new Uint16Array(bytes.length);
  for (let i = 0; i < bytes.length; i += 1) {
    const green = bytes[i - (i % 4) + 1], stored = (green + bytes[i]) / 510;
    light[i] = THREE.DataUtils.toHalfFloat(i % 4 === 3 ? 1 : Math.expm1(STEEP * stored) / 1000 * scale);
  }
  const line = image.height / 2 + 2, wide = image.width * 4, sum = [0, 0, 0];  // rows run from the ground up
  for (let i = 0; i < wide; i += 1) if (i % 4 < 3) sum[i % 4] += Math.min(1.5, THREE.DataUtils.fromHalfFloat(light[line * wide + i])) / image.width;
  if (horizon) for (let row = 0; row < line; row += 1) light.copyWithin(row * wide, line * wide, (line + 1) * wide);
  const map = new THREE.DataTexture(light, image.width, image.height, THREE.RGBAFormat, THREE.HalfFloatType);
  map.userData.horizon = new THREE.Color(...sum);
  map.userData.shade = open(light, image.width, image.height);
  Object.assign(map, { mapping: THREE.EquirectangularReflectionMapping, colorSpace: THREE.LinearSRGBColorSpace, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, wrapS: THREE.RepeatWrapping, needsUpdate: true });
  return map;
}

/**
 * Window glass: one flat sheet that mirrors more the flatter you look at it. `around` was taken at
 * `probe`; `room` = [[low], [high]] is the box in which the reflected things stand, so that the
 * reflection moves correctly when the camera moves.
 */
export function glass(around, probe, room) {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide, premultipliedAlpha: true,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    uniforms: { around: { value: around }, probe: { value: new THREE.Vector3(...probe) }, low: { value: new THREE.Vector3(...room[0]) }, high: { value: new THREE.Vector3(...room[1]) } },
    vertexShader: `
      varying vec3 at; varying vec3 out_;
      void main() {
        vec4 world = modelMatrix * vec4( position, 1.0 );
        at = world.xyz; out_ = mat3( modelMatrix ) * normal;
        gl_Position = projectionMatrix * viewMatrix * world;
      }`,
    fragmentShader: `
      uniform sampler2D around; uniform vec3 probe, low, high; varying vec3 at; varying vec3 out_;
      void main() {
        vec3 eye = normalize( at - cameraPosition ), n = normalize( out_ );
        if ( dot( eye, n ) > 0.0 ) n = -n;
        vec3 way = reflect( eye, n );
        vec3 ends = max( ( high - at ) / way, ( low - at ) / way );
        vec3 seen = normalize( at + way * min( min( ends.x, ends.y ), ends.z ) - probe );
        vec2 spot = vec2( atan( seen.z, seen.x ) * 0.15915494 + 0.5, asin( clamp( seen.y, -1.0, 1.0 ) ) * 0.31830989 + 0.5 );
        float one = 0.04 + 0.96 * pow( 1.0 + dot( eye, n ), 5.0 );
        float mirror = 2.0 * one / ( 1.0 + one );  // a pane has two faces
        gl_FragColor = vec4( textureLod( around, spot, 0.0 ).rgb * mirror, mirror );
      }`,
  });
}

/**
 * Still water on a flat sheet: a mirror with weak ripples, and the basin below through the rest. The
 * scene is drawn a second time for it, so `hide` takes out what nobody misses there, such as grass, and
 * a phone gets half the `size`. Without `samples` the mirrored edges look like a saw. `slope` and the
 * waves are those of `water` in realism_kit.py; `reach` is how far away the mirrored things are. The
 * seconds in `material.uniforms.time` move the waves.
 */
export function water(sheet, { size = 1024, samples = 4, slope = 0.012, reach = 8, hide = [] } = {}) {
  const from = sheet.geometry.getAttribute('position'), spots = [], spot = new THREE.Vector3();
  sheet.updateWorldMatrix(true, false);
  for (let index = 0; index < from.count; index += 1) {
    spot.fromBufferAttribute(from, index).applyMatrix4(sheet.matrixWorld);
    spots.push(spot.x, -spot.z, 0);  // a mirror of three.js looks along its own Z
  }
  const shape = new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(spots, 3));
  shape.setIndex(sheet.geometry.index);
  const pool = new Reflector(shape, { textureWidth: size, textureHeight: size, multisample: samples, clipBias: 0.002, shader: {
    name: 'water',
    uniforms: { color: { value: null }, tDiffuse: { value: null }, textureMatrix: { value: null }, mirror: { value: new THREE.Matrix4() }, slope: { value: slope }, reach: { value: reach }, time: { value: 0 } },
    vertexShader: `
      varying vec3 at;
      void main() { vec4 world = modelMatrix * vec4( position, 1.0 ); at = world.xyz; gl_Position = projectionMatrix * viewMatrix * world; }`,
    fragmentShader: `
      uniform sampler2D tDiffuse; uniform mat4 mirror; uniform float slope, reach, time; varying vec3 at;
      void main() {
        vec4 phase = vec4( dot( at.xz, vec2( 3.1, 1.7 ) ), dot( at.xz, vec2( 7.3, -5.1 ) ), dot( at.xz, vec2( -1.3, 3.7 ) ), dot( at.xz, vec2( 4.3, 8.1 ) ) );
        phase += time * vec4( 5.889, 9.347, 6.203, 9.485 );  // long waves run faster, as on deep water
        vec2 tilt = slope * vec2( 0.5 * sin( phase.x ) + 0.3 * sin( phase.y ), 0.5 * cos( phase.z ) + 0.3 * cos( phase.w ) );
        vec3 n = normalize( vec3( -tilt.x, 1.0, -tilt.y ) ), eye = normalize( at - cameraPosition ), way = reflect( eye, n );
        float c = max( -dot( eye, n ), 0.001 ), g = sqrt( 0.776889 + c * c ), a = ( g - c ) / ( g + c ), b = ( c * ( g + c ) - 1.0 ) / ( c * ( g - c ) + 1.0 );
        float share = 0.5 * a * a * ( 1.0 + b * b );  // Fresnel for water, 1.333
        vec4 seen = mirror * vec4( at + vec3( way.x, abs( way.y ), way.z ) * reach, 1.0 );
        gl_FragColor = vec4( texture2D( tDiffuse, seen.xy / seen.w ).rgb * share, share );
      }`,
  } });
  Object.assign(pool.material, { transparent: true, depthWrite: false, side: THREE.DoubleSide, premultipliedAlpha: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor });
  pool.rotation.x = -Math.PI / 2;
  pool.position.y = spot.y;
  pool.renderOrder = -1;  // before the panes, because it is seen through them
  pool.updateMatrixWorld();
  const { mirror, textureMatrix } = pool.material.uniforms, back = pool.matrixWorld.clone().invert(), draw = pool.onBeforeRender;
  pool.onBeforeRender = function drawWithout(...all) {
    const gone = hide.filter((thing) => thing.visible);
    for (const thing of gone) thing.visible = false;
    draw.apply(pool, all);
    for (const thing of gone) thing.visible = true;
    mirror.value.copy(textureMatrix.value).multiply(back);
  };
  return pool;
}

/**
 * A lawn of single blades, coloured by the ground's light map. `map` must be a view from above of `area` =
 * [x1, x2, y1, y2] in Blender's axes. Up to `near` metres from a lens of 27 mm there are `dense` tufts on
 * a square metre; farther away they get fewer and their blades wider. The lawn is divided into squares of
 * 2.4 m, and those outside the picture cost nothing. `root` and `tip` are how bright the two ends of a
 * blade are beside the middle: dark below, light above. `sun` points to the sun, and `shade` is the light
 * of the sky alone. Use it with the `gaps` of `grain`: without shade between the blades the ground looks
 * like a painted board.
 */
export function grass({ area, avoid = [], map, color = 0x657438, height = 0.06, spread = 0.1, dense = 210, blades = 10, root = 0.4, tip = 1.3, sun = [0, 1, 0], shade = [0, 0, 0], near = 4, seed = 7 }) {
  let state = seed;
  const chance = () => { state = (state * 16807) % 2147483647; return state / 2147483647; };
  const lines = [], roots = [], ends = [];
  for (let blade = 0; blade < blades; blade += 1) {
    const turn = chance() * 2 * Math.PI, far = spread * Math.sqrt(chance()), wide = 0.003 + 0.0025 * chance(), tone = 0.5 + chance();
    const [x, z] = [Math.cos(turn) * far, Math.sin(turn) * far], tall = height * (0.6 + 0.65 * chance());
    // One triangle per blade: at eye height nobody sees that it is straight, and three times as many fit
    lines.push(0, 0, 0, 0, 0, 0, (chance() - 0.5) * tall, tall, (chance() - 0.5) * tall);
    roots.push(x, z, x, z, x, z);
    for (const side of [-wide, wide, 0]) ends.push(side ? 0 : 1, tone, Math.cos(turn) * side, Math.sin(turn) * side);
  }
  const line = new THREE.Float32BufferAttribute(lines, 3), foot = new THREE.Float32BufferAttribute(roots, 2), blade = new THREE.Float32BufferAttribute(ends, 4);
  const material = new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    uniforms: { map: { value: map }, scale: { value: map.userData.scale }, area: { value: new THREE.Vector4(...area) }, color: { value: new THREE.Color(color) }, ends: { value: new THREE.Vector2(root, tip) }, near: { value: near }, sun: { value: new THREE.Vector3(...sun) }, shade: { value: new THREE.Vector3(...shade) } },
    vertexShader: `
      attribute vec2 root; attribute vec4 blade, tuft; uniform sampler2D map; uniform vec4 area; uniform float scale, near; uniform vec3 color, sun, shade; uniform vec2 ends; varying vec3 light;${split}${upright}
      void main() {
        float far = max( 1.0, distance( cameraPosition, vec3( tuft.x, 0.0, tuft.y ) ) / near / ( ${LENS} ) ), share = 1.1 / ( far * far ) - 0.022;
        float any = fract( tuft.x * 91.7 + tuft.y * 37.3 ), turn = 6.283 * any;
        float size = ( 0.7 + 0.6 * fract( any * 57.0 ) ) * clamp( 10.0 * ( share - tuft.w ), 0.0, 1.0 );  // the last ones grow as one comes closer
        vec3 at = ( position + vec3( root.x * tuft.z, 0.0, root.y * tuft.z ) + vec3( blade.z, 0.0, blade.w ) * min( far, 2.0 ) ) * size;
        at = vec3( tuft.x + cos( turn ) * at.x + sin( turn ) * at.z, at.y, tuft.y + cos( turn ) * at.z - sin( turn ) * at.x );
        vec3 baked = texture2D( map, vec2( ( at.x - area.x ) / ( area.y - area.x ), 1.0 - ( - at.z - area.z ) / ( area.w - area.z ) ) ).rgb;
        light = upright( ${pictured('baked')} * scale, shade, sun, at.xz - cameraPosition.xz ) * ( color * blade.y * ( 0.65 + 0.7 * fract( any * 91.0 ) ) * mix( ends.x, ends.y, blade.x ) + 0.05 * blade.y * blade.x );
        gl_Position = projectionMatrix * viewMatrix * vec4( at, 1.0 );
      }`,
    fragmentShader: 'varying vec3 light; void main() { gl_FragColor = vec4( light, 1.0 ); }',
  });
  const lawn = new THREE.Group(), side = 2.4, all = dense * side * side, eye = new THREE.Vector3();
  for (let left = area[0]; left < area[1]; left += side) {
    for (let front = area[2]; front < area[3]; front += side) {
      const tufts = [];  // x, z, reach, and rank: only those whose rank is below the share for the distance are drawn
      for (let index = 0; index < all; index += 1) {
        const x = left + side * chance(), y = front + side * chance();
        const reach = avoid.reduce((least, [a, b, c, d]) => Math.min(least, Math.max(a - x, x - b, c - y, y - d) / spread / 1.3), 1);
        if (x < area[1] && y < area[3] && reach > 0) tufts.push(x, -y, reach, index / all);  // narrow beside a stone, or blades would come through it
      }
      if (!tufts.length) continue;
      const shape = new THREE.InstancedBufferGeometry(), box = new THREE.Box3(new THREE.Vector3(left, 0, -front - side), new THREE.Vector3(left + side, 2 * height, -front));
      shape.setAttribute('position', line).setAttribute('root', foot).setAttribute('blade', blade).setAttribute('tuft', new THREE.InstancedBufferAttribute(new Float32Array(tufts), 4));
      shape.boundingSphere = box.getBoundingSphere(new THREE.Sphere());
      const patch = new THREE.Mesh(shape, material);
      patch.onBeforeRender = (renderer, scene, camera) => {
        const [wide, , , , , tall] = camera.projectionMatrix.elements, lens = Math.min(wide, tall) / 1.5;
        const far = Math.max(1, box.distanceToPoint(eye.setFromMatrixPosition(camera.matrixWorld)) / near / lens);
        shape.instanceCount = Math.ceil(tufts.length / 4 * Math.max(0, Math.min(1, 1.1 / far ** 2 - 0.022)));  // none at seven times `near`
      };
      lawn.add(patch);
    }
  }
  return lawn;
}

/**
 * The last step: draw in full light range, then apply the colour table written by `colour_table`, so
 * that web, photo, and video share one curve. A little noise hides the steps in a smooth sky.
 *
 * A room is darker and warmer than the garden, and a photographer sets the camera anew for it. So does
 * `composer.look({ table, stops })`: which of the `tables` to use, and the exposure beyond the first view.
 */
export async function finish(renderer, scene, camera, tables, [size, low, high]) {
  const curves = await Promise.all([tables].flat().map(async (url) => {
    const curve = new THREE.Texture(await pictures.loadAsync(url));
    return Object.assign(curve, { flipY: false, generateMipmaps: false, minFilter: THREE.LinearFilter, needsUpdate: true });
  }));
  renderer.toneMapping = THREE.NoToneMapping;
  const target = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 });
  const composer = new EffectComposer(renderer, target);
  const { x, y } = renderer.getSize(new THREE.Vector2());
  composer.setSize(x, y);  // call it again with every resize, or the picture stays at its first size
  composer.addPass(new RenderPass(scene, camera));
  const last = new ShaderPass({
    uniforms: { tDiffuse: { value: null }, table: { value: curves[0] }, stops: { value: 0 }, size: { value: size }, low: { value: low }, high: { value: high } },
    vertexShader: 'varying vec2 at; void main() { at = uv; gl_Position = vec4( position.xy, 0.0, 1.0 ); }',
    fragmentShader: `
      uniform sampler2D tDiffuse, table; uniform float size, low, high, stops; varying vec2 at;
      vec3 cell( float r, float g, float b ) {
        return texture2D( table, vec2( ( r + 0.5 + size * g ) / ( size * size ), 1.0 - ( b + 0.5 ) / size ) ).rgb;
      }
      void main() {
        vec3 c = clamp( ( log2( max( texture2D( tDiffuse, at ).rgb, 1e-6 ) ) + stops - low ) / ( high - low ), 0.0, 1.0 ) * ( size - 1.0 );
        vec3 a = floor( c ), f = c - a, b = min( a + 1.0, size - 1.0 );
        vec3 near = mix( cell( c.r, a.g, a.b ), cell( c.r, b.g, a.b ), f.g ), far = mix( cell( c.r, a.g, b.b ), cell( c.r, b.g, b.b ), f.g );
        float grain = fract( 52.9829189 * fract( dot( gl_FragCoord.xy, vec2( 0.06711056, 0.00583715 ) ) ) ) - 0.5;
        gl_FragColor = vec4( mix( near, far, f.b ) + grain / 255.0, 1.0 );
      }`,
  });
  composer.addPass(last);
  composer.look = ({ table = 0, stops = 0 }) => {
    last.uniforms.table.value = curves[table];
    last.uniforms.stops.value = stops;
  };
  return composer;
}

/** The camera of the photo: lens in millimetres on a 36 mm sensor, as in Blender. Axes of three.js. */
export function photoCamera({ eye, target, lens, size: [width, height] }) {
  const half = Math.atan((18 / lens) * height / Math.max(width, height));
  const camera = new THREE.PerspectiveCamera(THREE.MathUtils.radToDeg(2 * half), width / height, 0.1, 2000);
  Object.assign(camera.userData, { width, height, lens });
  return aim(camera, eye, target);
}

/**
 * Point it at something. It stays level and shifts the lens instead, so that verticals stay straight.
 * Between 12 and 35 degrees it goes over to tilting, or a view from above would be stretched.
 */
export function aim(camera, eye, target) {
  const { width, height, lens } = camera.userData, [x, y, z] = target.map((value, axis) => value - eye[axis]);
  const flat = Math.hypot(x, z), up = Math.atan2(y, flat), tilt = up * THREE.MathUtils.smoothstep(Math.abs(up), 0.21, 0.61);
  camera.position.set(...eye);
  camera.lookAt(target[0], eye[1] + flat * Math.tan(tilt), target[2]);
  camera.setViewOffset(width, height, 0, -Math.tan(up - tilt) * (lens / 36) * Math.max(width, height), width, height);
  return camera;
}

/** Haze in the colour of the horizon: at `distance` metres about a third of a surface is left. */
export function haze(scene, color, distance = 1100) {
  scene.fog = new THREE.FogExp2(0, 1 / distance);
  scene.fog.color.copy(color);
}

/** Draw only after something changed: call the returned function from every control and animation. */
export function onDemand(draw, frames = 40) {
  let left = 0;
  const step = () => {
    draw();
    left -= 1;
    if (left > 0) requestAnimationFrame(step);
  };
  return () => {
    if (left <= 0) requestAnimationFrame(step);
    left = frames;
  };
}

/** Whether to load the small maps and less grass. */
export const isPhone = () => matchMedia('(pointer: coarse)').matches || Math.min(innerWidth, innerHeight) < 700;

/**
 * Record a clip one frame at a time, however slow the machine is. `draw(seconds, share)` has to place
 * the camera and everything that moves from its arguments alone. Stop every other animation first.
 * The pictures go to frames.py.
 */
export async function record(canvas, draw, { seconds = 8, fps = 24, from = 0 } = {}) {
  const count = Math.round(seconds * fps), start = performance.now();
  for (let frame = from; frame < count; frame += 1) {
    draw(frame / fps, frame / (count - 1));
    const picture = await (await fetch(canvas.toDataURL('image/png'))).blob(); // `toBlob` nearly stops in a hidden tab
    const answer = await fetch(`frames/${String(frame).padStart(4, '0')}.png`, { method: 'PUT', body: picture });
    if (!answer.ok) throw new Error(`Frame ${frame} was not saved: ${answer.status}`);
  }
  return { frames: count - from, secondsPerFrame: (performance.now() - start) / 1000 / Math.max(1, count - from) };
}
