// node benchmark/viewer.mjs [--compare]  (the optional comparison needs the original Git commit)
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { threeFile } from '../viewer/tests/three_path.mjs';
if (!threeFile) throw Error('Run npm ci --prefix viewer/deps');
const THREE = await import(pathToFileURL(threeFile).href);
const root = new URL('../', import.meta.url);
const base = 'bbcf23ed7ba65f2369ad429a46ffb56c66123252';
const model = { parts: [] }, scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(60, 1, .01, 10000);
camera.position.z = 1000;
camera.updateMatrixWorld();
function operations(old) {
  function read(name, start, end) {
    const path = 'viewer/appjs/' + name + '.js';
    const text = old ? execFileSync('git', ['show', base + ':' + path], { cwd: fileURLToPath(root), encoding: 'utf8' })
      : readFileSync(new URL(path, root), 'utf8');
    const a = text.indexOf(start), b = text.indexOf(end, a + 1);
    if (a < 0 || b < 0) throw Error('Update benchmark boundary for ' + name);
    return text.slice(a, b);
  }
  const env = { THREE, model, camera, faceHit: () => null, eventPx: e => e, visibleAt: () => true };
  return new Function(...Object.keys(env),
    read('01-core', 'function partWorldMatrix', 'const dirToWorld') +
    read('12-analysis', 'function partMatrix', 'function runCollisions') +
    read('04-select', 'function toScreen', 'function visibleAt') +
    read('04-select', 'function pickAt', '// ---- highlighting') +
    'return {pairs, pickAt}')( ...Object.values(env));
}
const methods = process.argv.includes('--compare') ? [operations(true), operations(false)] : [operations(false)];
function measure(label, fn) {
  const times = methods.map(op => {
    fn(op); fn(op);
    const values = Array.from({ length: 7 }, () => {
      const start = performance.now();
      fn(op);
      return performance.now() - start;
    });
    return values.sort((a, b) => a - b)[3].toFixed(2);
  });
  console.log(label, ...times);
}
console.log('Median milliseconds (7 samples, 2 warm-ups):', methods.length === 2 ? '3.3.0 / working tree' : 'working tree');
for (const n of [100, 300, 700]) {
  scene.clear();
  model.parts = Array.from({ length: n }, (_, index) => {
    const pose = new THREE.Group(), group = new THREE.Group(), mesh = new THREE.Mesh();
    scene.add(pose); pose.add(group); group.add(mesh);
    pose.matrixAutoUpdate = false;
    pose.matrix.makeTranslation(index % 30 * 4, Math.floor(index / 30) * 4, 0);
    const bbox = new THREE.Box3(new THREE.Vector3(-1, -1, -1), new THREE.Vector3(1, 1, 1));
    return { index, visible: true, pose, group, mesh, bbox };
  });
  measure(n + ' separated parts, collision candidates', op => {
    if (op.pairs(false).length) throw Error('Unexpected candidate');
  });
}
for (const count of [20, 100, 200]) {
  for (const p of model.parts) {
    const points = Array.from({ length: count + 1 }, (_, i) => [Math.cos(i), Math.sin(i), 0]);
    p.an = { verts: [], edges: [{ points }] };
  }
  measure(count * model.parts.length + ' segments, edge miss without raycast', op => {
    if (op.pickAt({ x: 1, y: 1, w: 1000, h: 1000 }, 'edge')) throw Error('Unexpected edge');
  });
}
