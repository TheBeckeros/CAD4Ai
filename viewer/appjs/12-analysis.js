// CAD4Ai viewer part 12-analysis: analysis, start.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ================================================================ analysis
// Colour maps (wall thickness, draft, overhang), collisions and mass properties. Everything is
// computed and shown here in the browser; nothing of it goes into notes for Claude.
const anaState = { kind: '', values: new Map(), thick: new Map(), colliding: null, homeContacts: null, livePairs: null, liveT: -Infinity, liveTimer: null, poseT: -Infinity, poseRaf: 0 };
const parseDir = s => new THREE.Vector3(...s.split(',').map(Number));
/** A world direction expressed in the part's own frame (the motion pose may rotate parts). */
function dirInPart(p, d) { return d.clone().transformDirection(partWorldMatrix(p.index).clone().invert()); }   // a world direction in the part's own frame
const heightOfPart = (p, up) => toWorld(p.index, [0, 0, 0]).dot(up);   // the part's placement along a world direction
function anaParams() { return { minWall: Math.max(0.001, +$('anaMinWall').value || 1), minDraft: Math.max(0, +$('anaMinDraft').value || 0), crit: Math.min(89, Math.max(0, +$('anaCrit').value || 45)) }; }

// --- form: zebra stripes (a matcap of reflection bands, so it follows the view like a real zebra) and curvature
const zebraCache = new Map();
/** Matcap whose bands are the reflected view ray: at sphere point (x, y) the normal is (x, y, z) and the reflection
 * of the view direction has the component 2·z·y (or 2·z·x for vertical stripes). */
function zebraTex(n, dir) {
  const key = `${n}:${dir}`;
  if (zebraCache.has(key)) return zebraCache.get(key);
  const S = 512, c = document.createElement('canvas'); c.width = c.height = S;
  const g = c.getContext('2d'), img = g.createImageData(S, S);
  for (let py = 0; py < S; py++) for (let px = 0; px < S; px++) {
    const x = (px + 0.5) / S * 2 - 1, y = 1 - (py + 0.5) / S * 2, r2 = x * x + y * y;
    const z = Math.sqrt(Math.max(0, 1 - r2)), rv = 2 * z * (dir === 'v' ? x : y);
    const f = (rv + 1) * n / 2, frac = f - Math.floor(f);
    const w = Math.min(1, Math.max(0, (Math.min(frac, 1 - frac) - 0.25) * 12 + 0.5));   // soft band edges
    const v = Math.floor(f) % 2 ? 235 * w + 20 * (1 - w) : 20 * w + 235 * (1 - w);
    const o = (py * S + px) * 4; img.data[o] = img.data[o + 1] = img.data[o + 2] = v; img.data[o + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  zebraCache.set(key, t);
  return t;
}
function zebraMat(p) {
  const tex = zebraTex(+$('anaZebraN').value || 14, $('anaZebraDir').value);
  if (!p.mats.zebra) p.mats.zebra = clipMat(new THREE.MeshMatcapMaterial({ color: 0xffffff, matcap: tex, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, side: p.an.open ? THREE.DoubleSide : THREE.FrontSide }));
  else if (p.mats.zebra.matcap !== tex) { p.mats.zebra.matcap = tex; p.mats.zebra.needsUpdate = true; }
  return p.mats.zebra;
}
/** Signed normal curvature along every mesh edge, k = (n_j − n_i)·(p_j − p_i) / |p_j − p_i|² (convex > 0 with outward
 * normals): per vertex the mean (sign: dome or dent) and the largest magnitude (tightest radius). */
function vertexCurvature(geo) {
  const P = geo.attributes.position.array, N = geo.attributes.normal.array, I = geo.index.array, nV = P.length / 3;
  const sum = new Float64Array(nV), cnt = new Uint16Array(nV), kmax = new Float32Array(nV);
  const add = (i, j) => {
    const a = i * 3, b = j * 3, dx = P[b] - P[a], dy = P[b + 1] - P[a + 1], dz = P[b + 2] - P[a + 2], d2 = dx * dx + dy * dy + dz * dz;
    if (d2 < 1e-16) return;
    const k = ((N[b] - N[a]) * dx + (N[b + 1] - N[a + 1]) * dy + (N[b + 2] - N[a + 2]) * dz) / d2;
    sum[i] += k; sum[j] += k; cnt[i]++; cnt[j]++;
    if (Math.abs(k) > Math.abs(kmax[i])) kmax[i] = k;
    if (Math.abs(k) > Math.abs(kmax[j])) kmax[j] = k;
  };
  for (let t = 0; t < I.length; t += 3) { add(I[t], I[t + 1]); add(I[t + 1], I[t + 2]); add(I[t + 2], I[t]); }
  const mean = new Float32Array(nV);
  for (let i = 0; i < nV; i++) mean[i] = cnt[i] ? sum[i] / cnt[i] : 0;
  return { mean, kmax };
}
const curvCache = new Map();

function runAnalysis() {
  const kind = anaState.kind;
  if (!kind || kind === 'collide' || !model.parts.length) return;
  const P = anaParams();
  const L0 = (c, t) => `<div class="k"><i style="background:rgb(${c.map(x => Math.round(x * 255)).join(',')})"></i>${t}</div>`;
  if (kind === 'zebra') {
    for (const p of model.parts) { zebraMat(p); applyPartLook(p); }
    $('legend').innerHTML = `<div class="t">Zebra</div><div class="k">broken stripes: kink (G0)</div><div class="k">corner in the stripes: G1 (fillet)</div><div class="k">flowing stripes: G2</div>`;
    $('legend').classList.add('on');
    $('anaStats').textContent = 'Orbit the model; the stripes move with the view like a reflection. Exact numbers per edge: cad4ai form continuity.';
    return;
  }
  if (kind === 'curv') {
    const R = Math.max(0.01, +$('anaCurvR').value || 2), mode = $('anaCurvMode').value;
    let tight = null;
    for (const p of model.parts) {
      let c = curvCache.get(p.geo);
      if (!c) { c = vertexCurvature(p.geo); curvCache.set(p.geo, c); }
      const vals = mode === 'sign' ? c.mean : c.kmax;
      anaState.values.set(p.index, vals);
      for (let i = 0; i < c.kmax.length; i++) { const r = 1 / Math.max(Math.abs(c.kmax[i]), 1e-9); if (!tight || r < tight.r) tight = { r, p }; }
      ana.paint(p.geo, i => {
        const k = vals[i];
        if (mode === 'sign') {
          const s = Math.min(1, Math.abs(k) * R * 4);
          return Math.abs(k) * 50 * R < 0.05 ? ana.NEUTRAL : k > 0 ? [ana.NEUTRAL[0] + (ana.ORANGE[0] - ana.NEUTRAL[0]) * s, ana.NEUTRAL[1] + (ana.ORANGE[1] - ana.NEUTRAL[1]) * s, ana.NEUTRAL[2] + (ana.ORANGE[2] - ana.NEUTRAL[2]) * s]
            : [ana.NEUTRAL[0] + (ana.BLUE[0] - ana.NEUTRAL[0]) * s, ana.NEUTRAL[1] + (ana.BLUE[1] - ana.NEUTRAL[1]) * s, ana.NEUTRAL[2] + (ana.BLUE[2] - ana.NEUTRAL[2]) * s];
        }
        const r = 1 / Math.max(Math.abs(k), 1e-9);
        return r < R ? ana.RED : r < 2 * R ? ana.ORANGE : r < 5 * R ? ana.YELLOW : r < 25 * R ? ana.GREEN : ana.NEUTRAL;
      });
      applyPartLook(p);
    }
    $('legend').innerHTML = mode === 'sign'
      ? `<div class="t">Curvature</div>${L0(ana.ORANGE, 'convex (dome)')}${L0(ana.BLUE, 'concave (dent, waist)')}${L0(ana.NEUTRAL, 'flat')}`
      : `<div class="t">Tightest radius</div>${L0(ana.RED, `under ${fmtn(R)} mm`)}${L0(ana.ORANGE, `${fmtn(R)} – ${fmtn(2 * R)} mm`)}${L0(ana.YELLOW, `up to ${fmtn(5 * R)} mm`)}${L0(ana.GREEN, `up to ${fmtn(25 * R)} mm`)}${L0(ana.NEUTRAL, 'flatter')}`;
    $('legend').classList.add('on');
    $('anaStats').innerHTML = tight ? `Tightest bend <b>${fmtn(tight.r)} mm</b>${model.parts.length > 1 ? ` in ${esc(tight.p.name)}` : ''} (from the mesh normals; exact per face: cad4ai form curvature). Hover to read the radius.` : '';
    return;
  }
  if (kind === 'thick' && model.parts.some(p => !anaState.thick.has(p.index))) {
    $('loading').textContent = 'Measuring wall thickness…'; $('loading').classList.add('on');
    // let the overlay paint before the (synchronous) ray casting
    return setTimeout(() => {
      try { for (const p of model.parts) if (!anaState.thick.has(p.index)) anaState.thick.set(p.index, ana.thickness(p.geo, model.radius * 1e-5, model.radius * 4)); }
      finally { $('loading').classList.remove('on'); $('loading').textContent = 'Loading model…'; }
      runAnalysis();
    }, 30);
  }
  let worst = null, bad = 0;
  // one build plate for the whole assembly: a part that floats above the others is not resting on the bed
  let floorW = null;
  if (kind === 'overhang') {
    const upW = parseDir($('anaBuild').value).normalize();
    for (const p of model.parts) if (p.visible) floorW = Math.min(floorW ?? Infinity, ana.lowest(p.geo, dirInPart(p, upW), heightOfPart(p, upW)));
  }
  for (const p of model.parts) {
    let vals, color;
    if (kind === 'thick') {
      vals = anaState.thick.get(p.index);
      color = i => ana.scales.thick(vals[i], P.minWall);
      for (let i = 0; i < vals.length; i++) if (isFinite(vals[i]) && (!worst || vals[i] < worst.v)) worst = { v: vals[i], p };
    } else if (kind === 'draft') {
      const pull = dirInPart(p, parseDir($('anaPull').value));
      vals = ana.normalAngles(p.geo, pull);
      color = i => ana.scales.draft(vals[i], P.minDraft);
      for (const f of p.an.faces) if (f.type === 'plane' && f.normal && Math.abs(Math.asin(Math.max(-1, Math.min(1, pull.dot(new THREE.Vector3(...f.normal))))) * 180 / Math.PI) < P.minDraft) bad++;
    } else {
      const up = dirInPart(p, parseDir($('anaBuild').value));
      const upW = parseDir($('anaBuild').value).normalize();
      const ang = ana.normalAngles(p.geo, up), hgt = ana.heights(p.geo, up, heightOfPart(p, upW), floorW), bed = model.radius * 1e-3;
      vals = ang.map(a => -a);   // degrees the surface faces downwards: 90 = flat ceiling
      color = i => hgt[i] < bed && vals[i] > 89 ? ana.NEUTRAL : ana.scales.overhang(vals[i], P.crit);
    }
    anaState.values.set(p.index, vals);
    ana.paint(p.geo, color);
    applyPartLook(p);
  }
  const L = (c, t) => `<div class="k"><i style="background:rgb(${c.map(x => Math.round(x * 255)).join(',')})"></i>${t}</div>`;
  if (kind === 'thick') {
    $('legend').innerHTML = `<div class="t">Wall thickness</div>${L(ana.RED, `under ${fmtn(P.minWall)} mm`)}${L(ana.YELLOW, `${fmtn(P.minWall)} – ${fmtn(P.minWall * 1.5)} mm`)}${L(ana.GREEN, `up to ${fmtn(P.minWall * 2)} mm`)}${L(ana.NEUTRAL, 'thicker')}`;
    $('anaStats').innerHTML = worst ? `Thinnest wall <b style="color:${worst.v < P.minWall ? 'var(--bad)' : 'var(--ok)'}">${fmtn(worst.v)} mm</b>${model.parts.length > 1 ? ` in ${esc(worst.p.name)}` : ''}. Hover the model to read the thickness.` : 'No walls found.';
  } else if (kind === 'draft') {
    $('legend').innerHTML = `<div class="t">Draft to ${$('anaPull').selectedOptions[0].text}</div>${L(ana.GREEN, `≥ ${fmtn(P.minDraft, 1)}° towards the pull`)}${L(ana.BLUE, `≥ ${fmtn(P.minDraft, 1)}° the other way`)}${L(ana.RED, `under ${fmtn(P.minDraft, 1)}° (needs draft)`)}`;
    $('anaStats').innerHTML = bad ? `<b style="color:var(--bad)">${bad}</b> planar face${bad > 1 ? 's' : ''} with too little draft. Hover to read the angle.` : 'Every planar face has enough draft (or is square to the pull).';
  } else {
    $('legend').innerHTML = `<div class="t">Overhang, build ${$('anaBuild').selectedOptions[0].text}</div>${L(ana.RED, `needs support (over ${fmtn(P.crit, 0)}°)`)}${L(ana.ORANGE, `close to the limit`)}${L(ana.NEUTRAL, 'prints without support')}`;
    $('anaStats').textContent = 'Faces resting on the bed are not marked. Hover to read the angle from vertical.';
  }
  $('legend').classList.add('on');
}
function clearColours() {
  for (const p of model.parts) resetVertexColors(p);
  if (ghost.geo) computeDiff();
}
function setAnalysis(kind) {
  const wasZebra = anaState.kind === 'zebra';
  anaState.kind = kind;
  document.querySelectorAll('#anaSeg button, #anaSeg2 button').forEach(b => b.classList.toggle('on', b.dataset.k === (kind === 'collide' ? '' : kind)));
  for (const [id, k] of [['anaThickCtl', 'thick'], ['anaDraftCtl', 'draft'], ['anaOverCtl', 'overhang'], ['anaZebraCtl', 'zebra'], ['anaCurvCtl', 'curv']]) $(id).style.display = kind === k ? '' : 'none';
  anaState.values.clear();
  if (wasZebra && kind !== 'zebra') for (const p of model.parts) applyPartLook(p);   // back to the normal material
  if (!kind) { clearColours(); for (const p of model.parts) applyPartLook(p); $('legend').classList.remove('on'); $('anaStats').textContent = ''; return; }
  if (kind !== 'collide') runAnalysis();
}
function anaReadout(h) {
  const v = anaState.values.get(h.part)?.[h.vertex];
  if (v === undefined) return '';
  if (anaState.kind === 'thick') return isFinite(v) ? ` · wall ${fmtn(v)} mm` : '';
  if (anaState.kind === 'draft') return ` · draft ${fmtn(v, 1)}°`;
  if (anaState.kind === 'overhang') return v > 0 ? ` · overhang ${fmtn(v, 1)}° from vertical` : '';
  if (anaState.kind === 'curv') return Math.abs(v) < 1e-6 ? ' · flat' : ` · radius ${fmtn(1 / Math.abs(v))} mm ${v > 0 ? 'convex' : 'concave'}`;
  return '';
}

// --- collisions
function partMatrix(p, home) {
  return home ? new THREE.Matrix4().makeTranslation(p.group.position.x, p.group.position.y, p.group.position.z) : partWorldMatrix(p.index).clone();
}
function pairs(home) {
  const vis = [], out = [];
  for (const p of model.parts) {
    if (!p.visible) continue;
    const matrix = partMatrix(p, home);
    vis.push({ p, matrix, box: p.bbox.clone().applyMatrix4(matrix) });
  }
  for (let i = 0; i < vis.length; i++) for (let j = i + 1; j < vis.length; j++) {
    const a = vis[i], b = vis[j];
    if (a.box.intersectsBox(b.box)) out.push({ a: a.p, b: b.p, ma: a.matrix, mb: b.matrix });
  }
  return out;
}
function collisionTolerance(a, b, tol) {
  // Meshing tolerance scales with the individual shape. Unrelated large parts
  // should not hide an interference between two small parts.
  const meshTol = model.exact ? Math.max(a.bbox.min.distanceTo(a.bbox.max), b.bbox.min.distanceTo(b.bbox.max)) * 0.0015 : 0;
  return Math.max(tol, meshTol);
}
function collisionResult(a, b, ma, mb, tol) {
  return ana.collide({ geo: a.geo, mw: ma, open: a.an.open }, { geo: b.geo, mw: mb, open: b.an.open }, tol);
}
function collisionSeverity(r, tol) {
  return !r ? 0 : r.depth > tol ? 3 : r.uncertain ? 2 : 1;
}
const collisionLabels = ['clear', 'contact', 'possible interference', 'interference'];
function runCollisions() {
  if (model.parts.length < 2) { $('colList').textContent = 'Collisions need an assembly of two or more parts.'; return; }
  const tol = Math.max(0, +$('colTol').value || 0);
  const res = [];
  for (const { a, b, ma, mb } of pairs(false)) {
    const margin = collisionTolerance(a, b, tol);
    const r = collisionResult(a, b, ma, mb, margin);
    if (r) res.push({ a, b, r, ma, mb, severity: collisionSeverity(r, margin) });
  }
  anaState.kind = 'collide';
  setAnalysis('collide');
  // Orange where surfaces meet, red at confirmed interference.
  const mark = new Map(model.parts.map(p => [p.index, { touch: new Set(), inside: new Set() }]));
  for (const { a, b, r, severity } of res) {
    for (const [part, touch, inside] of [[a, r.touchA, r.insideA], [b, r.touchB, r.insideB]]) {
      const m = mark.get(part.index);
      const vertices = severity === 3 ? m.inside : m.touch;
      for (const v of touch) vertices.add(v);
      for (const v of inside) vertices.add(v);
    }
  }
  for (const p of model.parts) {
    const m = mark.get(p.index);
    ana.paint(p.geo, i => m.inside.has(i) ? ana.RED : m.touch.has(i) ? ana.ORANGE : ana.NEUTRAL);
    applyPartLook(p);
  }
  anaState.colliding = res;
  const L = (c, t) => `<div class="k"><i style="background:rgb(${c.map(x => Math.round(x * 255)).join(',')})"></i>${t}</div>`;
  $('legend').innerHTML = `<div class="t">Collisions</div>${L(ana.RED, 'interference')}${L(ana.ORANGE, 'contact or possible interference')}`;
  $('legend').classList.add('on');
  const nVis = model.parts.filter(p => p.visible).length;
  $('colList').classList.toggle('muted', !res.length);
  $('colList').innerHTML = res.length ? res.map((x, i) => {
    const { severity } = x;
    const detail = severity === 3 ? `sampled depth ${fmtn(x.r.depth)} mm`
      : severity === 2 ? 'surfaces cross, depth unresolved at this tolerance'
      : x.r.depth > 0 ? `sampled overlap ${fmtn(x.r.depth)} mm is within tolerance` : 'surface contact';
    return `<div class="item"><div class="row" style="margin:0"><span class="t grow">${esc(x.a.name)} ↔ ${esc(x.b.name)}</span><span class="badge ${severity === 3 ? 'bad' : 'open'}">${collisionLabels[severity]}</span></div>
      <div class="d">${detail} · <button class="ghost" data-i="${i}" style="padding:0 6px">Focus</button></div></div>`;
  }).join('') : `No collisions between the ${nVis} visible parts.`;
  $('colList').querySelectorAll('button[data-i]').forEach(btn => btn.onclick = () => {
    const x = res[+btn.dataset.i], pts = [];
    for (const [part, matrix, touch, inside] of [[x.a, x.ma, x.r.touchA, x.r.insideA], [x.b, x.mb, x.r.touchB, x.r.insideB]]) {
      for (const v of [...(touch.size ? touch : inside)].slice(0, 1000)) {
        pts.push(new THREE.Vector3().fromBufferAttribute(part.geo.attributes.position, v).applyMatrix4(matrix));
      }
    }
    if (pts.length) fitTo(new THREE.Sphere().setFromPoints(pts));
  });
}
function sameCollisionPose(a, b) {
  return a.elements.every((v, i) => Math.abs(v - b.elements[i]) < 1e-9);
}
function cachedCollision(previous, a, b, ma, mb, tol) {
  const relative = ma.clone().invert().multiply(mb);
  if (previous?.tol === tol && sameCollisionPose(previous.relative, relative)) return previous;
  const t = performance.now(), r = collisionResult(a, b, ma, mb, tol);
  return { relative, tol, severity: collisionSeverity(r, tol), depth: r?.depth ?? 0, ms: performance.now() - t };
}
// The full measurement of one sliding pair (a pin in its bush) takes 20..250 ms: while things move, such a pair only
// gets the quick "do the surfaces meet" test and is measured when the motion stops.
const LIVE_PAIR_MS = 12, LIVE_PASS_MS = 36;
function quickCollision(previous, a, b, ma, mb) {
  const meet = a.geo.boundsTree.intersectsGeometry(b.geo, ma.clone().invert().multiply(mb));
  return { severity: meet ? Math.max(1, previous.severity) : 0, depth: meet ? previous.depth : 0 };
}
// Report new contacts and worsening interference. A home contact can still become a clash.
function liveCollisions() {
  if (!$('colLive').checked || !motion.def) return;
  const now = performance.now();
  const wait = 120 - (now - anaState.liveT);
  if (wait > 0) {
    // Test the final pose even if playback or dragging has just ended.
    anaState.liveTimer ??= setTimeout(() => { anaState.liveTimer = null; liveCollisions(); }, wait);
    return;
  }
  clearTimeout(anaState.liveTimer);
  anaState.liveTimer = null;
  anaState.liveT = now;
  const tol = Math.max(0, +$('colTol').value || 0);
  const previous = anaState.livePairs?.parts === model.parts ? anaState.livePairs.entries : new Map();
  const live = new Map(), home = anaState.homeContacts ?? new Map();
  const hit = new Set(), names = [];
  const moving = now - anaState.poseT < 100;
  let later = 0;
  for (const { a, b, ma, mb } of pairs(false)) {
    const key = `${a.index}|${b.index}`, margin = collisionTolerance(a, b, tol), known = previous.get(key);
    let current;
    if (moving && known && (known.ms > LIVE_PAIR_MS || performance.now() - now > LIVE_PASS_MS)
        && !sameCollisionPose(known.relative, ma.clone().invert().multiply(mb))) {
      current = quickCollision(known, a, b, ma, mb);
      live.set(key, known);   // its old pose: measured in the first pass after the motion
      later++;
    } else {
      current = cachedCollision(known, a, b, ma, mb, margin);
      live.set(key, current);
    }
    if (!current.severity) continue;
    const baseline = cachedCollision(home.get(key) ?? live.get(key), a, b, partMatrix(a, true), partMatrix(b, true), margin);
    home.set(key, baseline);
    if (current.severity > baseline.severity || (current.severity === 3 && current.depth > baseline.depth + Math.max(margin, 1e-8))) {
      hit.add(a);
      hit.add(b);
      names.push(`${a.name} ↔ ${b.name} (${collisionLabels[current.severity]})`);
    }
  }
  anaState.livePairs = { parts: model.parts, entries: live };
  anaState.homeContacts = home;
  if (later) anaState.liveTimer ??= setTimeout(() => { anaState.liveTimer = null; liveCollisions(); }, 150);
  for (const p of model.parts) if (p.alert !== hit.has(p)) { p.alert = hit.has(p); applyPartLook(p); }
  $('colList').classList.toggle('muted', !names.length);
  $('colList').innerHTML = names.length ? `<b style="color:var(--bad)">Colliding now:</b> ${names.map(esc).join(', ')}` : `Live: no new or worsening collisions${later ? ` · ${later} pair(s) are measured when the motion stops` : ''}.`;
}
function onPoseChange() {
  if (section.on) needOutline = true;
  anaState.poseT = performance.now();
  liveCollisions();
  if ((anaState.kind === 'draft' || anaState.kind === 'overhang' || $('massCom').checked) && !anaState.poseRaf) {
    anaState.poseRaf = requestAnimationFrame(() => { anaState.poseRaf = 0; if (anaState.kind === 'draft' || anaState.kind === 'overhang') runAnalysis(); if ($('massCom').checked) renderMass(); });
  }
}

// --- mass properties
const comMarker = (() => {
  const g = new THREE.Group();
  g.add(new THREE.Mesh(new THREE.SphereGeometry(1, 20, 14), new THREE.MeshBasicMaterial({ color: C_SEL, depthTest: false, transparent: true, opacity: 0.9 })));
  for (const ax of [[1, 0, 0], [0, 1, 0], [0, 0, 1]]) {
    const geo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...ax).multiplyScalar(-2.5), new THREE.Vector3(...ax).multiplyScalar(2.5)]);
    g.add(new THREE.Line(geo, new THREE.LineBasicMaterial({ color: 0xfaf9f5, depthTest: false })));
  }
  g.traverse(o => { o.renderOrder = 12; });
  g.visible = false; scene.add(g);
  return g;
})();
function renderMass() {
  if (!model.parts.length) { $('massOut').innerHTML = ''; comMarker.visible = false; return; }
  const rho = Math.max(1e-6, +$('massRho').value || 1) / 1000;   // g/mm³
  const items = model.parts.filter(p => p.visible && !p.an.open).map(p => {   // a sheet has no mass
    p.massProps ??= ana.massProps(p.geo);
    const mp = p.massProps, m = mp.volume * rho;
    return { p, mass: m, com: mp.com.clone().applyMatrix4(p.pose.matrix), inertia: ana.rotateInertia(mp.inertia.map(r => r.map(x => x * rho)), p.pose.matrix) };
  });
  if (!items.length) { $('massOut').innerHTML = '<div class="d muted">No visible parts.</div>'; comMarker.visible = false; return; }
  const tot = ana.combineMass(items);
  const fm = g => g >= 1000 ? `${fmtn(g / 1000, 3)} kg` : `${fmtn(g, 1)} g`;
  const pr = tot.principal.values.map(v => fmtn(v / 1000, 1));   // g·mm² → kg·mm²
  $('massOut').innerHTML = `<div class="kv" style="margin-top:4px">
      <span>Mass</span><b>${fm(tot.mass)}</b>
      <span>Volume</span><span>${fmtn(tot.mass / rho / 1000, 2)} cm³</span>
      <span>Centre of mass</span><span class="mono">${fmtv(tot.com.toArray())} mm</span>
      ${DASH ? '' : `<span>Principal inertia</span><span class="mono">${pr.join(' · ')} kg·mm²</span>`}</div>
    ${DASH ? '' : items.length > 1 ? `<h4>Per part</h4>${items.map(i => `<div class="row" style="margin:2px 0"><span class="grow">${esc(i.p.name)}</span><span class="mono">${fm(i.mass)}</span></div>`).join('')}` : ''}
    <div class="d muted" style="margin-top:6px">${DASH ? 'The whole model in one material.' : 'Visible parts only, current pose, without the exploded offset.'}</div>`;
  comMarker.visible = $('massCom').checked;
  comMarker.position.copy(tot.com);
  comMarker.scale.setScalar(model.radius * 0.025);
}

function initAnalysis() {
  document.querySelectorAll('#anaSeg button, #anaSeg2 button').forEach(b => b.onclick = () => setAnalysis(b.dataset.k));
  for (const id of ['anaMinWall', 'anaMinDraft', 'anaCrit', 'anaPull', 'anaBuild', 'anaZebraN', 'anaZebraDir', 'anaCurvR', 'anaCurvMode']) $(id).oninput = () => runAnalysis();
  $('colRun').onclick = runCollisions;
  $('colLive').onchange = e => {
    anaState.homeContacts = null;
    anaState.livePairs = null;
    clearTimeout(anaState.liveTimer);
    anaState.liveTimer = null;
    if (!e.target.checked) { for (const p of model.parts) if (p.alert) { p.alert = false; applyPartLook(p); } $('colList').textContent = ''; return; }
    if (!motion.def) toast('Live checking needs motion (Motion tab).', true);
    anaState.liveT = -Infinity; liveCollisions();
  };
  $('colTol').onchange = () => { if ($('colLive').checked) liveCollisions(); };
  $('massMat').innerHTML = ana.MATERIALS.map(([n, r]) => `<option value="${r}">${n}</option>`).join('') + '<option value="">Custom…</option>';
  let saved = null; try { saved = localStorage.getItem('cadp.density'); } catch { /* default */ }
  $('massRho').value = saved || '7.85';
  $('massMat').value = [...$('massMat').options].some(o => o.value === $('massRho').value) ? $('massRho').value : '';
  $('massMat').onchange = e => { if (e.target.value) $('massRho').value = e.target.value; else $('massRho').focus(); saveRho(); renderMass(); };
  $('massRho').oninput = () => { $('massMat').value = [...$('massMat').options].some(o => o.value === $('massRho').value) ? $('massRho').value : ''; saveRho(); renderMass(); };
  $('massCom').onchange = renderMass;
  function saveRho() { try { localStorage.setItem('cadp.density', $('massRho').value); } catch { /* per-viewer convenience */ } }
}

// --- help
$('bHelp').onclick = () => $('help').classList.add('open');
$('helpClose').onclick = () => $('help').classList.remove('open');
$('help').addEventListener('pointerdown', e => { if (e.target === $('help')) $('help').classList.remove('open'); });

// ================================================================= start
// v2: the grid starts off; settings saved before that keep everything except the grid
try { const { axes: _, v, ...saved } = JSON.parse(localStorage.getItem('cadp.display') || '{}'); if (v !== 2) delete saved.grid; Object.assign(display, saved); } catch { /* defaults */ }
applyDisplay();
initAnalysis();
if (location.search.includes('selftest')) { const ok = ana.selfTest(); toast(ok ? 'Self-test passed' : 'Self-test FAILED', !ok); }
setTool('select');
resize();
poll();
setInterval(() => { if (model.info) loadNotes(false); }, 3000);
setInterval(() => { if (model.info) loadVariants(); }, 4000);  // variants Claude exports later appear in the switcher
setInterval(() => { if (model.info && document.querySelector('#tabs button[data-tab="vers"]').classList.contains('on')) loadVersions(); }, 4000);
window.__cad = { model, motion, setMotionT, motionHome, selection, measurements, section, region: () => region, notes: () => notes, pickAt, faceHit, setView, setTool, computeMeasure, entGeom, toggleSelect, addMeasurement, openNote, saveShot, setSectionOn, updateSection, loadGhost, clearGhost, versions: () => versions, setOrtho, camera: () => camera, controls };
