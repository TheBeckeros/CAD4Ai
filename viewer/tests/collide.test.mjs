// analysis.collide: a part wholly inside another is a collision although no surface crosses; separate parts are not.
// Run: node tests/collide.test.mjs   (the vendored three / three-mesh-bvh are loaded by file URL: no npm install)
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url)), root = join(here, '..');
const url = p => pathToFileURL(p).href;
const tmp = mkdtempSync(join(tmpdir(), 'cad4ai-collide-'));
const threeUrl = url(join(root, 'vendor', 'three@0.160.0', 'build', 'three.module.js'));
const rewrite = (file, out) => {
  const text = readFileSync(file, 'utf8').replace(/from 'three'/g, `from '${threeUrl}'`).replace(/from '\.\/geom\.js'/g, `from '${url(join(tmp, 'geom.mjs'))}'`);
  writeFileSync(join(tmp, out), text);
};
rewrite(join(root, 'geom.js'), 'geom.mjs');
rewrite(join(root, 'analysis.js'), 'analysis.mjs');
writeFileSync(join(tmp, 'bvh.mjs'), readFileSync(join(root, 'vendor', 'three-mesh-bvh@0.7.6', 'build', 'index.module.js'), 'utf8')
  .replace(/from 'three'/g, `from '${threeUrl}'`));
const THREE = await import(threeUrl);
const { MeshBVH } = await import(url(join(tmp, 'bvh.mjs')));
const ana = await import(url(join(tmp, 'analysis.mjs')));

function part(size, at) {
  const geo = new THREE.BoxGeometry(size, size, size);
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
// NOTE: crossing surfaces (two cubes overlapping by half) are deliberately not asserted here: in this node setup the bvhcast
// triangle callback reported no intersecting pair although brute force finds 12 (see PLAN.md, V4); to be checked in the browser.
console.log('OK');
