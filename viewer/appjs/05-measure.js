// CAD4Ai viewer part 05-measure: measurement.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ============================================================ measurement
const measGroup = new THREE.Group(); scene.add(measGroup);
let measSeq = 0;
function entGeom(pk) {
  const p = model.parts[pk.part];
  const e = { pick: pk, part: pk.part, point: pk.local.slice() };
  if (pk.type === 'face') {
    const f = p.an.faces[pk.id];
    e.face = f;
    if (f.type === 'plane') { e.kind = 'plane'; e.n = f.normal; e.c = f.centroid; }
    else if (f.type === 'cylinder') { e.kind = 'cyl'; e.axis = f.axis; e.center = f.center; e.r = f.radius; e.len = f.length; }
    else e.kind = 'point';
  } else if (pk.type === 'edge') {
    const ed = p.an.edges[pk.id];
    e.edge = ed;
    if (ed.type === 'line') { e.kind = 'line'; e.dir = ed.dir; e.p0 = ed.points[0]; }
    else if (ed.type === 'circle' || ed.type === 'arc') { e.kind = 'circle'; e.axis = ed.normal; e.center = ed.center; e.r = ed.radius; }
    else e.kind = 'point';
  } else { e.kind = 'point'; e.point = (pk.type === 'vertex' ? p.an.verts[pk.id].p : pk.local).slice(); }
  return e;
}
const ang = (a, b) => THREE.MathUtils.radToDeg(Math.acos(Math.min(1, Math.abs(v3.dot(v3.norm(a), v3.norm(b))))));
function lineLineClosest(p1, d1, p2, d2) {
  const w = v3.sub(p1, p2), a = v3.dot(d1, d1), b = v3.dot(d1, d2), c = v3.dot(d2, d2), d = v3.dot(d1, w), e = v3.dot(d2, w);
  const den = a * c - b * b;
  if (Math.abs(den) < 1e-12) { const t = e / c; const q = v3.add(p2, v3.mul(d2, t)); return [p1, q]; }
  const s = (b * e - c * d) / den, t = (a * e - b * d) / den;
  return [v3.add(p1, v3.mul(d1, s)), v3.add(p2, v3.mul(d2, t))];
}
function describeEnt(e) { return entityInfo(e.pick).title; }
// vertex and the two leg directions of an angle, for the arc; like the distances, A and B are taken in one frame
function angleGeom(A, B) {
  const V = a => new THREE.Vector3(...a);
  const P1 = V(A.point), P2 = V(B.point);
  const lineOf = e => e.kind === 'line' ? [V(e.p0), V(e.dir).normalize()] : (e.kind === 'cyl' || e.kind === 'circle') ? [V(e.center), V(e.axis).normalize()] : null;
  const toward = (d, o, p) => d.clone().multiplyScalar(p.clone().sub(o).dot(d) < 0 ? -1 : 1);
  const anyPerp = n => new THREE.Vector3().crossVectors(n, Math.abs(n.x) < 0.9 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0)).normalize();
  let vx, u, w;
  if (A.kind === 'plane' && B.kind === 'plane') {
    const n1 = V(A.n).normalize(), n2 = V(B.n).normalize(), L = new THREE.Vector3().crossVectors(n1, n2), l2 = L.lengthSq();
    if (l2 < 1e-12) return {};
    const x0 = new THREE.Vector3().crossVectors(n2, L).multiplyScalar(n1.dot(V(A.c))).add(new THREE.Vector3().crossVectors(L, n1).multiplyScalar(n2.dot(V(B.c)))).divideScalar(l2);
    L.normalize();
    const M = P1.clone().add(P2).multiplyScalar(0.5);
    vx = x0.clone().addScaledVector(L, L.dot(M.sub(x0)));
    const leg = (p, n) => { const d = p.clone().sub(vx); d.addScaledVector(L, -L.dot(d)); return d.lengthSq() > 1e-12 ? d.normalize() : new THREE.Vector3().crossVectors(L, n).normalize(); };
    u = leg(P1, n1); w = leg(P2, n2);
  } else if (A.kind === 'plane' || B.kind === 'plane') {
    const pl = A.kind === 'plane' ? A : B, o = pl === A ? B : A, lo = lineOf(o);
    if (!lo) return {};
    const [p0, d] = lo, n = V(pl.n).normalize(), den = n.dot(d);
    if (Math.abs(den) < 1e-9) return {};
    vx = p0.clone().addScaledVector(d, n.dot(V(pl.c).sub(p0)) / den);
    const uL = toward(d, vx, V(o.point)), uP = uL.clone().addScaledVector(n, -n.dot(uL));
    const uPn = uP.lengthSq() > 1e-12 ? uP.normalize() : anyPerp(n);
    [u, w] = pl === A ? [uPn, uL] : [uL, uPn];
  } else {
    const la = lineOf(A), lb = lineOf(B);
    if (!la || !lb) return {};
    const [q1, q2] = lineLineClosest(la[0].toArray(), la[1].toArray(), lb[0].toArray(), lb[1].toArray());
    vx = V(q1).lerp(V(q2), 0.5);
    u = toward(la[1], vx, P1); w = toward(lb[1], vx, P2);
  }
  return { vertex: { part: A.part, p: vx.toArray() }, u: u.toArray(), w: w.toArray() };
}

function computeMeasure(mode, A, B) {
  const refs = B ? [describeEnt(A), describeEnt(B)] : [describeEnt(A)];
  const isRound = e => e.kind === 'cyl' || e.kind === 'circle';
  // centre line drawn with axis dimensions: through the feature, a bit longer than it
  const axisOf = e => ({ part: e.part, c: e.center, d: v3.norm(e.axis), half: Math.max(e.len ?? 0, 2 * e.r) / 2 + e.r * 0.6 });
  if (!B) {
    if (isRound(A)) return { kind: 'dia', value: 2 * A.r, text: `Ø ${fmtn(2 * A.r)} mm (R ${fmtn(A.r)})`, a: { part: A.part, p: A.center }, b: { part: A.part, p: A.point }, round: { axis: A.axis, center: A.center, point: A.point, r: A.r }, refs };
    return null;
  }
  const P1 = A.point, P2 = B.point;
  const ptpt = () => {
    const d = v3.dist(P1, P2), dd = v3.sub(P2, P1);
    return { kind: 'dist', value: d, text: `${fmtn(d)} mm`, comp: dd, a: { part: A.part, p: P1 }, b: { part: B.part, p: P2 }, refs };
  };
  if (mode === 'pp') return ptpt();
  const dirOf = e => (e.kind === 'plane' ? e.n : e.kind === 'line' ? e.dir : isRound(e) ? e.axis : null);
  if (mode === 'angle') {
    const da = dirOf(A), db = dirOf(B);
    if (!da || !db) return { error: 'Measure angles between planes or straight edges.' };
    let deg;
    if ((A.kind === 'plane') !== (B.kind === 'plane') && (A.kind === 'line' || B.kind === 'line')) deg = 90 - ang(da, db);
    else deg = ang(da, db);
    return { kind: 'angle', value: deg, text: `${fmtn(deg, 2)}°${deg > 0.01 && deg < 179.99 ? ` (${fmtn(180 - deg, 2)}°)` : ''}`, a: { part: A.part, p: P1 }, b: { part: B.part, p: P2 }, refs, ...angleGeom(A, B) };
  }
  // auto
  if (isRound(A) && isRound(B)) {
    if (ang(A.axis, B.axis) < 0.05) {
      // pitch of two parallel axes: closest points on the axes near the clicked spots, with ΔX ΔY ΔZ
      const [q1, q2] = lineLineClosest(A.point, A.axis, B.center, B.axis);
      const d = v3.dist(q1, q2);
      return { kind: 'dist', value: d, text: `axes ${fmtn(d)} mm`, comp: v3.sub(q2, q1), a: { part: A.part, p: q1 }, b: { part: B.part, p: q2 }, refs, axes: [axisOf(A), axisOf(B)] };
    }
    const d = v3.dist(A.center, B.center);
    return { kind: 'dist', value: d, text: `centers ${fmtn(d)} mm`, a: { part: A.part, p: A.center }, b: { part: B.part, p: B.center }, refs };
  }
  if (A.kind === 'plane' && B.kind === 'plane') {
    if (ang(A.n, B.n) < 0.05) {
      const d = Math.abs(v3.dot(A.n, v3.sub(P1, B.c)));
      const q = v3.sub(P1, v3.mul(B.n, v3.dot(B.n, v3.sub(P1, B.c))));
      return { kind: 'dist', value: d, text: `${fmtn(d)} mm (parallel faces)`, a: { part: A.part, p: P1 }, b: { part: B.part, p: q }, refs };
    }
    const deg = ang(A.n, B.n);
    return { kind: 'angle', value: deg, text: `${fmtn(deg, 2)}° mezi plochami`, a: { part: A.part, p: P1 }, b: { part: B.part, p: P2 }, refs, ...angleGeom(A, B) };
  }
  // a point or a straight edge against the axis of a hole / pin
  const round = isRound(A) ? A : isRound(B) ? B : null, rest = round === A ? B : A;
  if (round && (rest.kind === 'point' || (rest.kind === 'line' && ang(rest.dir, round.axis) < 0.05))) {
    const ax = v3.norm(round.axis), from = rest.point;
    const q = v3.add(round.center, v3.mul(ax, v3.dot(v3.sub(from, round.center), ax)));
    const d = v3.dist(from, q);
    const what = rest.kind === 'line' ? 'edge ∥ axis' : 'point ↔ axis';
    return { kind: 'dist', value: d, text: `${what} ${fmtn(d)} mm`, comp: v3.sub(from, q), a: { part: round.part, p: q }, b: { part: rest.part, p: from }, refs, axes: [axisOf(round)] };
  }
  const plane = A.kind === 'plane' ? A : B.kind === 'plane' ? B : null;
  const other = plane === A ? B : A;
  if (plane && (other.kind === 'point')) {
    const d = Math.abs(v3.dot(plane.n, v3.sub(other.point, plane.c)));
    const q = v3.sub(other.point, v3.mul(plane.n, v3.dot(plane.n, v3.sub(other.point, plane.c))));
    return { kind: 'dist', value: d, text: `${fmtn(d)} mm (normal to face)`, a: { part: other.part, p: other.point }, b: { part: plane.part, p: q }, refs };
  }
  if (plane && other.kind === 'line') {
    if (Math.abs(v3.dot(plane.n, other.dir)) < 1e-3) {
      const d = Math.abs(v3.dot(plane.n, v3.sub(other.point, plane.c)));
      const q = v3.sub(other.point, v3.mul(plane.n, v3.dot(plane.n, v3.sub(other.point, plane.c))));
      return { kind: 'dist', value: d, text: `${fmtn(d)} mm (edge ∥ face)`, a: { part: other.part, p: other.point }, b: { part: plane.part, p: q }, refs };
    }
    const deg = 90 - ang(plane.n, other.dir);
    return { kind: 'angle', value: deg, text: `${fmtn(deg, 2)}° edge to face`, a: { part: other.part, p: other.point }, b: { part: plane.part, p: P2 === other.point ? P1 : P2 }, refs, ...angleGeom(A, B) };
  }
  if (plane && isRound(other)) {
    const parallel = Math.abs(v3.dot(plane.n, other.axis)) < 1e-3;
    if (parallel) {
      const d = Math.abs(v3.dot(plane.n, v3.sub(other.center, plane.c)));
      const q = v3.sub(other.center, v3.mul(plane.n, v3.dot(plane.n, v3.sub(other.center, plane.c))));
      return { kind: 'dist', value: d, text: `axis ${fmtn(d)} mm, surface ${fmtn(d - other.r)} mm`, a: { part: other.part, p: other.center }, b: { part: plane.part, p: q }, refs };
    }
    // axis normal to the face: where the axis hits the face and how far that is from the clicked point
    const ax = v3.norm(other.axis);
    const t = v3.dot(plane.n, v3.sub(plane.c, other.center)) / v3.dot(plane.n, ax);
    const hitP = v3.add(other.center, v3.mul(ax, t));
    const d = v3.dist(hitP, plane.point);
    return { kind: 'dist', value: d, text: `axis ↔ point ${fmtn(d)} mm (axis meets face at ${fmtv(hitP)})`, a: { part: other.part, p: hitP }, b: { part: plane.part, p: plane.point }, refs, comp: v3.sub(plane.point, hitP) };
  }
  if (A.kind === 'line' && B.kind === 'line') {
    if (ang(A.dir, B.dir) < 0.05) {
      const [q1, q2] = lineLineClosest(P1, A.dir, B.p0, B.dir);
      const d = v3.dist(q1, q2);
      return { kind: 'dist', value: d, text: `${fmtn(d)} mm (parallel edges)`, a: { part: A.part, p: q1 }, b: { part: B.part, p: q2 }, refs };
    }
    const deg = ang(A.dir, B.dir);
    return { kind: 'angle', value: deg, text: `${fmtn(deg, 2)}° mezi hranami`, a: { part: A.part, p: P1 }, b: { part: B.part, p: P2 }, refs, ...angleGeom(A, B) };
  }
  return ptpt();
}

// ---- dimensions on screen: sizes are in screen pixels (pxWorld) and every dimension is redrawn when the camera moves,
// so arrows, offsets and arcs keep their size at any zoom and the dimension line stays square to the view
controls.addEventListener('change', () => { measDirty = true; });
const MEAS_PX = { off: 34, arrow: 13, ext: 7, arc: 58, lead: 30, dot: 7 };
/** World length of one CSS pixel at `at` (perspective depends on the depth, orthographic does not). */
function pxWorld(at) {
  const h = view.clientHeight || 1;
  if (camera === ortho) return (ortho.top - ortho.bottom) / ortho.zoom / h;
  const dir = camera.getWorldDirection(new THREE.Vector3());
  const depth = Math.max(1e-6, at.clone().sub(camera.position).dot(dir));
  return 2 * depth * Math.tan(THREE.MathUtils.degToRad(persp.fov / 2)) / h;
}
function screenDir(from, dir) {   // unit 2D screen direction (CSS px, y down) of a world direction at a point
  const px = { w: view.clientWidth, h: view.clientHeight };
  const a = toScreen(from, px), b = toScreen(from.clone().addScaledVector(dir, pxWorld(from) * 20), px);
  const v = new THREE.Vector2(b.x - a.x, b.y - a.y);
  return v.lengthSq() > 1e-9 ? v.normalize() : new THREE.Vector2(1, 0);
}
function storeMeas() {
  if (!model.info) return;
  const keep = measurements.map(({ objs, label, _drag, ...m }) => m);
  try { localStorage.setItem('cadp.meas:' + model.info.path, JSON.stringify({ seq: measSeq, list: keep })); } catch { /* per-viewer convenience */ }
}
function restoreMeas() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem('cadp.meas:' + (model.info?.path || '')) || 'null'); } catch { /* none */ }
  if (!saved?.list?.length) return;
  measSeq = Math.max(measSeq, saved.seq || 0);
  for (const m of saved.list) if (model.parts[m.a?.part] && model.parts[m.b?.part]) { measurements.push(m); drawMeasurement(m); }
  renderMeasurements();
}
function addMeasurement(m) {
  m.id = ++measSeq;
  measurements.push(m);
  measSel = m.id;
  drawMeasurement(m);
  renderMeasurements(); storeMeas(); hint();
}
// measurement drawing helpers: every object owns its geometry and material, disposeMeas frees them
const MEAS_COLOR = 0x8fb4ff, AXIS_COL = [0xe5655a, 0x7cbf8a, 0x7fa7d6];
function measLine(pts, opts) {
  const g = new LineGeometry(); g.setPositions(pts.flatMap(p => p.toArray()));
  const ln = new Line2(g, lineMat({ color: MEAS_COLOR, linewidth: 1.5, depthTest: false, ...opts }));
  if (opts?.dashed) ln.computeLineDistances();
  ln.renderOrder = 12; return ln;
}
const measDash = (at = model.center) => { const k = pxWorld(at); return { dashed: true, dashSize: k * 7, gapSize: k * 5 }; };
function measPoints(pts, size = MEAS_PX.dot, color = MEAS_COLOR) {
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pts.flatMap(p => p.toArray()), 3));
  const o = new THREE.Points(g, new THREE.PointsMaterial({ color, size, sizeAttenuation: false, depthTest: false })); o.renderOrder = 12; return o;
}
function measLabel(text, pos, cls = '') {
  const div = document.createElement('div'); div.className = `lbl meas ${cls}`; div.textContent = text;
  const l = new CSS2DObject(div); l.position.copy(pos); return l;
}
function measArrow(tip, dir, h) {  // cone whose tip sits at `tip`, pointing along `dir`
  const c = new THREE.Mesh(new THREE.ConeGeometry(h * 0.33, h, 12), new THREE.MeshBasicMaterial({ color: MEAS_COLOR, depthTest: false }));
  c.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir); c.position.copy(tip).addScaledVector(dir, -h / 2); c.renderOrder = 12; return c;
}
function disposeMeas(objs) {
  for (const o of objs || []) {
    o.parent?.remove(o); if (o.element) o.element.remove();
    o.geometry?.dispose();
    if (o.material) { lineMats.delete(o.material); o.material.dispose(); }
  }
}
let measFirst = [], measPrev = [];   // temporary: marker of the first pick, hover preview
function clearMeasPrev() { disposeMeas(measPrev); measPrev = []; }
function clearMeasTemp() { disposeMeas(measFirst); measFirst = []; clearMeasPrev(); }
/** The label is one persistent HTML element per dimension (it must survive redraws while it is dragged). */
function measLabelObj(m) {
  if (!m.label) {
    m.label = measLabel('', new THREE.Vector3());
    const el = m.label.element;
    el.style.pointerEvents = 'auto'; el.style.cursor = 'move';
    el.addEventListener('pointerdown', ev => {
      if (ev.button !== 0) return;
      ev.stopPropagation(); ev.preventDefault();
      measSel = m.id; renderMeasurements(); measDirty = true;
      const start = { x: ev.clientX, y: ev.clientY, off: m.offPx ?? null, dir: m._drag?.clone() };
      // listen on the window: the pointer may leave the label while dragging
      const move = e => {
        if (!start.dir) return;
        const d = (e.clientX - start.x) * start.dir.x + (e.clientY - start.y) * start.dir.y;
        m.offPx = (start.off ?? defaultOff(m)) + d; measDirty = true;
      };
      const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); storeMeas(); };
      addEventListener('pointermove', move); addEventListener('pointerup', up);
    });
  }
  return m.label;
}
const defaultOff = m => (m.kind === 'angle' ? MEAS_PX.arc : m.kind === 'dist' ? MEAS_PX.off : MEAS_PX.lead);
function drawMeasurement(m) {
  disposeMeas(m.objs);
  m.objs = [];
  const a = toWorld(m.a.part, m.a.p), b = toWorld(m.b.part, m.b.p);
  const mid = a.clone().lerp(b, 0.5), k = pxWorld(mid), off = m.offPx ?? defaultOff(m);
  const camRight = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0), camUp = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1);
  let labelPos, anchor = null, dragDir = camRight.clone().add(camUp).normalize();
  if (m.kind === 'dia' && m.round) {
    // circle around the axis at the clicked point, diameter with arrows, label on a leader outside the circle
    const R = m.round, ax = new THREE.Vector3(...R.axis).normalize(), o = partOffset(m.a.part);
    const c = new THREE.Vector3(...R.center); const pp = new THREE.Vector3(...R.point);
    c.addScaledVector(ax, pp.clone().sub(c).dot(ax));
    // the diameter is drawn square to the view, so it reads at any angle
    let u = new THREE.Vector3().crossVectors(ax, camera.getWorldDirection(new THREE.Vector3()));
    if (u.lengthSq() < 1e-8) u.crossVectors(ax, Math.abs(ax.x) < 0.9 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0));
    u.normalize();
    const w = new THREE.Vector3().crossVectors(ax, u);
    const pts = [];
    for (let i = 0; i <= 64; i++) { const t = i / 64 * Math.PI * 2; pts.push(c.clone().addScaledVector(u, Math.cos(t) * R.r).addScaledVector(w, Math.sin(t) * R.r).add(o)); }
    const d1 = c.clone().addScaledVector(u, R.r).add(o), d2 = c.clone().addScaledVector(u, -R.r).add(o), kc = pxWorld(d1);
    m.objs.push(measLine(pts, { linewidth: 2.2 }), measLine([d1, d2], { linewidth: 1.4 }),
      measArrow(d1, u.clone(), MEAS_PX.arrow * kc), measArrow(d2, u.clone().negate(), MEAS_PX.arrow * kc));
    anchor = d1; labelPos = d1.clone().addScaledVector(u, off * kc); dragDir = u;
    m.objs.push(measLine([d1, labelPos], { linewidth: 1 }));
  } else if (m.kind === 'angle' && m.vertex) {
    // arc between the two legs at the vertex, radius in screen pixels
    const V = toWorld(m.vertex.part, m.vertex.p), u = new THREE.Vector3(...m.u).normalize(), w = new THREE.Vector3(...m.w).normalize();
    const R = Math.abs(off) * pxWorld(V), th = Math.acos(THREE.MathUtils.clamp(u.dot(w), -1, 1));
    const e2 = w.clone().addScaledVector(u, -u.dot(w));
    if (e2.lengthSq() < 1e-12) e2.crossVectors(u, Math.abs(u.x) < 0.9 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0));
    e2.normalize();
    const at = (t, r) => V.clone().addScaledVector(u, Math.cos(t) * r).addScaledVector(e2, Math.sin(t) * r);
    const arc = []; for (let i = 0; i <= 40; i++) arc.push(at(th * i / 40, R));
    const kv = pxWorld(V), h = MEAS_PX.arrow * kv;
    const tan0 = e2.clone(), tan1 = u.clone().multiplyScalar(-Math.sin(th)).addScaledVector(e2, Math.cos(th));
    m.objs.push(measLine(arc, { linewidth: 2 }), measLine([V, V.clone().addScaledVector(u, R * 1.15)], { linewidth: 1 }), measLine([V, V.clone().addScaledVector(w, R * 1.15)], { linewidth: 1 }),
      measArrow(at(0, R), tan0.negate(), h), measArrow(at(th, R), tan1, h), measPoints([a, b]));
    anchor = at(th / 2, R); labelPos = at(th / 2, R + 18 * kv); dragDir = anchor.clone().sub(V).normalize();
  } else if (m.kind === 'dist' && a.distanceTo(b) > 1e-9) {
    // dimension line offset sideways, square to the segment and the current view; extension lines past it, arrowheads
    const dir = b.clone().sub(a).normalize(), vd = camera.getWorldDirection(new THREE.Vector3());
    const side = new THREE.Vector3().crossVectors(dir, vd);
    if (side.lengthSq() < 1e-8) side.copy(camUp).addScaledVector(dir, -camUp.dot(dir));
    side.normalize();
    // keep the side the label was on: flip so the side points up/right on screen
    if (side.dot(camUp) + side.dot(camRight) * 0.3 < 0) side.negate();
    const a2 = a.clone().addScaledVector(side, off * k), b2 = b.clone().addScaledVector(side, off * k), h = MEAS_PX.arrow * k;
    const ext = Math.sign(off || 1) * MEAS_PX.ext * k;
    const inside = a.distanceTo(b) > 2.6 * h;   // arrows outside when the dimension is too short for them
    m.objs.push(measLine([a2, b2], { linewidth: 1.8 }), measLine([a, a2.clone().addScaledVector(side, ext)], { linewidth: 1 }), measLine([b, b2.clone().addScaledVector(side, ext)], { linewidth: 1 }),
      measArrow(a2, inside ? dir.clone().negate() : dir.clone(), h), measArrow(b2, inside ? dir.clone() : dir.clone().negate(), h), measPoints([a, b]));
    if (!inside) m.objs.push(measLine([a2.clone().addScaledVector(dir, -3 * h), b2.clone().addScaledVector(dir, 3 * h)], { linewidth: 1.2 }));
    labelPos = a2.clone().lerp(b2, 0.5).addScaledVector(side, Math.sign(off || 1) * 14 * k); dragDir = side;
    // ΔX ΔY ΔZ drawn as three axis-coloured legs from A to B
    if ($('measComp').checked && m.comp) {
      let p = a.clone();
      [0, 1, 2].forEach(i => {
        if (Math.abs(m.comp[i]) < 1e-6) return;
        const q = p.clone(); q.setComponent(i, q.getComponent(i) + m.comp[i]);
        m.objs.push(measLine([p, q], { color: AXIS_COL[i], linewidth: 1.4, ...measDash(p) }));
        const l = measLabel(`${'XYZ'[i]} ${fmtn(Math.abs(m.comp[i]))}`, p.clone().lerp(q, 0.5), 'comp'); l.element.style.borderColor = '#' + AXIS_COL[i].toString(16).padStart(6, '0');
        m.objs.push(l); p = q;
      });
    }
    // centre lines of the measured axes (dash-dot style of a drawing)
    for (const x of m.axes || []) {
      const o = partOffset(x.part), c = new THREE.Vector3(...x.c).add(o), d = new THREE.Vector3(...x.d);
      m.objs.push(measLine([c.clone().addScaledVector(d, -x.half), c.clone().addScaledVector(d, x.half)], { linewidth: 1, ...measDash(c) }));
    }
  } else if (m.kind === 'info') {
    // one feature: dot and a label on a short leader up-right on screen
    const kp = pxWorld(a);
    m.objs.push(measPoints([a], 9));
    anchor = a; dragDir = camRight.clone().add(camUp).normalize(); labelPos = a.clone().addScaledVector(dragDir, off * kp);
    m.objs.push(measLine([a, labelPos], { linewidth: 1 }));
  } else {
    m.objs.push(measLine([a, b], { linewidth: 2, ...measDash(mid) }), measPoints([a, b]));
    labelPos = mid;
  }
  let text = m.text;
  if ($('measComp').checked && m.comp && m.kind !== 'dist') text += `  ΔX ${fmtn(m.comp[0])} ΔY ${fmtn(m.comp[1])} ΔZ ${fmtn(m.comp[2])}`;
  const lbl = measLabelObj(m);
  lbl.element.textContent = `${m.id}: ${text}`;
  lbl.element.classList.toggle('sel', m.id === measSel);
  lbl.position.copy(labelPos);
  if (lbl.parent !== measGroup) measGroup.add(lbl);
  m._drag = screenDir(labelPos, dragDir);
  // a label on a leader starts at the leader's end instead of covering it
  if (anchor) { const d = m._drag.clone().multiplyScalar(Math.sign(off || 1)); lbl.center.set(d.x > 0.35 ? 0 : d.x < -0.35 ? 1 : 0.5, d.y > 0.35 ? 0 : d.y < -0.35 ? 1 : 0.5); }
  else lbl.center.set(0.5, 0.5);
  for (const o of m.objs) measGroup.add(o);
  measGroup.visible = $('measShow').checked;
}
function removeMeasurement(id) {
  const i = measurements.findIndex(m => m.id === id);
  if (i < 0) return;
  disposeMeas(measurements[i].objs); disposeMeas([measurements[i].label]);
  measurements.splice(i, 1);
  if (measSel === id) measSel = null;
  renderMeasurements(); storeMeas();
}
function clearMeasurements(keepStore) {
  for (const m of [...measurements]) { disposeMeas(m.objs); disposeMeas([m.label]); }
  measurements.length = 0; measSel = null; measPicks = []; clearMeasTemp(); renderMeasurements();
  if (!keepStore) storeMeas();
}
function renderMeasurements() {
  $('nMeas').textContent = measurements.length;
  const el = $('measList');
  el.innerHTML = measurements.map(m => `<div class="item ${m.id === measSel ? 'sel' : ''}" data-id="${m.id}"><div class="t">${m.id}: ${esc(m.text)}</div>
    <div class="d">${esc(m.refs.join(' ↔ '))}${m.comp ? `<br>ΔX ${fmtn(m.comp[0])} · ΔY ${fmtn(m.comp[1])} · ΔZ ${fmtn(m.comp[2])} mm` : ''}</div>
    <div class="acts"><button data-id="${m.id}" data-a="note">Request for this dimension…</button><button data-id="${m.id}" data-a="copy" title="Copy the value">Copy</button><button data-id="${m.id}" data-a="rm" class="danger">Delete</button></div></div>`).join('')
    || '<div class="muted">No measurements yet.</div>';
  el.querySelectorAll('.item[data-id]').forEach(it => it.onclick = e => { if (e.target.closest('button')) return; measSel = +it.dataset.id; renderMeasurements(); measDirty = true; });
  el.querySelectorAll('button').forEach(b => b.onclick = () => {
    const id = +b.dataset.id, m = measurements.find(x => x.id === id);
    if (b.dataset.a === 'rm') removeMeasurement(id);
    else if (b.dataset.a === 'copy') navigator.clipboard?.writeText(m.value !== undefined ? fmtn(m.value) : m.text).then(() => toast('Copied: ' + fmtn(m.value)), () => toast('The browser did not allow copying.', true));
    else openNote({ measurementOnly: id });
  });
}
/** Point-point mode: a click near the middle of a straight edge snaps to the middle, on a circular edge to its centre. */
function snapPick(pick, ev) {
  if (pick?.type !== 'edge' || !ev) return pick;
  const p = model.parts[pick.part], e = p.an.edges[pick.id], px = { w: view.clientWidth, h: view.clientHeight }, mouse = eventPx(ev);
  const near = (local, r) => { const s = toScreen(toWorld(pick.part, local), px); return Math.hypot(s.x - mouse.x, s.y - mouse.y) < r; };
  if ((e.type === 'circle' || e.type === 'arc') && e.center) return { ...pick, local: [...e.center], snap: 'centre' };
  if (e.type === 'line') {
    const m = e.points[0].map((c, i) => (c + e.points[e.points.length - 1][i]) / 2);
    if (near(m, 14)) return { ...pick, local: m, snap: 'middle' };
  }
  return pick;
}
/** One feature on its own: area of a face, length of an edge, coordinates of a point. */
function infoMeasure(pick) {
  const p = model.parts[pick.part], refs = [entityInfo(pick).title];
  const at = { part: pick.part, p: pick.local.slice() };
  if (pick.type === 'face') {
    const f = p.an.faces[pick.id];
    const t = f.type === 'cylinder' ? `Ø ${fmtn(2 * f.radius)} · L ${fmtn(f.length)} · A ${fmtn(f.area)} mm²` : `A ${fmtn(f.area)} mm²${f.type === 'plane' ? ` · n ${fmtv(f.normal)}` : ''}`;
    return { kind: 'info', value: f.area, text: t, a: at, b: at, refs };
  }
  if (pick.type === 'edge') {
    const e = p.an.edges[pick.id];
    const t = e.type === 'line' ? `L ${fmtn(e.length)} mm` : e.radius ? `R ${fmtn(e.radius)} (Ø ${fmtn(2 * e.radius)}) · L ${fmtn(e.length)} mm` : `L ${fmtn(e.length)} mm`;
    return { kind: 'info', value: e.length, text: t, a: at, b: at, refs };
  }
  const v = pick.type === 'vertex' ? p.an.verts[pick.id].p : pick.local;
  const w = toWorld(pick.part, v);
  return { kind: 'info', value: 0, text: `X ${fmtn(v[0])}  Y ${fmtn(v[1])}  Z ${fmtn(v[2])}`, a: { part: pick.part, p: v.slice() }, b: { part: pick.part, p: v.slice() }, refs, world: w.toArray() };
}
/** Shortest distance between two parts (their meshes in the current placement). */
function minDistance(ia, ib) {
  const A = model.parts[ia], B = model.parts[ib];
  const oa = partOffset(ia), ob = partOffset(ib);
  const M = new THREE.Matrix4().makeTranslation(ob.x - oa.x, ob.y - oa.y, ob.z - oa.z);   // B local -> A local
  const t1 = {}, t2 = {};
  A.geo.boundsTree.closestPointToGeometry(B.geo, M, t1, t2);
  // three-mesh-bvh gives target1 in A's frame and target2 already back in B's own frame
  const p1 = t1.point.clone(), p2 = t2.point.clone();
  const d = t1.distance;
  return { kind: 'dist', value: d, text: d < 1e-4 ? 'touching / overlapping (0 mm)' : `min ${fmtn(d)} mm`, comp: v3.sub(p2.clone().add(ob).toArray(), p1.clone().add(oa).toArray()),
    a: { part: ia, p: p1.toArray() }, b: { part: ib, p: p2.toArray() }, refs: [`Part ${A.name}`, `Part ${B.name}`] };
}
function measureClick(pick, shift, ev) {
  clearMeasPrev();
  if (!pick) return;
  const mode = $('measMode').value;
  if (mode === 'one') return addMeasurement(infoMeasure(pick));
  if (mode === 'min') {
    measPicks.push({ part: pick.part, obj: highlight({ type: 'part', part: pick.part, id: pick.part }, 0x8fb4ff, true) });
    if (measPicks.length < 2) { hint(); return; }
    const [A, B] = measPicks;
    for (const mp of measPicks) dropObj(mp.obj);
    measPicks = []; clearMeasTemp(); hint();
    if (A.part === B.part) return toast('Pick two different parts.', true);
    return addMeasurement(minDistance(A.part, B.part));
  }
  if (mode === 'pp') pick = snapPick(pick, ev);
  const e = entGeom(pick);
  if (pick.snap) e.kind = 'point', e.point = pick.local.slice();
  if (mode === 'dia') {
    const m = computeMeasure('auto', e);
    if (!m) return toast('Click a hole, pin or circular edge.', true);
    return addMeasurement(m);
  }
  if (mode === 'auto' && measPicks.length === 0 && (e.kind === 'cyl' || e.kind === 'circle') && !shift) {
    const m = computeMeasure('auto', e); addMeasurement(m);
    toast('Ø measured. Shift+click to measure the distance from the hole.');
    return;
  }
  measPicks.push({ e, obj: highlight(pick, 0x8fb4ff, true) });
  if (measPicks.length === 2) {
    const [A, B] = measPicks;
    const m = computeMeasure(mode, A.e, B.e);
    for (const mp of measPicks) dropObj(mp.obj);
    measPicks = []; clearMeasTemp();
    if (!m || m.error) return toast(m?.error || 'Cannot measure this combination.', true);
    addMeasurement(m);
  } else {
    // show the first point right away
    measFirst = [measPoints([toWorld(e.part, e.point)], 11)];
    if (mode === 'pp') measFirst.push(measLabel(pick.snap ? `${pick.snap} · click the second point` : 'Click the second point', toWorld(e.part, e.point)));
    for (const o of measFirst) measGroup.add(o);
    measGroup.visible = $('measShow').checked;
    hint();
  }
}
// hover preview while one pick is held: dashed line and value to the feature under the cursor
function measPreview(pk, ev) {
  clearMeasPrev();
  const mode = $('measMode').value;
  if (tool !== 'measure' || measPicks.length !== 1 || !pk || mode === 'min' || mode === 'one') return;
  if (mode === 'pp') pk = snapPick(pk, ev);
  const e = entGeom(pk);
  if (pk.snap) e.kind = 'point', e.point = pk.local.slice();
  const m = computeMeasure(mode, measPicks[0].e, e);
  if (!m || m.error || !m.a || !m.b) return;
  const a = toWorld(m.a.part, m.a.p), b = toWorld(m.b.part, m.b.p);
  measPrev = [measLine([a, b], { linewidth: 1.5, ...measDash(a.clone().lerp(b, 0.5)) }), measLabel(m.text, a.clone().lerp(b, 0.5))];
  if (pk.snap) measPrev.push(measPoints([toWorld(pk.part, pk.local)], 11, 0xd97757));
  for (const o of measPrev) measGroup.add(o);
}
