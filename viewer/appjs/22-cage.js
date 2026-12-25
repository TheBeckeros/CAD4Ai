// CAD4Ai viewer part 22-cage: pull the cage of an organic body in the view (subd.Cage.tune, Shape tab).
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// The smooth surface is a fixed matrix times the cage points (subdivision is linear). The server gives the matrix once, a
// dragged point then moves the surface in the page at once and exactly as the script will build it. No Claude, no tokens.
const cage = { all: {}, name: '', on: false, base: null, P: null, M: null, group: null, drag: null, hot: -1, undo: [], axis: '', hid: new Set() };
const cageRec = () => cage.all[cage.name];
async function loadCages() {
  if (DASH) return;
  try { cage.all = model.info?.cages ? await api('/api/cages') : {}; } catch { cage.all = {}; }
  const names = Object.keys(cage.all);
  $('cageTabBtn').style.display = names.length ? '' : 'none';
  if (!names.includes(cage.name)) { cageOff(); cage.name = names[0] || ''; }
  $('cageName').innerHTML = names.map(n => `<option ${n === cage.name ? 'selected' : ''}>${esc(n)}</option>`).join('');
  if (cage.on) { cageOff(); await cageOn(); } else cageInfo();   // the model was built anew: its parts are other objects
}
const cageMoved = () => cage.P ? cage.P.reduce((n, p, i) => n + (Math.hypot(p[0] - cage.base[i][0], p[1] - cage.base[i][1], p[2] - cage.base[i][2]) > 1e-4), 0) : (cageRec()?.moves.length || 0);
function cageDirty() {
  if (!cage.P) return false;
  const old = new Map(cageRec().moves.map(m => [m.i, m.d]));
  return cage.P.some((p, i) => { const d = old.get(i) || [0, 0, 0]; return Math.hypot(...[0, 1, 2].map(k => p[k] - cage.base[i][k] - d[k])) > 1e-3; });
}
function cageInfo(size) {
  const n = cageMoved();
  $('cageInfo').innerHTML = `${cageRec()?.points.length || 0} points, ${n} pulled${size ? `<br>${size.map(x => fmtn(x)).join(' × ')} mm` : ''}`;
  $('cageEdit').textContent = cage.on ? 'Stop pulling' : 'Pull the shape';
  $('cageEdit').classList.toggle('primary', !cage.on);
  $('cageCtl').style.display = cage.on ? '' : 'none';
  $('cageSave').disabled = !cageDirty(); $('cageReset').disabled = !n; $('cageUndo').disabled = !cage.undo.length;
}
function cageDraw() {
  const { P, M, group } = cage, pos = group.surf.geometry.attributes.position.array;
  for (let r = 0; r + 1 < M.start.length; r++) {
    let x = 0, y = 0, z = 0;
    for (let k = M.start[r]; k < M.start[r + 1]; k++) { const p = P[M.col[k]], w = M.val[k]; x += w * p[0]; y += w * p[1]; z += w * p[2]; }
    pos[r * 3] = x; pos[r * 3 + 1] = y; pos[r * 3 + 2] = z;
  }
  const g = group.surf.geometry;
  g.attributes.position.needsUpdate = true; g.computeVertexNormals(); g.computeBoundingSphere(); g.computeBoundingBox();
  const lp = group.net.geometry.attributes.position, a = lp.array;
  group.pairs.forEach(([i, j], k) => { a.set(P[i], k * 6); a.set(P[j], k * 6 + 3); });
  lp.needsUpdate = true; group.net.geometry.computeBoundingSphere();
  const dp = group.dots.geometry.attributes.position, dc = group.dots.geometry.attributes.color;
  P.forEach((p, i) => {
    dp.setXYZ(i, ...p);
    const moved = Math.hypot(p[0] - cage.base[i][0], p[1] - cage.base[i][1], p[2] - cage.base[i][2]) > 1e-4;
    const c = i === cage.hot ? [1, 1, 1] : moved ? [1, .55, .2] : [.35, .62, 1];
    dc.setXYZ(i, ...c);
  });
  dp.needsUpdate = dc.needsUpdate = true; group.dots.geometry.computeBoundingSphere();
  invalidate();
}
const cageSize = () => cage.group.surf.geometry.boundingBox.getSize(new THREE.Vector3()).toArray();
async function cageOn() {
  const rec = cageRec();
  if (!rec) return;
  try { cage.M = await api('/api/cage/surface?name=' + encodeURIComponent(cage.name)); }
  catch (e) { toast('Could not read the cage: ' + e.message, true); return; }
  motionHome(); explode = 0; applyExplode(); clearSelection();
  cage.base = rec.points; cage.P = rec.points.map(p => p.slice()); cage.undo = []; cage.hot = -1; cage.on = true;
  for (const m of rec.moves) cage.P[m.i] = cage.P[m.i].map((x, k) => x + m.d[k]);
  const own = model.parts.filter(p => p.name === cage.name || p.name.startsWith(cage.name + '#'));
  const g = new THREE.Group(), n = cage.M.start.length - 1, surf = new THREE.BufferGeometry();
  surf.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  surf.setIndex(cage.M.quads.flatMap(([a, b, c, d]) => [a, b, c, a, c, d]));
  g.surf = new THREE.Mesh(surf, clipMat(new THREE.MeshStandardMaterial({ color: own[0]?.color ?? BASE_COLOR, metalness: .1, roughness: .55, side: THREE.DoubleSide })));
  const pairs = new Map();
  for (const f of rec.faces) f.forEach((a, i) => { const b = f[(i + 1) % f.length]; pairs.set(Math.min(a, b) + '|' + Math.max(a, b), [a, b]); });
  g.pairs = [...pairs.values()];
  const net = new THREE.BufferGeometry();
  net.setAttribute('position', new THREE.BufferAttribute(new Float32Array(g.pairs.length * 6), 3));
  g.net = new THREE.LineSegments(net, new THREE.LineBasicMaterial({ color: 0x7fb4ff, transparent: true, opacity: .45, depthTest: false }));
  const dots = new THREE.BufferGeometry();
  dots.setAttribute('position', new THREE.BufferAttribute(new Float32Array(cage.P.length * 3), 3));
  dots.setAttribute('color', new THREE.BufferAttribute(new Float32Array(cage.P.length * 3), 3));
  g.dots = new THREE.Points(dots, new THREE.PointsMaterial({ size: 9, sizeAttenuation: false, vertexColors: true, depthTest: false, transparent: true }));
  g.net.renderOrder = 8; g.dots.renderOrder = 9;
  for (const o of [g.surf, g.net, g.dots]) { o.raycast = () => {}; g.add(o); }
  if (rec.loc) { g.matrixAutoUpdate = false; g.matrix.set(...rec.loc, 0, 0, 0, 1); }
  scene.add(g); g.updateMatrixWorld(true);
  cage.group = g; cage.inv = g.matrixWorld.clone().invert();
  const hide = own.filter(p => p.visible);
  for (const p of hide) { cage.hid.add(p.stateKey); p.visible = false; applyPartLook(p); }
  refreshPartIcons(hide);
  cageDraw(); cageInfo(cageSize());
}
function cageOff() {
  if (cage.group) {
    scene.remove(cage.group);
    for (const o of cage.group.children) { o.geometry.dispose(); clipMats.delete(o.material); o.material.dispose(); }
    cage.group = null;
  }
  const back = model.parts.filter(p => cage.hid.has(p.stateKey));   // by key: the model may have been built anew
  cage.hid.clear();
  for (const p of back) { p.visible = true; applyPartLook(p); }
  if (back.length) refreshPartIcons(back);
  Object.assign(cage, { on: false, P: null, M: null, drag: null, undo: [] });
  controls.enabled = true;
  invalidate(); cageInfo();
}
// ---- pulling
function cageAt(ev) {
  const px = eventPx(ev), v = new THREE.Vector3();
  let best = -1, bd = 13;
  cage.P.forEach((p, i) => {
    v.set(...p).applyMatrix4(cage.group.matrixWorld).project(camera);
    if (v.z < -1 || v.z > 1) return;
    const d = Math.hypot((v.x + 1) / 2 * px.w - px.x, (1 - v.y) / 2 * px.h - px.y) + (v.z + 1) * 2;   // of two in line the nearer one
    if (d < bd) { bd = d; best = i; }
  });
  return best;
}
/** The points that follow point i: [index, share, mirrored axes]. */
function cageFollowers(i) {
  const B = cage.base, soft = +$('cageSoft').value, out = new Map([[i, [1, 1, 1, 1]]]);
  if (soft > 0) B.forEach((p, j) => {
    const d = Math.hypot(p[0] - B[i][0], p[1] - B[i][1], p[2] - B[i][2]) / soft;
    if (j !== i && d < 1) out.set(j, [(1 - d * d) ** 2, 1, 1, 1]);
  });
  const box = new THREE.Box3().setFromPoints(B.map(p => new THREE.Vector3(...p))), tol = box.getSize(new THREE.Vector3()).length() * 1e-3;
  ['X', 'Y', 'Z'].forEach((a, k) => {
    if (!$('cageM' + a).checked) return;
    for (const [j, w] of [...out]) {
      const q = B[j].slice(); q[k] = -q[k];
      const m = B.findIndex(p => Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]) < tol);
      if (m < 0) continue;
      const s = w.slice(); s[k + 1] *= -1;
      if (m === j) { const own = w.slice(); own[k + 1] = 0; out.set(j, own); }   // on the mirror plane: stays on it
      else if (!out.has(m) || Math.abs(out.get(m)[0]) < w[0]) out.set(m, s);
    }
  });
  return [...out];
}
function cageRay(ev, normal, origin) {
  const px = eventPx(ev);
  raycaster.setFromCamera(ndc.set(px.x / px.w * 2 - 1, -(px.y / px.h) * 2 + 1), camera);
  return raycaster.ray.intersectPlane(new THREE.Plane().setFromNormalAndCoplanarPoint(normal, origin), new THREE.Vector3());
}
function cageDown(ev) {
  if (!cage.on || ev.button !== 0) return;
  const i = cageAt(ev);
  if (i < 0) return;
  ev.stopPropagation(); ev.preventDefault();
  const origin = new THREE.Vector3(...cage.P[i]).applyMatrix4(cage.group.matrixWorld), normal = camera.getWorldDirection(new THREE.Vector3());
  cage.drag = { i, id: ev.pointerId, origin, normal, from: cage.P.map(p => p.slice()), who: cageFollowers(i), grab: cageRay(ev, normal, origin) };
  cage.hot = i; controls.enabled = false; pivot = null; showPivot(null);
  try { cvs.setPointerCapture(ev.pointerId); } catch { /* synthetic pointer */ }
}
function cageMove(ev) {
  if (!cage.on) return;
  const g = cage.drag;
  if (!g) {
    if (ev.buttons) return;
    const i = cageAt(ev);
    if (i !== cage.hot) { cage.hot = i; cageDraw(); }
    if (i >= 0) { ev.stopPropagation(); setHover(null); cvs.style.cursor = 'move'; $('hover').textContent = `Cage point ${i} ${fmtv(cage.P[i])} · drag; X, Y or Z = along one axis · Ctrl+Z = undo`; }
    return;
  }
  ev.stopPropagation();
  const at = cageRay(ev, g.normal, g.origin);
  if (!at || !g.grab) return;
  at.sub(g.grab);
  const len = at.length(), d = at.transformDirection(cage.inv).multiplyScalar(len).toArray();   // into the cage's own axes
  const k = 'xyz'.indexOf(cage.axis);
  const by = cage.axis ? d.map((x, j) => (j === k ? x : 0)) : d;
  for (const [j, w] of g.who) cage.P[j] = g.from[j].map((x, a) => x + by[a] * w[0] * w[a + 1]);
  cageDraw();
  $('hover').textContent = `Δ ${fmtv(by)} mm · ${cageSize().map(x => fmtn(x)).join(' × ')} mm`;
}
function cageUp(ev) {
  const g = cage.drag;
  if (!g) return;
  ev.stopPropagation();
  cage.drag = null; controls.enabled = true;
  if (cage.P.some((p, i) => p.some((x, k) => Math.abs(x - g.from[i][k]) > 1e-6))) cage.undo.push(g.from);
  cageInfo(cageSize());
}
function cageBack() {
  if (!cage.on || !cage.undo.length) return false;
  cage.P = cage.undo.pop(); cageDraw(); cageInfo(cageSize());
  return true;
}
async function cageSave() {
  const name = cage.name, moves = [];
  cage.P.forEach((p, i) => { const d = p.map((x, k) => +(x - cage.base[i][k]).toFixed(4)); if (d.some(x => Math.abs(x) > 1e-4)) moves.push({ i, d }); });
  $('cageSave').disabled = true; $('cageState').textContent = 'Building the model with this shape…';
  try {
    const r = await api('/api/cage', { name, moves });
    if (!r.ok) throw new Error(r.error);
    $('cageState').textContent = `Built in ${((r.ms || 0) / 1000).toFixed(1)} s. The state before it is in Versions.`;
    await checkLatest();
  } catch (e) { $('cageState').textContent = ''; toast('The model could not be built with this shape: ' + e.message, true); }
  cageInfo(cage.on ? cageSize() : undefined);
}
if (!DASH) {
  view.addEventListener('pointerdown', cageDown, true); view.addEventListener('pointermove', cageMove, true);
  view.addEventListener('pointerup', cageUp, true); view.addEventListener('pointercancel', cageUp, true);
  addEventListener('keydown', e => {
    if (!cage.on || /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName) && document.activeElement.type !== 'range' && document.activeElement.type !== 'checkbox') return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && cageBack()) { e.stopImmediatePropagation(); e.preventDefault(); return; }
    if (cage.drag && 'xyz'.includes(e.key.toLowerCase()) && e.key.length === 1) { const a = e.key.toLowerCase(); cage.axis = cage.axis === a ? '' : a; e.stopImmediatePropagation(); e.preventDefault(); }
  }, true);
  addEventListener('pointerup', () => { cage.axis = ''; }, true);
  $('cageEdit').onclick = () => (cage.on ? cageOff() : cageOn());
  $('cageName').onchange = e => { const on = cage.on; cageOff(); cage.name = e.target.value; if (on) cageOn(); else cageInfo(); };
  $('cageSoft').oninput = e => { $('cageSoftV').textContent = +e.target.value ? `${e.target.value} mm` : 'off'; };
  $('cageUndo').onclick = cageBack;
  $('cageReset').onclick = () => { cage.undo.push(cage.P.map(p => p.slice())); cage.P = cage.base.map(p => p.slice()); cageDraw(); cageInfo(cageSize()); };
  $('cageSave').onclick = cageSave;
}
