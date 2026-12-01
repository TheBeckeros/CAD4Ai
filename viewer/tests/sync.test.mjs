// canvas.js / sketch.js poll(): what this device has changed and not had confirmed is not overwritten by another device;
// once confirmed, the server's state is shown (our own revision is no longer thrown away). Run: node tests/sync.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
function load(file, itemsName, field) {
  const src = readFileSync(join(here, '..', file), 'utf8').replace(/\r\n/g, '\n');
  const a = src.indexOf('const pendingIds ='), b = src.indexOf('function setSync(');
  assert(a > 0 && b > a, `${file}: poll not found`);
  const code = src.slice(a, b).replace(/addEventListener\([^\n]*\n/, '');
  return (env) => new Function(...Object.keys(env), `${code}; return { poll };`)(...Object.values(env));
}

for (const [file, items, field] of [['canvas.js', 'objs', 'objs'], ['sketch.js', 'items', 'items']]) {
  const answers = [];
  const store = { X: { id: 'X', v: 'mine', by: 'me' } };
  const env = {
    me: 'me', rev: 5, loaded: true, S: { view: 1 }, sel: new Set(), snaps: {}, briefs: {}, reqs: {}, regions: [], layers: [], api: null,
    outbox: [{ put: [{ id: 'X', v: 'mine' }], del: [] }],
    [items]: store,
    call: async () => { const r = answers.shift(); if (!r) throw new Error('stop'); return r; },
    sleep: async () => { throw new Error('end of test'); },
    setSync() {}, dirty() {}, fit() {}, applyVis() {}, renderAI() {}, renderBubbles() {}, renderSnaps() {}, sideDirty: false,
  };
  const { poll } = load(file, items, field)(env);
  const reply = (list, rev) => ({ rev, [field]: list, snaps: [], briefs: [], reqs: [], regions: [], layers: [], api: null });

  // 1. another device changed X while our change is still in the outbox: ours stays
  answers.push(reply([{ id: 'X', v: 'theirs', by: 'B' }], 6));
  await assert.rejects(poll(), /end of test/);
  assert.equal(store.X.v, 'mine', `${file}: a pending local change must not be overwritten`);

  // 2. our change was confirmed (outbox empty); the server now holds ours, delivered with our own `by`
  env.outbox.length = 0;
  answers.push(reply([{ id: 'X', v: 'mine', by: 'me' }], 7));
  await assert.rejects(poll(), /end of test/);
  assert.equal(store.X.v, 'mine');

  // 3. a later edit by another device (nothing pending) is shown
  answers.push(reply([{ id: 'X', v: 'later', by: 'B' }], 8));
  await assert.rejects(poll(), /end of test/);
  assert.equal(store.X.v, 'later', `${file}: another device's confirmed edit must show`);
}
console.log('OK');
