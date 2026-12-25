// CAD4Ai viewer part 19-batch: big models drawn in a few calls.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// Every part is an object of its own (picking, colours, motion, sections need that), which costs two draw calls each.
// While parts rest, chunks of them are drawn from one merged copy; the originals move to a layer the camera does not
// see (the ray that picks does). Nothing has to report a change: each drawn frame compares what a part looks like with
// what was merged, and a chunk with a difference goes back to its own parts at once and is merged again after a rest.
// Parts of a chunk that stand in the same motion pose (a gantry with 300 parts) are one object: while a joint moves, only its
// matrix changes. When their poses part, the chunk is merged anew by the poses of that moment.
raycaster.layers.enable(BATCH.layer);

/** Fills `out` with everything the merged copy depends on; true when it equals what was there. */
function batchLook(p, out) {
  const m = p.mat, c = m.color, g = p.group.position;
  let same = true, i = 0;
  const put = x => { if (out[i] !== x) { out[i] = x; same = false; } i++; };
  put(p.group.visible && p.mesh.visible); put(m); put(c.r); put(c.g); put(c.b); put(m.transparent); put(m.wireframe);
  const e = p.edgesObj.material.color;   // (not getHex: it converts to sRGB, a third of this function's time)
  put(p.edgesObj.visible); put(e.r); put(e.g); put(e.b); put(p.geo.attributes.color.version); put(g.x); put(g.y); put(g.z);
  put(p.group.children.length > 3); put(!!p.uncut);
  return same;
}
const batchable = p => p.group.visible && p.mesh.visible && !p.an.open && !p.mat.transparent && !p.mat.wireframe && (p.mat === p.mats.shaded || p.mat === p.mats.matcap);

function batchSplit(ch) {
  if (!ch.objs) return;
  for (const g of ch.objs) for (const o of g.objs) { o.removeFromParent(); o.geometry.dispose(); if (o !== g.cap) o.material.dispose(); }
  ch.objs = null;
  for (const p of ch.set) { p.mesh.layers.set(0); p.edgesObj.layers.set(0); p.cap.layers.set(0); if (!p.pose.parent && model.parts[p.index] === p) scene.add(p.pose); }
  ch.set = new Set();
}
function batchClear() {
  for (const ch of BATCH.chunks) batchSplit(ch);
  BATCH.chunks = []; BATCH.parts = null;
}
function batchMerge(ch, now) {
  ch.objs = []; ch.set = new Set(); ch.left = new Set();
  const groups = new Map();
  ch.parts.forEach((p, k) => {
    if (!batchable(p)) return;
    if (now - ch.moved[k] <= BATCH.rest) { ch.left.add(p); return; }   // its look keeps changing: it stays on its own
    const key = p.pose.matrix.elements.join() + !!p.uncut;   // a part the section leaves whole has materials of its own
    if (groups.has(key)) groups.get(key).push(p); else groups.set(key, [p]);
  });
  for (const parts of groups.values()) if (parts.length > 1) {
    const g = { parts, objs: mergeParts(parts) };
    if (!parts[0].uncut) {   // the cut faces: the same mesh, one material for all chunks, so a section needs no new merge
      g.cap = capOf(g.objs[0].geometry);
      g.cap.raycast = () => {}; g.cap.matrixAutoUpdate = false;
      g.objs.push(g.cap); scene.add(g.cap);
    }
    ch.objs.push(g);
    batchPose(g);
    for (const p of parts) ch.set.add(p);
  }
}
/** The merged copy stands in the pose its parts share. */
function batchPose(g) {
  for (const o of g.objs) { o.matrix.copy(g.parts[0].pose.matrix); o.matrixWorldNeedsUpdate = true; }
}
/** false: the poses of the group have parted. */
function batchFollow(g) {
  const e = g.parts[0].pose.matrix.elements;
  for (const p of g.parts) { const f = p.pose.matrix.elements; for (let k = 0; k < 15; k++) if (f[k] !== e[k]) return false; }
  if (!g.objs[0].matrix.equals(g.parts[0].pose.matrix)) {
    batchPose(g);
    for (const p of g.parts) p.pose.updateMatrixWorld(true);   // they are out of the scene, the ray that picks still meets them
  }
  return true;
}
function mergeParts(parts) {
  const objs = [];
  let nv = 0, ni = 0, ne = 0, threads = false;
  for (const p of parts) {
    nv += p.geo.attributes.position.count; ni += p.geo.index.count; threads ||= !!p.geo.attributes.threadO;
    if (p.edgesObj.visible) ne += p.edgesObj.geometry.attributes.position.count;
  }
  const P = new Float32Array(nv * 3), N = new Float32Array(nv * 3), C = new Float32Array(nv * 3), K = new Float32Array(nv), I = new Uint32Array(ni), E = new Float32Array(ne * 3);
  const O = threads ? new Float32Array(nv * 4) : null, A = threads ? new Float32Array(nv * 3) : null;
  let v = 0, i = 0, e = 0;
  const M = new THREE.Matrix4();
  for (const p of parts) {
    const a = p.geo.attributes, n = a.position.count, col = p.mat.color;
    const m = M.makeTranslation(p.group.position.x, p.group.position.y, p.group.position.z).elements;
    const move = (src, dst, at, count, w, step = 3) => {
      for (let k = 0, s = 0, d = at; k < count; k++, s += step, d += step) {
        const x = src[s], y = src[s + 1], z = src[s + 2];
        dst[d] = m[0] * x + m[4] * y + m[8] * z + m[12] * w;
        dst[d + 1] = m[1] * x + m[5] * y + m[9] * z + m[13] * w;
        dst[d + 2] = m[2] * x + m[6] * y + m[10] * z + m[14] * w;
      }
    };
    move(a.position.array, P, v * 3, n, 1); move(a.normal.array, N, v * 3, n, 0);
    K.fill(p.index, v, v + n);   // which part: the angle of its hatching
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
  geo.setAttribute('color', new THREE.BufferAttribute(C, 3)); geo.setAttribute('capK', new THREE.BufferAttribute(K, 1)); geo.setIndex(new THREE.BufferAttribute(I, 1));
  const mat = parts[0].mat.clone();
  mat.color.setRGB(1, 1, 1);
  if (threads) {
    geo.setAttribute('threadO', new THREE.BufferAttribute(O, 4)); geo.setAttribute('threadA', new THREE.BufferAttribute(A, 3));
    mat.onBeforeCompile = threadShader; mat.customProgramCacheKey = () => 'cad4ai-thread';
  } else { mat.onBeforeCompile = () => {}; mat.customProgramCacheKey = () => ''; }
  const mesh = new THREE.Mesh(geo, clipMat(mat));
  mesh.castShadow = mesh.receiveShadow = true;
  objs.push(mesh);
  if (ne) {
    const eg = new THREE.BufferGeometry();
    eg.setAttribute('position', new THREE.BufferAttribute(E, 3));
    const lines = new THREE.LineSegments(eg, clipMat(parts[0].edgesObj.material.clone()));
    lines.renderOrder = parts[0].edgesObj.renderOrder;
    objs.push(lines);
  }
  for (const o of objs) { if (parts[0].uncut) o.material.clippingPlanes = null; o.raycast = () => {}; o.matrixAutoUpdate = false; scene.add(o); }
  for (const p of parts) {
    p.mesh.layers.set(BATCH.layer); p.edgesObj.layers.set(BATCH.layer); p.cap.layers.set(BATCH.layer);
    // nothing of the part is drawn: out of the scene, whose walk took 25 ms a frame for 4600 parts. A
    // highlight hangs on the part's group, then it stays. Its matrices are up to date for the ray that picks.
    p.pose.updateMatrixWorld(true);
    if (p.group.children.length <= 3) p.pose.removeFromParent();
  }
  return objs;
}
/** An update of the model: the chunks whose parts all stayed (02-model reuses unchanged parts) stay merged, the other parts get new
 *  ones. All of them anew meant 7000 draw calls for the first picture of a changed house and a second of merging after it. */
function batchUpdate(now) {
  const at = new Map(model.parts.map((p, i) => [p, i])), kept = new Map();
  for (const ch of BATCH.chunks) {
    const k = at.get(ch.parts[0]);
    if (ch.objs && k !== undefined && ch.parts.every((p, j) => model.parts[k + j] === p)) kept.set(k, ch); else batchSplit(ch);
  }
  BATCH.chunks = []; BATCH.parts = model.parts;
  for (let k = 0; k < model.parts.length;) {
    const ch = kept.get(k);
    if (ch) {
      BATCH.chunks.push(ch); k += ch.parts.length;
      for (const p of ch.set) { p.pose.updateMatrixWorld(true); if (p.group.children.length <= 3) p.pose.removeFromParent(); }   // loading put it back into the scene
      for (const g of ch.objs) {   // the numbers of its parts may have moved on: the angle of the hatching
        const K = g.objs[0].geometry.attributes.capK;
        let v = 0, moved = false;
        for (const p of g.parts) { const n = p.geo.attributes.position.count; if (K.array[v] !== p.index) { K.array.fill(p.index, v, v + n); moved = true; } v += n; }
        if (moved) K.needsUpdate = true;
      }
      continue;
    }
    let end = k;
    while (end < model.parts.length && end - k < BATCH.size && !kept.has(end)) end++;
    const parts = model.parts.slice(k, end);
    BATCH.chunks.push({ parts, looks: parts.map(() => []), moved: parts.map(() => now), at: now, objs: null, set: new Set(), left: new Set() });
    k = end;
  }
}
/** Before every drawn frame. */
function batchTick(now) {
  if (BATCH.parts !== model.parts) {
    const on = BATCH.on && model.parts.length >= BATCH.min && model.parts.reduce((s, p) => s + p.an.nTri, 0) <= BATCH.maxTris;
    // many updates with parts added leave small chunks behind: then all anew
    if (!on || BATCH.chunks.length > 1.5 * model.parts.length / BATCH.size + 4) batchClear();
    if (!on) return;
    batchUpdate(now);
  }
  let one = false;
  for (const ch of BATCH.chunks) {
    // a changed part that was merged breaks the chunk; one that stands alone because it kept changing does not, and joins
    // again when it has rested for a while
    let broken = false, back = false;
    for (let k = 0; k < ch.parts.length; k++) {
      const p = ch.parts[k];
      if (!batchLook(p, ch.looks[k])) { ch.moved[k] = now; if (!ch.objs || ch.set.has(p) || !ch.left.has(p)) broken = true; }
      else if (ch.left.has(p) && now - ch.moved[k] > BATCH.rest * 5) back = true;
    }
    if (ch.objs && !broken) for (const g of ch.objs) if (!batchFollow(g)) broken = true;
    if (broken) { if (ch.objs) ch.at = now; batchSplit(ch); } else if (back) { ch.at = 0; batchSplit(ch); }
    if (ch.objs) continue;
    invalidate(100);   // keep drawing until it is merged
    if (!one && now - ch.at > BATCH.rest) { one = true; batchMerge(ch, now); }   // one per frame: no hitch
  }
}
