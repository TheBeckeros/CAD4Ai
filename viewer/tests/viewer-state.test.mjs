// Regression tests for the actual classic-script helpers. No renderer or GPU needed.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { threeFile, skipUnlessThree } from './three_path.mjs';
skipUnlessThree('viewer-state.test.mjs');
const THREE = await import(pathToFileURL(threeFile).href);
const part = name => readFileSync(new URL('../appjs/' + name + '.js', import.meta.url), 'utf8');
function slice(name, from, to) {
  const text = part(name), a = text.indexOf(from), b = text.indexOf(to, a + 1);
  assert(a >= 0 && b > a, from);
  return text.slice(a, b);
}
const run = (env, src) => new Function(...Object.keys(env), src)(...Object.values(env));
const selection = slice('04-select', 'function pickAt', '// ---- highlighting');
const tiny = slice('04-select', 'function tinyOnScreen', '/** Finds the feature');
const world = slice('01-core', 'function partWorldMatrix', 'const dirToWorld');
const screen = slice('04-select', 'function toScreen', 'function visibleAt');
const model = { parts: [] };
for (const camera of [new THREE.OrthographicCamera(-5, 5, 5, -5, .1, 100), new THREE.PerspectiveCamera(60, 1, .1, 100)]) {
  camera.position.z = 10;
  camera.updateMatrixWorld();
  const mesh = new THREE.Mesh(), parent = new THREE.Group();
  parent.position.set(1, 0, 0);
  parent.rotation.z = Math.PI / 2;
  parent.add(mesh);
  let updated = 0;
  const old = mesh.updateWorldMatrix.bind(mesh);
  mesh.updateWorldMatrix = (...args) => { updated++; old(...args); };
  const points = [[-1, 0, 0], [1, 0, 3]];
  const distant = new THREE.Mesh();
  distant.position.x = 50;
  const bbox = new THREE.Box3(new THREE.Vector3(-1, -1, 0), new THREE.Vector3(1, 1, 3));
  model.parts = [
    { index: 0, visible: true, mesh, bbox, an: { verts: [{ p: points[0], id: 2 }], edges: [{ id: 4, points }] } },
    { index: 1, visible: true, mesh: distant, bbox, get an() { throw Error('distant part should have been skipped'); } },
  ];
  let clipped = false;
  const pick = run({ THREE, model, camera, faceHit: () => null, eventPx: e => e, visibleAt: () => !clipped, tool: 'select', view: { clientWidth: 1000, clientHeight: 1000 } },
    world + screen + tiny + selection + 'return pickAt;');
  const pixel = (x, y, z) => {
    const v = new THREE.Vector3(x, y, z).project(camera);
    return { x: 500 * (1 + v.x), y: 500 * (1 - v.y), w: 1000, h: 1000 };
  };
  const edge = pick(pixel(1, 0, 1.5), 'auto');
  assert.equal(edge.id, 4);
  assert.equal(updated, 1, 'one world matrix update per part');
  assert(new THREE.Vector3(...edge.local).distanceTo(new THREE.Vector3(0, 0, 1.5)) < 1e-8);
  const point = pixel(1, -1, 0);
  point.x += 8;
  assert.equal(pick(point, 'auto').id, 2, 'snap tolerance extends beyond projected bounds');
  clipped = true;
  assert.equal(pick(point, 'auto'), null);
  assert.equal(pick(pixel(4, 4, 0), 'edge'), null);
  // seen from far away nobody aims at a corner: the part under the cursor is meant, and a tiny neighbour is left alone
  clipped = false;
  camera.zoom = 0.004; camera.updateProjectionMatrix();
  const hit = { part: 0, faceId: 7, local: [0, 0, 3], normal: [0, 0, 1], world: new THREE.Vector3(1, 0, 3) };
  assert.equal(pick(pixel(1, 0, 1.5), 'auto', hit).type, 'part');
  assert.equal(pick(pixel(1, 0, 1.5), 'auto'), null);
  assert.equal(pick(pixel(1, 0, 1.5), 'vertex').type, 'vertex', 'asked for by the filter');
  camera.zoom = 1; camera.updateProjectionMatrix();
}

const staging = slice('02-model', 'function partMaterials', 'async function loadModel');
let disposed = 0;
function buildPart(src) {
  if (src.fail) throw new Error('bad mesh');
  const hl = new THREE.BufferGeometry();
  hl.addEventListener('dispose', () => disposed++);
  return { ...src, pose: new THREE.Group(), geo: new THREE.BufferGeometry(), faceHl: new Map([[0, hl]]),
    edgesObj: new THREE.LineSegments(), mats: {}, cap: new THREE.Mesh() };
}
const { stageParts, partState, disposePart } = run({ DASH: false, buildPart, clipMats: new Set(), model },
  'let meshAn = new Map(), meshAnOld = new Map(); const PALETTE = [1, 2];' + staging + 'return { stageParts, partState, disposePart };');
const src = { path: ['frame'], name: 'pin' };
const oldParts = model.parts;
assert.throws(() => stageParts([src, { fail: true }]), /bad mesh/);
assert.equal(model.parts, oldParts);
assert.equal(disposed, 1, 'clean up incomplete replacement');
const parts = stageParts([src, src, { name: 'pin', path: ['arm'] }]);
const saved = Object.fromEntries(parts.map((p, i) => [p.stateKey, i]));
assert.deepEqual(parts.map(p => partState(saved, p)), [0, 1, 2]);
assert.equal(partState({ pin: 'legacy' }, parts[0]), 'legacy');
{ // a part whose mesh, place and colour stayed is taken over, a changed one is built; a failed load disposes no taken one
  const s = (name, sig) => ({ name, path: [], sig, color: 1 });
  model.parts = stageParts([s('a', 'A'), s('b', 'B')]);
  for (const p of model.parts) p.sig += '';
  const before = disposed;
  assert.throws(() => stageParts([s('a', 'A'), { name: 'c', path: [], fail: true }]), /bad mesh/);
  assert.equal(disposed, before, 'the part on screen stays whole when the new model fails');
  const next = stageParts([s('b', 'B2'), s('a', 'A')]);
  assert(next[1] === model.parts[0] && next[0] !== model.parts[1]);
}
parts.forEach(disposePart);
assert.equal(disposed, 4);

let notes = [{ id: '1', number: 1, status: 'open', statusNote: 'before' }], draws = 0;
const told = [];
const loadNotes = run({ api: async () => notes, renderNotes() { draws++; }, renderPins() {}, renderWaiting() {}, TK: { noteWords: null }, toast: t => told.push(t) },
  'let notes; ' + slice('26-talk', 'function noteNews', 'async function replyNote') + slice('07-versions', 'async function loadNotes', 'function noteAnchor') + 'return loadNotes;');
await loadNotes(true);
await loadNotes(false);
notes = [{ ...notes[0], statusNote: 'after' }];
await loadNotes(false);
assert.equal(draws, 2);
assert.deepEqual(told, ['Pin 1, Claude: after'], 'new words of Claude are said once, old ones not at all');
notes = [{ ...notes[0], reached: 'claude' }];
await loadNotes(false); await loadNotes(true);
assert.deepEqual(told.slice(1), ['Claude has comment 1 ✔'], 'that a message carried it is said once');

{ // a link of a flat linkage follows its table between the rows and stops at the ends (cadtools/linkage.py)
  const { tableValue } = run({}, slice('11-motion', 'function tableValue', 'function jointValue') + 'return { tableValue };');
  const t = [[-10, 5], [0, 0], [4, -2], [20, -2]];
  assert.deepEqual([-99, -10, -5, 0, 1, 4, 12, 20, 99].map(x => tableValue(t, x)), [5, 5, 2.5, 0, -0.5, -2, -2, -2, -2]);
}
// Vertex colours that come out as they are are not sent to the graphics card again: every update of the model did, for all parts, which also
// broke all merged chunks (19-batch). A colour painted over them (a map, paint) is still taken away.
{
  const src = part('06-parts').replace(/\r\n/g, '\n');
  const resetVertexColors = run({ THREE }, src.slice(src.indexOf('const ownColor'), src.indexOf('function applyPartLook')) + 'return resetVertexColors;');
  const geo = new THREE.BufferGeometry(), color = new THREE.Color(0x336699), at = geo.attributes;
  geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(9).fill(1), 3));
  geo.setAttribute('faceId', new THREE.BufferAttribute(new Float32Array([0, 0, 1]), 1));
  const p = { geo, color, defaultColor: color.clone(), baseCol: null, paint: new Map(), paintRev: 0, vSig: '' };
  resetVertexColors(p); assert.equal(at.color.version, 0); assert(p.vSig);
  at.color.array[4] = 0.2; resetVertexColors(p); assert.equal(at.color.version, 1); assert.deepEqual([...at.color.array], Array(9).fill(1));
  p.paint.set(1, 0xff0000); resetVertexColors(p); assert.equal(at.color.version, 2);
  assert.deepEqual([...at.color.array].slice(6), [1, 0, 0]); assert(p.vtint);
  resetVertexColors(p); assert.equal(at.color.version, 2);
}
console.log('OK (picking, staged swap, per-instance state, disposal, note updates, vertex colours)');
