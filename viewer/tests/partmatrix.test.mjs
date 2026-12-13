// toWorld / toLocal / dirToWorld (appjs/01-core.js): a part inside rotated and moved groups converts points and
// directions with its whole placement, not only the explode translation. Run: node tests/partmatrix.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
import { threeFile, bvhFile, skipUnlessThree } from './three_path.mjs';
skipUnlessThree('partmatrix.test.mjs');
const threeURL = pathToFileURL(threeFile).href;
const THREE = await import(threeURL);
const src = readFileSync(join(here, '..', 'appjs', '01-core.js'), 'utf8').replace(/\r\n/g, '\n');
const a = src.indexOf('function partWorldMatrix(p)');
const b = src.indexOf('const dirToWorld', a);
assert(a > 0 && b > a, 'helpers not found');
const code = src.slice(a, src.indexOf('\n', b) + 1);

// a part (mesh) in its own group (explode offset) inside a parent group that an animation turned 90 deg about Z and moved
const parent = new THREE.Group(), group = new THREE.Group(), mesh = new THREE.Mesh();
parent.add(group); group.add(mesh);
parent.rotation.z = Math.PI / 2; parent.position.set(0, 1, 0); group.position.set(1, 0, 0);
const model = { parts: [{ mesh, group }] };
const { toWorld, toLocal, dirToWorld } = new Function('THREE', 'model', `${code}; return { toWorld, toLocal, dirToWorld };`)(THREE, model);

const w = toWorld(0, [2, 0, 0]);          // (2,0,0) + group (1,0,0) = (3,0,0) in the parent; turned 90 deg -> (0,3,0); moved -> (0,4,0)
assert.deepEqual([w.x, w.y, w.z].map(v => Math.round(v * 1e6) / 1e6), [0, 4, 0]);
const l = toLocal(0, w);
assert.deepEqual([l.x, l.y, l.z].map(v => Math.round(v * 1e6) / 1e6), [2, 0, 0], 'a picked point must come back as the same local point');
const d = dirToWorld(0, [1, 0, 0]);
assert.deepEqual([d.x, d.y, d.z].map(v => Math.round(v * 1e6) / 1e6), [0, 1, 0], 'directions turn with the part');
// the old translation-only conversion gave (3,0,0) for the point: it is not what the screen shows
assert.notDeepEqual([w.x, w.y, w.z].map(Math.round), [3, 0, 0]);
console.log('OK');

// A section through a translated, rotated part also uses its complete placement.
const pos = readFileSync(join(here, '..', 'appjs', '06-parts.js'), 'utf8');
const outlineCode = pos.slice(pos.indexOf('function sectionRange('), pos.indexOf('function setSectionOn('));
const geo = new THREE.BoxGeometry(2, 4, 6);
geo.computeBoundingBox();
const bvhSource = readFileSync(bvhFile, 'utf8').replace(/from 'three'/g, `from '${threeURL}'`);
const { MeshBVH } = await import('data:text/javascript;base64,' + Buffer.from(bvhSource).toString('base64'));
geo.boundsTree = new MeshBVH(geo);
Object.assign(model.parts[0], { index: 0, visible: true, bbox: geo.boundingBox, geo });
const section = { on: true, mode: 'y', d: 2 };
const normal = new THREE.Vector3(0, 1, 0);
const planes = [new THREE.Plane(normal, -section.d)];
const elements = { secOutline: { checked: true }, secInfo: { textContent: '' } };
const scene = new THREE.Scene(), lineMats = new Set();
let geometryDeletes = 0, materialDeletes = 0;
class TestLineGeometry extends THREE.BufferGeometry {
  setPositions(positions) { this.positions = positions; }
  dispose() { geometryDeletes++; super.dispose(); }
}
const lineMat = () => {
  const mat = new THREE.LineBasicMaterial();
  mat.addEventListener('dispose', () => { materialDeletes++; });
  lineMats.add(mat);
  return mat;
};
const env = { THREE, model, section, scene, lineMats, $: id => elements[id], activePlanes: () => planes,
  LineSegmentsGeometry: TestLineGeometry, LineSegments2: THREE.LineSegments, lineMat, fmtn: v => Math.round(v) };
const { sectionRange, buildOutline, outline } = new Function(...Object.keys(env),
  `let outlineObj = null; ${code}${outlineCode}; return { sectionRange, buildOutline, outline: () => outlineObj };`)(...Object.values(env));
assert.deepEqual(sectionRange(normal).map(Math.round), [1, 3]);
buildOutline();
assert.match(elements.secInfo.textContent, /outline 6 × 4 mm/);
const vertices = outline().geometry.positions;
assert(vertices.length);
for (let i = 1; i < vertices.length; i += 3) assert(Math.abs(vertices[i] - 2) < 1e-8);

planes.push(new THREE.Plane(new THREE.Vector3(1, 0, 0), 0));
buildOutline();
assert.equal(geometryDeletes, 1);
assert.equal(materialDeletes, 1);
assert.equal(lineMats.size, 1);
assert(outline().geometry.positions.filter((_, i) => i % 3 === 0).every(x => x >= -1e-8), 'additional clipping plane trims in world coordinates');

section.on = false;
buildOutline();
assert.equal(geometryDeletes, 2);
assert.equal(materialDeletes, 2);
assert.equal(scene.children.length, 0);
console.log('OK (posed section and resource disposal)');
