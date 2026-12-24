// CAD4Ai viewer part 19-batch: big models drawn in a few calls.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// Every part is an object of its own (picking, colours, motion, sections need that), which costs two draw calls each.
// While parts rest, chunks of them are drawn from one merged copy; the originals move to a layer the camera does not
// see (the ray that picks does). Nothing has to report a change: each drawn frame compares what a part looks like with
// what was merged, and a chunk with a difference goes back to its own parts at once and is merged again after a rest.
raycaster.layers.enable(BATCH.layer);

/** Fills `out` with everything the merged copy depends on; true when it equals what was there. */
function batchLook(p, out) {
  const m = p.mat, c = m.color, g = p.group.position, e = p.pose.matrix.elements;
  let same = true, i = 0;
  const put = x => { if (out[i] !== x) { out[i] = x; same = false; } i++; };
  put(p.group.visible && p.mesh.visible); put(m); put(c.r); put(c.g); put(c.b); put(m.transparent); put(m.wireframe);
  put(p.edgesObj.visible); put(p.edgesObj.material.color.getHex()); put(p.geo.attributes.color.version); put(g.x); put(g.y); put(g.z);
  for (let k = 0; k < 15; k++) put(e[k]);
  put(p.cap.visible || p.group.children.length > 3);
  return same;
}
const batchable = p => p.group.visible && p.mesh.visible && !p.an.open && !p.mat.transparent && !p.mat.wireframe && (p.mat === p.mats.shaded || p.mat === p.mats.matcap);

function batchSplit(ch) {
  if (!ch.objs) return;
  for (const o of ch.objs) { o.removeFromParent(); o.geometry.dispose(); clipMats.delete(o.material); o.material.dispose(); }
  ch.objs = null;
  for (const p of ch.merged) { p.mesh.layers.set(0); p.edgesObj.layers.set(0); if (!p.pose.parent && model.parts[p.index] === p) scene.add(p.pose); }
  ch.merged = [];
}
function batchClear() {
  for (const ch of BATCH.chunks) batchSplit(ch);
  BATCH.chunks = []; BATCH.parts = null;
}
function batchMerge(ch) {
  const parts = ch.parts.filter(batchable);
  ch.objs = []; ch.merged = parts;
  if (parts.length < 2) { ch.merged = []; return; }
  let nv = 0, ni = 0, ne = 0, threads = false;
  for (const p of parts) {
    nv += p.geo.attributes.position.count; ni += p.geo.index.count; threads ||= !!p.geo.attributes.threadO;
    if (p.edgesObj.visible) ne += p.edgesObj.geometry.attributes.position.count;
  }
  const P = new Float32Array(nv * 3), N = new Float32Array(nv * 3), C = new Float32Array(nv * 3), I = new Uint32Array(ni), E = new Float32Array(ne * 3);
  const O = threads ? new Float32Array(nv * 4) : null, A = threads ? new Float32Array(nv * 3) : null;
  let v = 0, i = 0, e = 0;
  const M = new THREE.Matrix4(), T = new THREE.Matrix4();
  for (const p of parts) {
    const a = p.geo.attributes, n = a.position.count, col = p.mat.color;
    const m = M.copy(p.pose.matrix).multiply(T.makeTranslation(p.group.position.x, p.group.position.y, p.group.position.z)).elements;
    const move = (src, dst, at, count, w, step = 3) => {
      for (let k = 0, s = 0, d = at; k < count; k++, s += step, d += step) {
        const x = src[s], y = src[s + 1], z = src[s + 2];
        dst[d] = m[0] * x + m[4] * y + m[8] * z + m[12] * w;
        dst[d + 1] = m[1] * x + m[5] * y + m[9] * z + m[13] * w;
        dst[d + 2] = m[2] * x + m[6] * y + m[10] * z + m[14] * w;
      }
    };
    move(a.position.array, P, v * 3, n, 1); move(a.normal.array, N, v * 3, n, 0);
    const cs = a.color.array;
    for (let k = 0; k < n * 3; k += 3) { C[v * 3 + k] = cs[k] * col.r; C[v * 3 + k + 1] = cs[k + 1] * col.g; C[v * 3 + k + 2] = cs[k + 2] * col.b; }
    if (a.threadO) {
      const to = a.threadO.array;
      move(to, O, v * 4, n, 1, 4); move(a.threadA.array, A, v * 3, n, 0);
      for (let k = 0; k < n; k++) { const at = (v + k) * 4; O[at + 3] = to[k * 4 + 3]; if (!O[at + 3]) O[at] = O[at + 1] = O[at + 2] = 0; }
    }
    const idx = p.geo.index.array;
    for (let k = 0; k < idx.length; k++) I[i + k] = idx[k] + v;
    if (p.edgesObj.visible) { const es = p.edgesObj.geometry.attributes.position; move(es.array, E, e * 3, es.count, 1); e += es.count; }
    v += n; i += idx.length;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(P, 3)); geo.setAttribute('normal', new THREE.BufferAttribute(N, 3));
  geo.setAttribute('color', new THREE.BufferAttribute(C, 3)); geo.setIndex(new THREE.BufferAttribute(I, 1));
  const mat = parts[0].mat.clone();
  mat.color.setRGB(1, 1, 1);
  if (threads) {
    geo.setAttribute('threadO', new THREE.BufferAttribute(O, 4)); geo.setAttribute('threadA', new THREE.BufferAttribute(A, 3));
    mat.onBeforeCompile = threadShader; mat.customProgramCacheKey = () => 'cad4ai-thread';
  } else { mat.onBeforeCompile = () => {}; mat.customProgramCacheKey = () => ''; }
  const mesh = new THREE.Mesh(geo, clipMat(mat));
  mesh.castShadow = mesh.receiveShadow = true;
  ch.objs.push(mesh);
  if (ne) {
    const eg = new THREE.BufferGeometry();
    eg.setAttribute('position', new THREE.BufferAttribute(E, 3));
    ch.objs.push(new THREE.LineSegments(eg, clipMat(parts[0].edgesObj.material.clone())));
  }
  for (const o of ch.objs) { o.raycast = () => {}; scene.add(o); }
  for (const p of parts) {
    p.mesh.layers.set(BATCH.layer); p.edgesObj.layers.set(BATCH.layer);
    // nothing of the part is drawn: out of the scene, whose walk took 25 ms a frame for 4600 parts. A section fill or a
    // highlight hangs on the part's group, then it stays. Its matrices are up to date for the ray that picks.
    p.pose.updateMatrixWorld(true);
    if (!p.cap.visible && p.group.children.length <= 3) p.pose.removeFromParent();
  }
}
/** Before every drawn frame. */
function batchTick(now) {
  if (BATCH.parts !== model.parts) {
    batchClear();
    if (!BATCH.on || model.parts.length < BATCH.min || model.parts.reduce((s, p) => s + p.an.nTri, 0) > BATCH.maxTris) return;
    BATCH.parts = model.parts;
    for (let k = 0; k < model.parts.length; k += BATCH.size) {
      const parts = model.parts.slice(k, k + BATCH.size);
      BATCH.chunks.push({ parts, looks: parts.map(() => []), at: now, objs: null, merged: [] });
    }
  }
  let one = false;
  for (const ch of BATCH.chunks) {
    let same = true;
    for (let k = 0; k < ch.parts.length; k++) if (!batchLook(ch.parts[k], ch.looks[k])) same = false;
    if (!same) { ch.at = now; batchSplit(ch); }
    if (ch.objs) continue;
    invalidate(100);   // keep drawing until it is merged
    if (!one && now - ch.at > BATCH.rest) { one = true; batchMerge(ch); }   // one per frame: no hitch
  }
}
