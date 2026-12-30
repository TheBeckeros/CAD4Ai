// node viewer/tests/words.test.mjs : features in a person's words (geom.js).
import assert from 'assert';

// ---- features in a person's words, and what else the same words could mean (the bar under the model)
{
  const { featureWords, sameFaces, rimOf } = await import('../geom.js');
  const hole = (x, y, r = 3.3, len = 10, inner = true, turn = 1) => ({ type: 'cylinder', inner, radius: r, axis: [0, 0, 1], center: [x, y, 5], length: len, area: 2 * Math.PI * r * len * turn });
  const an = {
    faces: [
      { type: 'plane', normal: [0, 0, 1], centroid: [0, 0, 10] }, { type: 'plane', normal: [0, 0, 1], centroid: [0, 0, 4] }, { type: 'plane', normal: [0, 0.7, 0.7], centroid: [0, 0, 5] },
      hole(10, 10), hole(-10, 10), hole(0, 0, 5), hole(20, 0, 3, 10, false, 0.25),
      hole(10, -10, 3.3, 10, true, 0.5), hole(10, -10, 3.3, 10, true, 0.5),   // one hole in two halves
    ],
    edges: [{ type: 'circle', radius: 3.3, faces: [0, 3] }, { type: 'circle', radius: 3.3, faces: [0, 1] }, { type: 'line', length: 40 }],
  };
  const box = { min: [-30, -30, 0], max: [30, 30, 10] }, w = i => featureWords(an, 'face', i, { min: { 0: -30, 1: -30, 2: 0 }, max: { 0: 30, 1: 30, 2: 10 } });
  assert.ok(box);
  assert.deepStrictEqual([w(0), w(1), w(2), w(3), w(6)], ['top face (+Z)', 'inner flat face towards top (+Z)', 'slanted face', 'hole Ø6.6, 10 long', 'outside rounding R3']);
  assert.strictEqual(w(7), 'hole Ø6.6, 10 long', 'two halves are one hole');
  assert.deepStrictEqual(sameFaces(an, 3), [3, 4, 7], 'three equal holes, the halved one once');
  assert.deepStrictEqual(sameFaces(an, 6), [6], 'a rounding has no twins');
  assert.strictEqual(rimOf(an, 0), 3); assert.strictEqual(rimOf(an, 1), -1);
  assert.strictEqual(featureWords(an, 'edge', 0), 'rim of hole Ø6.6, 10 long');
  assert.strictEqual(featureWords(an, 'edge', 2), 'straight edge, 40 long');
  console.log('feature words: ok');
}
