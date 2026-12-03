// CAD4Ai viewer part 16-threads: cosmetic threads: a helix drawn by the graphics card on a smooth cylinder face.
// The mesh pack names the thread faces (native.py "th": face, pitch, radius, start, axis, length). Each vertex of such a
// face carries its thread's data, so all parts share one shader program, however many screws a model has.

/** Threads of a mesh moved by the part's 3x4 matrix: [{face, p, r, o, a, len}] or null. */
function placeThreads(th, m) {
  if (!th) return null;
  const rot = v => [0, 4, 8].map(k => m[k] * v[0] + m[k + 1] * v[1] + m[k + 2] * v[2]);
  return th.map(([face, p, r, o, a, len]) => ({ face, p, r, len, a: rot(a), o: rot(o).map((x, i) => x + m[i * 4 + 3]) }));
}

const THREAD_VERT = 'attribute vec4 threadO; attribute vec3 threadA; varying vec4 vThO; varying vec3 vThA; varying vec3 vThP; varying vec3 vThV;\n';
const THREAD_FRAG = 'varying vec4 vThO; varying vec3 vThA; varying vec3 vThP; varying vec3 vThV;\n';
// far away (pixel > about half a pitch) the helix fades into an even darker tone, so it never flickers
const THREAD_CODE = `
  if (vThO.w > 0.) {
    vec3 a = normalize(vThA), q = vThP - vThO.xyz;
    vec3 u = normalize(cross(abs(a.x) < .9 ? vec3(1., 0., 0.) : vec3(0., 1., 0.), a)), w = cross(a, u);
    float c = dot(q, a) / vThO.w - atan(dot(q, w), dot(q, u)) / 6.2831853, f = fract(c), d = 1. - abs(f * 2. - 1.);
    float fw = length(vec2(length(dFdx(vThP)), length(dFdy(vThP)))) / vThO.w, k = 1. - smoothstep(.25, .6, fw);
    normal = normalize(normal + normalize(vThV) * (f < .5 ? 1. : -1.) * 1.1 * smoothstep(.08, .2, d) * k);
    diffuseColor.rgb *= mix(.78, mix(1., .45, smoothstep(.2, 1., d)), k);
  }`;
function threadShader(s) {
  s.vertexShader = THREAD_VERT + s.vertexShader.replace('#include <begin_vertex>',
    '#include <begin_vertex>\n vThO = threadO; vThA = threadA; vThP = position; vThV = normalMatrix * threadA;');
  s.fragmentShader = THREAD_FRAG + s.fragmentShader.replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\n' + THREAD_CODE);
}
function setThreads(geo, an, threads, mats) {
  const n = geo.attributes.position.count, O = new Float32Array(n * 4), A = new Float32Array(n * 3);
  const by = new Map(threads.map(t => [t.face, t]));
  for (let t = 0; t < an.nTri; t++) {
    const th = by.get(an.triFace[t]);
    if (th) for (let k = 0; k < 3; k++) { const v = an.index[t * 3 + k]; O.set([...th.o, th.p], v * 4); A.set(th.a, v * 3); }
  }
  geo.setAttribute('threadO', new THREE.BufferAttribute(O, 4));
  geo.setAttribute('threadA', new THREE.BufferAttribute(A, 3));
  for (const m of mats) { m.onBeforeCompile = threadShader; m.customProgramCacheKey = () => 'cad4ai-thread'; }
}
/** " · thread Ø20 pitch 2.5, length 80 mm" when the point (model coordinates) lies on a thread of the part. */
function threadAt(p, pt) {
  if (!p?.threads || !pt) return '';
  const q = new THREE.Vector3(...(Array.isArray(pt) ? pt : [pt.x, pt.y, pt.z]));
  for (const t of p.threads) {
    const a = new THREE.Vector3(...t.a), d = q.clone().sub(new THREE.Vector3(...t.o)), h = d.dot(a);
    if (h >= -1e-3 && h <= t.len + 1e-3 && Math.abs(d.addScaledVector(a, -h).length() - t.r) < 0.03 * t.r) return ` · thread Ø${fmtn(2 * t.r)} pitch ${fmtn(t.p)}, length ${fmtn(t.len)} mm`;
  }
  return '';
}
