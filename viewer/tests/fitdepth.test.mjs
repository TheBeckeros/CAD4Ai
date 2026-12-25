// fitDepth (appjs/03-view.js): the depth buffer's step at the model stays well under a plate's thickness, wherever the
// camera is. A restored tab kept near = 0.01 mm: 25 mm steps at 5 m. Run: node tests/fitdepth.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'appjs', '03-view.js'), 'utf8').replace(/\r\n/g, '\n');
const a = src.indexOf('function fitDepth()'), body = src.slice(a, src.indexOf('\n}\n', a) + 2);
assert(a > 0);
const vec = x => ({ x, distanceTo: o => Math.abs(x - o.x) });
function run(cam, target, center, radius) {
  const persp = { near: 0.01, far: 1e7, updateProjectionMatrix() {}, position: vec(cam) };
  new Function('camera', 'persp', 'ortho', 'model', 'controls', `${body}; fitDepth();`)(persp, persp, {}, { center: vec(center), radius }, { target: vec(target) });
  return persp;
}
for (const [cam, target, center, r] of [[5000, 0, 0, 1000], [300, 290, 0, 1000], [50000, 0, 0, 10], [1.5, 1, 0, 1000], [200, 0, 0, 50]]) {
  const p = run(cam, target, center, r), look = Math.abs(cam - target);
  assert(p.near <= look / 100 || p.near < Math.abs(cam - center) - r, 'nothing looked at is cut away');
  assert(p.far > Math.abs(cam - center) + r, 'the whole model fits');
  const step = look * look / (p.near * 2 ** 24);
  assert(step < look * 3e-5, `depth step ${step} mm at ${look} mm`);
}
{ // from outside, near lies just before the model: a sheet of 1 mm at 40 m has a front and a back (a section's fill came through it)
  const persp = { near: 0.01, far: 1e7, updateProjectionMatrix() {}, position: vec(40000) };
  const run2 = (explode, s) => new Function('camera', 'persp', 'ortho', 'model', 'controls', 'explode', 'xplan', `${body}; fitDepth();`)(persp, persp, {},
    { center: vec(0), radius: 10000, bbox: { distanceToPoint: p => p.x - 9000 } }, { target: vec(0) }, explode, { s });
  run2(0, 0);
  assert(persp.near < 40000 - 9000 - 2000 && 31000 ** 2 / (persp.near * 2 ** 24) < 0.01, 'near ' + persp.near);
  run2(1, 0); assert(persp.near <= 3000, 'exploded parts are not cut away');
}
console.log('OK');
