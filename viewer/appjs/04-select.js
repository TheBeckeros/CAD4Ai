// CAD4Ai viewer part 04-select: selection, drawing.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ============================================================== selection
const raycaster = new THREE.Raycaster();
const ndc = new THREE.Vector2();
function eventPx(ev) {
  const r = renderer.domElement.getBoundingClientRect();
  return { x: ev.clientX - r.left, y: ev.clientY - r.top, w: r.width, h: r.height };
}
/** Cut away by the section; `p`: the part the point belongs to (one the section leaves whole is never cut). */
function isClipped(world, p) { return !p?.uncut && CLIP.some(pl => pl.distanceToPoint(world) < -1e-6); }
/** Where the ray enters what the section leaves: the distance along it (0: no cut in front) and the plane. */
function cutEntry(ray) {
  let t = 0, plane = null;
  for (const pl of CLIP) {
    const k = pl.normal.dot(ray.direction), at = k > 1e-9 ? -pl.distanceToPoint(ray.origin) / k : 0;
    if (at > t) { t = at; plane = pl; }
  }
  return { t, plane };
}
/** The first surface under the cursor. On the cut face of a part: that part, `cut: true` and the point on the plane. */
function faceHit(ev) {
  const px = eventPx(ev);
  ndc.set((px.x / px.w) * 2 - 1, -(px.y / px.h) * 2 + 1);
  raycaster.setFromCamera(ndc, camera);
  const caps = CLIP.length > 0 && $('secCap').checked, meshes = [];
  for (const p of model.parts) if (p.visible) { meshes.push(p.mesh); if (caps && !p.uncut && !p.an.open) meshes.push(p.cap); }
  for (const h of raycaster.intersectObjects(meshes, false)) {
    const part = h.object.userData.part ?? h.object.parent.userData.part;
    const p = model.parts[part];
    if (isClipped(h.point, p)) continue;
    if (h.object === p.cap) {   // from inside: the material was cut where the ray came through the plane
      const { t, plane } = cutEntry(raycaster.ray);
      if (!plane) continue;
      const world = raycaster.ray.at(t, new THREE.Vector3()), local = toLocal(part, world);
      return { part, cut: true, faceId: -1, local: [local.x, local.y, local.z], world, distance: t, normal: plane.normal.clone().negate().toArray(), vertex: h.face.a };
    }
    const fid = p.geo.attributes.faceId.getX(h.face.a);
    const local = toLocal(part, h.point);
    const n = h.face.normal.clone().transformDirection(h.object.matrixWorld);
    return { part, faceId: fid, local: [local.x, local.y, local.z], world: h.point.clone(), distance: h.distance, normal: [n.x, n.y, n.z], vertex: h.face.a };
  }
  return null;
}
function toScreen(world, px) {
  const v = world.clone().project(camera);
  return { x: (v.x + 1) / 2 * px.w, y: (1 - v.y) / 2 * px.h, z: v.z };
}
function visibleAt(world, hit, p) {
  if (isClipped(world, p)) return false;
  if (!hit) return true;
  const d = camera === ortho
    ? world.clone().sub(camera.position).dot(camera.getWorldDirection(new THREE.Vector3()))
    : world.distanceTo(camera.position);
  const hd = camera === ortho
    ? hit.world.clone().sub(camera.position).dot(camera.getWorldDirection(new THREE.Vector3()))
    : hit.distance;
  return d <= hd + model.radius * 0.015;
}
/** So small on the screen that nobody can aim at its corners and edges: a batten of a whole house. */
function tinyOnScreen(p, world) {
  const side = p.bbox.getSize(new THREE.Vector3()).toArray().sort((a, b) => b - a)[1];   // the second size: a long rod is thin
  const right = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0).multiplyScalar(side), px = { w: view.clientWidth, h: view.clientHeight };
  const a = toScreen(world, px), b = toScreen(world.clone().add(right), px);
  return Math.hypot(a.x - b.x, a.y - b.y) < 14;
}
/** Finds the feature under the cursor according to the filter (auto/face/edge/vertex/part). */
function pickAt(ev, filter, hit = faceHit(ev)) {
  const px = eventPx(ev);
  if (filter === 'auto' && tool === 'select' && hit && tinyOnScreen(model.parts[hit.part], hit.world)) filter = 'part';
  const wantV = filter === 'auto' || filter === 'vertex';
  const wantE = filter === 'auto' || filter === 'edge';
  const tolV = filter === 'vertex' ? 14 : 9, tolE = filter === 'edge' ? 11 : 6;
  let candidates = wantV || wantE ? pickCandidates(px, Math.max(wantV ? tolV : 0, wantE ? tolE : 0)) : [];
  // the handle of a door seen from the street must not take the click meant for the door
  if (filter === 'auto' && tool === 'select') candidates = candidates.filter(c => !tinyOnScreen(c.p, c.p.bbox.getCenter(new THREE.Vector3()).applyMatrix4(c.matrix)));
  let best = null;
  if (wantV) {
    for (const { p, matrix } of candidates) {
      for (const v of p.an.verts) {
        const w = new THREE.Vector3().fromArray(v.p).applyMatrix4(matrix);
        const s = toScreen(w, px);
        if (s.z < -1 || s.z > 1) continue;
        const d = Math.hypot(s.x - px.x, s.y - px.y);
        if (d < tolV && (!best || d < best.d) && visibleAt(w, hit, p)) best = { d, type: 'vertex', part: p.index, id: v.id, local: [...v.p] };
      }
    }
  }
  if (!best && wantE) {
    const vp = new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    const a = new THREE.Vector4(), b = new THREE.Vector4(), clip = new THREE.Matrix4();
    for (const { p, matrix } of candidates) {
      clip.multiplyMatrices(vp, matrix);
      for (const e of p.an.edges) {
        if (e.points.length < 2) continue;
        const project = (v, point) => v.set(point[0], point[1], point[2], 1).applyMatrix4(clip);
        project(b, e.points[0]);
        for (let k = 1; k < e.points.length; k++) {
          a.copy(b); project(b, e.points[k]);
          // Clip to the camera before dividing by w. Keep the uncut endpoint for the next segment.
          let lo = 0, hi = 1;
          const nearA = a.w + a.z, nearB = b.w + b.z, farA = a.w - a.z, farB = b.w - b.z;
          if ((nearA < 0 && nearB < 0) || (farA < 0 && farB < 0)) continue;
          if (nearA < 0) lo = nearA / (nearA - nearB);
          if (nearB < 0) hi = nearA / (nearA - nearB);
          if (farA < 0) lo = farA / (farA - farB);
          if (farB < 0) hi = farA / (farA - farB);
          const wa = a.w + lo * (b.w - a.w), wb = a.w + hi * (b.w - a.w);
          const x = (1 + (a.x + lo * (b.x - a.x)) / wa) * px.w / 2;
          const y = (1 - (a.y + lo * (b.y - a.y)) / wa) * px.h / 2;
          const dx = (1 + (a.x + hi * (b.x - a.x)) / wb) * px.w / 2 - x;
          const dy = (1 - (a.y + hi * (b.y - a.y)) / wb) * px.h / 2 - y;
          const t = Math.max(0, Math.min(1, ((px.x - x) * dx + (px.y - y) * dy) / (dx * dx + dy * dy || 1)));
          const d = Math.hypot(x + t * dx - px.x, y + t * dy - px.y);
          if (d < tolE && (!best || d < best.d)) {
            // Screen-space interpolation is not linear along a perspective ray.
            const u = lo + (hi - lo) * t * wa / ((1 - t) * wb + t * wa);
            const local = new THREE.Vector3().fromArray(e.points[k - 1]).lerp(new THREE.Vector3().fromArray(e.points[k]), u);
            if (visibleAt(local.clone().applyMatrix4(matrix), hit, p)) best = { d, type: 'edge', part: p.index, id: e.id, local: local.toArray() };
          }
        }
      }
    }
  }
  if (best) return best;
  if (!hit || filter === 'vertex' || filter === 'edge') return null;
  if (filter === 'part' || (hit.cut && filter === 'auto')) return { type: 'part', part: hit.part, id: hit.part, local: hit.local };
  if (hit.cut) return null;   // the cut is no face of the part
  return { type: 'face', part: hit.part, id: hit.faceId, local: hit.local, normal: hit.normal };
}

// A narrow frustum around the pointer works for orthographic and perspective cameras,
// including boxes intersecting the near plane. Test each box in its own local frame.
function pickCandidates(px, tolerance) {
  const sx = px.w / (2 * tolerance), sy = px.h / (2 * tolerance);
  const crop = new THREE.Matrix4().makeScale(sx, sy, 1);
  crop.setPosition(sx - px.x / tolerance, px.y / tolerance - sy, 0);
  crop.multiply(camera.projectionMatrix).multiply(camera.matrixWorldInverse);
  const local = new THREE.Matrix4(), frustum = new THREE.Frustum(), out = [];
  for (const p of model.parts) {
    if (!p.visible) continue;
    const matrix = partWorldMatrix(p.index);
    if (frustum.setFromProjectionMatrix(local.multiplyMatrices(crop, matrix)).intersectsBox(p.bbox)) out.push({ p, matrix });
  }
  return out;
}

// ---- highlighting
function faceGeometry(p, fid) {
  if (p.faceHl.has(fid)) return p.faceHl.get(fid);
  const f = p.an.faces[fid];
  const pos = new Float32Array(f.tris.length * 9);
  const P = p.geo.attributes.position.array, I = p.an.index;
  f.tris.forEach((t, i) => { for (let k = 0; k < 3; k++) { const vi = I[t * 3 + k]; pos.set([P[vi * 3], P[vi * 3 + 1], P[vi * 3 + 2]], i * 9 + k * 3); } });
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  p.faceHl.set(fid, g);
  return g;
}
function highlight(pick, color, strong) {
  const p = model.parts[pick.part];
  if (!p) return null;
  let obj;
  if (pick.type === 'face') {
    obj = new THREE.Mesh(faceGeometry(p, pick.id), clipMat(new THREE.MeshBasicMaterial({ color, transparent: true, opacity: strong ? 0.5 : 0.32, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })));
  } else if (pick.type === 'edge') {
    const g = new LineGeometry(); g.setPositions(p.an.edges[pick.id].points.flat());
    obj = new Line2(g, clipMat(lineMat({ color, linewidth: strong ? 4 : 3, depthTest: false })));
    obj.renderOrder = 10;
  } else if (pick.type === 'vertex') {
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p.an.verts[pick.id].p, 3));
    obj = new THREE.Points(g, clipMat(new THREE.PointsMaterial({ color, size: strong ? 12 : 10, sizeAttenuation: false, depthTest: false })));
    obj.renderOrder = 11;
  } else if (pick.type === 'part') {
    obj = new THREE.Mesh(p.geo, clipMat(new THREE.MeshBasicMaterial({ color, transparent: true, opacity: strong ? 0.28 : 0.18, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })));
  }
  if (obj && p.uncut) obj.material.clippingPlanes = null;
  if (obj) p.group.add(obj);
  return obj;
}
function dropObj(o) {
  if (!o) return;
  o.parent?.remove(o);
  if (o.material) { lineMats.delete(o.material); o.material.dispose(); }
  if (o.geometry && (o.isLine2 || o.isPoints || o.userData.ownGeo)) o.geometry.dispose();
}
let hoverObj = null, hoverKey = '';

function entityInfo(pick) {
  const p = model.parts[pick.part];
  const prefix = model.parts.length > 1 ? `${p.name}: ` : '';
  if (pick.type === 'face') { const f = p.an.faces[pick.id]; return { title: `${prefix}Face #${pick.id}`, desc: describeFace(f) }; }
  if (pick.type === 'edge') { const e = p.an.edges[pick.id]; return { title: `${prefix}Edge #${pick.id}`, desc: describeEdge(e) }; }
  if (pick.type === 'vertex') { const v = p.an.verts[pick.id]; return { title: `${prefix}Vertex #${pick.id}`, desc: `point ${fmtv(v.p)}` }; }
  const s = p.bbox.getSize(new THREE.Vector3());
  return { title: `Part ${p.name}`, desc: `${fmtn(s.x)} × ${fmtn(s.y)} × ${fmtn(s.z)} mm, volume ${fmtn(p.an.volume, 1)} mm³, ${p.an.faces.length} faces` };
}

function setHover(pick) {
  const key = pick ? `${pick.type}:${pick.part}:${pick.id}` : '';
  if (key === hoverKey) return;
  hoverKey = key; dropObj(hoverObj); hoverObj = null;
  if (pick && !selection.some(s => `${s.type}:${s.part}:${s.id}` === key)) hoverObj = highlight(pick, C_HOVER, false);
}

function selKey(s) { return `${s.type}:${s.part}:${s.id}`; }
function toggleSelect(pick, additive) {
  const k = selKey(pick);
  const i = selection.findIndex(s => selKey(s) === k);
  if (!additive) { const had = i >= 0 && selection.length === 1; clearSelection(); if (had) return; selection.push(pick); }
  else if (i >= 0) { dropObj(selection[i].obj); selection.splice(i, 1); renderSelection(); return; }
  else selection.push(pick);
  pick.obj = highlight(pick, C_SEL, true);
  dropObj(hoverObj); hoverObj = null; hoverKey = '';
  renderSelection();
}
function clearSelection() { for (const s of selection) dropObj(s.obj); selection.length = 0; renderSelection(); }

function renderSelection() {
  clearTool();
  markPartRows();
  $('nSel').textContent = selection.length;
  const el = $('selList');
  if (!selection.length) { el.innerHTML = '<div class="muted">With the Select tool (S) click a face, edge or vertex. Shift adds more. Your next chat message then knows what "this" is.</div>'; }
  else {
    el.innerHTML = selection.map((s, i) => { const inf = entityInfo(s); return `<div class="item"><div class="t">${esc(inf.title)}</div><div class="d">${esc(inf.desc)}</div><div class="acts"><button data-i="${i}" data-a="rm">Remove</button><button data-i="${i}" data-a="zoom">Focus</button></div></div>`; }).join('');
  }
  el.querySelectorAll('button').forEach(b => b.onclick = () => {
    const s = selection[+b.dataset.i];
    if (b.dataset.a === 'rm') { dropObj(s.obj); selection.splice(+b.dataset.i, 1); renderSelection(); }
    else focusPick(s);
  });
  const fSel = selection.find(s => s.type === 'face' && model.parts[s.part].an.faces[s.id].type === 'plane');
  $('selSection').disabled = !fSel;
  $('selFocus').disabled = !selection.length;
  talkBar(); hint();
}
function pickSphere(s) {
  const p = model.parts[s.part];
  const pts = [];
  if (s.type === 'face') for (const t of p.an.faces[s.id].tris.slice(0, 400)) pts.push(...[0, 1, 2].map(k => { const vi = p.an.index[t * 3 + k]; return new THREE.Vector3().fromBufferAttribute(p.geo.attributes.position, vi); }));
  else if (s.type === 'edge') pts.push(...p.an.edges[s.id].points.map(q => new THREE.Vector3(...q)));
  else if (s.type === 'part') return p.bbox.clone().applyMatrix4(partWorldMatrix(s.part)).getBoundingSphere(new THREE.Sphere());
  else pts.push(new THREE.Vector3(...p.an.verts[s.id].p));
  const sp = new THREE.Sphere().setFromPoints(pts);
  sp.applyMatrix4(partWorldMatrix(s.part));
  if (sp.radius < model.radius * 0.08) sp.radius = model.radius * 0.08;
  return sp;
}
function focusPick(s) { fitTo(pickSphere(s)); }

// ================================================================ comment
// One tool to show Claude a place: a click means "this", a line drawn round something means "all this", and the card to
// write in stands right there (placeCard, 26-talk). When the hand lifts, the line becomes a line in space and the parts
// seen inside it are found, so the view stays free to turn.
const C_LOOP = 0xff7a45;
let loopDraw = null;   // [[x, y]] css px while the hand draws
const loopSvg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
loopSvg.style.cssText = 'position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;display:none';
loopSvg.innerHTML = '<path fill="rgba(255,122,69,.10)" stroke="#ff7a45" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>';
view.appendChild(loopSvg);
function loopMove(ev) {
  const px = eventPx(ev), last = loopDraw.at(-1);
  if (last && Math.hypot(px.x - last[0], px.y - last[1]) < 3) return;
  loopDraw.push([px.x, px.y]);
  loopSvg.style.display = loopDraw.length > 2 ? '' : 'none';
  loopSvg.firstChild.setAttribute('d', 'M' + loopDraw.map(p => p.map(c => c.toFixed(1)).join(' ')).join('L'));
}
function loopCancel() { loopDraw = null; loopSvg.style.display = 'none'; }
function inLoop(pts, x, y) {
  let hit = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, yi] = pts[i], [xj, yj] = pts[j];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) hit = !hit;
  }
  return hit;
}
/** The hand lifted: false when it was only a click. */
function loopEnd() {
  const pts = loopDraw;
  loopCancel();
  if (!pts || pts.length < 4) return false;
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys), size = Math.hypot(x1 - x0, y1 - y0);
  if (size < 12) return false;
  const [a, b] = [pts[0], pts.at(-1)], closed = Math.hypot(a[0] - b[0], a[1] - b[1]) < 0.4 * size && Math.min(x1 - x0, y1 - y0) > 0.12 * size;
  const r = cvs0().getBoundingClientRect(), evAt = ([x, y]) => ({ clientX: x + r.left, clientY: y + r.top });
  const thin = pts.filter((_, i) => i % Math.ceil(pts.length / 40) === 0);
  const hits = thin.map(p => faceHit(evAt(p))).filter(Boolean);
  // what is seen inside: a grid of rays, spread evenly so that a big model may stop early
  const probes = [];
  if (closed) { const n = 14; for (let i = 0; i < n * n; i++) { const p = [x0 + ((i % n) + .5) / n * (x1 - x0), y0 + (Math.floor(i / n) + .5) / n * (y1 - y0)]; if (inLoop(pts, ...p)) probes.push(p); } }
  const seen = [], t0 = performance.now();
  for (let k = 0; k < 5 && performance.now() - t0 < 400; k++) for (let i = k; i < probes.length; i += 5) { const h = faceHit(evAt(probes[i])); if (h) seen.push({ h, p: probes[i] }); }
  const all = seen.length ? seen : hits.map(h => ({ h, p: null }));
  const by = new Map();
  for (const x of all) { if (!by.has(x.h.part)) by.set(x.h.part, []); by.get(x.h.part).push(x); }
  const mid = [(x0 + x1) / 2, (y0 + y1) / 2], dist = q => (q ? Math.hypot(q[0] - mid[0], q[1] - mid[1]) : 0);
  const inside = [...by].map(([part, l]) => ({ part, share: Math.round(100 * l.length / all.length), h: l.reduce((m, q) => (dist(q.p) < dist(m.p) ? q : m)).h }))
    .sort((p, q) => q.share - p.share).slice(0, 8);
  const depths = all.map(x => viewDepth(x.h.world)).sort((p, q) => p - q);
  const depth = depths.length ? depths[depths.length >> 1] : viewDepth(controls.target);
  const line = thin.map(p => rayPointAt(evAt(p), depth));
  if (closed) line.push(line[0].clone());
  dropRegion();
  const g = new LineGeometry(); g.setPositions(line.flatMap(v => v.toArray()));
  const obj = new Line2(g, lineMat({ color: C_LOOP, linewidth: 3, depthTest: false }));
  obj.renderOrder = 13; scene.add(obj);
  region = { closed, hits, inside, line, obj, at: inside[0]?.h.world.clone() ?? rayPointAt(evAt(mid), depth), edge: rayPointAt(evAt([x1, mid[1]]), depth) };
  return true;
}
function dropRegion() { if (!region) return; dropObj(region.obj); region = null; }
function commentHere(ev, keep) {
  if (!keep) dropRegion();
  const pk = pickAt(ev, 'auto');
  if (!pk) { if (!keep && !$('tkText').value.trim()) talkClose(); return; }
  toggleSelect(pk, keep);
  talkFocus();
}
