// batchTick (appjs/19-batch.js): resting parts are merged, a moving one stands alone without breaking its chunk again and
// again, a changed look breaks it at once, and nothing flips to and fro. Run: node tests/batch.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { threeFile, skipUnlessThree } from './three_path.mjs';
skipUnlessThree('batch.test.mjs');
const THREE = await import(pathToFileURL(threeFile).href);
const src = readFileSync(new URL('../appjs/19-batch.js', import.meta.url), 'utf8');
const scene = new THREE.Scene(), model = { parts: [] }, clipMats = new Set(), capMat = new THREE.MeshBasicMaterial();
const BATCH = { min: 3, size: 100, rest: 400, maxTris: 1e6, layer: 7, on: true, parts: null, chunks: [] };
const { batchTick } = new Function('THREE', 'scene', 'model', 'clipMats', 'BATCH', 'raycaster', 'invalidate', 'clipMat', 'threadShader', 'capOf',
  src + '; return { batchTick };')(THREE, scene, model, clipMats, BATCH, new THREE.Raycaster(), () => {}, m => { clipMats.add(m); return m; }, null, g => new THREE.Mesh(g, capMat));
function part(x) {
  const geo = new THREE.BoxGeometry(1, 1, 1), n = geo.attributes.position.count;
  geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(n * 3).fill(1), 3));
  const mat = new THREE.MeshStandardMaterial({ color: 0x336699, vertexColors: true });
  const mesh = new THREE.Mesh(geo, mat), cap = new THREE.Mesh(geo), edgesObj = new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial());
  cap.visible = false;
  const group = new THREE.Group(), pose = new THREE.Group();
  group.add(mesh, cap, edgesObj); pose.matrixAutoUpdate = false; pose.add(group); scene.add(pose); group.position.x = x;
  return { geo, mesh, cap, edgesObj, group, pose, mat, mats: { shaded: mat, matcap: null }, an: { nTri: 12, open: false } };
}
model.parts = [0, 2, 4, 6].map(part);
model.parts.forEach((p, i) => { p.index = i; });
const [a, b, c, d] = model.parts, ch = () => BATCH.chunks[0];
let t = 1000;
const run = (ms, step = () => {}) => { for (const end = t + ms; t < end; t += 16) { step(); batchTick(t); } };
batchTick(t); assert.equal(ch().objs, null, 'nothing is merged before it has rested');
run(600);
assert.equal(ch().set.size, 4);
assert.equal(model.parts.filter(p => p.pose.parent).length, 0, 'merged parts leave the scene');
const box = new THREE.Box3().setFromBufferAttribute(ch().objs[0].objs[0].geometry.attributes.position);
assert(Math.abs(box.min.x + 0.5) < 1e-6 && Math.abs(box.max.x - 6.5) < 1e-6, 'the copy stands where the parts stand');

// a section that is turned on (the fill of every part becomes visible) needs no new merge: it did, and cost 500 ms on a house and
// two draw calls a part from then on. A part the section leaves whole is merged apart from the others.
{
  const was = ch().objs, cap = was[0].cap;
  assert(cap && cap.geometry === was[0].objs[0].geometry && cap.material === capMat && cap.parent === scene, 'the chunk has cut faces of its own');
  for (const p of model.parts) p.cap.visible = true;
  run(1000);
  assert.equal(ch().objs, was, 'the section does not break the chunk');
  assert.equal(model.parts.filter(p => p.pose.parent).length, 0);
  a.uncut = b.uncut = true; run(1000);
  assert.deepEqual(ch().objs.map(g => [g.parts.length, !!g.cap]).sort(), [[2, false], [2, true]]);
  assert(ch().objs.find(g => !g.cap).objs.every(o => o.material.clippingPlanes === null));
  a.uncut = b.uncut = false; for (const p of model.parts) p.cap.visible = false;
  run(1000); assert.equal(ch().objs.length, 1);
}

let builds = 0, last = null;
const count = () => { if (ch().objs && ch().objs !== last) { builds++; last = ch().objs; } };
last = ch().objs;
run(4000, () => { for (const p of [b, c]) p.pose.matrix.elements[13] += 0.1; count(); });   // a joint moves two parts
assert.deepEqual(ch().objs.map(g => g.parts.length).sort(), [2, 2], 'what moves together is one object');
assert(builds <= 1, `one rebuild, not ${builds}`);
scene.updateMatrixWorld();
const moving = ch().objs.find(g => g.parts[0] === b), y = b.pose.matrix.elements[13];
assert(y > 10 && Math.abs(moving.objs[0].matrixWorld.elements[13] - y) < 1e-9 && Math.abs(b.mesh.matrixWorld.elements[13] - y) < 1e-9, 'the copy and the ray target follow');
run(4000, () => { b.pose.matrix.elements[13] -= 0.1; count(); });   // now it leaves the other
assert.equal(ch().set.size, 2);
assert(b.pose.parent === scene && c.pose.parent === scene && !a.pose.parent);
assert(builds <= 2, `${builds} rebuilds`);
builds = 0; run(4000, () => { c.mat.opacity = 1; c.mat.color.r = (c.mat.color.r + 0.01) % 1; count(); });   // a colour being dragged
assert(builds <= 1, `${builds} rebuilds`);
b.pose.matrix.identity(); c.pose.matrix.identity();
c.mat.color.g = 0.5; a.mat.color.g = 0.5;
run(4000); assert.equal(ch().set.size, 4, 'after a rest all are together');

c.mat.color.set(0xff0000); batchTick(t);
assert.equal(ch().objs, null, 'a new colour shows at once');
assert.equal(scene.children.length, 4);
run(1000); assert.equal(ch().set.size, 4);
for (const p of [a, b, c]) p.group.visible = false;
run(1000); builds = 0; last = ch().objs;
run(5000, count); assert.equal(builds, 0, 'a chunk with one visible part comes to rest');
assert(d.pose.parent === scene, 'and that part is drawn');
model.parts = [d]; batchTick(t); assert.equal(BATCH.chunks.length, 0);
console.log('OK');
