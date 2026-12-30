// CAD4Ai viewer part 01-core: scene, state, utilities.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
THREE.Mesh.prototype.raycast = acceleratedRaycast;
const $ = id => document.getElementById(id);
// the look (skin.js: Claude warm greys with the clay accent, or SolidCraft slate with its blue)
const SKIN3 = (window.CAD4AI_SKIN && window.CAD4AI_SKIN.three) || { bg: 0x262624, grid1: 0x55524b, grid2: 0x33322f,
  base: 0xa9a49a, hover: 0x7fa7d6, sel: 0xd97757, edge: 0x101210, axes: [0xe5655a, 0x7cbf8a, 0x7fa7d6], hub: 0xc2c0b6, cube: ['#33322f', '#4d4b46', '#faf9f5', 0x8e8c84] };
const BASE_COLOR = SKIN3.base;
const PALETTE = [SKIN3.base, 0x8ea3bd, 0xc79b80, 0x9db79a, 0xb79bb8, 0xc9b47f, 0x8fb5b1, 0xbb9090];
const C_HOVER = SKIN3.hover, C_SEL = SKIN3.sel;
const WHITE = new THREE.Color(1, 1, 1), ALERT = new THREE.Color(0xe5655a);

// =================================================================== scene
const view = $('view');
// ?dash=1: the dashboard beside SolidCraft, which draws the model. The same page without 3D: the parts come as a list
// (/api/partslist), nothing is rendered; see 18-dash.js
const DASH = new URLSearchParams(location.search).has('dash');
let dashSel = new Set();   // names of the parts selected in SolidCraft (18-dash.js)
const renderer = DASH
  ? { domElement: document.createElement('canvas'), shadowMap: {}, setPixelRatio() {}, setSize() {}, render() {} }
  : new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(devicePixelRatio);
renderer.localClippingEnabled = true;
view.appendChild(renderer.domElement);
const labelRenderer = new CSS2DRenderer();
labelRenderer.domElement.style.cssText = 'position:absolute;inset:0;pointer-events:none';
view.appendChild(labelRenderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(SKIN3.bg);
const persp = new THREE.PerspectiveCamera(35, 1, 0.01, 1e7);
const ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, -1e6, 1e6);
for (const c of [persp, ortho]) c.up.set(0, 0, 1);
let camera = persp;
// free 360° rotation like SolidWorks (OrbitControls stops at the poles)
const controls = new TrackballControls(camera, renderer.domElement);
controls.rotateSpeed = 3;
controls.zoomSpeed = 1.2;
controls.staticMoving = true;   // no inertia: the model stops where you let go
controls.keys = [];             // A/S/D are viewer shortcuts, not control modifiers
// TrackballControls keys are the actions (LEFT = rotate, MIDDLE = zoom, RIGHT = pan), values the button numbers: middle rotates, right or Ctrl + middle pans, wheel zooms
controls.mouseButtons = { LEFT: 1, MIDDLE: -1, RIGHT: -1 };
scene.add(new THREE.HemisphereLight(0xffffff, 0x3d3c38, 1.05));
const camLight = new THREE.DirectionalLight(0xffffff, 1.5);
camLight.position.set(0.6, 1, 0.8);
persp.add(camLight);
const camLight2 = camLight.clone();
ortho.add(camLight2);
scene.add(persp, ortho);
// world-fixed light from above that casts the optional shadows onto a ground plane
const sunLight = new THREE.DirectionalLight(0xffffff, 0);
sunLight.shadow.mapSize.set(2048, 2048);
sunLight.shadow.bias = -0.0004;
scene.add(sunLight, sunLight.target);
const ground = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ opacity: 0.45 }));
ground.receiveShadow = true; ground.visible = false;
scene.add(ground);

const grid = new THREE.GridHelper(1, 20, SKIN3.grid1, SKIN3.grid2);
grid.rotation.x = Math.PI / 2;
scene.add(grid);
const axes = new THREE.AxesHelper(1);
scene.add(axes);

const lineMats = new Set();
function lineMat(opts) {
  const m = new LineMaterial({ resolution: new THREE.Vector2(view.clientWidth, view.clientHeight), ...opts });
  lineMats.add(m);
  return m;
}
// matcap textures drawn once on a canvas: a soft clay look and a rim glow for X-ray
function matcapTex(stops) {
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d');
  const gr = g.createRadialGradient(100, 90, 4, 128, 128, 128);
  for (const [o, col] of stops) gr.addColorStop(o, col);
  g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
const MATCAP = {
  clay: matcapTex([[0, '#fbf8f2'], [0.35, '#d8d3c9'], [0.75, '#8d887f'], [1, '#3b3935']]),
  xray: (() => {
    const c = document.createElement('canvas'); c.width = c.height = 256;
    const g = c.getContext('2d'), gr = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    gr.addColorStop(0, '#000'); gr.addColorStop(0.55, '#0a0a0a'); gr.addColorStop(0.85, '#5b6f8c'); gr.addColorStop(1, '#c9dcf5');
    g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  })(),
};
let composer = null, gtao = null, renderPass = null;
// The planes that cut now (updateSection fills it). Every material that can be cut holds this one array and three.js looks at its
// length itself, so moving the cut or turning it on touches no material (a house has 23 000 of them).
const CLIP = [];
function clipMat(m) { m.clippingPlanes = CLIP; return m; }

function resize() {
  const w = view.clientWidth, h = view.clientHeight;
  renderer.setSize(w, h);
  labelRenderer.setSize(w, h);
  persp.aspect = w / h; persp.updateProjectionMatrix();
  updateOrthoFrustum();
  for (const m of lineMats) m.resolution.set(w, h);
  measDirty = true;
  if (composer) composer.setSize(w, h);
  controls.handleResize();
}
// a new size empties the canvas: draw in the same frame, otherwise the view blinks while a panel edge is dragged
new ResizeObserver(() => { resize(); if (!DASH) drawFrame(); }).observe(view);

// ================================================================= state
const model = { info: null, failed: null, parts: [], radius: 10, center: new THREE.Vector3(), bbox: null, source: '', exact: false };
let tool = 'select';
const selection = [];       // {type, part, id, local:[x,y,z]}
let region = null;          // the place circled with the Comment tool, not sent yet: {closed, hits, inside: [{part, share, h}], line, obj, at, edge}
const measurements = [];    // see addMeasurement
let measPicks = [];
let measSel = null;          // id of the selected dimension (label click or list click), Delete removes it
let measDirty = false;       // redraw all dimensions on the next frame (camera moved, display changed)
const section = { on: false, mode: 'z', flip: false, t: 0.5, d: 0, n: new THREE.Vector3(0, 0, 1), plane: new THREE.Plane(), az: 0, el: 90, extra: [], box: new THREE.Box3(),
  slab: 0, whole: new Set(), wholeFast: false };   // slab: only this many mm behind the plane stay; whole: stateKeys of parts that are not cut
const display = { edges: true, wire: false, grid: false, axes: false, look: 'shaded', shadow: false, ao: false, cube: true, triad: true, pivot: false, alpha: 0.4 }; // alpha: opacity of parts marked transparent
let explode = 0;
const xplan = { def: null, error: '', mode: 'radial', s: 0, playing: false, last: 0, modelPath: '', trails: new THREE.Group() };
scene.add(xplan.trails);
const motion = { def: null, error: '', byName: {}, values: {}, loose: {}, anims: [], anim: 0, playing: false, t: 0, last: 0, axes: new THREE.Group(), modelPath: '' };
let notes = [];
let noteFilter = 'all';
let activePin = null;

// ============================================================= utilities
const fmtTime = t => {   // today: the time; earlier: the day too
  const d = new Date(t * 1000), now = new Date();
  return d.toDateString() === now.toDateString() ? d.toLocaleTimeString('cs-CZ') : d.toLocaleString('cs-CZ', { day: 'numeric', month: 'numeric', ...(d.getFullYear() === now.getFullYear() ? {} : { year: 'numeric' }), hour: '2-digit', minute: '2-digit' });
};
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const r2 = x => Math.round(x * 100) / 100;
const arr = v => [r2(v.x), r2(v.y), r2(v.z)];
let toastT;
function toast(msg, err) {
  const t = $('toast'); t.textContent = msg; t.classList.toggle('err', !!err); t.style.display = 'block';
  clearTimeout(toastT); toastT = setTimeout(() => (t.style.display = 'none'), 2800);
}
async function api(path, body) {
  const res = await fetch(path, body === undefined ? { cache: 'no-store' } : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}
function partOffset(p) { return model.parts[p]?.group.position ?? new THREE.Vector3(); }
/** The part's whole placement in the world: the explode offset and every transform of the groups it hangs in (an animation
 * turns and moves parents too, not only the part), not just its translation. */
function partWorldMatrix(p) {
  const m = model.parts[p]?.mesh;
  if (!m) return new THREE.Matrix4();
  m.updateWorldMatrix(true, false);
  return m.matrixWorld;
}
const toWorld = (p, local) => new THREE.Vector3(...local).applyMatrix4(partWorldMatrix(p));
const toLocal = (p, world) => world.clone().applyMatrix4(partWorldMatrix(p).clone().invert());
const dirToWorld = (p, dir) => new THREE.Vector3(...dir).transformDirection(partWorldMatrix(p));
