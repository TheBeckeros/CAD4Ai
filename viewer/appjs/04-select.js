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
  talkBar();
  renderStrokeInfo();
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

// ================================================================ drawing
// The pen draws over the screen (a 2D layer above the 3D view), so the view is locked while a
// drawing exists. Each screen point that lands on the model also keeps its exact 3D hit for Claude.
let active = null;
const ink = document.createElement('canvas');
// explicit size: a canvas is shown at its pixel size (w × devicePixelRatio) otherwise, which drifts from the cursor
ink.style.cssText = 'position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none';
view.appendChild(ink);
function drawInk() {
  const w = view.clientWidth, h = view.clientHeight, d = devicePixelRatio;
  if (ink.width !== Math.round(w * d) || ink.height !== Math.round(h * d)) { ink.width = Math.round(w * d); ink.height = Math.round(h * d); }
  const c = ink.getContext('2d');
  c.setTransform(d, 0, 0, d, 0, 0);
  c.clearRect(0, 0, w, h);
  c.lineWidth = 3; c.lineCap = c.lineJoin = 'round';
  for (const s of strokes) {
    c.strokeStyle = s.color;
    c.beginPath();
    s.screen.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y));
    if (s.screen.length === 1) c.lineTo(s.screen[0][0] + 0.1, s.screen[0][1]);
    c.stroke();
  }
}
new ResizeObserver(drawInk).observe(view);
function penPoint(s, ev) {
  const px = eventPx(ev);
  s.screen.push([px.x, px.y]);
  const h = faceHit(ev);
  if (h) s.hits.push({ part: h.part, local: h.local, normal: h.normal });
  else s.misses.push([px.x / px.w, px.y / px.h]);
}
// a drawing is tied to the current view: the view moves freely until the first stroke starts
function lockView() { controls.enabled = !strokes.length; }
function clearStrokes(silent) {
  strokes.length = 0;
  drawInk(); lockView();
  if (!silent) renderStrokeInfo();
}
function undoStroke() { strokes.pop(); drawInk(); lockView(); renderStrokeInfo(); }
function renderStrokeInfo() {
  talkBar();
  $('strokeInfo').textContent = strokes.length ? `${strokes.length} pen ${strokes.length === 1 ? 'stroke' : 'strokes'}.` : 'No strokes.';
  hint();
}
