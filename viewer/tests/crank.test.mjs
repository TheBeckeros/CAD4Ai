// crankSolve / crankDrag (appjs/11-motion.js): the crank linkage stays closed over a full turn, a drag passes the dead
// centres in the direction it was turning. Run: node tests/crank.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { threeFile, skipUnlessThree } from './three_path.mjs';

skipUnlessThree('crank.test.mjs');
const here = dirname(fileURLToPath(import.meta.url));
const THREE = await import(pathToFileURL(threeFile).href);
const src = readFileSync(join(here, '..', 'appjs', '11-motion.js'), 'utf8').replace(/\r\n/g, '\n');
const a = src.indexOf('function crankSolve('), b = src.indexOf('function jointValue(', a);
assert(a > 0 && b > a, 'crank helpers not found');
const { crankSolve, crankDrag } = new Function('THREE', `${src.slice(a, b)}; return { crankSolve, crankDrag };`)(THREE);

const V = v => new THREE.Vector3(...v);
const cases = [   // top dead centre; modelled at 90 deg; slide line offset; slider below the crank
  { center: [0, 0, 0], axis: [1, 0, 0], pin: [0, 0, 25], wrist: [0, 0, 125], slide: [0, 0, 1] },
  { center: [0, 0, 0], axis: [1, 0, 0], pin: [0, -25, 0], wrist: [0, 0, Math.sqrt(1e4 - 625)], slide: [0, 0, 1] },
  { center: [5, 1, 2], axis: [1, 0, 0], pin: [5, 1, 27], wrist: [5, 9, 110], slide: [0, 0, 1] },
  { center: [0, 0, 0], axis: [0, 1, 0], pin: [20, 0, 0], wrist: [-60, 0, 0], slide: [1, 0, 0] },
];
for (const c of cases) {
  const L = V(c.pin).distanceTo(V(c.wrist));
  const h = crankSolve(c, 0);
  assert(Math.abs(h.slider) < 1e-9 && Math.abs(h.rod) < 1e-9, 'home pose must be zero');
  for (let t = 0; t <= 360; t += 5) {
    const r = crankSolve(c, t), pin = V(c.pin).sub(V(c.center)).applyAxisAngle(V(c.axis), t * Math.PI / 180).add(V(c.center));
    const w = V(c.wrist).addScaledVector(V(c.slide), r.slider);
    assert(Math.abs(pin.distanceTo(w) - L) < 1e-9, `rod length changes at ${t}`);
    // the rod turned by r.rod about the wrist must end on the crank pin
    const end = V(c.pin).sub(V(c.wrist)).applyAxisAngle(V(c.axis), r.rod * Math.PI / 180).add(w);
    assert(end.distanceTo(pin) < 1e-9, `rod leaves the pin at ${t}`);
  }
}
const c0 = cases[0];
const stroke = Math.max(...Array.from({ length: 361 }, (_, t) => -crankSolve(c0, t).slider));
assert(Math.abs(stroke - 50) < 1e-9);

// pull the slider down past the bottom and up again: the crank goes round, it does not turn back
let v = 0, dir = 1;
const pull = y => { const n = crankDrag(v, dir, t => Math.abs(crankSolve(c0, t).slider - y) * 4); if (n !== v) dir = Math.sign(n - v); v = n; };
for (let y = -2; y >= -60; y -= 2) pull(y);
assert(Math.abs(v - 180) < 3, `bottom dead centre: ${v}`);
v = 180;
for (let y = -48; y <= 10; y += 2) pull(y);
assert(Math.abs(v - 360) < 8, `round to the top: ${v}`);
for (let i = 0; i < 20; i++) { const q = v; pull(10); assert(Math.abs(v - q) < 5, 'must not run away while the cursor rests'); }
// turning back in mid stroke is followed
v = 90; dir = 1; const mid = crankSolve(c0, 90).slider;
pull(mid + 5); assert(v < 90 && v > 70, `mid-stroke reversal: ${v}`);
console.log('OK');
