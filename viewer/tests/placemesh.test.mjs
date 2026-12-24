// placeAnalysis (geom.js): the analysis of a placed copy must equal the analysis of its moved vertices.
// Run: node tests/placemesh.test.mjs
import assert from 'node:assert/strict';
import { analyzeMesh, placeAnalysis, isRigid } from '../geom.js';

// a prism with a round side: planes, a cylinder, lines, arcs and corners
const n = 24, P = [], I = [], FR = [];
const ring = Array.from({ length: n + 1 }, (_, i) => { const a = Math.PI * i / n; return [10 * Math.cos(a), 10 * Math.sin(a)]; });
const face = tris => { const first = I.length / 3; for (const t of tris) for (const p of t) { I.push(P.length / 3); P.push(...p); } FR.push({ first, last: I.length / 3 - 1 }); };
const lo = ring.map(p => [...p, 0]), hi = ring.map(p => [...p, 7]);
face(ring.slice(0, n).flatMap((_, i) => [[lo[i], lo[i + 1], hi[i + 1]], [lo[i], hi[i + 1], hi[i]]]));
face([[lo[n], lo[0], hi[0]], [lo[n], hi[0], hi[n]]]);
face(ring.slice(1, n).map((_, i) => [lo[0], lo[i + 2], lo[i + 1]]));
face(ring.slice(1, n).map((_, i) => [hi[0], hi[i + 1], hi[i + 2]]));

const c = Math.cos(0.7), s = Math.sin(0.7);
const m = [c, -s, 0, 120, 0, 0, -1, -40, s, c, 0, 15];
assert(isRigid(m));
assert(!isRigid([-1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]), 'a mirror is not rigid');
assert(!isRigid([2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]), 'nor is a scale');
const moved = new Float64Array(P.length);
for (let i = 0; i < P.length; i += 3) for (let k = 0; k < 3; k++) moved[i + k] = m[k * 4] * P[i] + m[k * 4 + 1] * P[i + 1] + m[k * 4 + 2] * P[i + 2] + m[k * 4 + 3];
const a = placeAnalysis(analyzeMesh(Float64Array.from(P), I, FR), m), b = analyzeMesh(moved, I, FR);
const near = (x, y, what) => { x = [x].flat(Infinity); y = [y].flat(Infinity); assert.equal(x.length, y.length, what); x.forEach((v, i) => assert(Math.abs(v - y[i]) < 1e-3, `${what}: ${x} / ${y}`)); };
const axis = (x, y, what) => near(x.map(v => v * Math.sign(x.reduce((q, v2, i) => q + v2 * y[i], 0))), y, what);
assert.deepEqual(a.faces.map(f => f.type), b.faces.map(f => f.type));
assert(a.faces.some(f => f.type === 'cylinder') && a.edges.some(e => e.type === 'arc') && a.edges.some(e => e.type === 'line'));
a.faces.forEach((f, i) => {
  const g = b.faces[i];
  near(f.area, g.area, 'area'); near(f.centroid, g.centroid, 'centroid'); near(f.normal, g.normal, 'normal');
  if (f.type === 'plane') near(f.offset, g.offset, 'offset');
  if (f.type === 'cylinder') { near(f.radius, g.radius, 'radius'); near(f.center, g.center, 'centre'); axis(f.axis, g.axis, 'axis'); assert.equal(f.inner, g.inner); }
});
assert.equal(a.edges.length, b.edges.length);
a.edges.forEach((e, i) => {
  const g = b.edges[i];
  assert.equal(e.type, g.type); near(e.points, g.points, 'points'); near(e.length, g.length, 'length');
  if (e.dir) near(e.dir, g.dir, 'dir');
  if (e.center) { near(e.center, g.center, 'edge centre'); axis(e.normal, g.normal, 'edge normal'); }
});
near(a.verts.map(v => v.p), b.verts.map(v => v.p), 'corners');
near([a.volume, a.area], [b.volume, b.area], 'volume, area');
console.log('OK');
