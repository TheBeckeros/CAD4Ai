// toWorld / toLocal / dirToWorld (appjs/01-core.js): a part inside rotated and moved groups converts points and
// directions with its whole placement, not only the explode translation. Run: node tests/partmatrix.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
import { threeFile, skipUnlessThree } from './three_path.mjs';
skipUnlessThree('partmatrix.test.mjs');
const THREE = await import(pathToFileURL(threeFile).href);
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
