// analysis.collide: a part wholly inside another is a collision although no surface crosses; separate parts are not.
// Run: node tests/collide.test.mjs   (the vendored three / three-mesh-bvh are loaded by file URL: no npm install)
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url)), root = join(here, '..');
const url = p => pathToFileURL(p).href;
const tmp = mkdtempSync(join(tmpdir(), 'cad4ai-collide-'));
import { threeFile, bvhFile, skipUnlessThree } from './three_path.mjs';
skipUnlessThree('collide.test.mjs');
const threeUrl = url(threeFile);
const rewrite = (file, out) => {
  const text = readFileSync(file, 'utf8').replace(/from 'three'/g, `from '${threeUrl}'`).replace(/from 'three-mesh-bvh'/g, `from '${url(join(tmp, 'bvh.mjs'))}'`).replace(/from '\.\/geom\.js'/g, `from '${url(join(tmp, 'geom.mjs'))}'`);
  writeFileSync(join(tmp, out), text);
};
rewrite(join(root, 'geom.js'), 'geom.mjs');
rewrite(join(root, 'analysis.js'), 'analysis.mjs');
writeFileSync(join(tmp, 'bvh.mjs'), readFileSync(bvhFile, 'utf8')
  .replace(/from 'three'/g, `from '${threeUrl}'`));
const THREE = await import(threeUrl);
const { MeshBVH } = await import(url(join(tmp, 'bvh.mjs')));
const ana = await import(url(join(tmp, 'analysis.mjs')));
rmSync(tmp, { recursive: true, force: true });

function part(size, at) {
  const geo = new THREE.BoxGeometry(...(Array.isArray(size) ? size : [size, size, size]));
  geo.computeBoundingBox();
  geo.boundsTree = new MeshBVH(geo);
  const mw = new THREE.Matrix4().makeTranslation(...at);
  return { geo, mw };
}
const big = part(20, [0, 0, 0]);
const inner = ana.collide(big, part(6, [0, 0, 0]), 0);
assert(inner, 'a cube inside a bigger cube must be reported');
assert(inner.insideB.size > 0 && inner.depth > 0, 'the small one is inside the big one');
assert.equal(ana.collide(part(6, [0, 0, 0]), big, 0)?.insideA.size > 0, true, 'the same the other way round');
assert.equal(ana.collide(big, part(6, [40, 0, 0]), 0), null, 'separate parts do not collide');
const cross = ana.collide(big, part(10, [10, 0, 0]), 0);   // overlapping by half: the surfaces cross
assert(cross && cross.touchA.size > 0 && cross.touchB.size > 0, 'crossing surfaces must be found');
const cross2 = ana.collide(big, part(10, [8, 3, 2]), 0);
assert(cross2 && cross2.touchA.size > 0, 'an off-centre crossing too');
const bars = [part([20, 2, 2], [0, 0, 0]), part([2, 20, 2], [0, 0, 0])];
for (const [a, b] of [bars, [...bars].reverse()]) {
  const crossing = ana.collide(a, b, 0.01);
  assert(crossing && crossing.depth > 0.01, 'perpendicular bars overlap without a vertex inside either bar');
}
for (const at of [[15, 0, 0], [15, 15, 0], [15, 15, 15]]) {
  const contact = ana.collide(big, part(10, at), 0.01);
  assert(contact && contact.depth === 0 && !contact.uncertain, 'face, edge and corner contacts remain contacts');
}
const coincident = ana.collide(big, part(20, [0, 0, 0]), 0.01);
assert(coincident && coincident.depth > 0.01, 'coincident solids share volume even if no vertex is strictly inside');
const shallow = ana.collide(big, part(10, [14.999, 0, 0]), 0.01);
assert(shallow && shallow.depth <= 0.01 && !shallow.uncertain, 'overlap below tolerance stays a contact');
console.log('OK');

// Use the browser integration with explicit animation and clock state.
const panel = readFileSync(join(root, 'appjs', '12-analysis.js'), 'utf8');
const collisionCode = panel.slice(panel.indexOf('function partMatrix('), panel.indexOf('function onPoseChange('));
const colTol = { value: '0.01' }, colLive = { checked: true }, colList = { classList: { toggle() {} } };
const ui = { colTol, colLive, colList };
const model = { exact: false, parts: [] };
const state = { homeContacts: null, livePairs: null, liveT: -Infinity, liveTimer: null };
let now = 0, pending, matrices = 0, queries = 0;
const env = {
  THREE, ana: { ...ana, collide: (...args) => { queries++; return ana.collide(...args); } },
  anaState: state, model, motion: { def: {} }, $: id => ui[id], applyPartLook() {}, esc: x => x,
  partWorldMatrix: i => { matrices++; return model.parts[i].mw; },
  performance: { now: () => now },
  setTimeout: fn => { pending = fn; return 1; }, clearTimeout: () => { pending = null; },
};
const { liveCollisions, pairs } = new Function(...Object.keys(env), `${collisionCode}; return { liveCollisions, pairs };`)(...Object.values(env));
const groupAt = x => ({ position: new THREE.Vector3(x, 0, 0) });
function scenePart(index, x, size, visible = true) {
  const p = part(size, [x, 0, 0]);
  return { ...p, index, name: String(index), group: groupAt(x), an: { open: false }, bbox: p.geo.boundingBox, visible };
}
const fixed = scenePart(0, 0, 20), moving = scenePart(1, 13, 6);
model.parts = [fixed, moving];
liveCollisions();
assert.match(colList.innerHTML, /no new/);
now = 10;
moving.mw.makeTranslation(0, 0, 0);
liveCollisions();
assert.equal(typeof pending, 'function', 'the pose inside the throttle window is queued');
now = 120;
pending();
assert.match(colList.innerHTML, /0 ↔ 1 \(interference\)/, 'the home contact becomes a fully enclosed live interference');
assert.equal(moving.alert, true);
const before = queries;
now = 240;
liveCollisions();
assert.equal(queries, before, 'unchanged relative poses reuse their collision result');
now = 360;
moving.mw.makeTranslation(60, 0, 0);
liveCollisions();
assert.equal(moving.alert, false);

// a pair that is slow to measure: only the quick test while it moves, the full measurement once it stands still
env.ana.collide = (...args) => { queries++; now += 50; return ana.collide(...args); };
Object.assign(state, { homeContacts: null, livePairs: null, liveT: -Infinity, poseT: -Infinity });
moving.mw.makeTranslation(13, 0, 0);
liveCollisions();
pending = null;
const measured = queries;
for (let step = 1; step <= 5; step++) {
  now += 200; state.poseT = now;
  moving.mw.makeTranslation(13 - step, 0, 0);   // pushed into the fixed part: both surfaces still meet
  liveCollisions();
}
assert.equal(queries, measured, 'a slow pair is not measured while it moves');
assert.match(colList.innerHTML, /1 pair\(s\) are measured when the motion stops/);
assert.equal(typeof pending, 'function', 'the measurement after the motion is queued');
now += 150;
pending();
assert.equal(queries, measured + 1, 'measured once, the home pose is remembered');
assert.match(colList.innerHTML, /0 ↔ 1 \(interference\)/);

model.parts = Array.from({ length: 700 }, (_, i) => ({ index: i, mw: new THREE.Matrix4().makeTranslation(i * 3, 0, 0),
  bbox: fixed.bbox, visible: i !== 4 }));
matrices = 0;
const candidates = pairs(false);
assert.equal(matrices, 699, 'candidate selection updates the matrix once per visible part');
assert(candidates.some(({ a, b }) => a.index === 0 && b.index === 6));
assert(candidates.every(({ a, b }) => b.index - a.index <= 6 && a.visible && b.visible));
console.log('OK (live collision and candidate selection)');

// overhang bed: one build plate for the assembly (a cube floating 10 mm above another is not resting on the bed)
const g1 = part(10, [0, 0, 0]).geo, g2 = part(10, [0, 0, 0]).geo;
const up = new THREE.Vector3(0, 0, 1);
const floorW = Math.min(ana.lowest(g1, up, 0), ana.lowest(g2, up, 20));            // second cube placed 20 mm higher
assert.equal(floorW, -5);
const h2own = ana.heights(g2, up, 20);                                              // its own bed: its lowest vertex is 0
assert.equal(Math.min(...h2own), 0);
const h2common = ana.heights(g2, up, 20, floorW);                                   // the shared bed: it floats 20 mm up
assert.equal(Math.min(...h2common), 20);
console.log('OK (bed)');
