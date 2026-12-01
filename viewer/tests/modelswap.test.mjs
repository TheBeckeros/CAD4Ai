// checkLatestOnce (appjs/02-model.js): a model that fails to load must not become the viewer's identity while the
// scene still shows the previous one; the failed state is retried later, with one toast. Run: node tests/modelswap.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'appjs', '02-model.js'), 'utf8').replace(/\r\n/g, '\n');
const start = src.indexOf('async function checkLatestOnce()');
const end = src.indexOf('\n}\n', start) + 2;
assert(start > 0 && end > start, 'checkLatestOnce not found');
const body = src.slice(start, end);

function world(latest) {
  const w = { toasts: [], loads: [], failLoad: true, now: 1000, latest };
  w.model = { info: { path: 'A.cad4ai', mtimeMs: 1, stepMtimeMs: 0 }, failed: null };
  const ctx = {
    model: w.model, LOAD_RETRY_MS: 15000,
    api: async () => w.latest,
    variantBase: p => p.replace(/@.*$/, ''),
    toast: (m, bad) => w.toasts.push([m, !!bad]),
    $: () => ({ classList: { remove() {} } }),
    loadModel: async (info) => {
      w.loads.push(info.path);
      if (w.failLoad) throw new Error('bad geometry');
      w.model.info = info;
    },
    loadMotion() {}, loadExplode() {}, loadPartsMeta() {},
    console: { error() {} },
    Date: { now: () => w.now },
  };
  w.run = new Function(...Object.keys(ctx), `${body}; return checkLatestOnce();`).bind(null, ...Object.values(ctx));
  return w;
}

// A -> B fails: the identity stays A, one toast, no hammering inside the retry window
const w = world({ path: 'B.cad4ai', mtimeMs: 2, stepMtimeMs: 0 });
await w.run();
assert.equal(w.model.info.path, 'A.cad4ai', 'identity must stay with the model that is drawn');
assert.equal(w.toasts.length, 1);
w.now += 1200; await w.run();
w.now += 1200; await w.run();
assert.equal(w.loads.length, 1, 'no retry inside the window');
assert.equal(w.toasts.length, 1, 'no repeated toast');

// after the window the same state is tried again (still failing: no second toast), then succeeds
w.now += 20000; await w.run();
assert.equal(w.loads.length, 2);
assert.equal(w.toasts.length, 1);
w.failLoad = false; w.now += 20000; await w.run();
assert.equal(w.model.info.path, 'B.cad4ai');
assert.equal(w.model.failed, null);

// a different state of the failed model is tried at once
const w2 = world({ path: 'B.cad4ai', mtimeMs: 2, stepMtimeMs: 0 });
await w2.run();
w2.latest = { path: 'B.cad4ai', mtimeMs: 3, stepMtimeMs: 0 };
await w2.run();
assert.equal(w2.loads.length, 2);
console.log('OK');

// loading a model drops the "touching at home" exceptions of the previous one (they are keyed by part names only)
const load = src.indexOf('anaState.thick.clear()');
assert(load > 0 && src.slice(load, load + 120).includes('anaState.homeContacts = null'), 'loadModel must reset homeContacts');
console.log('OK (homeContacts)');

// the cached Checks report belongs to the revision of the model, and a version comparison does not follow a tab switch
const win = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'appjs', '14-windows.js'), 'utf8').replace(/\r\n/g, '\n');
assert(win.includes('const modelRev = () =>') && win.includes('lastReport.key !== modelRev()') && win.includes('lastReport.key === key'), 'report cache must be keyed by revision');
assert(/if \(ghost\.id && model\.info && tabKey\(model\.info\.path\) !== tabKey\(info\.path\)\) clearGhost\(\)/.test(src), 'loadModel must drop the ghost of another model');
console.log('OK (report key, ghost)');
