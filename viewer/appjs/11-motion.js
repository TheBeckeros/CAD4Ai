// CAD4Ai viewer part 11-motion: disassembly, motion.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ============================================================ disassembly
// <model>.explode.json (skill cad-explode): {base, steps:[{name, parts, direction, distance, note?, tool?, locked?}],
// locked:[parts], notes:[...]}. Steps run in disassembly order; a part listed in several steps adds them up.
const ease = k => k * k * (3 - 2 * k);
function applyPlan() {
  const off = new Map(model.parts.map(p => [p, new THREE.Vector3()]));
  xplan.def.steps.forEach((st, i) => {
    const k = ease(Math.min(1, Math.max(0, xplan.s - i)));
    if (!k || !st.direction) return;
    const d = new THREE.Vector3(...st.direction).normalize().multiplyScalar((st.distance ?? model.radius) * k);
    for (const ref of st.parts ?? []) { const p = findPart(ref); if (p) off.get(p).add(d); }
  });
  for (const [p, o] of off) p.group.position.copy(o);
}
function drawTrails() {
  for (const c of [...xplan.trails.children]) { c.geometry.dispose(); c.material.dispose(); xplan.trails.remove(c); }
  if (!$('xTrails').checked) return;
  for (const p of model.parts) {
    if (p.group.position.lengthSq() < 1e-6 || !p.visible) continue;
    const a = p.center.clone(), b = p.center.clone().add(p.group.position);
    const g = new THREE.BufferGeometry().setFromPoints([a, b]);
    const l = new THREE.Line(g, new THREE.LineDashedMaterial({ color: 0x8e8c84, dashSize: model.radius / 30, gapSize: model.radius / 40, depthTest: false, transparent: true, opacity: 0.8 }));
    l.computeLineDistances(); l.renderOrder = 9;
    xplan.trails.add(l);
  }
}
async function loadExplode() {
  const info = model.info;
  const fresh = xplan.modelPath !== (info?.path || '');
  xplan.modelPath = info?.path || '';
  let def = null, error = '';
  if (info?.explode) { try { def = await api('/api/explode'); } catch (e) { error = e.message; } }
  const had = !!xplan.def;
  xplan.def = def && Array.isArray(def.steps) ? def : null;
  xplan.error = error || (def && !xplan.def ? 'explode.json has no steps' : '');
  xplan.playing = false;
  if (xplan.def && (!had || fresh)) {  // a new plan: show it fully exploded
    xplan.s = xplan.def.steps.length; setXMode('dis');
    if (!had && !fresh) toast(`Disassembly plan: ${xplan.def.steps.length} steps, see the Parts panel`);
  } else if (!xplan.def && xplan.mode !== 'radial' && fresh) setXMode('radial');
  xplan.s = Math.min(xplan.s, xplan.def?.steps.length ?? 0);
  renderPlan(); applyExplode();
}
function setXMode(m) {
  if (DASH && m === 'radial') m = 'dis';   // the radial explode is a view of SolidCraft's
  xplan.mode = m;
  document.querySelectorAll('#xMode button').forEach(b => b.classList.toggle('on', b.dataset.m === m));
  $('xRadial').style.display = m === 'radial' ? '' : 'none';
  $('xPlan').style.display = m === 'radial' ? 'none' : '';
  xplan.playing = false;
  renderPlan(); applyExplode();
}
// xplan.s is always the disassembly state (0 assembled … n exploded); Assembly runs it backwards
const xAsm = () => xplan.mode === 'asm';
const xN = () => xplan.def?.steps.length ?? 0;
const xProg = () => xAsm() ? xN() - xplan.s : xplan.s;
const xSetProg = p => { xplan.s = xAsm() ? xN() - p : p; };
function renderPlan() {
  const d = xplan.def, n = xN(), asm = xAsm();
  $('xEmpty').style.display = d ? 'none' : '';
  $('xBody').style.display = d || xplan.error ? '' : 'none';
  const warn = [xplan.error, ...(d?.locked ?? []).map(p => asm ? `Cannot be assembled: ${p}` : `Locked: ${p} cannot be taken out`),
    ...(d?.steps ?? []).flatMap(st => (st.parts ?? []).filter(r => !findPart(r)).map(r => `${st.name}: part “${r}” not found`))];
  $('xWarn').innerHTML = warn.filter(Boolean).map(esc).join('<br>');
  const p = xProg();
  $('xT').max = n; $('xT').step = 0.001; $('xT').value = p;
  $('xTV').textContent = `${Math.ceil(p - 1e-6)}/${n}`;
  $('xPlay').textContent = xplan.playing ? '❚❚ Pause' : '▶ Play';
  const cur = Math.ceil(p - 1e-6) - 1;
  const order = (d?.steps ?? []).map((st, i) => ({ st, i }));
  if (asm) order.reverse();
  $('xSteps').innerHTML = order.map(({ st }, j) => {
    const name = asm ? st.assemblyName || `Install ${(st.parts ?? []).join(', ')}` : st.name;
    const dir = st.direction && (asm ? st.direction.map(x => -x) : st.direction);
    return `<div class="item xs ${j < cur ? 'done' : ''} ${j === cur ? 'sel' : ''} ${st.locked ? 'locked' : ''}" data-j="${j}">
    <div class="t">${j + 1}. ${esc(name)}${st.locked ? ` <span class="badge bad">${asm ? 'cannot be assembled' : 'locked'}</span>` : ''}</div>
    <div class="d">${esc((st.parts ?? []).join(', '))}${dir ? ` · ${esc(dirLabel(dir))}` : ''}${st.tool ? ` · 🔧 ${esc(st.tool)}` : ''}</div>
    ${(asm && st.assemblyNote) || st.note ? `<div class="d muted">${esc(asm && st.assemblyNote ? st.assemblyNote : st.note)}</div>` : ''}</div>`;
  }).join('')
    + ((d?.notes ?? []).length ? `<h4>Notes</h4>${d.notes.map(t => `<div class="d" style="margin:3px 0">• ${esc(t)}</div>`).join('')}` : '');
  $('xSteps').querySelectorAll('.xs').forEach(it => it.onclick = () => { xplan.playing = false; xSetProg(+it.dataset.j + 1); renderPlan(); applyExplode(); });
}
function dirLabel(v) {
  const ax = ['X', 'Y', 'Z'], i = v.map(Math.abs).indexOf(Math.max(...v.map(Math.abs)));
  return Math.abs(Math.abs(v[i]) - 1) < 1e-3 ? (v[i] > 0 ? '+' : '−') + ax[i] : `[${v.map(x => r2(x)).join(', ')}]`;
}
(function xTick() {
  requestAnimationFrame(xTick);
  const now = performance.now(), dt = now - xplan.last; xplan.last = now;
  if (!xplan.playing || !xplan.def) return;
  const n = xN(), p = Math.min(n, xProg() + dt / 1000 / 1.2);  // 1.2 s per step
  xSetProg(p);
  if (p >= n) xplan.playing = false;
  applyExplode(); renderPlan();
})();
document.querySelectorAll('#xMode button').forEach(b => b.onclick = () => setXMode(b.dataset.m));
$('xT').oninput = e => { xplan.playing = false; xSetProg(+e.target.value); applyExplode(); renderPlan(); };
$('xPlay').onclick = () => {
  if (!xplan.def) return;
  if (!xplan.playing && xProg() >= xN() - 1e-6) xSetProg(0);
  xplan.playing = !xplan.playing; renderPlan();
};
$('xTrails').onchange = drawTrails;
async function requestPlan() {
  if (!model.info) return;
  try {
    await api('/api/annotate', { kind: 'explode', model: model.info.path, name: model.info.name, step: model.info.step || null,
      comment: $('xFocus').value.trim() || 'explode', parts: model.parts.map(p => p.name) });
    toast('Added to your chat draft ✔');
    loadNotes(true);
  } catch (e) { toast('Sending failed: ' + e.message, true); }
}
$('xCreate').onclick = requestPlan;
/** The order of assembly, computed here (cadtools/assemble.py); it lands in <model>.explode.json, which the view then plays. */
async function computePlan(el) {
  try {
    const r = await runJob({ tool: 'assembly' }, el, 'Looking who stops whom');
    el.textContent = '';
    toast(r.locked.length ? `${r.locked.length} parts cannot be put together as modelled: ${r.locked.slice(0, 4).join(', ')}` : `Order found: ${r.steps.length + (r.more_steps || 0)} steps`, !!r.locked.length);
    await checkLatest();
    return r;
  } catch (e) { el.textContent = ''; toast('No order: ' + e.message, true); return null; }
}
$('xCompute').onclick = async () => { $('xCompute').disabled = true; await computePlan($('xJob')); $('xCompute').disabled = false; };
$('xRedo').onclick = requestPlan;

// ================================================================= motion
// <model>.motion.json: {joints:[{name, type:'revolute'|'prismatic', parts:[...], origin, axis, min, max, home,
//   parent?, drive?:{joint, ratio, offset}}], animations?:[{name, duration, keyframes:[{t, values:{joint: v}}]}]}
// Revolute values are degrees, prismatic mm. The STEP geometry is the pose where every joint = home.
motion.axes.renderOrder = 10;
scene.add(motion.axes);

async function loadMotion() {
  if (DASH) return;   // the joints move in SolidCraft
  const info = model.info;
  const samePath = motion.modelPath === (info?.path || '');
  motion.modelPath = info?.path || '';
  if (!info?.motion) { setMotionDef(null, ''); return; }
  try {
    const def = await api('/api/motion');
    // computed for an older geometry: not applied; the PC recomputes it and the new file reloads by itself
    if (def?.stale) { setMotionDef(null, 'Motion is being recomputed for the changed geometry…'); return; }
    setMotionDef(def, '', samePath);
  }
  catch (e) { setMotionDef(null, e.message); }
}
const jMin = j => j.min ?? (j.type === 'prismatic' ? 0 : -180);
const jMax = j => j.max ?? (j.type === 'prismatic' ? 10 : 180);
const jHome = j => j.home ?? 0;
const limited = (j, v) => j.wrap ? jMin(j) + THREE.MathUtils.euclideanModulo(v - jMin(j), 360) : THREE.MathUtils.clamp(v, jMin(j), jMax(j));   // wrap: turns round and round
const isLoose = j => j.type === 'free';           // a part held by nothing: dragged and turned freely
const isFree = j => !j.drive && !isLoose(j);      // a joint with its own slider (not driven by another)
function setMotionDef(def, error, keep) {
  const had = !!motion.def;
  motion.playing = false;
  motion.def = def && Array.isArray(def.joints) && def.joints.length ? def : null;
  motion.error = error || (def && !motion.def ? 'motion.json has no joints' : '');
  const old = motion.seed ?? (keep ? motion.values : {});   // seed: joint positions from a saved project
  motion.seed = null;
  const oldLoose = keep ? motion.loose : {};
  motion.byName = {}; motion.values = {}; motion.loose = {};
  for (const j of motion.def?.joints ?? []) {
    motion.byName[j.name] = j;
    if (isLoose(j)) { motion.loose[j.name] = oldLoose[j.name] ?? new THREE.Matrix4(); continue; }
    const v = old[j.name];
    motion.values[j.name] = v !== undefined && v >= jMin(j) && v <= jMax(j) ? v : jHome(j);
  }
  motion.anims = motion.def ? [...(motion.def.animations ?? []).filter(a => a.keyframes?.length), defaultAnimation()] : [];
  motion.anim = Math.min(motion.anim, Math.max(0, motion.anims.length - 1));
  motion.t = 0;
  const show = motion.def || motion.error || model.parts.length > 1;
  $('motionTabBtn').style.display = show ? '' : 'none';
  $('motionEmpty').style.display = motion.def ? 'none' : '';
  $('motionBody').style.display = motion.def || motion.error ? '' : 'none';
  $('nJoints').textContent = motion.def?.joints.length ?? 0;
  if (!show && $('tab-motion').classList.contains('on')) openTab('sel', false);
  if (motion.def && !had) toast(`Motion: ${motion.def.joints.length} joint${motion.def.joints.length > 1 ? 's' : ''}, see the Motion tab`);
  renderMotion(); applyMotion();
}
function defaultAnimation() {
  // home -> max -> min -> home on every free joint at once
  const free = motion.def.joints.filter(isFree);
  const at = f => Object.fromEntries(free.map(j => [j.name, f(j)]));
  return { name: 'Full range (all joints)', duration: 4, keyframes: [
    { t: 0, values: at(jHome) }, { t: 1 / 3, values: at(jMax) }, { t: 2 / 3, values: at(jMin) }, { t: 1, values: at(jHome) }] };
}
function sampleAnimation(a, t) {
  const kf = [...a.keyframes].sort((x, y) => x.t - y.t);
  const out = {};
  for (const name of new Set(kf.flatMap(k => Object.keys(k.values || {})))) {
    const pts = kf.filter(k => name in (k.values || {}));
    const i = pts.findIndex(k => k.t >= t);
    if (i < 0) out[name] = pts[pts.length - 1].values[name];
    else if (i === 0) out[name] = pts[0].values[name];
    else {
      const A = pts[i - 1], B = pts[i], u = B.t > A.t ? (t - A.t) / (B.t - A.t) : 1;
      out[name] = A.values[name] + (B.values[name] - A.values[name]) * u;
    }
  }
  return out;
}
// crank - rod - slider: where the slider (mm from home) and the rod (deg from home) are when the crank turned by `deg`.
// The wrist stays on its line and at the rod length from the crank pin, on the side it was modelled.
function crankSolve(c, deg) {
  const V = v => new THREE.Vector3(...v);
  const C = V(c.center), ax = V(c.axis).normalize(), W = V(c.wrist), s = V(c.slide).normalize();
  const P0 = V(c.pin), P = P0.clone().sub(C).applyAxisAngle(ax, THREE.MathUtils.degToRad(deg)).add(C);
  const r0 = P0.clone().sub(W), q = W.clone().sub(P), b = q.dot(s);
  const root = Math.sqrt(Math.max(0, b * b - q.lengthSq() + r0.lengthSq()));
  const slider = -b + (r0.dot(s) <= 0 ? root : -root);
  const r1 = P.clone().sub(W).addScaledVector(s, -slider);
  return { slider, rod: THREE.MathUtils.radToDeg(Math.atan2(r0.clone().cross(r1).dot(ax), r0.dot(r1))) };
}
// dragging the rod or the slider: the crank angle within `span` deg of `from` with the smallest cost(angle) [px]. At a dead
// centre both ways are equally good; then the crank keeps turning the way it turned last (dir).
function crankDrag(from, dir, cost, span = 60) {
  const best = sign => {
    let v = from, c = cost(from);
    for (let d = 0.25; d <= span; d += 0.25) { const k = cost(from + sign * d) + 0.02 * d; if (k < c - 1e-9) { c = k; v = from + sign * d; } }
    return { v, c };
  };
  const p = best(1), n = best(-1);
  return Math.abs(p.c - n.c) < 0.5 ? (dir >= 0 ? p.v : n.v) : p.c < n.c ? p.v : n.v;
}
// a link of a flat linkage (cadtools/linkage.py): its value between the rows [driver, own] of the table
function tableValue(t, x) {
  let a = 0, b = t.length - 1;
  if (x <= t[0][0]) return t[0][1];
  if (x >= t[b][0]) return t[b][1];
  while (b - a > 1) { const m = (a + b) >> 1; if (t[m][0] <= x) a = m; else b = m; }
  return t[a][1] + (t[b][1] - t[a][1]) * (x - t[a][0]) / ((t[b][0] - t[a][0]) || 1);
}
function jointValue(j, depth = 0) {
  const src = j.drive && depth < 16 && motion.byName[j.drive.joint];
  if (src && j.drive.crank) return crankSolve(j.drive.crank, jointValue(src, depth + 1) - jHome(src))[j.drive.out];
  if (src && j.drive.table) return tableValue(j.drive.table, jointValue(src, depth + 1));
  if (src) return jointValue(src, depth + 1) *(j.drive.ratio ?? 1) + (j.drive.offset ?? 0);
  return motion.values[j.name] ?? jHome(j);
}
function jointMatrix(j, cache, depth = 0) {
  if (cache.has(j.name)) return cache.get(j.name);
  const d = isLoose(j) ? 0 : jointValue(j) - jHome(j);
  const o = new THREE.Vector3(...(j.origin ?? [0, 0, 0])), a = new THREE.Vector3(...(j.axis ?? [0, 0, 1])).normalize();
  const m = isLoose(j) ? (motion.loose[j.name] ?? new THREE.Matrix4()).clone() : j.type === 'prismatic'
    ? new THREE.Matrix4().makeTranslation(a.x * d, a.y * d, a.z * d)
    : new THREE.Matrix4().makeTranslation(o.x, o.y, o.z)
      .multiply(new THREE.Matrix4().makeRotationAxis(a, THREE.MathUtils.degToRad(d)))
      .multiply(new THREE.Matrix4().makeTranslation(-o.x, -o.y, -o.z));
  const parent = j.parent && depth < 16 && motion.byName[j.parent];
  if (parent) m.premultiply(jointMatrix(parent, cache, depth + 1));
  cache.set(j.name, m);
  return m;
}
function partsByName() {   // name -> parts with that name (a multi-solid part has one mesh per solid, same name)
  if (model._byName?.parts !== model.parts) {
    const m = new Map();
    for (const p of model.parts) { if (!m.has(p.name)) m.set(p.name, []); m.get(p.name).push(p); }
    model._byName = { parts: model.parts, m };
  }
  return model._byName.m;
}
function findPart(ref) {
  if (typeof ref === 'number') return model.parts[ref];
  const m = partsByName(), r = String(ref);
  const hit = m.get(r);
  if (hit) return hit[0];
  const k = /^(.*)#(\d+)$/.exec(r);   // "BEARING#3": the 3rd solid of BEARING (motion.json names solids like this)
  if (k && m.get(k[1])) return m.get(k[1])[+k[2] - 1] ?? m.get(k[1])[0];
  const s = r.toLowerCase();
  return model.parts.find(p => p.name.toLowerCase() === s);
}
function applyMotion() {
  invalidate();
  const cache = new Map();
  for (const p of model.parts) p.pose.matrix.identity();
  for (const j of motion.def?.joints ?? []) {
    const m = jointMatrix(j, cache);
    for (const ref of j.parts ?? []) { const p = findPart(ref); if (p) p.pose.matrix.copy(m); }
  }
  applyChains(cache);
  applySprings();
  applyBelts(cache);
  for (const p of model.parts) p.pose.matrixWorldNeedsUpdate = true;
  // joint axes, carried by their parent joint
  for (const c of [...motion.axes.children]) { c.geometry.dispose(); c.material.dispose(); motion.axes.remove(c); }
  if (motion.def && $('motionAxes').checked) {
    const L = model.radius * 0.5;
    for (const j of motion.def.joints.filter(q => !isLoose(q))) {
      const o = new THREE.Vector3(...(j.origin ?? [0, 0, 0])), a = new THREE.Vector3(...(j.axis ?? [0, 0, 1])).normalize();
      const pm = j.parent && motion.byName[j.parent] ? jointMatrix(motion.byName[j.parent], cache) : new THREE.Matrix4();
      const ends = j.type === 'prismatic' ? [jMin(j) - jHome(j), jMax(j) - jHome(j)] : [-L, L];
      const g = new THREE.BufferGeometry().setFromPoints(ends.map(e => o.clone().addScaledVector(a, e).applyMatrix4(pm)));
      motion.axes.add(new THREE.Line(g, new THREE.LineBasicMaterial({ color: j.type === 'prismatic' ? 0x4fc3f7 : 0xffa726, depthTest: false, transparent: true })));
    }
  }
  renderJointValues();
  $('bPoseReset').style.display = motion.def ? '' : 'none';   // toolbar Home: lit only when something moved
  $('bPoseReset').disabled = !motion.def || motionAtHome();
  onPoseChange();
}

// ---- energy chains (motion.json "chains", written by the model through parts.json): a fixed number of links between
// a fixed end and a moving end on a joint. Line - semicircle - line in the bend plane (u along the runs, w towards the
// second run); the bend is placed so that the last link ends on the moving end (same solve as the model script), each
// link is moved from its home frame to its new frame, cables are bent point by point along the same path.
function chainSolve(c, um) {
  const R = c.R, P = c.pitch;
  const p2 = (s, ub) => {
    const L1 = c.u_f - ub;
    if (s <= L1) return [c.u_f - s, 0];
    s -= L1;
    if (s <= Math.PI * R) { const f = s / R; return [ub - R * Math.sin(f), R - R * Math.cos(f)]; }
    return [ub + s - Math.PI * R, 2 * R];
  };
  const walk = ub => {
    const pts = [[0, p2(0, ub)]];
    let s = 0;
    for (let i = 0; i < c.n; i++) {
      const a = pts[pts.length - 1][1];
      let lo = s, hi = s + P * 1.6;
      for (let k = 0; k < 40; k++) { const mid = (lo + hi) / 2, b = p2(mid, ub); if (Math.hypot(b[0] - a[0], b[1] - a[1]) < P) lo = mid; else hi = mid; }
      s = (lo + hi) / 2;
      pts.push([s, p2(s, ub)]);
    }
    return pts;
  };
  const endU = ub => { const q = walk(ub).at(-1)[1]; return q[1] > 2 * R - 1e-6 ? q[0] : -1e18; };
  let hi = Math.min(c.u_f, um), lo = hi - c.n * P;
  for (let k = 0; k < 40; k++) { const mid = (lo + hi) / 2; if (endU(mid) < um) lo = mid; else hi = mid; }
  const ub = (lo + hi) / 2;
  return { ub, piv: walk(ub).map(q => q[1]), p2 };
}
function chainFrames(c, sol) {   // THREE.Matrix4 of every link: x along the chord, y across, z = x cross y
  const U = new THREE.Vector3(...c.U), W = new THREE.Vector3(...c.W), O = new THREE.Vector3(...c.O);
  const Wd = U.clone().cross(W).normalize();
  const P3 = q => O.clone().addScaledVector(U, q[0]).addScaledVector(W, q[1]);
  const out = [];
  for (let i = 0; i < sol.piv.length - 1; i++) {
    const a = P3(sol.piv[i]), d = P3(sol.piv[i + 1]).sub(a).normalize(), z = d.clone().cross(Wd);
    out.push(new THREE.Matrix4().makeBasis(d, Wd, z).setPosition(a));
  }
  return out;
}
function chainBend(c, part, sol0, sol) {   // cable: every vertex keeps its arc length and offsets along the path
  const U = new THREE.Vector3(...c.U), W = new THREE.Vector3(...c.W), O = new THREE.Vector3(...c.O), R = c.R;
  const Wd = U.clone().cross(W).normalize();
  const geos = [part.geo, part.edgesObj.geometry];
  if (!part._bend) part._bend = geos.map(g => {
    const a = g.attributes.position.array, prm = new Float32Array(a.length), L1 = c.u_f - sol0.ub, t = new THREE.Vector3();
    for (let i = 0; i < a.length; i += 3) {
      t.set(a[i], a[i + 1], a[i + 2]).sub(O);
      const u = t.dot(U), w = t.dot(W), y = t.dot(Wd);
      let sArc, off;
      if (u >= sol0.ub && w < R) { sArc = c.u_f - u; off = w; }
      else if (u < sol0.ub) { const dx = u - sol0.ub, dz = w - R; sArc = L1 + R * Math.atan2(-dx, -dz); off = R - Math.hypot(dx, dz); }
      else { sArc = L1 + Math.PI * R + (u - sol0.ub); off = 2 * R - w; }
      prm[i] = sArc; prm[i + 1] = off; prm[i + 2] = y;
    }
    return prm;
  });
  const L1 = c.u_f - sol.ub, v = new THREE.Vector3();
  geos.forEach((g, gi) => {
    const a = g.attributes.position.array, prm = part._bend[gi];
    for (let i = 0; i < a.length; i += 3) {
      const sArc = prm[i], off = prm[i + 1];
      let u, w;
      if (sArc <= L1) { u = c.u_f - sArc; w = off; }
      else if (sArc <= L1 + Math.PI * R) { const f = (sArc - L1) / R, r = R - off; u = sol.ub - r * Math.sin(f); w = R - r * Math.cos(f); }
      else { u = sol.ub + sArc - L1 - Math.PI * R; w = 2 * R - off; }
      v.copy(O).addScaledVector(U, u).addScaledVector(W, w).addScaledVector(Wd, prm[i + 2]);
      a[i] = v.x; a[i + 1] = v.y; a[i + 2] = v.z;
    }
    g.attributes.position.needsUpdate = true;
    g.computeBoundingSphere();
  });
}
function applyChains(cache) {
  for (const c of motion.def?.chains ?? []) {
    const drive = motion.byName[c.drive];
    if (!drive) continue;
    const U = new THREE.Vector3(...c.U);
    const du = drive.type === 'prismatic' ? (jointValue(drive) - jHome(drive)) * new THREE.Vector3(...drive.axis).normalize().dot(U) : 0;
    c._home ??= chainSolve(c, c.u_m);
    c._homeF ??= chainFrames(c, c._home);
    const sol = Math.abs(du) < 1e-9 ? c._home : chainSolve(c, c.u_m + du);
    const fr = sol === c._home ? c._homeF : chainFrames(c, sol);
    const carrier = c.carrier && motion.byName[c.carrier] ? jointMatrix(motion.byName[c.carrier], cache) : new THREE.Matrix4();
    c.links.forEach((names, i) => {
      if (!fr[i]) return;
      const m = carrier.clone().multiply(fr[i].clone().multiply(c._homeF[i].clone().invert()));
      for (const n of names) for (const p of partsByName().get(n) ?? []) p.pose.matrix.copy(m);
    });
    for (const n of c.cables ?? []) for (const p of partsByName().get(n) ?? []) {
      chainBend(c, p, c._home, sol);
      p.pose.matrix.copy(carrier);
    }
  }
}

// ---- dragging parts in the view (Select tool), as in SolidWorks: left-drag moves a part along its joint
// (revolute: turns about the axis, prismatic: slides, both stopped at the joint limits; a driven part moves its
// driver); a free part (parts.json "free") follows the cursor and turns with a right-drag.
let partDrag = null;
function jointOfPart(i) {
  if (!motion.def || tool !== 'select') return null;
  const name = model.parts[i]?.name;
  return motion.def.joints.find(j => (j.parts ?? []).some(r => findPart(r)?.name === name)) ?? null;
}
function dragTarget(j) {   // the joint that really moves, and how much of it reaches the dragged part
  let ratio = 1;
  for (let k = 0; j?.drive && k < 16 && motion.byName[j.drive.joint]; k++) {
    if (j.drive.crank || j.drive.table) return { j: motion.byName[j.drive.joint], ratio: 1, follower: j };
    ratio *= j.drive.ratio ?? 1; j =motion.byName[j.drive.joint];
  }
  return { j, ratio: ratio || 1 };
}
function parentMatrix(j) { return j.parent && motion.byName[j.parent] ? jointMatrix(motion.byName[j.parent], new Map()) : new THREE.Matrix4(); }
function startPartDrag(ev) {
  if (!(ev.button === 0 || ev.button === 2) || cubeDir(ev)) return false;
  const h = faceHit(ev);
  const j0 = h && jointOfPart(h.part);
  if (!j0) return false;
  if (ev.button === 2 && !isLoose(j0)) return false;   // right-drag over a jointed part pans as before
  const { j, ratio, follower } = dragTarget(j0);
  const pm = parentMatrix(j);
  // a part on stacked slides (spindle on Z on Y on X) follows the cursor with all of them; Shift keeps one axis
  const slides = [];
  for (let q = j, k = 0; q && k < 16 && q.type === 'prismatic' && !q.drive; q = motion.byName[q.parent], k++)
    slides.push({ j: q, v0: motion.values[q.name] ?? jHome(q), a: new THREE.Vector3(...(q.axis ?? [0, 0, 1])).transformDirection(parentMatrix(q)) });
  partDrag = { j, ratio, button: ev.button, id: ev.pointerId, x: ev.clientX, y: ev.clientY, on: false, grab: h.world.clone(),
    v0: motion.values[j.name] ?? jHome(j), m0: (motion.loose[j.name] ?? new THREE.Matrix4()).clone(),
    o: new THREE.Vector3(...(j.origin ?? [0, 0, 0])).applyMatrix4(pm),
    a: new THREE.Vector3(...(j.axis ?? [0, 0, 1])).transformDirection(pm), turned: 0, prev: null,
    slides: slides.length > 1 && !ev.shiftKey && ev.button === 0 ? slides : null };
  if (follower) {   // rod or slider of a crank: the grabbed point follows the cursor by turning the crank
    partDrag.follower = follower;
    partDrag.local = h.world.clone().applyMatrix4(jointMatrix(follower, new Map()).invert());
  } else if (!isLoose(j) && j.type !== 'prismatic') {
    // grabbed on the axis (a knob's face) or the axis seen edge-on: a sideways drag turns it instead
    const p = planeHit(ev, partDrag.o, partDrag.a);
    if (p && p.distanceTo(partDrag.o) > model.radius * 0.04) partDrag.prev = p; else partDrag.linear = true;
  }
  return true;
}
function planeHit(ev, o, a) {   // cursor ray on the plane through o normal to a; null when it runs almost along it
  const px = eventPx(ev);
  ndc.set((px.x / px.w) * 2 - 1, -(px.y / px.h) * 2 + 1);
  raycaster.setFromCamera(ndc, camera);
  const r = raycaster.ray, dn = r.direction.dot(a);
  if (Math.abs(dn) < 0.25) return null;
  return r.origin.clone().addScaledVector(r.direction, o.clone().sub(r.origin).dot(a) / dn);
}
function movePartDrag(ev) {
  const d = partDrag;
  if (!d || ev.pointerId !== d.id) return false;
  const dx = ev.clientX - d.x, dy = ev.clientY - d.y;
  if (!d.on) {
    if (Math.hypot(dx, dy) <= 5) return true;
    d.on = true; d.ctl = controls.enabled; controls.enabled = false; motion.playing = false; renderMotionTransport();
    cvs.style.cursor = 'grabbing';
    try { cvs.setPointerCapture(ev.pointerId); } catch { /* synthetic pointer */ }
  }
  const j = d.j;
  if (d.slides) {   // the grabbed point stays under the cursor at its depth; each slide takes its share of the move
    const off = rayPointAt(ev, viewDepth(d.grab)).sub(d.grab);
    for (const s of d.slides) motion.values[s.j.name] = THREE.MathUtils.clamp(s.v0 + off.dot(s.a), jMin(s.j), jMax(s.j));
    applyMotion();
    return true;
  }
  if (d.follower) {
    const px = eventPx(ev), v0 = motion.values[j.name] ?? jHome(j);
    const v = crankDrag(v0, motion.crankDir?.[j.name] ?? 1, a => {
      motion.values[j.name] = a;
      const s = toScreen(d.local.clone().applyMatrix4(jointMatrix(d.follower, new Map())), px);
      return Math.hypot(s.x - px.x, s.y - px.y);
    });
    if (Math.abs(v - v0) > 1e-9) (motion.crankDir ??= {})[j.name] = Math.sign(v - v0);
    motion.values[j.name] = limited(j, v);
    applyMotion();
    return true;
  }
  if (isLoose(j)) {
    let m;
    if (d.button === 0) {   // the grabbed point stays under the cursor, at its depth
      const off = rayPointAt(ev, viewDepth(d.grab)).sub(d.grab);
      m = new THREE.Matrix4().makeTranslation(off.x, off.y, off.z).multiply(d.m0);
    } else {                // turn about the part's centre: sideways about the screen's up, up/down about its right
      const c = d.o.clone().applyMatrix4(d.m0), up = camera.up.clone().applyQuaternion(camera.quaternion).normalize();
      const right = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion).normalize();
      const q = new THREE.Quaternion().setFromAxisAngle(up, dx * 0.01).multiply(new THREE.Quaternion().setFromAxisAngle(right, dy * 0.01));
      m = new THREE.Matrix4().makeTranslation(c.x, c.y, c.z).multiply(new THREE.Matrix4().makeRotationFromQuaternion(q))
        .multiply(new THREE.Matrix4().makeTranslation(-c.x, -c.y, -c.z)).multiply(d.m0);
    }
    motion.loose[j.name] = m;
  } else {
    let delta;
    if (j.type === 'prismatic') {   // cursor travel along the axis as drawn on the screen
      const px = eventPx(ev), L = Math.max(1e-3, model.radius * 0.1);
      const s0 = toScreen(d.o, px), s1 = toScreen(d.o.clone().addScaledVector(d.a, L), px);
      const sx = (s1.x - s0.x) / L, sy = (s1.y - s0.y) / L, s2 = sx * sx + sy * sy;
      delta = s2 > 0.01 ? (dx * sx + dy * sy) / s2 : -dy * model.radius / 300;   // axis towards the eye: up = out
    } else if (d.linear) {
      delta = (dx - dy) * 0.6;      // right or up = positive turn
    } else {                        // angle swept about the axis by the cursor on the plane of rotation
      const p = planeHit(ev, d.o, d.a);
      if (p && d.prev) {
        const v0 = d.prev.clone().sub(d.o), v1 = p.clone().sub(d.o);
        d.turned += THREE.MathUtils.radToDeg(Math.atan2(v0.clone().cross(v1).dot(d.a), v0.dot(v1)));
      } else if (!p) d.turned += (ev.movementX || 0) * 0.5;   // axis edge-on: sideways drag turns it
      d.prev = p;
      delta = d.turned;
    }
    motion.values[j.name] = limited(j, d.v0 + delta / d.ratio);
  }
  applyMotion();
  return true;
}
function endPartDrag(ev) {
  const d = partDrag;
  if (!d || (ev && ev.pointerId !== d.id)) return false;
  partDrag = null;
  if (d.on) {
    controls.enabled = d.ctl; cvs.style.cursor = 'grab';
    if (d.button === 2) rightDownAt = null;   // no context menu after a turn
  }
  return d.on;
}
function motionAtHome() {
  return (motion.def?.joints ?? []).every(j => isLoose(j) ? motion.loose[j.name]?.equals(new THREE.Matrix4()) ?? true
    : Math.abs((motion.values[j.name] ?? 0) - jHome(j)) < 1e-9);
}
function motionHome() {
  motion.playing = false; motion.t = 0;
  for (const j of motion.def?.joints ?? []) { if (isLoose(j)) motion.loose[j.name] = new THREE.Matrix4(); else motion.values[j.name] = jHome(j); }
  applyMotion(); renderMotionTransport();
}
function setMotionT(t) {
  motion.t = t;
  const a = motion.anims[motion.anim];
  if (a) Object.assign(motion.values, sampleAnimation(a, t));
  applyMotion(); renderMotionTransport();
}
function tickMotion() {
  const now = performance.now(), dt = now - motion.last;
  motion.last = now;
  if (!motion.playing) return;
  const a = motion.anims[motion.anim];
  let t = motion.t + dt / 1000 * +$('motionSpeed').value / (a.duration || 4);
  if (t >= 1) { if ($('motionLoop').checked) t %= 1; else { t = 1; motion.playing = false; } }
  setMotionT(t);
}
function renderMotion() {
  const joints = motion.def?.joints ?? [];
  const warn = [motion.error,
    ...joints.flatMap(j => (j.parts ?? []).filter(r => !findPart(r)).map(r => `${j.name}: part “${r}” not found`)),
    ...joints.filter(j => j.parent && !motion.byName[j.parent]).map(j => `${j.name}: unknown parent “${j.parent}”`),
    ...joints.filter(j => j.drive && !motion.byName[j.drive.joint]).map(j => `${j.name}: unknown drive joint “${j.drive.joint}”`)];
  $('motionWarn').innerHTML = warn.filter(Boolean).map(esc).join('<br>');
  $('motionAnim').innerHTML = motion.anims.map((a, i) => `<option value="${i}" ${i === motion.anim ? 'selected' : ''}>${esc(a.name || 'Animation ' + (i + 1))}</option>`).join('');
  $('jointList').innerHTML = joints.map(j => {
    const unit = j.type === 'prismatic' ? 'mm' : '°';
    const head = `<span class="nm">${esc(j.name)}</span><span class="mono" data-jv="${esc(j.name)}"></span>`;
    if (isLoose(j)) return `<div class="param"><span class="nm">${esc(j.name)}</span><span class="cm">free part ${esc((j.parts ?? []).join(', '))} · drag it in the view, right-drag turns it · Home puts it back</span></div>`;
    const what = `${j.type === 'prismatic' ? 'slides' : 'rotates'} ${esc((j.parts ?? []).join(', '))}${j.parent ? ` · on ${esc(j.parent)}` : ''}${j.note ? ' · ' + esc(j.note) : ''}`;
    if (!isFree(j)) return `<div class="param">${head}<span class="cm">${what} · follows ${esc(j.drive.joint)}${j.drive.crank || j.drive.table ? ' (linkage)' : ` × ${j.drive.ratio ?? 1}`}${j.drive.offset ? ` + ${j.drive.offset}` : ''}</span></div>`;
    return `<div class="param">${head}<input type="range" data-j="${esc(j.name)}" min="${jMin(j)}" max="${jMax(j)}" step="${j.type === 'prismatic' ? 0.1 : 0.5}">
      <span class="cm">${what} · ${jMin(j)} … ${jMax(j)} ${unit}</span></div>`;
  }).join('');
  $('jointList').querySelectorAll('input[data-j]').forEach(r => r.oninput = () => {
    motion.playing = false; motion.values[r.dataset.j] = +r.value; applyMotion(); renderMotionTransport();
  });
  renderJointValues(); renderMotionTransport();
}
function renderJointValues() {
  for (const j of (motion.def?.joints ?? []).filter(q => !isLoose(q))) {
    const el = $('jointList').querySelector(`[data-jv="${CSS.escape(j.name)}"]`);
    if (el) el.textContent = `${fmtn(jointValue(j), j.type === 'prismatic' ? 2 : 1)} ${j.type === 'prismatic' ? 'mm' : '°'}`;
    const r = $('jointList').querySelector(`input[data-j="${CSS.escape(j.name)}"]`);
    if (r && document.activeElement !== r) r.value = motion.values[j.name];
  }
}
function renderMotionTransport() {
  $('motionPlay').textContent = motion.playing ? '❚❚ Pause' : '▶ Play';
  if (document.activeElement !== $('motionT')) $('motionT').value = motion.t;
  $('motionTV').textContent = Math.round(motion.t * 100) + ' %';
}
$('motionPlay').onclick = () => {
  if (!motion.def) return;
  if (tool !== 'select') setTool('select');
  if (!motion.playing && motion.t >= 1) motion.t = 0;
  motion.playing = !motion.playing; motion.last = performance.now(); renderMotionTransport();
};
$('motionT').oninput = e => { motion.playing = false; setMotionT(+e.target.value); };
$('motionAnim').onchange = e => { motion.anim = +e.target.value; motion.playing = false; setMotionT(0); };
$('motionHome').onclick = motionHome;
$('bPoseReset').onclick = motionHome;
$('motionCreate').onclick = async () => {
  if (!model.info) return;
  try {
    await api('/api/annotate', { kind: 'motion', model: model.info.path, name: model.info.name, step: model.info.step || null,
      comment: 'Create motion for this assembly', parts: model.parts.map(p => p.name) });
    toast('Added to your chat draft ✔');
    loadNotes(true);
  } catch (e) { toast('Sending failed: ' + e.message, true); }
};
$('motionAxes').onchange = applyMotion;
