// CAD4Ai viewer part 10-input: pointer, keyboard, context menu.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ================================================================= input
function setTool(t) {
  // picks, strokes and measurements are stored in home-pose model coordinates
  if (t !== 'select' && motion.def && !motionAtHome()) { motionHome(); toast('Motion returned to the home pose'); }
  tool = t;
  for (const [id, name] of [['tSelect', 'select'], ['tPen', 'pen'], ['tMeasure', 'measure'], ['tMark', 'mark'], ['tPaint', 'paint']]) $(id).classList.toggle('on', t === name);
  for (const [id, name] of [['ctxSelect', 'select'], ['ctxPen', 'pen'], ['ctxMeasure', 'measure'], ['ctxMark', 'mark'], ['ctxPaint', 'paint']]) $(id).classList.toggle('on', t === name);
  lockView();
  renderer.domElement.style.cursor = t === 'pen' || t === 'mark' || t === 'paint' ? 'crosshair' : 'default';
  if (markDraft) { markDraft = null; drawMarkers(); }
  for (const mp of measPicks) dropObj(mp.obj);
  measPicks = []; clearMeasTemp();
  setHover(null);
  hint();
}
function hint() {
  const h = {
    select: 'Click = select · Shift+click = add · Esc = clear · middle drag = rotate (pivot under cursor) · right drag or Ctrl + middle drag = pan · wheel = zoom · ? = all shortcuts',
    pen: strokes.length ? 'Draw over the view · view locked by the drawing · Enter = write the note · Ctrl+Z = undo'
      : 'Left = draw over the view · middle = rotate · right = pan · wheel = zoom (locked once you draw)',
    mark: markDraft ? (markDraft.type === 'area' ? `Click more points · click the first point or Enter = close the area (${markDraft.pts.length} so far) · Esc = cancel` : 'Click point B · Esc = cancel')
      : 'Click the model = new marker (type in Options) · click a label = edit · drag = move · Delete = remove',
    paint: 'Click or drag over faces to paint (Face / Part in Options) · Alt+click = pick a colour · Ctrl+Z = undo · middle = rotate',
    measure: measPicks.length ? ($('measMode').value === 'min' ? 'Click the second part · Esc = cancel' : $('measMode').value === 'pp' ? 'Click the second point (snaps to edge middles and circle centres) · Esc = cancel' : 'Pick the second feature · Esc = cancel') : ({ auto: 'Click a hole (Ø) or the first of two features', pp: 'Click the first point (snaps to vertices/edges)', angle: 'Click the first plane or edge', dia: 'Click a hole, pin or circular edge', one: 'Click a face (area), edge (length) or vertex (coordinates)', min: 'Click the first part' })[$('measMode').value],
  }[tool];
  $('hint').textContent = h + (strokes.length && tool !== 'pen' ? ' · view locked by the drawing: send the note or clear it 🗑' : '');
}
$('tSelect').onclick = () => setTool('select');
$('tPen').onclick = () => setTool('pen');
$('tMeasure').onclick = () => setTool('measure');
$('tMark').onclick = () => setTool('mark');
$('markType').onchange = () => setTool('mark');
$('bMarkSend').onclick = () => openNote();
$('measMode').onchange = () => { setTool('measure'); };
$('selFilter').onchange = () => setTool('select');
document.querySelectorAll('.sw').forEach(b => b.onclick = () => { document.querySelectorAll('.sw').forEach(x => x.classList.remove('on')); b.classList.add('on'); penColor = b.dataset.c; setTool('pen'); });

let downAt = null, rightDownAt = null, midDownAt = null, lastPointer = null, cubeDown = null;
const cvs = renderer.domElement;
// middle drag rotates, right drag and Ctrl + middle drag pan. Set before TrackballControls reads the press.
// Pans (right drag, Ctrl + middle drag) are handled here (startPan / movePan), so the controls get no button for them.
cvs.addEventListener('pointerdown', ev => {
  if (model.parts.length && startPartDrag(ev)) {
    controls.mouseButtons = { LEFT: -1, MIDDLE: -1, RIGHT: -1 };
    if (ev.button === 2) rightDownAt = { x: ev.clientX, y: ev.clientY };
    return;
  }
  const pan = (ev.button === 1 && ev.ctrlKey) || ev.button === 2;
  controls.mouseButtons = pan ? { LEFT: -1, MIDDLE: -1, RIGHT: -1 } : { LEFT: 1, MIDDLE: -1, RIGHT: -1 };
  if (pan && controls.enabled && model.parts.length) startPan(ev);
}, true);
cvs.addEventListener('pointermove', ev => { if (movePartDrag(ev) || movePan(ev)) ev.stopImmediatePropagation(); }, true);
cvs.addEventListener('pointerup', ev => { endPartDrag(ev); endPan(ev); }, true);
cvs.addEventListener('pointercancel', ev => { endPartDrag(ev); endPan(ev); }, true);
// middle-drag pivot (as in SolidWorks): TrackballControls rotates about controls.target; after each rotation step shift
// camera and target by (I - q)(pivot - target), which turns that into the same rotation about the pivot (no jump).
// Pivot = the surface point under the cursor. Over empty space: the point on the cursor ray at the depth of the last
// surface the cursor was over (so a zoomed-in view keeps rotating locally), or at the target depth before any hover.
// After the drag the target moves along the view axis to the pivot depth: later zoom / rotation stays local too.
let pivot = null, lastHitDepth = null;
const pivotQ = new THREE.Quaternion();
const pivotMark = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), new THREE.MeshBasicMaterial({ color: 0xe07a5f, depthTest: false, transparent: true, opacity: 0.9 }));
pivotMark.renderOrder = 10; pivotMark.visible = false; scene.add(pivotMark);
function viewDepth(p) { const v = camera.getWorldDirection(new THREE.Vector3()); return v.dot(p.clone().sub(camera.position)); }
function rayPointAt(ev, depth) {   // point on the cursor ray at a view depth (perspective and ortho)
  const px = eventPx(ev);
  ndc.set((px.x / px.w) * 2 - 1, -(px.y / px.h) * 2 + 1);
  raycaster.setFromCamera(ndc, camera);
  const v = camera.getWorldDirection(new THREE.Vector3());
  const along = depth - v.dot(raycaster.ray.origin.clone().sub(camera.position));     // ortho rays start on the near plane
  return raycaster.ray.origin.clone().addScaledVector(raycaster.ray.direction, along / Math.max(1e-6, v.dot(raycaster.ray.direction)));
}
function pivotAt(ev) {   // surface point under the cursor, else the cursor ray at the last surface depth
  const h = faceHit(ev);
  if (h) { lastHitDepth = viewDepth(h.world); return h.world; }
  const d = lastHitDepth ?? viewDepth(controls.target);
  return rayPointAt(ev, d > 0 ? d : viewDepth(controls.target));
}

// Zoom and pan feel the same at any zoom level: the wheel scales the view about the point under the cursor by a
// fixed ratio per notch, and a pan drags the grabbed point exactly with the cursor (rate from that point's depth).
controls.noZoom = true; controls.noPan = true;
const ZOOM_STEP = 1.15;    // per wheel notch
cvs0().addEventListener('wheel', ev => {
  if (!controls.enabled || !model.parts.length) return;
  ev.preventDefault(); ev.stopImmediatePropagation();
  const notches = THREE.MathUtils.clamp(ev.deltaY / (ev.deltaMode === 1 ? 3 : ev.deltaMode === 2 ? 0.1 : 100), -5, 5);
  const f = Math.pow(ZOOM_STEP, notches);   // > 1 = out
  const P = pivotAt(ev);
  if (camera.isOrthographicCamera) {
    ortho.zoom = THREE.MathUtils.clamp(ortho.zoom / f, 1e-4, 1e6); ortho.updateProjectionMatrix();
    const off = P.clone().sub(rayPointAt(ev, viewDepth(P)));   // keep P under the cursor
    camera.position.add(off); controls.target.add(off);
  } else {
    camera.position.sub(P).multiplyScalar(f).add(P);
    controls.target.sub(P).multiplyScalar(f).add(P);
    const d = camera.position.distanceTo(P);
    persp.near = Math.max(1e-5, Math.min(fitNear, d / 400));
    persp.far = Math.max(persp.far, camera.position.distanceTo(model.center) + model.radius * 4);
    persp.updateProjectionMatrix();
  }
  controls.update();
}, { passive: false, capture: true });
let panGrab = null;   // { point, depth, id }
function startPan(ev) {
  const P = pivotAt(ev);
  panGrab = { point: P, depth: viewDepth(P), id: ev.pointerId };
  try { cvs0().setPointerCapture(ev.pointerId); } catch { /* synthetic pointer */ }
}
function movePan(ev) {
  if (!panGrab || ev.pointerId !== panGrab.id) return false;
  const off = panGrab.point.clone().sub(rayPointAt(ev, panGrab.depth));
  if (off.lengthSq() > 0) { camera.position.add(off); controls.target.add(off); controls.update(); }
  return true;
}
function endPan(ev) { if (panGrab && (!ev || ev.pointerId === panGrab.id)) panGrab = null; }
function cvs0() { return renderer.domElement; }
function showPivot(p) {
  pivotMark.visible = !!p && display.pivot;   // Display menu > Orbit centre marker (off by default)
  if (!p) return;
  pivotMark.position.copy(p);
  const s = camera.isOrthographicCamera ? (camera.top - camera.bottom) / camera.zoom * 0.006 : Math.max(1e-3, viewDepth(p)) * 0.006;
  pivotMark.scale.setScalar(s);
}
function retargetToPivot(p) {   // same view, target on the view axis at the pivot depth
  const v = camera.getWorldDirection(new THREE.Vector3()), d = viewDepth(p);
  if (d > 0) { controls.target.copy(camera.position).addScaledVector(v, d); controls.update(); }
}
controls.addEventListener('change', () => {
  if (!pivot) return;
  const q = camera.quaternion.clone().multiply(pivotQ.invert());
  pivotQ.copy(camera.quaternion);
  const d = pivot.clone().sub(controls.target), off = d.clone().sub(d.clone().applyQuaternion(q));
  camera.position.add(off); controls.target.add(off);
  showPivot(pivot);
});
cvs.addEventListener('pointerdown', ev => {
  $('pinpop').style.display = 'none';
  closeMenus();
  if (ev.button === 2) rightDownAt = { x: ev.clientX, y: ev.clientY };
  if (ev.button === 1) midDownAt = { x: ev.clientX, y: ev.clientY };
  if (ev.button === 1 && !ev.ctrlKey && controls.enabled && model.parts.length) { pivot = pivotAt(ev); pivotQ.copy(camera.quaternion); showPivot(pivot); }
  if (ev.button !== 0) return;
  downAt = { x: ev.clientX, y: ev.clientY };
  cubeDown = cubeDir(ev);
  if (cubeDown) return;
  if (tool === 'paint') {
    if (ev.altKey) { pickPaintColor(ev); return; }
    painting = true; paintStroke = []; paintAt(ev);
    try { cvs.setPointerCapture(ev.pointerId); } catch { /* synthetic pointer */ }
    return;
  }
  if (tool === 'pen') {
    active = { color: penColor, screen: [], hits: [], misses: [] };
    penPoint(active, ev);
    strokes.push(active); drawInk(); lockView(); renderStrokeInfo();
    cvs.setPointerCapture(ev.pointerId);
  }
});
let moveRaf = 0, lastMove = null;
cvs.addEventListener('pointermove', ev => {
  lastPointer = ev;
  if (painting) { if (ev.buttons & 1) paintAt(ev); else endPaint(); return; }
  if (active) {
    const px = eventPx(ev), last = active.screen[active.screen.length - 1];
    if (Math.hypot(px.x - last[0], px.y - last[1]) < 3) return;
    penPoint(active, ev); drawInk();
    return;
  }
  lastMove = ev;
  if (moveRaf) return;
  moveRaf = requestAnimationFrame(() => {
    moveRaf = 0;
    const e = lastMove;
    if (!model.parts.length || e.buttons) { return; }
    const cd = cubeDir(e);
    cubeHl.visible = !!cd;
    if (cd) { cubeHl.position.set(...cd).multiplyScalar(0.5); cvs.style.cursor = 'pointer'; setHover(null); $('hover').textContent = 'View cube: click a face, edge or corner'; return; }
    cvs.style.cursor = tool === 'pen' || tool === 'mark' || tool === 'paint' ? 'crosshair' : 'default';
    const filter = tool === 'select' ? $('selFilter').value : 'auto';
    const surface = faceHit(e);
    const pk = (tool === 'select' || tool === 'measure' || tool === 'mark') ? pickAt(e, filter, surface) : null;
    setHover(pk);
    if (measPicks.length || measPrev.length) measPreview(pk, e);
    const h = pk || surface;
    if (surface) lastHitDepth = viewDepth(surface.world);
    if (h && tool === 'select' && jointOfPart(h.part)) cvs.style.cursor = 'grab';
    if (pk) { const inf = entityInfo(pk); $('hover').textContent = `${inf.title}: ${inf.desc} · point ${fmtv(pk.local)}${threadAt(model.parts[pk.part], pk.local)}`; }
    else if (h) $('hover').textContent = `point ${fmtv(h.local)} · ${model.parts.length > 1 ? model.parts[h.part].name + ' · ' : ''}face #${h.faceId}${anaReadout(h)}`;
    else $('hover').textContent = '';
  });
});
const endStroke = () => { active = null; };
cvs.addEventListener('pointerup', ev => {
  if (painting) { endPaint(); return; }
  // keep the pivot for the controls' last update (next frame), then drop it so view animations are not corrected
  if (ev.button === 1) {
    const p = pivot;
    requestAnimationFrame(() => { if (pivot === p) { pivot = null; showPivot(null); if (p) retargetToPivot(p); } });
    // a middle click (not a rotate drag) in Measure deletes all dimensions
    const click = midDownAt && Math.hypot(ev.clientX - midDownAt.x, ev.clientY - midDownAt.y) <= 5;
    midDownAt = null;
    if (click && tool === 'measure' && (measurements.length || measPicks.length)) {
      const n = measurements.length; clearMeasurements(); toast(`Deleted ${n} dimension(s).`);
    }
  }
  if (active) { endStroke(); return; }
  if (ev.button !== 0 || !downAt || Math.hypot(ev.clientX - downAt.x, ev.clientY - downAt.y) > 5) return;
  if (cubeDown) { const d = cubeDir(ev); cubeDown = null; if (d) setView('', true, d); return; }
  if (tool === 'select') {
    const pk = pickAt(ev, $('selFilter').value);
    if (!pk) { if (!ev.shiftKey) clearSelection(); return; }
    toggleSelect(pk, ev.shiftKey);
  } else if (tool === 'measure') {
    measureClick(pickAt(ev, $('measMode').value === 'min' ? 'part' : 'auto'), ev.shiftKey, ev);
  } else if (tool === 'mark') markClick(ev);
});
cvs.addEventListener('pointercancel', () => { endStroke(); endPaint(); pivot = null; showPivot(null); });
cvs.addEventListener('pointerleave', () => { lastPointer = null; cubeHl.visible = false; setHover(null); clearMeasPrev(); $('hover').textContent = ''; });
// right click (no drag, since right-drag pans) on a part: hide, isolate, transparency, look at the face
cvs.addEventListener('contextmenu', ev => {
  ev.preventDefault();
  if (!rightDownAt || Math.hypot(ev.clientX - rightDownAt.x, ev.clientY - rightDownAt.y) > 5) return;
  const h = faceHit(ev);
  if (!h) return;
  const p = model.parts[h.part], pop = $('pinpop');
  pop.innerHTML = `<div class="row" style="margin:0 0 4px"><b>${esc(p.name)}</b><span class="grow"></span><button class="icon" data-a="x">✕</button></div>
    <div class="row"><label><input type="checkbox" data-a="tr" ${p.transp ? 'checked' : ''}> Transparent</label></div>
    <button class="mi" data-a="hide">Hide <kbd>H</kbd></button>
    <button class="mi" data-a="solo">${isolated ? 'Show the others again' : 'Isolate'} <kbd>I</kbd></button>
    <button class="mi" data-a="look">Look at this face <kbd>N</kbd></button>
    <button class="mi" data-a="focus">Zoom to this part</button>
    ${paramScript ? `<button class="mi" data-a="rel" title="Group the parameters that drive this part or this place at the top of the Params tab">Show related parameters</button>
    <button class="mi" data-a="quick" title="A short request for Claude about this place: few tokens, no screenshot by default">Quick change…</button>` : ''}
    ${model.parts.some(q => !q.visible) ? '<button class="mi" data-a="all">Show all parts <kbd>Shift+H</kbd></button>' : ''}`;
  const vr = view.getBoundingClientRect();
  pop.style.display = 'block';
  pop.style.left = Math.min(vr.width - 260, Math.max(6, ev.clientX - vr.left + 8)) + 'px';
  pop.style.top = Math.min(vr.height - pop.offsetHeight - 6, Math.max(6, ev.clientY - vr.top - 10)) + 'px';
  const close = () => { pop.style.display = 'none'; };
  pop.querySelector('[data-a=tr]').onchange = e => { p.transp = e.target.checked; applyPartLook(p); renderParts(); };
  const acts = {
    x: () => {}, hide: () => hideParts([p]), solo: () => isolate([p]), all: () => setPartsVisible(() => true),
    rel: () => showRelated(h), quick: () => openQuick(h),
    look: () => setView('', true, h.normal), focus: () => fitTo(p.bbox.clone().translate(p.group.position).getBoundingSphere(new THREE.Sphere())),
  };
  pop.querySelectorAll('button[data-a]').forEach(b => b.onclick = () => { acts[b.dataset.a](); close(); });
});
// parts under the cursor or the selected ones, for the H / T / I keys
function targetParts() {
  const sel = [...new Set(selection.map(s => s.part))].map(i => model.parts[i]);
  if (sel.length) return sel;
  const h = lastPointer && faceHit(lastPointer);
  return h ? [model.parts[h.part]] : [];
}
// Shift pressed and released on its own (no click, no other key in between) = reveal; Shift+click keeps adding to the selection
let shiftAlone = false;
addEventListener('pointerdown', () => { shiftAlone = false; }, true);
addEventListener('keyup', e => {
  if (e.key !== 'Shift' || !shiftAlone) return;
  shiftAlone = false;
  if (!/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName)) revealPartUnderCursor();
});
function revealPartUnderCursor() {
  const h = lastPointer && model.parts.length > 1 && faceHit(lastPointer);
  if (!h) return;
  $('pside').classList.remove('hidden');
  revealPart(h.part);
}
/** Find a part in the parts tree: open its groups, scroll to it and flash it. */
function revealPart(i) {
  if ($('partsFilter').value) { $('partsFilter').value = ''; renderParts(); }
  const it = document.querySelector(`#partList .item[data-i="${i}"]`);
  if (!it) return;
  for (let g = it.closest('.pgrp'); g; g = g.parentElement.closest('.pgrp')) { if (!g.classList.contains('open')) { g.classList.add('open'); partGrpClosed.delete(g.dataset.g); } }
  fitPartRows();
  it.scrollIntoView({ block: 'center', inline: 'start', behavior: 'smooth' });
  it.classList.remove('flash'); void it.offsetWidth; it.classList.add('flash');
}
let isolated = null;   // visibility before I was pressed
function isolate(parts) {
  if (isolated) { const prev = isolated; isolated = null; setPartsVisible(q => prev.get(q.stateKey) ?? true); return; }
  if (!parts.length) return;
  isolated = new Map(model.parts.map(q => [q.stateKey, q.visible]));
  setPartsVisible(q => parts.includes(q));
}
function hideParts(parts) {
  if (!parts.length) return;
  for (const q of parts) { q.visible = false; applyPartLook(q); }
  renderParts(); updateSection();
  toast(`Hidden: ${parts.map(q => q.name).join(', ')} · Shift+H shows all`);
}
cvs.addEventListener('dblclick', ev => { if (strokes.length) return; const h = faceHit(ev); if (h) { const s = new THREE.Sphere(h.world, Math.max(model.radius * 0.2, 1)); fitTo(s); } });

// --- toolbar
function closeMenus() { document.querySelectorAll('.menu.open').forEach(m => m.classList.remove('open')); }
for (const [b, m] of [['bViewMenu', 'menuView'], ['bDispMenu', 'menuDisp'], ['bExportMenu', 'menuExport']]) $(b).onclick = () => {
  const open = $(m).classList.contains('open');
  closeMenus();
  if (!open) { $(m).classList.add('open'); if (m === 'menuView') renderSavedViews(); if (m === 'menuExport') loadExportFormats(); }
};
addEventListener('pointerdown', e => { if (!e.target.closest('.dd')) closeMenus(); });
function viewNormalToSelection() {
  const f = selection.find(s => s.type === 'face' && model.parts[s.part].an.faces[s.id].type === 'plane');
  if (!f) return toast('Select a planar face first, or hover a face and press N.', true);
  setView('', true, model.parts[f.part].an.faces[f.id].normal);
}
document.querySelectorAll('#menuView [data-v]').forEach(b => b.onclick = () => {
  closeMenus();
  if (b.dataset.v === 'normal') viewNormalToSelection(); else setView(b.dataset.v);
});

// --- saved views: camera + which parts are shown, kept in this browser per model
const svKey = () => 'cadp.views:' + (model.info?.path || '');
function savedViews() { try { return JSON.parse(localStorage.getItem(svKey()) || '[]'); } catch { return []; } }
function storeViews(v) { try { localStorage.setItem(svKey(), JSON.stringify(v)); } catch { toast('This browser does not allow saving views.', true); } }
function renderSavedViews() {
  const vs = savedViews();
  $('savedViews').innerHTML = vs.length ? vs.map((v, i) => `<div class="row" style="margin:2px 0"><button class="grow" data-i="${i}" data-a="go" style="justify-content:flex-start">${esc(v.name)}</button><button class="icon" data-i="${i}" data-a="rm" title="Delete">✕</button></div>`).join('')
    : '<div class="d muted">None yet. Set up the view and the visible parts, then save.</div>';
  $('savedViews').querySelectorAll('button').forEach(b => b.onclick = () => {
    const all = savedViews(), v = all[+b.dataset.i];
    if (b.dataset.a === 'rm') { all.splice(+b.dataset.i, 1); storeViews(all); renderSavedViews(); return; }
    closeMenus(); restoreView(v);
  });
}
function restoreView(v) {
  setOrtho(!!v.ortho);
  if (v.ortho) { ortho.zoom = v.zoom || 1; ortho.updateProjectionMatrix(); }
  flyTo(new THREE.Vector3(...v.pos), new THREE.Vector3(...v.target), new THREE.Vector3(...v.up));
  if (v.parts) setPartsVisible(q => partState(v.parts, q)?.[0] ?? q.visible);
  for (const q of model.parts) {
    const state = partState(v.parts, q);
    if (state) { q.transp = state[1] < 1; applyPartLook(q); }
  }
  if (v.explode !== undefined) { explode = v.explode; $('explode').value = explode; $('explodeV').textContent = Math.round(explode / 1.5 * 100) + ' %'; applyExplode(); }
  renderParts();
}
$('svSave').onclick = () => {
  const all = savedViews();
  all.push({ name: $('svName').value.trim() || `View ${all.length + 1}`, pos: camera.position.toArray(), target: controls.target.toArray(), up: camera.up.toArray(),
    ortho: camera === ortho, zoom: ortho.zoom, explode, parts: Object.fromEntries(model.parts.map(q => [q.stateKey, [q.visible, partAlpha(q)]])) });
  storeViews(all); $('svName').value = ''; renderSavedViews();
};
$('svName').onkeydown = e => { if (e.key === 'Enter') $('svSave').click(); };
$('bOrtho').onclick = () => setOrtho(camera !== ortho);
/**
 * The view as Claude should see it: the 3D render, the pen drawing, the HTML labels (dimensions, markers, pins)
 * and a numbered badge on every selected feature. The numbers and letters match the lists in the note text.
 */
function composeShot() {
  renderer.render(scene, camera);
  const c = document.createElement('canvas');
  c.width = renderer.domElement.width; c.height = renderer.domElement.height;
  const g = c.getContext('2d');
  g.drawImage(renderer.domElement, 0, 0);
  drawInk(); g.drawImage(ink, 0, 0, c.width, c.height);
  const k = c.width / view.clientWidth;
  const vr = view.getBoundingClientRect();
  g.font = `${12 * k}px Consolas, monospace`; g.textBaseline = 'middle';
  for (const el of labelRenderer.domElement.querySelectorAll('.lbl, .pin')) {
    if (el.style.display === 'none' || !el.offsetParent) continue;
    const r = el.getBoundingClientRect();
    const x = (r.left - vr.left) * k, y = (r.top - vr.top) * k, w = r.width * k, h = r.height * k;
    if (el.classList.contains('pin')) {
      g.fillStyle = getComputedStyle(el).backgroundColor; g.beginPath(); g.arc(x + w / 2, y + h / 2, w / 2, 0, 7); g.fill();
      g.fillStyle = '#111'; g.textAlign = 'center'; g.fillText(el.textContent, x + w / 2, y + h / 2);
    } else {
      const mark = el.classList.contains('mark');
      g.fillStyle = 'rgba(20,22,26,.88)'; g.fillRect(x, y, w, h); g.strokeStyle = mark ? '#e0b050' : '#8fb4ff'; g.lineWidth = 1.5 * k; g.strokeRect(x, y, w, h);
      g.fillStyle = '#fff'; g.textAlign = 'left'; g.fillText(el.textContent, x + 5 * k, y + h / 2);
    }
  }
  // selected features: badge "1", "2"… at the clicked point, as in "Selected features" of the note
  const px = { w: c.width, h: c.height };
  selection.forEach((s, i) => {
    const s2 = toScreen(toWorld(s.part, s.local), px);
    if (s2.z > 1) return;
    const R = 10 * k;
    g.fillStyle = '#d97757'; g.beginPath(); g.arc(s2.x, s2.y, R, 0, 7); g.fill();
    g.lineWidth = 2 * k; g.strokeStyle = '#fff'; g.stroke();
    g.fillStyle = '#fff'; g.textAlign = 'center'; g.font = `700 ${12 * k}px system-ui, sans-serif`; g.fillText(String(i + 1), s2.x, s2.y + 0.5 * k);
  });
  return c;
}
// ---- save project: model, script, exports, history, notes and a viewer copy into one folder (project.py)
// What only this browser keeps (dimensions, saved views, paint, markers) goes along in viewer-state.json and is
// loaded back the first time the saved project is opened.
const STATE_KEYS = ['meas', 'views', 'paint', 'markers'];
// The scene as it is on screen: hidden / transparent parts and their edge mode, explode, joint positions and
// the Display menu (part colours go with the paint). Applied back when a saved project opens.
function sceneState() {
  const parts = {};
  for (const p of model.parts) if (!p.visible || p.transp || p.mode) parts[p.stateKey] = { v: p.visible, t: p.transp, m: p.mode };
  return { parts, explode, joints: { ...motion.values }, display: { ...display, axes: undefined } };
}
let pendingScene = null;   // {scene, camera} from a project's viewer-state.json, applied once its model is built
function applySceneState({ scene, camera: cam }) {
  if (scene?.display) { const { axes: _, ...d } = scene.display; Object.assign(display, d); applyDisplay(); }
  for (const p of model.parts) {
    const s = partState(scene?.parts, p);
    if (s) { p.visible = s.v !== false; p.transp = !!s.t; p.mode = s.m || ''; applyPartLook(p); }
  }
  if (typeof scene?.explode === 'number') { explode = scene.explode; $('explode').value = explode; $('explodeV').textContent = Math.round(explode / 1.5 * 100) + ' %'; applyExplode(); }
  if (scene?.joints) motion.seed = scene.joints;   // loadMotion() puts them on the joints
  if (cam?.position && cam?.target) {
    setOrtho(!!cam.ortho);
    if (cam.ortho && cam.zoom) { ortho.zoom = cam.zoom; ortho.updateProjectionMatrix(); }
    flyTo(new THREE.Vector3(...cam.position), new THREE.Vector3(...cam.target), new THREE.Vector3(...(cam.up || [0, 0, 1])), false);
  }
  renderParts(); updateSection();
}
function openPackAndGo() {
  if (!model.info) return toast('No model is loaded.', true);
  if ($('bProjectAs').disabled) return;
  openPop($('bProjectAs'), `<form style="padding:6px">
    ${model.info.format === 'cad4ai' ? '<label><input name="withStep" type="checkbox"> Also add STEP for other CAD</label>' : ''}
    <div class="row"><button type="submit" class="primary">Choose folder…</button></div>
  </form>`, el => {
    const form = el.querySelector('form');
    form.onsubmit = e => {
      e.preventDefault();
      const withStep = !!form.elements.withStep?.checked;
      closePop();
      saveProject(true, withStep);
    };
    form.querySelector('button').focus();
  });
}
async function saveProject(saveAs, withStep = false) {
  if (!model.info) return toast('No model is loaded.', true);
  if ($('bProject').disabled) return;
  const storage = {};
  for (const k of STATE_KEYS) { try { const v = localStorage.getItem(`cadp.${k}:${model.info.path}`); if (v) storage[k] = JSON.parse(v); } catch { /* skip */ } }
  const state = {
    id: String(Date.now()), storage, params: { pins: [...paramPins], orig: paramOrig },
    // the dashboard shows no scene: the saved one stays (project.py write_data)
    ...DASH ? {} : { scene: sceneState(), camera: { position: arr(camera.position), target: arr(controls.target), up: arr(camera.up), ortho: camera === ortho, zoom: ortho.zoom } },
  };
  $('bProject').disabled = $('bProjectAs').disabled = true;
  const shown = paramPreview;   // a preview on screen is what gets saved
  if (shown) { paramBusy = true; updateParamButtons(); renderParamsState('Saving…'); }
  toast(saveAs ? 'Choose a folder for the project (the dialog may open behind this window)…'
    : 'Saving…');
  try {
    if (shown) await checkLatest();   // the preview is on screen before it is saved
    const r = await api('/api/project/save', { state, as: saveAs, with_step: withStep });
    // this browser already shows what was saved: do not apply it again on the next reload
    if (!r.cancelled && r.mode !== 'current') try { localStorage.setItem('cadp.seeded:' + model.info.path, state.id); } catch { /* ignore */ }
    if (r.cancelled) toast('Saving the project was cancelled.');
    else if (r.changes) {   // saved in place: the geometry on screen stays, no reload
      const info = await api('/api/latest');
      if (model.info && info.path === model.info.path) { model.info = info; $('src').textContent = model.source; }
      const failed = r.failed?.length ? `. Not written (open in another program?): ${r.failed.join(', ')}` : '';
      renderParamsState(`Saved: ${r.changes.join(', ')}${failed}`, !!failed);
      toast(`Saved: ${r.changes.join(', ')}${r.mode === 'updated' ? ` · project updated` : ''}${failed}`, !!failed);
      loadVersions(); afterRebuildChecks();
    } else if (r.mode === 'current') {
      toast('Saved. Pack and Go… collects the model, dimensions, views and paint in a project folder.');
    } else {
      const warn = (r.log || []).some(l => l.startsWith('WARNING'));
      toast(`Project ${r.mode === 'updated' ? 'updated' : 'saved'}: ${r.path} · ${(r.log || []).join(' · ')}`, warn);
    }
  } catch (e) { toast('Saving the project failed: ' + e.message, true); }
  finally {
    $('bProject').disabled = $('bProjectAs').disabled = false;
    if (shown) {
      // values typed but not previewed yet stay in their fields
      const typed = Object.entries(paramEdits).filter(([k, v]) => v !== shown[k]);
      paramBusy = false;
      await loadParams();
      for (const [k, v] of typed) if (params.find(p => p.name === k)?.value !== v) paramEdits[k] = v;
      renderParams();
    }
  }
}
async function openFile() {
  $('bOpen').disabled = true;
  toast('Choose a model (.cad4ai: open its folder and pick any file in it; the dialog may open behind this window)…');
  try {
    const r = await api('/api/open/dialog', {});
    toast(r.cancelled ? 'Opening was cancelled.' : 'Opening ' + r.path.split(/[\\/]/).pop());
  } catch (e) { toast('Could not open the file: ' + e.message, true); }
  finally { $('bOpen').disabled = false; }
}
// A saved project carries what the viewer keeps for its model. Each save has an id: a save this browser
// has not seen yet (first open, or saved on another PC) replaces what this browser kept for the model;
// what it already saw is left alone, so later work here is not undone on reload.
async function seedProjectState(info) {
  const flag = 'cadp.seeded:' + info.path;
  let seen = null;
  try { seen = localStorage.getItem(flag); } catch { return; }
  let st = {};
  try { st = await api('/api/project-state'); } catch { return; }
  if (!st.storage && !st.scene) return;   // not a saved project
  const id = st.id || st.saved || '1';
  if (seen === id || (seen && !st.id)) return;   // seen already (older projects without an id: once)
  const replace = !!st.id;
  const put = (key, v) => {
    try {
      if (v === undefined || v === null) { if (replace) localStorage.removeItem(key); }
      else if (replace || !localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify(v));
    } catch { /* per-viewer convenience */ }
  };
  for (const k of STATE_KEYS) put(`cadp.${k}:${info.path}`, st.storage?.[k]);
  if (info.script && st.params) {
    put(`cadp.paramPins:${info.script}`, st.params.pins);
    put(`cadp.paramOrig:${info.script}`, st.params.orig);
  }
  pendingScene = { scene: st.scene, camera: st.camera };
  try { localStorage.setItem(flag, id); } catch { /* ignore */ }
  // scripts use the plugin's helpers (~/.CAD4Ai/lib): another version may build the model a little differently
  if (st.plugin && st.runningPlugin && st.plugin !== st.runningPlugin)
    setTimeout(() => toast(`This project was saved with CAD4Ai ${st.plugin}, this is ${st.runningPlugin}. A rebuild may differ slightly.`), 1500);
}
async function saveShot() {
  const c = composeShot();
  const r = await api('/api/screenshot', { image: c.toDataURL('image/png') });
  toast('Screenshot saved: ' + r.path.split(/[\\/]/).pop());
  return r.path;
}
/** Reload (R key): geometry again from disk, clip planes fitted to where the camera is now (a long zoom
 *  session leaves a tiny near plane and a huge far plane, the depth buffer runs out and faces flicker
 *  black), shadow map and AO buffers rebuilt. Camera, visibility and colours stay. */
async function reloadModel() {
  if (!model.info) return;
  try {
    const info = await api('/api/latest').catch(() => model.info);
    await loadModel(info.path ? info : model.info, true);
    const s = visibleSphere(), d = camera.position.distanceTo(s.center);
    persp.near = Math.max(1e-5, Math.max(d - s.radius, d / 50) / 1000);
    persp.far = d + s.radius * 4; persp.updateProjectionMatrix();
    fitNear = Math.max(persp.near, s.radius * 2.5 / 1000);
    if (camera === ortho) updateOrthoFrustum();
    const od = ortho.position.distanceTo(s.center) + s.radius * 4;   // ±1e6 by default: depth steps of ~0.1 mm
    ortho.near = -od; ortho.far = od; ortho.updateProjectionMatrix();
    if (sunLight.shadow.map) { sunLight.shadow.map.dispose(); sunLight.shadow.map = null; }
    composer?.dispose(); gtao?.dispose(); composer = null;
    renderer.setSize(view.clientWidth, view.clientHeight, false);
    toast('Model reloaded');
  } catch (e) { toast('Could not reload the model: ' + e.message, true); }
}
$('bOpen').onclick = openFile;
$('bProject').onclick = () => saveProject(false);
$('bProjectAs').onclick = openPackAndGo;
addEventListener('keydown', e => {
  if (!(e.ctrlKey || e.metaKey) || e.code !== 'KeyS') return;
  e.preventDefault();   // not the browser's "save page"
  if (e.shiftKey) openPackAndGo(); else saveProject(false);
});
$('bShot').onclick = () => saveShot().catch(e => toast('Could not save the screenshot: ' + e.message, true));
$('bFit').onclick = () => setView('', true, camera.position.clone().sub(controls.target).normalize().toArray());
const DISP = [['dEdges', 'edges'], ['dWire', 'wire'], ['dGrid', 'grid'], ['dAxes', 'axes'], ['dShadow', 'shadow'], ['dAO', 'ao'], ['dCube', 'cube'], ['dTriad', 'triad'], ['dPivot', 'pivot']];
function applyDisplay() {
  invalidate();
  renderer.shadowMap.enabled = display.shadow; sunLight.castShadow = display.shadow; sunLight.intensity = display.shadow ? 1.7 : 0;
  camLight.intensity = camLight2.intensity = display.shadow ? 0.6 : 1.5;   // the sun takes over so its shadows read
  ground.visible = display.shadow; ground.material.needsUpdate = true;
  for (const p of model.parts) applyPartLook(p);
  grid.visible = display.grid; axes.visible = display.axes;
  for (const [id, k] of DISP) $(id).checked = display[k];
  document.querySelectorAll('#lookSeg button').forEach(b => b.classList.toggle('on', b.dataset.l === display.look));
  try { localStorage.setItem('cadp.display', JSON.stringify({ ...display, axes: undefined, v: 2 }));  /* axes always start hidden */ } catch { /* per-viewer convenience only */ }
}
for (const [id, k] of DISP) $(id).onchange = e => { display[k] = e.target.checked; applyDisplay(); };
document.querySelectorAll('#lookSeg button').forEach(b => b.onclick = () => { display.look = b.dataset.l; applyDisplay(); });
$('bUndo').onclick = undoStroke;
$('bClear').onclick = () => { clearStrokes(); clearSelection(); };
$('bNote').onclick = () => openNote();

// active version at the right end of the toolbar; a warning colour when a newer install waits for a restart
api('/api/system').then(s => {
  if (!s.running_version) return;
  const b = $('bVersion'), stale = s.installed_version && s.installed_version !== s.running_version;
  b.textContent = 'v' + s.running_version + (stale ? ' ⚠' : '');
  b.classList.toggle('stale', !!stale);
  if (stale) b.title = `Running ${s.running_version}, installed ${s.installed_version} · restart the viewer · opens System`;
}).catch(() => { $('bVersion').textContent = '?'; });
$('bVersion').onclick = () => showWin('system');
$('bSide').onclick = () => { $('side').classList.toggle('hidden'); };
$('bParts').onclick = () => { $('pside').classList.toggle('hidden'); };
if (innerWidth < 640) $('side').classList.add('hidden');
// Right panel: a thin rail of icons; clicking an icon opens its details, clicking the open one closes them.
$('side').classList.add('rail');
document.querySelectorAll('#tabs button').forEach(b => {
  if (!b.title) b.title = b.textContent.replace(/\s+\d+\s*$/, '').trim();
  b.onclick = () => {
    const was = b.classList.contains('on') && !$('side').classList.contains('rail');
    document.querySelectorAll('#tabs button').forEach(x => x.classList.toggle('on', x === b));
    document.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.id === 'tab-' + b.dataset.tab));
    $('side').classList.toggle('rail', was);
  };
});
function openTab(name, expand = true) {
  const b = document.querySelector(`#tabs button[data-tab="${name}"]`);
  if (!b) return;
  document.querySelectorAll('#tabs button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.id === 'tab-' + name));
  if (expand) $('side').classList.remove('hidden', 'rail');
}
// zero counters do not show a badge on the rail
new MutationObserver(() => document.querySelectorAll('#tabs .n').forEach(n => n.toggleAttribute('data-zero', n.textContent.trim() === '0'))).observe($('tabs'), { subtree: true, childList: true, characterData: true });
document.querySelectorAll('#tabs .n').forEach(n => n.toggleAttribute('data-zero', n.textContent.trim() === '0'));

// --- selection
$('selClear').onclick = clearSelection;
$('selFocus').onclick = () => { if (!selection.length) return; const sp = selection.map(pickSphere).reduce((a, b) => a.union(b)); fitTo(sp); };
$('selSection').onclick = () => {
  const s = selection.find(x => x.type === 'face' && model.parts[x.part].an.faces[x.id].type === 'plane');
  if (!s) return;
  const f = model.parts[s.part].an.faces[s.id];
  section.mode = 'face'; section.n.copy(dirToWorld(s.part, f.normal));
  section.d = section.n.dot(toWorld(s.part, f.centroid));
  syncSecMode();
  setSectionOn(true); openTab('sect');
};

// --- parts
$('explode').oninput = e => { explode = +e.target.value; $('explodeV').textContent = Math.round(explode / 1.5 * 100) + ' %'; applyExplode(); };
$('partsFilter').oninput = renderParts;
document.querySelectorAll('#partsGroup button').forEach(b => b.onclick = () => {
  partGroupMode = b.dataset.m; try { localStorage.setItem('cadp.partsGroup', partGroupMode); } catch { /* per-viewer convenience */ }
  renderParts();
});
$('partsExpand').onclick = () => { for (const p of model.parts) partOpen.add(p.name); renderParts(); };
$('partsCollapse').onclick = () => { partOpen.clear(); renderParts(); };
$('partsShowAll').onclick = () => { isolated = null; setPartsVisible(() => true); };
$('partsReset').onclick = () => { for (const p of model.parts) { p.color.copy(p.defaultColor); p.paint.clear(); p.paintRev++; p.transp = false; applyPartLook(p); } paintUndo = []; storePaint(); renderParts(); };
$('partsAlpha').oninput = e => { display.alpha = 1 - e.target.value / 100; $('partsAlphaV').textContent = `${e.target.value} %`; for (const p of model.parts) applyPartLook(p); };

// --- measurement
$('measShow').onchange = e => { measGroup.visible = e.target.checked; };
$('measComp').onchange = () => { measDirty = true; };
$('measClear').onclick = clearMeasurements;

// --- section
$('secOn').onchange = e => setSectionOn(e.target.checked);
document.querySelectorAll('#secAxis button').forEach(b => b.onclick = () => {
  if (b.dataset.a === 'face') {
    const s = selection.find(x => x.type === 'face' && model.parts[x.part].an.faces[x.id].type === 'plane');
    if (!s) { toast('Select a planar face first (Select tool).', true); return; }
    const f = model.parts[s.part].an.faces[s.id];
    section.n.copy(dirToWorld(s.part, f.normal)); section.d = section.n.dot(toWorld(s.part, f.centroid));
  }
  section.mode = b.dataset.a;
  syncSecMode();
  if (section.mode === 'box') { if (section.box.isEmpty() || !section.box.intersectsBox(model.bbox ?? section.box)) section.box.copy(visibleBox()).expandByScalar(model.radius * 0.01); renderSecBox(); }
  else if (section.mode !== 'face') { const [lo, hi] = sectionRange(sectionNormal()); section.d = (lo + hi) / 2; }
  if (!section.on) setSectionOn(true); else updateSection();
});
function syncSecMode() {
  document.querySelectorAll('#secAxis button').forEach(x => x.classList.toggle('on', x.dataset.a === section.mode));
  $('secCustom').style.display = section.mode === 'custom' ? 'block' : 'none';
  $('secPlaneCtl').style.display = section.mode === 'box' ? 'none' : '';
  $('secBoxCtl').style.display = section.mode === 'box' ? '' : 'none';
}
$('secKeep').onclick = () => {
  if (!section.on) return toast('Turn the section on first.', true);
  section.extra.push({ plane: section.plane.clone(), on: true });
  renderSecExtra(); updateSection();
  toast('Plane kept · move the cut to add another');
};
$('secBoxFit').onclick = () => fitSecBox(visibleBox());
$('secBoxSel').onclick = () => {
  if (!selection.length) return toast('Select something first (S).', true);
  const box = new THREE.Box3();
  for (const s of selection) { const sp = pickSphere(s); box.union(new THREE.Box3().setFromCenterAndSize(sp.center, new THREE.Vector3().setScalar(sp.radius * 2))); }
  fitSecBox(box);
};
$('secFlip').onclick = () => { section.flip = !section.flip; $('secFlip').classList.toggle('on', section.flip); updateSection(); };
$('secAz').oninput = e => { section.az = +e.target.value; $('secAzV').textContent = section.az + '°'; updateSection(); };
$('secEl').oninput = e => { section.el = +e.target.value; $('secElV').textContent = section.el + '°'; updateSection(); };
$('secOff').oninput = e => { const [lo, hi] = sectionRange(sectionNormal()); section.d = lo + (+e.target.value) * (hi - lo); if (!section.on) setSectionOn(true); else updateSection(); };
$('secOffN').onchange = e => { section.d = +e.target.value; if (!section.on) setSectionOn(true); else updateSection(); };
$('secMinus').onclick = () => { section.d -= +$('secStep').value; updateSection(); };
$('secPlus').onclick = () => { section.d += +$('secStep').value; updateSection(); };
for (const id of ['secPlane', 'secOutline', 'secCap']) $(id).onchange = () => updateSection();
$('secCapColor').oninput = e => { for (const p of model.parts) p.cap.material.color.set(e.target.value); };

// --- versions
$('ghostOff').onclick = clearGhost;
$('ghostOp').oninput = e => { if (ghost.mesh) ghost.mesh.material.opacity = +e.target.value; };
$('diffOn').onchange = computeDiff;
$('diffTol').onchange = computeDiff;

// --- notes
document.querySelectorAll('#noteFilter button').forEach(b => b.onclick = () => {
  noteFilter = b.dataset.f;
  document.querySelectorAll('#noteFilter button').forEach(x => x.classList.toggle('on', x === b));
  renderNotes(); renderPins();
});
$('pinsOn').onchange = renderPins;

// --- parameters
$('paramSearch').oninput = () => renderParams();
document.querySelectorAll('#paramFilter button').forEach(b => b.onclick = () => { paramFilter = b.dataset.f; renderParams(); });
$('paramApply').onclick = applyParams;
$('paramRevert').onclick = discardParams;
$('paramSave').onclick = () => saveProject(false);

// --- modal
$('mCancel').onclick = closeNote;
$('mSend').onclick = sendNote;
$('modal').addEventListener('pointerdown', e => { if (e.target === $('modal')) closeNote(); });

// --- keyboard
addEventListener('keydown', e => {
  if ($('modal').classList.contains('open')) {
    if (e.key === 'Escape') closeNote();
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) sendNote();
    return;
  }
  if ($('help').classList.contains('open')) { if (e.key === 'Escape' || e.key === '?') $('help').classList.remove('open'); return; }
  if (/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName)) return;
  const k = e.key.toLowerCase();
  if (DASH && !['escape', 'enter', '[', ']', 'r'].includes(k)) return;   // the other keys are for the 3D view
  // Shift alone over a part: find it in the parts tree (Shift+click still adds to the selection)
  if (e.key === 'Shift') { if (!e.repeat) shiftAlone = !e.ctrlKey && !e.altKey && !e.metaKey; return; }
  shiftAlone = false;
  if (e.ctrlKey || e.metaKey || e.altKey) { if (k === 'z' && !e.altKey) { if (tool === 'paint') undoPaint(); else undoStroke(); e.preventDefault(); } return; }
  if (k === 'escape') { closeMenus(); if (measPicks.length) setTool('measure'); else if (markDraft || markSel >= 0) { markDraft = null; markSel = -1; markEdit = false; drawMarkers(); hint(); } else { clearSelection(); $('pinpop').style.display = 'none'; clearNoteOverlay(); activePin = null; renderPins(); } }
  else if (k === 'h' && e.shiftKey) { isolated = null; setPartsVisible(() => true); }
  else if (k === 'h') hideParts(targetParts());
  else if (k === 't') { const ps = targetParts(); const next = !ps[0]?.transp; for (const q of ps) { q.transp = next; applyPartLook(q); } renderParts(); }
  else if (k === 'i') isolate(targetParts());
  else if (k === 'n') { const h = lastPointer && faceHit(lastPointer); if (h) setView('', true, h.normal); else viewNormalToSelection(); }
  else if (e.key === '?') $('help').classList.add('open');
  else if (e.key === '[' || e.key === ']') stepVariant(e.key === ']' ? 1 : -1);
  else if (k === 's') setTool('select');
  else if (k === 'd') setTool('pen');
  else if (k === 'm') setTool('measure');
  else if (k === 'k') setTool('mark');
  else if (k === 'b') setTool('paint');
  else if ((k === 'delete' || k === 'backspace') && markSel >= 0) deleteMarker(markSel);
  else if ((k === 'delete' || k === 'backspace') && measSel !== null) removeMeasurement(measSel);
  else if (k === 'f') $('bFit').click();
  else if (k === 'r') reloadModel();
  else if (k === 'p') setOrtho(camera !== ortho);
  else if (k === 'x') setSectionOn(!section.on);
  else if (k === 'enter' && markDraft?.type === 'area') finishMarkDraft();
  else if (k === 'enter') openNote();
  else if (k === '1') setView('iso'); else if (k === '2') setView('front'); else if (k === '3') setView('top'); else if (k === '4') setView('right');
  else return;
  e.preventDefault();
});
