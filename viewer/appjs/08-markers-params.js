// CAD4Ai viewer part 08-markers-params: markers, paint, parameters.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ================================================================ markers
// Point / line / area markers with a note each, sent together as one batch. Points are home-pose model coordinates
// (part-local, like picks) and labels are CSS2DObjects, so the label renderer re-projects them every frame.
// Area = a few clicks on the model (closed by clicking the first point or Enter), not the pen: it stays 3D and draggable.
const markGroup = new THREE.Group(); scene.add(markGroup);
let markers = [];        // {type: point|line|area, pts: [{part: name, local, normal}], note}
let markDraft = null;    // the line / area being clicked
let markSel = -1, markEdit = false, markText = '';
const MARK_NEED = { point: 1, line: 2 };
const markKey = () => 'cadp.markers:' + (model.info?.path || '');
function storeMarkers() { try { localStorage.setItem(markKey(), JSON.stringify(markers)); } catch { /* storage blocked: markers last until reload */ } }
function loadMarkers() {
  try { markers = JSON.parse(localStorage.getItem(markKey()) || '[]'); } catch { markers = []; }
  markDraft = null; markSel = -1; markEdit = false; drawMarkers();
}
function markWorld(pt) {
  const i = model.parts.findIndex(p => p.name === pt.part);
  return i >= 0 ? toWorld(i, pt.local) : new THREE.Vector3(...pt.local);
}
function markPick(ev) {
  const pk = pickAt(ev, 'auto');
  if (!pk) return null;
  // what lies under the click, in words ("Face #5: cylindrical face (hole) Ø5.5 mm…"): Claude reads it next to the screenshot
  const inf = entityInfo(pk);
  return { part: model.parts[pk.part].name, local: pk.local.map(r2), normal: (pk.normal || faceHit(ev)?.normal || [0, 0, 0]).map(r2), feature: `${inf.title}: ${inf.desc}` };
}
function markClick(ev) {
  const type = $('markType').value;
  if (markDraft?.type !== type) markDraft = { type, pts: [], note: '' };
  const first = markDraft.pts[0];
  if (type === 'area' && markDraft.pts.length >= 3) {
    const s = toScreen(markWorld(first), eventPx(ev)), px = eventPx(ev);
    if (Math.hypot(s.x - px.x, s.y - px.y) < 10) return finishMarkDraft();
  }
  const pt = markPick(ev);
  if (!pt) return toast('Click on the model.', true);
  markDraft.pts.push(pt);
  if (markDraft.pts.length === MARK_NEED[type]) return finishMarkDraft();
  drawMarkers(); hint();
}
function finishMarkDraft() {
  if (!markDraft) return;
  if (markDraft.type === 'area' && markDraft.pts.length < 3) return toast('An area needs at least 3 points.', true);
  markers.push(markDraft); markDraft = null; storeMarkers();
  openMarker(markers.length - 1);
}
function openMarker(i) { markSel = i; markEdit = true; markText = markers[i].note; drawMarkers(); hint(); }
function closeMarker(save) {
  if (save && markers[markSel]) { markers[markSel].note = markText.trim(); storeMarkers(); }
  markEdit = false; drawMarkers();
}
function deleteMarker(i) {
  markers.splice(i, 1); markSel = -1; markEdit = false; storeMarkers(); drawMarkers(); hint();
}
function markDrag(ev, i, k, el) {
  ev.stopPropagation(); ev.preventDefault();
  if (motion.def && !motionAtHome()) motionHome();   // anchors are home-pose coordinates
  const o = el.__obj, x0 = ev.clientX, y0 = ev.clientY;
  let moved = false;
  const move = e => {
    if (!moved && Math.hypot(e.clientX - x0, e.clientY - y0) < 4) return;
    moved = true;
    const pt = markPick(e);
    if (pt) o.position.copy(markWorld(pt));   // preview only; the anchor changes on drop
  };
  const up = e => {
    removeEventListener('pointermove', move); removeEventListener('pointerup', up);
    if (!moved) return k === 0 && !(markEdit && markSel === i) ? openMarker(i) : undefined;
    const pt = markPick(e);
    if (pt && markers[i]) { markers[i].pts[k] = pt; storeMarkers(); } else toast('Not over the model: the marker stays where it was.', true);
    drawMarkers();
  };
  addEventListener('pointermove', move); addEventListener('pointerup', up);
}
function drawMarkers() {
  for (const o of [...markGroup.children]) { o.element?.remove(); dropObj(o); }
  const btn = $('bMarkSend');
  btn.style.display = markers.length ? '' : 'none'; btn.textContent = `Send markers (${markers.length})`;
  if (!model.parts.length) return;
  [...markers, ...(markDraft ? [markDraft] : [])].forEach((m, i) => {
    const draft = m === markDraft, sel = i === markSel;
    const w = m.pts.map(markWorld);
    if (!w.length) return;
    const color = sel ? C_SEL : 0xe0b050;
    if (w.length > 1) {
      const loop = m.type === 'area' && !draft ? [...w, w[0]] : w;
      const g = new LineGeometry(); g.setPositions(loop.flatMap(v => v.toArray()));
      const l = new Line2(g, lineMat({ color, linewidth: 2.5, depthTest: false })); l.renderOrder = 13; markGroup.add(l);
    }
    const pg = new THREE.BufferGeometry(); pg.setAttribute('position', new THREE.Float32BufferAttribute(w.flatMap(v => v.toArray()), 3));
    const pts = new THREE.Points(pg, new THREE.PointsMaterial({ color, size: 8, sizeAttenuation: false, depthTest: false }));
    pts.renderOrder = 13; markGroup.add(pts);
    if (draft) return;
    w.forEach((v, k) => {
      const div = document.createElement('div');
      if (k === 0) {
        div.className = `lbl mark${sel ? ' sel' : ''}`;
        div.innerHTML = sel && markEdit
          ? `<b>${markerLabel(i)}</b> <input type="text" placeholder="Note for this marker" value="${esc(markText)}"><button class="mx" title="Delete the marker">×</button>`
          : `<b>${markerLabel(i)}</b>${m.note ? ' ' + esc(m.note) : ''}`;
        div.title = `${m.type} marker ${markerLabel(i)} · click = edit, drag = move${sel ? ', Delete = remove' : ''}`;
      } else { div.className = 'mh'; div.title = `${markerLabel(i)}, point ${k + 1}: drag to move`; }
      const o = new CSS2DObject(div); o.position.copy(v); if (k === 0) o.center.set(0, 1);
      div.__obj = o;
      div.addEventListener('pointerdown', e => { if (e.target.closest('input, .mx')) { e.stopPropagation(); return; } markDrag(e, i, k, div); });
      markGroup.add(o);
      const inp = div.querySelector('input');
      if (!inp) return;
      inp.oninput = () => { markText = inp.value; };
      inp.onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') closeMarker(true); else if (e.key === 'Escape') closeMarker(false); };
      div.querySelector('.mx').onclick = () => deleteMarker(i);
      setTimeout(() => { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); }, 0);
    });
  });
}

// ================================================================= paint
// Paint tool (B): click or drag over faces (or whole parts) to colour them; Alt+click picks a colour from the model.
// Painted faces sit on top of the part and STEP colours (resetVertexColors), are kept per model in this browser
// and go to Claude with a note, so colours can mark places ("the red faces get a 1 mm chamfer").
let paintColor = '#e0533d', painting = false, paintStroke = [], paintUndo = [];
const paintKey = () => 'cadp.paint:' + (model.info?.path || '');
function storePaint() {
  if (DASH) return;
  const out = {};
  for (const p of model.parts) {
    const e = {};
    if (!ownColor(p)) e.color = '#' + p.color.getHexString();
    if (p.paint.size) e.faces = Object.fromEntries(p.paint);
    if (Object.keys(e).length) out[p.stateKey] = e;
  }
  try { localStorage.setItem(paintKey(), JSON.stringify(out)); } catch { /* per-viewer convenience */ }
}
function restorePaint() {
  if (DASH) return;
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(paintKey()) || '{}'); } catch { /* none */ }
  for (const p of model.parts) {
    const e = partState(saved, p);
    if (!e) continue;
    if (e.color) p.color.set(e.color);
    if (e.faces) p.paint = new Map(Object.entries(e.faces).filter(([f]) => +f < p.an.faces.length).map(([f, c]) => [+f, c]));
    p.paintRev++; applyPartLook(p);
  }
  paintUndo = [];
}
function setPaintColor(hex) {
  paintColor = hex.toLowerCase();
  $('paintColor').value = paintColor;
  document.querySelectorAll('#paintSw .psw').forEach(b => b.classList.toggle('on', b.dataset.c === paintColor));
}
function paintAt(ev) {
  const h = faceHit(ev);
  if (!h || (h.cut && $('paintMode').value !== 'part')) return;
  const p = model.parts[h.part];
  if ($('paintMode').value === 'part') {
    if ('#' + p.color.getHexString() === paintColor) return;
    paintStroke.push({ part: p.index, face: null, prev: p.color.clone() });
    p.color.set(paintColor); applyPartLook(p);
  } else {
    if (p.paint.get(h.faceId) === paintColor) return;
    paintStroke.push({ part: p.index, face: h.faceId, prev: p.paint.get(h.faceId) ?? null });
    p.paint.set(h.faceId, paintColor); p.paintRev++; applyPartLook(p);
  }
}
function endPaint() {
  if (!painting) return;
  painting = false;
  if (paintStroke.length) { paintUndo.push(paintStroke); storePaint(); if (paintStroke.some(x => x.face === null)) renderParts(); }
  paintStroke = [];
}
function undoPaint() {
  const st = paintUndo.pop();
  if (!st) return toast('Nothing to undo.');
  for (const x of [...st].reverse()) {
    const p = model.parts[x.part];
    if (x.face === null) p.color.copy(x.prev);
    else { if (x.prev) p.paint.set(x.face, x.prev); else p.paint.delete(x.face); p.paintRev++; }
    applyPartLook(p);
  }
  storePaint(); renderParts();
}
function pickPaintColor(ev) {
  const h = faceHit(ev);
  if (!h) return;
  const p = model.parts[h.part];
  const hex = p.paint.get(h.faceId) ?? (p.vtint
    ? '#' + new THREE.Color().fromArray(p.geo.attributes.color.array, h.vertex * 3).getHexString()
    : '#' + p.color.getHexString());
  setPaintColor(hex); toast(`Colour ${hex} picked`);
}
function clearPaint() {
  for (const p of model.parts) { p.paint.clear(); p.paintRev++; p.color.copy(p.defaultColor); applyPartLook(p); }
  paintUndo = []; storePaint(); renderParts();
}
// colour names for the note, so "the purple face" in the request finds #7c5cd6 (the nearest named colour for custom ones)
const COLOR_NAMES = { '#d9d4cc': 'light grey', '#9a9a9a': 'grey', '#3d3d3d': 'dark grey', '#e0533d': 'red', '#f0a23b': 'orange', '#f2d64b': 'yellow', '#7bc043': 'green', '#2fa39a': 'teal', '#3b82f6': 'blue', '#7c5cd6': 'purple', '#d6469f': 'pink', '#b08968': 'brown', '#ffffff': 'white', '#000000': 'black', '#4682b4': 'steel blue' };
function colorName(hex) {
  const c = new THREE.Color(hex);
  let best = '', bd = Infinity;
  for (const [h, n] of Object.entries(COLOR_NAMES)) { const k = new THREE.Color(h), d = (k.r - c.r) ** 2 + (k.g - c.g) ** 2 + (k.b - c.b) ** 2; if (d < bd) { bd = d; best = n; } }
  return best;
}
/** Painted faces and repainted parts, for the note to Claude. */
function paintData() {
  const out = [];
  for (const p of model.parts) {
    if (!ownColor(p)) out.push({ part: p.name, face: null, color: '#' + p.color.getHexString(), name: colorName('#' + p.color.getHexString()), description: 'whole part' });
    for (const [f, c] of p.paint) {
      const fa = p.an.faces[f];
      if (fa) out.push({ part: p.name, face: f, color: c, name: colorName(c), description: describeFace(fa), centroid: fa.centroid.map(r2) });
    }
  }
  return out;
}
$('paintSw').innerHTML = SWATCHES.map(c => `<button class="psw" data-c="${c}" style="background:${c}" title="${c}"></button>`).join('');
document.querySelectorAll('#paintSw .psw').forEach(b => b.onclick = () => { setPaintColor(b.dataset.c); setTool('paint'); });
$('paintColor').oninput = e => setPaintColor(e.target.value);
$('paintMode').onchange = () => setTool('paint');
$('paintClear').onclick = () => { if (confirm('Remove all paint and part colours of this model?')) clearPaint(); };
$('tPaint').onclick = () => setTool('paint');
setPaintColor(paintColor);

// ============================================================= parameters
let params = [], paramEdits = {}, paramBusy = false, liveT = null, paramScript = '', paramT = null;
let paramFilter = 'all';
const REL_G = '@@related';
let relState = null;   // {label, list: [{name, score, why}]} from the context menu
const relWhy = p => { const r = relState?.list.find(x => x.name === p.name); return r ? `<span class="why">◎ ${esc(r.why)}</span>` : ''; };
const paramGrpClosed = new Set();
// per script, in this browser: the values first seen (to reset to) and the pinned parameters
const pKey = k => `cadp.param${k}:${paramScript}`;
const pLoad = (k, d) => { try { return JSON.parse(localStorage.getItem(pKey(k)) || 'null') ?? d; } catch { return d; } };
const pSave = (k, v) => { try { localStorage.setItem(pKey(k), JSON.stringify(v)); } catch { /* per-viewer convenience */ } };
let paramOrig = {}, paramPins = new Set();
let paramPreview = null;   // values of the preview on screen (not saved), or null
async function loadParams() {
  let res;
  try { res = await api('/api/params'); } catch { res = { params: [] }; }
  if (res.script !== paramScript) relState = null;
  paramPreview = res.preview || null;
  params = res.params || []; paramEdits = { ...(paramPreview || {}) };
  paramScript = res.script || '';
  talkBar();
  paramOrig = pLoad('Orig', {}); paramPins = new Set(pLoad('Pins', []));
  let added = false;
  for (const p of params) if (!(p.name in paramOrig)) { paramOrig[p.name] = p.value; added = true; }
  if (added) pSave('Orig', paramOrig);
  $('paramHead').innerHTML = res.script
    ? `Script: <span class="mono">${esc(res.script.split(/[\\/]/).pop())}</span> · ${params.length} parameter${params.length === 1 ? '' : 's'}${res.error ? `<div style="color:var(--bad)">${esc(res.error)}</div>` : ''}`
    : 'No parametric script found for this model (a .py file in the same folder that mentions the model file name).';
  $('paramTools').style.display = params.length > 3 ? '' : 'none';
  renderParams(); renderSweep();
}
function paramStep(p) {
  if (p.type === 'int') return 1;
  const v = Math.abs(p.value);
  return v >= 100 ? 1 : v >= 10 ? 0.1 : v >= 1 ? 0.05 : 0.01;
}
const paramCur = p => (p.name in paramEdits ? paramEdits[p.name] : p.value);
const paramChanged = p => paramCur(p) !== (paramOrig[p.name] ?? p.value) || (p.name in paramEdits && paramEdits[p.name] !== p.value);
function paramHtml(p) {
  const v = paramCur(p), pending = p.name in paramEdits && paramEdits[p.name] !== p.value;
  const orig = paramOrig[p.name], off = orig !== undefined && v !== orig;
  const tools = `<span class="ptools"><button class="pico ${paramPins.has(p.name) ? 'act' : ''}" data-pin="${p.name}" title="${paramPins.has(p.name) ? 'Unpin' : 'Pin to the top'}">${paramPins.has(p.name) ? '★' : '☆'}</button>${off ? `<button class="pico" data-reset="${p.name}" title="Back to the original value ${esc(String(orig))}">↺</button>` : ''}</span>`;
  const cls = `param ${pending ? 'changed' : ''} ${off ? 'off' : ''}`;
  if (p.type === 'bool') return `<div class="${cls}" data-p="${p.name}"><span class="nm">${esc(p.name)}${tools}</span><input type="checkbox" data-n="${p.name}" ${v ? 'checked' : ''}><span class="cm">${esc(p.comment)}</span>${relWhy(p)}</div>`;
  const step = paramStep(p);
  let min, max;
  if (p.min !== undefined) { min = p.min; max = p.max; }
  else {
    const span = Math.max(Math.abs(p.value) * 2, step * 20);
    min = p.value >= 0 ? 0 : p.value - span / 2; max = p.value >= 0 ? Math.max(span, p.value * 2) : p.value + span / 2;
  }
  const out = p.min !== undefined && (v < p.min || v > p.max);
  return `<div class="${cls}" data-p="${p.name}"><span class="nm">${esc(p.name)}${tools}</span>
      <span><input type="number" data-n="${p.name}" value="${v}" step="${step}" ${p.min !== undefined ? `min="${p.min}" max="${p.max}"` : ''} ${out ? 'class="bad"' : ''}> <span class="muted">${esc(p.unit)}</span></span>
      <input type="range" data-r="${p.name}" min="${min}" max="${max}" step="${step}" value="${v}">
      <span class="cm">${esc(p.comment)}</span>${relWhy(p)}</div>`;
}
function renderParams() {
  const el = $('paramList');
  const q = $('paramSearch').value.trim().toLowerCase();
  document.querySelectorAll('#paramFilter button').forEach(b => b.classList.toggle('on', b.dataset.f === paramFilter));
  const shown = params.filter(p => (!q || [p.name, p.comment, p.group, p.unit].some(x => x && x.toLowerCase().includes(q)))
    && (paramFilter === 'all' || (paramFilter === 'changed' ? paramChanged(p) : paramPins.has(p.name))));
  // pinned first, then the groups in script order (from "# --- Name ---" comment lines)
  const groups = new Map();
  const pinned = paramFilter !== 'pinned' ? shown.filter(p => paramPins.has(p.name)) : [];
  if (pinned.length) groups.set('★ Pinned', pinned);
  // related to the right-clicked place (context menu): their own group at the top, best first
  const rel = relState ? relState.list.map(r => shown.find(p => p.name === r.name)).filter(p => p && !pinned.includes(p)) : [];
  if (rel.length) groups.set(REL_G, rel);
  for (const p of shown) { if (pinned.includes(p) || rel.includes(p)) continue; const g = p.group || ''; if (!groups.has(g)) groups.set(g, []); groups.get(g).push(p); }
  const many = groups.size > 1 || [...groups.keys()].some(Boolean);
  el.innerHTML = [...groups].map(([g, ps]) => {
    const open = q || !paramGrpClosed.has(g);
    const head = g === REL_G
      ? `<div class="pgh rel ${open ? 'open' : ''}" data-g="${esc(g)}" title="Found in the script: where the part is built and what feeds it; values equal to the clicked size"><span class="gcar">▸</span> ◎ Related: ${esc(relState.label)} <span class="muted">${ps.length}</span><button class="relx" data-a="relx" title="Back to the normal order" aria-label="Clear related">✕</button></div>`
      : many ? `<div class="pgh ${open ? 'open' : ''}" data-g="${esc(g)}"><span class="gcar">▸</span> ${esc(g || 'Other')} <span class="muted">${ps.length}</span></div>` : '';
    return head + (open || !many ? ps.map(paramHtml).join('') : '');
  }).join('') || `<div class="muted" style="padding:8px 0">${params.length ? 'No parameter matches.' : ''}</div>`;
  el.querySelector('[data-a=relx]')?.addEventListener('click', e => { e.stopPropagation(); relState = null; renderParams(); });
  el.querySelectorAll('.pgh').forEach(h => h.onclick = () => { const g = h.dataset.g; if (paramGrpClosed.has(g)) paramGrpClosed.delete(g); else paramGrpClosed.add(g); renderParams(); });
  el.querySelectorAll('[data-pin]').forEach(b => b.onclick = () => { const n = b.dataset.pin; if (paramPins.has(n)) paramPins.delete(n); else paramPins.add(n); pSave('Pins', [...paramPins]); renderParams(); });
  el.querySelectorAll('[data-reset]').forEach(b => b.onclick = () => {
    const p = params.find(x => x.name === b.dataset.reset), v = paramOrig[p.name];
    if (v === p.value) delete paramEdits[p.name]; else paramEdits[p.name] = v;
    renderParams(); updateParamButtons();
    if ($('paramLive').checked) { clearTimeout(liveT); liveT = setTimeout(applyParams, 800); }
  });
  el.querySelectorAll('input[data-n]').forEach(inp => {
    const name = inp.dataset.n, p = params.find(x => x.name === name);
    inp.onchange = inp.oninput = () => {
      const val = p.type === 'bool' ? inp.checked : (p.type === 'int' ? Math.round(+inp.value) : +inp.value);
      if (p.type !== 'bool' && !isFinite(val)) return;
      setEdit(p, val, inp);
    };
  });
  el.querySelectorAll('input[data-r]').forEach(r => {
    const p = params.find(x => x.name === r.dataset.r);
    r.oninput = () => { const val = p.type === 'int' ? Math.round(+r.value) : +r.value; const num = el.querySelector(`input[data-n="${p.name}"]`); num.value = val; setEdit(p, val, r); };
  });
  updateParamButtons();
}
function updateParamButtons() {
  const dirty = Object.keys(paramEdits).some(k => paramEdits[k] !== params.find(p => p.name === k)?.value);
  // the fields differ from what is on screen (the preview, else the saved model)
  const stale = params.some(p => paramCur(p) !== (paramPreview?.[p.name] ?? p.value));
  $('paramApply').disabled = !stale || paramBusy;
  $('paramSave').disabled = !(paramPreview || (DASH && stale)) || paramBusy;   // (the dashboard has no preview to look at)
  $('paramRevert').disabled = (!dirty && !paramPreview) || paramBusy;
  $('paramUnsaved').style.display = paramPreview ? '' : 'none';
}
function setEdit(p, val, srcEl) {
  paramEdits[p.name] = val;
  srcEl.closest('.param').classList.toggle('changed', val !== p.value);
  const num = srcEl.closest('.param').querySelector('input[type=number]');
  if (num && p.min !== undefined) num.classList.toggle('bad', val < p.min || val > p.max);
  updateParamButtons();
  if ($('paramLive').checked) { clearTimeout(liveT); liveT = setTimeout(applyParams, 800); }
}
/** Preview: the model is rebuilt with the values in the fields; the files stay until Save changes. */
async function applyParams() {
  if (paramBusy) { clearTimeout(liveT); liveT = setTimeout(applyParams, 600); return; }
  const values = {};
  for (const [k, v] of Object.entries(paramEdits)) if (v !== params.find(p => p.name === k)?.value) values[k] = v;
  if (!Object.keys(values).length && !paramPreview) return;
  paramBusy = true; renderParamsState('Building the preview…');
  updateParamButtons();
  const sent = { ...paramEdits };
  try {
    const r = await api('/api/params/preview', { values });
    const log = $('paramLog');
    log.style.display = (r.stderr || !r.ok) ? 'block' : 'none';
    log.classList.toggle('err', !r.ok);
    log.textContent = (r.stdout || '') + (r.stderr ? '\n' + r.stderr : '');
    if (r.ok && r.changes?.length) paramT = { t0: performance.now(), script: r.ms, warm: r.warm, changes: r.changes, preview: true };
    renderParamsState(r.ok ? (r.changes?.length ? `Script ${(r.ms / 1000).toFixed(2)} s, loading the preview…` : 'Back to the saved model.')
      : `The script failed (exit code ${r.code}). Nothing was changed.`, !r.ok);
    if (r.ok) checkLatest();
  } catch (e) {
    renderParamsState('Error: ' + e.message, true);
  } finally {
    paramBusy = false;
    const edited = { ...paramEdits };
    await loadParams();
    // keep what is in the fields, also values typed while the script ran
    paramEdits = Object.keys(sent).length || Object.keys(edited).length ? { ...sent, ...edited } : paramEdits;
    renderParams();
  }
}
async function discardParams() {
  paramEdits = {};
  if (!paramPreview) { renderParams(); return; }
  try { await api('/api/params/discard', {}); } catch (e) { renderParamsState('Error: ' + e.message, true); return; }
  renderParamsState('Preview discarded.');
  await loadParams();
  checkLatest();
}
function renderParamsState(t, err) { const s = $('paramState'); s.textContent = t; s.style.color = err ? 'var(--bad)' : ''; }
