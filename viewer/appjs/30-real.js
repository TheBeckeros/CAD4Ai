// The look "Real": every part in the colour and gloss of its material and finish (parts.json), as in `cad4ai photo` (cadtools/photo.py looks()), with a
// studio round it that metal and gloss reflect. Wood has its grain along each part, plywood its veneers on the edge: the same rings as in trace.py.
const REAL = { loaded: false, looks: {}, env: null };
/** Asked for only while the look is on: `again` = a new model or a changed parts.json. */
async function loadLooks(again) {
  if (again) REAL.loaded = false;
  if (DASH || REAL.loaded || display.look !== 'real') return;
  REAL.loaded = true;
  try { REAL.looks = (await api('/api/looks')).looks || {}; } catch { REAL.looks = {}; }
  for (const p of model.parts) if (p.mats.real) { p.mats.real.dispose(); delete p.mats.real; }
  if (display.look === 'real') for (const p of model.parts) applyPartLook(p);
}
function realStudio() {   // a grey room with two soft boxes and a bright ceiling, blurred by roughness once for all parts
  if (REAL.env) return REAL.env;
  const sc = new THREE.Scene(), wall = new THREE.MeshBasicMaterial({ side: THREE.BackSide, vertexColors: true });
  const g = new THREE.SphereGeometry(10, 32, 24), n = g.attributes.position.count, col = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const h = g.attributes.position.getZ(i) / 10, v = h > 0 ? 0.55 + 0.5 * h : 0.55 + 0.35 * h;      // Z is up in the models
    col.set([v, v, v * 1.02], 3 * i);
  }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  sc.add(new THREE.Mesh(g, wall));
  for (const [x, y, z, w, h, l] of [[6, -5, 5, 4, 5, 5], [-7, -3, 3, 2.5, 6, 3], [1, 7, 4, 7, 2, 2.4], [0, 0, 8.5, 6, 6, 2.2]]) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(l, l, l), side: THREE.DoubleSide }));
    m.position.set(x, y, z); m.lookAt(0, 0, 0); sc.add(m);
  }
  const gen = new THREE.PMREMGenerator(renderer);
  REAL.env = gen.fromScene(sc, 0.03).texture;
  gen.dispose();
  return REAL.env;
}
function boardFrame(p) {   // [middle, long way, through the thickness] by the part's own largest flat faces: photo.py _board()
  const a = p.geo.attributes.position, idx = p.geo.index, n = (idx ? idx.count : a.count) / 3, tri = [];
  const at = (t, k) => new THREE.Vector3().fromBufferAttribute(a, idx ? idx.getX(3 * t + k) : 3 * t + k);
  for (let t = 0, step = Math.max(1, Math.floor(n / 6000)); t < n; t += step) {
    const o = at(t, 0), c = at(t, 1).sub(o).cross(at(t, 2).sub(o)), l = c.length();
    if (l > 1e-9) tri.push([l, c.divideScalar(l)]);
  }
  tri.sort((x, y) => y[0] - x[0]);
  const ways = [];
  for (const [, d] of tri) { if (ways.every(w => Math.abs(w.dot(d)) < 0.02)) ways.push(d); if (ways.length === 3) break; }
  if (ways.length === 2) ways.push(ways[0].clone().cross(ways[1]));
  if (ways.length < 3) ways.splice(0, 3, new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, 0, 1));
  const size = ways.map(d => { let lo = Infinity, hi = -Infinity; for (let i = 0; i < a.count; i += Math.max(1, Math.floor(a.count / 3000))) { const v = a.getX(i) * d.x + a.getY(i) * d.y + a.getZ(i) * d.z; lo = Math.min(lo, v); hi = Math.max(hi, v); } return hi - lo; });
  const o = [0, 1, 2].sort((i, j) => size[i] - size[j]);
  const u = ways[o[2]], w = ways[o[0]].clone().addScaledVector(u, -ways[o[0]].dot(u)).normalize();
  return [p.bbox.getCenter(new THREE.Vector3()), u, w];
}
const WOOD_GLSL = `
varying vec3 vWp; varying vec3 vWn; uniform vec3 wO, wU, wW; uniform float wKind, wSeed;
float woodShade() {
  vec3 q = vWp - wO, v = cross(wW, wU); float la = dot(q, wU), lc = dot(q, wW), lb = dot(q, v), g, f;
  float fib = .025 * sin(2.1 * lb + 4. * sin(.021 * la + wSeed)) + .02 * sin(5.3 * lb + 1.7 * lc + 3. * sin(.013 * la));
  if (wKind > 1.5 && abs(dot(normalize(vWn), wW)) < .5) f = mod(lc / 1.4, 2.) < 1. ? .98 : .7;
  else if (wKind > 1.5) { g = lb / 26. + 1.1 * sin(la / 210. + wSeed) + .55 * sin(lb / 43. + la / 390. + 2. * wSeed) + .15 * sin(la / 47.); f = .97 - .13 * pow(fract(g), 2.); }
  else { float b = lb - 23. * sin(wSeed), c = lc + 55. + 25. * sin(3. * wSeed) + .035 * la + 3. * sin(la / 130. + wSeed);
    g = sqrt(b * b + c * c) / 4.6 + .35 * sin(la / 90. + 2. * wSeed) + .2 * sin(lb / 11. + la / 60.); f = 1.02 - .38 * pow(fract(g), 3.); }
  return f + fib;
}`;
function realMat(p) {
  if (p.mats.real) return p.mats.real;
  const l = REAL.looks[p.name] ?? { rgb: [p.defaultColor.r, p.defaultColor.g, p.defaultColor.b], rough: .5, metal: 0, glass: 0, wood: 0 }, s = p.mats.shaded;
  const m = new THREE.MeshStandardMaterial({ roughness: l.rough, metalness: l.metal, vertexColors: true, envMap: realStudio(), envMapIntensity: l.metal ? 1 : .55,
    stencilWrite: s.stencilWrite, stencilZPass: s.stencilZPass, polygonOffset: s.polygonOffset, polygonOffsetFactor: 1, polygonOffsetUnits: 1, side: s.side });
  m.userData = { rgb: new THREE.Color(...l.rgb), glass: l.glass };
  if (l.wood) {
    const [o, u, w] = boardFrame(p);
    m.onBeforeCompile = sh => {
      Object.assign(sh.uniforms, { wO: { value: o }, wU: { value: u }, wW: { value: w }, wKind: { value: l.wood }, wSeed: { value: 1.7 * p.index + 1 } });
      sh.vertexShader = 'varying vec3 vWp; varying vec3 vWn;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvWp = position; vWn = normal;');
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\n' + WOOD_GLSL).replace('#include <color_fragment>', '#include <color_fragment>\ndiffuseColor.rgb *= woodShade();');
    };
    m.customProgramCacheKey = () => 'wood';
  }
  p.mats.real = clipMat(m);
  return m;
}
