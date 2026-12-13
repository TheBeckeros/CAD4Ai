// CAD4Ai viewer part 07-versions: variants, export, versions, notes and pins.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// =============================================================== variants
// <base>@<label>.cad4ai models in one folder are design variants of one part (server: variants_of)
const variantBase = p => p.replace(/[^\\/]*$/, '') + p.replace(/^.*[\\/]/, '').replace(/\.(cad4ai|step|stp|stl)$/i, '').split('@')[0];
let variants = { items: [] };
async function loadVariants() {
  try { variants = await api('/api/variants'); } catch { variants = { items: [] }; }
  const items = variants.items || [];
  const cur = model.info?.path;
  $('variants').classList.toggle('on', items.length > 1);
  const html = items.map((v, i) => `<button data-i="${i}" class="${v.path === cur ? 'on' : ''}" title="${esc(v.name)}">${v.path === variants.chosen ? '★ ' : ''}${esc(v.label)}</button>`).join('');
  // rebuild only on change: the 4 s poll used to replace the buttons under the cursor and swallow clicks
  if ($('varSeg').dataset.html !== html) {
    $('varSeg').innerHTML = html; $('varSeg').dataset.html = html;
    $('varSeg').querySelectorAll('button').forEach(b => b.onclick = () => openVariant(+b.dataset.i));
  }
  const chosen = !!cur && cur === variants.chosen;
  $('varChoose').textContent = chosen ? '★ Chosen' : 'Choose';
  $('varChoose').disabled = chosen;
}
async function openVariant(i) {
  const v = variants.items?.[i];
  if (!v || v.path === model.info?.path) return;
  try { await api('/api/open', { path: v.path }); } catch (e) { toast('Could not open the variant: ' + e.message, true); }
}
function stepVariant(d) {
  const items = variants.items || [];
  if (items.length < 2) return;
  const i = items.findIndex(v => v.path === model.info?.path);
  openVariant((i + d + items.length) % items.length);
}
$('varChoose').onclick = async () => {
  try { await api('/api/variants/choose', { path: model.info.path }); toast('Choice added to your chat draft ✔'); loadVariants(); }
  catch (e) { toast('Could not save the choice: ' + e.message, true); }
};

// ================================================================= export
let exportQuality = 'normal';
async function loadExportFormats() {
  let fmts = [];
  try { fmts = await api('/api/export/formats'); } catch { /* server restarting */ }
  const isStl = !!model.info && !model.info.step;
  $('expList').classList.remove('muted');
  $('expList').innerHTML = fmts.map(f => {
    const ok = f.available && (!isStl || f.id === 'stl');
    const why = ok ? '' : isStl ? 'An STL model can only be saved as STL' : 'Needs CadQuery in the Python that runs the viewer';
    return `<button class="fmt" data-f="${f.id}" ${ok ? '' : 'disabled'} title="${why}"><b>${f.id.toUpperCase()}</b> ${esc(f.label)}<span class="muted">${f.ext}</span></button>`;
  }).join('') || '<div class="muted">The server did not answer.</div>';
  $('expList').querySelectorAll('button').forEach(b => b.onclick = () => runExport(b.dataset.f));
}
async function runExport(fmt) {
  if (!model.info) return toast('No model is loaded.', true);
  closeMenus();
  toast(`Choose where to save the ${fmt.toUpperCase()} file…`);
  try {
    const r = await api('/api/export', { format: fmt, quality: exportQuality });
    if (r.cancelled) toast('Export cancelled');
    else toast(`Saved ${r.path} (${Math.max(1, Math.round(r.size / 1024))} kB)`);
  } catch (e) { toast('Export failed: ' + e.message, true); }
}
document.querySelectorAll('#expQuality button').forEach(b => b.onclick = () => {
  exportQuality = b.dataset.q;
  document.querySelectorAll('#expQuality button').forEach(x => x.classList.toggle('on', x === b));
});

// =============================================================== versions
const ghost = { id: null, mesh: null, geo: null, volume: 0 };
let versions = [];
async function loadVersions() {
  try { versions = await api('/api/history'); } catch { versions = []; }
  renderVersions();
}
function renderVersions() {
  const el = $('versList');
  const cur = model.info?.version;
  el.classList.remove('muted');
  el.innerHTML = [...versions].reverse().map(v => `<div class="item ${v.id === ghost.id ? 'sel' : ''}"><div class="row" style="margin:0"><span class="t">${fmtTime(v.time)}</span>
    ${v.id === cur ? '<span class="badge done">current</span>' : ''}<span class="grow"></span>
    <button data-id="${v.id}" data-a="ghost">${v.id === ghost.id ? 'Ghost ✓' : 'Compare'}</button>
    ${v.id !== cur ? `<button data-id="${v.id}" data-a="restore">Restore</button>` : ''}</div>
    <div class="d">${esc(v.label)}</div>
    ${v.params?.length ? `<div class="d mono">${v.params.map(p => `${p.name}=${p.value}`).join('  ')}</div>` : ''}</div>`).join('') || '<div class="muted">Only one version of the model so far.</div>';
  el.querySelectorAll('button').forEach(b => b.onclick = async () => {
    const id = b.dataset.id;
    if (b.dataset.a === 'ghost') { if (ghost.id === id) clearGhost(); else loadGhost(id); }
    else if (b.dataset.a === 'restore') {
      if (b.dataset.confirm !== '1') { b.dataset.confirm = '1'; b.textContent = 'Sure?'; b.classList.add('danger'); setTimeout(() => { b.dataset.confirm = ''; b.textContent = 'Restore'; b.classList.remove('danger'); }, 3000); return; }
      try { await api('/api/history/restore', { id }); toast('Version restored'); } catch (e) { toast('Restore failed: ' + e.message, true); }
    }
  });
}
function clearGhost() {
  if (ghost.mesh) { scene.remove(ghost.mesh); ghost.geo.dispose(); ghost.mesh.material.dispose(); }
  if (ghost.removed) { scene.remove(ghost.removed); ghost.removed.geometry.dispose(); ghost.removed.material.dispose(); ghost.removed = null; }
  ghost.id = null; ghost.mesh = null; ghost.geo = null;
  for (const p of model.parts) resetVertexColors(p);
  $('ghostName').textContent = 'none'; $('diffStats').textContent = '';
  renderVersions();
}
async function loadGhost(id) {
  try {
    // Exact models keep their original geometry in history. Build one triangle soup for comparison.
    const v0 = versions.find(x => x.id === id);
    const kind = v0?.hasNative ? 'cad4ai' : v0?.hasStl === false ? 'step' : 'stl';
    const r = await fetch(`/api/history/file?id=${encodeURIComponent(id)}&kind=${kind}`, { cache: 'no-store' });
    if (!r.ok) throw new Error('This version has no saved geometry');
    const buf = await r.arrayBuffer();
    let geo;
    if (kind === 'stl') geo = new STLLoader().parse(buf);
    else {
      const soup = [];
      const parts = unpackMesh(buf);   // the server sends a STEP version as a mesh pack too
      for (const m of parts) for (const k of m.index) soup.push(m.positions[k * 3], m.positions[k * 3 + 1], m.positions[k * 3 + 2]);
      geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(soup, 3));
      geo.computeVertexNormals();
    }
    if (ghost.mesh) { scene.remove(ghost.mesh); ghost.geo.dispose(); ghost.mesh.material.dispose(); }
    geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(geo.attributes.position.count * 3).fill(1), 3));
    ghost.geo = geo; ghost.id = id;
    ghost.mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: 0x8fb4ff, vertexColors: true, transparent: true, opacity: +$('ghostOp').value, depthWrite: false, side: THREE.DoubleSide }));
    ghost.mesh.renderOrder = 3;
    scene.add(ghost.mesh);
    const v = versions.find(x => x.id === id);
    $('ghostName').textContent = v ? `${fmtTime(v.time)} · ${v.label}` : id;
    computeDiff();
    renderVersions();
  } catch (e) { toast('Could not load the version', true); }
}
function computeDiff() {
  if (!ghost.geo) return;
  const tol = Math.max(1e-4, +$('diffTol').value || 0.05);
  const on = $('diffOn').checked;
  // The comparison geometry is triangle soup. Indirect mode leaves its triangle order intact.
  const gB = on ? (ghost.geo.boundsTree ??= new MeshBVH(ghost.geo, { indirect: true })) : null;
  const target = {};
  const tri = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  const cen = new THREE.Vector3();
  let changedArea = 0, totalArea = 0;
  for (const p of model.parts) {
    resetVertexColors(p); const col = p.geo.attributes.color.array;
    if (on) {
      const P = p.geo.attributes.position, I = p.an.index;
      for (let t = 0; t < p.an.nTri; t++) {
        for (let k = 0; k < 3; k++) tri[k].fromBufferAttribute(P, I[t * 3 + k]);
        cen.copy(tri[0]).add(tri[1]).add(tri[2]).multiplyScalar(1 / 3);
        const area = new THREE.Triangle(tri[0], tri[1], tri[2]).getArea();
        totalArea += area;
        gB.closestPointToPoint(cen, target);
        if (target.distance > tol) {
          changedArea += area;
          for (let k = 0; k < 3; k++) { const vi = I[t * 3 + k]; col[vi * 3] = 0.45; col[vi * 3 + 1] = 1.9; col[vi * 3 + 2] = 0.6; }
        }
      }
    }
    p.geo.attributes.color.needsUpdate = true;
  }
  const gp = ghost.geo.attributes.position;
  let gVol = 0;
  const removed = [];
  for (let t = 0; t < gp.count / 3; t++) {
    for (let k = 0; k < 3; k++) tri[k].fromBufferAttribute(gp, t * 3 + k);
    gVol += tri[0].dot(new THREE.Vector3().crossVectors(tri[1], tri[2])) / 6;
    if (!on) continue;
    cen.copy(tri[0]).add(tri[1]).add(tri[2]).multiplyScalar(1 / 3);
    let dmin = Infinity;
    for (const p of model.parts) {
      if (p.geo.boundingBox.distanceToPoint(cen) > tol) continue;
      p.geo.boundsTree.closestPointToPoint(cen, target);
      dmin = Math.min(dmin, target.distance);
      if (dmin <= tol) break;
    }
    if (dmin > tol) for (let k = 0; k < 3; k++) removed.push(tri[k].x, tri[k].y, tri[k].z);
  }
  // with change highlighting on: show only what was removed instead of the whole ghost
  if (ghost.removed) { scene.remove(ghost.removed); ghost.removed.geometry.dispose(); ghost.removed.material.dispose(); ghost.removed = null; }
  if (on) {
    const rg = new THREE.BufferGeometry(); rg.setAttribute('position', new THREE.Float32BufferAttribute(removed, 3)); rg.computeVertexNormals();
    ghost.removed = new THREE.Mesh(rg, new THREE.MeshBasicMaterial({ color: 0xef6b6b, transparent: true, opacity: 0.55, depthWrite: false, side: THREE.DoubleSide }));
    ghost.removed.renderOrder = 4;
    scene.add(ghost.removed);
  }
  ghost.mesh.visible = !on;
  ghost.geo.computeBoundingBox();
  const gs = ghost.geo.boundingBox.getSize(new THREE.Vector3()), cs = model.bbox.getSize(new THREE.Vector3());
  const cVol = model.parts.reduce((s, p) => s + p.an.volume, 0);
  gVol = Math.abs(gVol);
  const d = (a, b) => `${b - a >= 0 ? '+' : ''}${fmtn(b - a)}`;
  $('diffStats').innerHTML = `Size: ${fmtn(gs.x)}×${fmtn(gs.y)}×${fmtn(gs.z)} → ${fmtn(cs.x)}×${fmtn(cs.y)}×${fmtn(cs.z)} mm (Δ ${d(gs.x, cs.x)}, ${d(gs.y, cs.y)}, ${d(gs.z, cs.z)})<br>
    Volume: ${fmtn(gVol, 1)} → ${fmtn(cVol, 1)} mm³ (Δ ${d(gVol, cVol)} mm³, ${gVol ? `${((cVol - gVol) / gVol * 100).toFixed(2)} %` : ''})<br>
    ${on ? `Changed ${fmtn(changedArea, 1)} mm² of surface (${totalArea ? (changedArea / totalArea * 100).toFixed(1) : 0} %)` : ''}`;
}

// ========================================================== notes, pins
const pinGroup = new THREE.Group(); scene.add(pinGroup);
async function loadNotes(force) {
  try {
    const list = await api('/api/annotations');
    const sig = JSON.stringify(list);  // the reply, comment or pin may change without a status change
    if (!force && sig === loadNotes.sig) return;
    loadNotes.sig = sig;
    notes = list;
  } catch { return; }
  renderNotes(); renderPins();
}
function noteAnchor(n) {
  if (n.anchor) return n.anchor;
  if (n.features?.length) return n.features[0].point || n.features[0].centroid;
  if (n.strokes?.length) return n.strokes[0].center;
  return model.center.toArray();
}
function renderPins() {
  for (const o of [...pinGroup.children]) { pinGroup.remove(o); o.element?.remove(); }
  if (!$('pinsOn').checked) return;
  for (const n of notes) {
    if (n.status === 'hidden') continue;
    if (noteFilter !== 'all' && n.status !== noteFilter) continue;
    const div = document.createElement('div');
    div.className = `pin ${n.status}${activePin === n.id ? ' active' : ''}`;
    div.innerHTML = `<span>${n.number}</span>`;
    div.title = n.comment;
    div.addEventListener('pointerdown', e => { e.stopPropagation(); showPinPop(n, div); });
    const o = new CSS2DObject(div);
    const partIdx = model.parts.findIndex(p => p.name === n.anchorPart);
    o.position.copy(partIdx >= 0 ? toWorld(partIdx, noteAnchor(n)) : new THREE.Vector3(...noteAnchor(n)));
    o.center.set(0, 1);
    pinGroup.add(o);
  }
}
let noteOverlay = [];
function clearNoteOverlay() { for (const o of noteOverlay) dropObj(o); noteOverlay = []; }
function showNoteOverlay(n) {
  clearNoteOverlay();
  for (const s of n.strokes || []) {
    if (!s.points || s.points.length < 2) continue;
    const g = new LineGeometry(); g.setPositions(s.points.flat());
    const l = new Line2(g, lineMat({ color: new THREE.Color(s.color || '#ff3b30'), linewidth: 3, depthTest: false, dashed: true, dashSize: model.radius * 0.02, gapSize: model.radius * 0.015 }));
    l.computeLineDistances(); l.renderOrder = 13; scene.add(l); noteOverlay.push(l);
  }
  for (const f of n.features || []) {
    if (f.points?.length > 1) {
      const g = new LineGeometry(); g.setPositions(f.points.flat());
      const l = new Line2(g, lineMat({ color: 0xc9d66b, linewidth: 4, depthTest: false })); l.renderOrder = 13; scene.add(l); noteOverlay.push(l);
    } else if (f.point || f.centroid) {
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(f.point || f.centroid, 3));
      const pt = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xc9d66b, size: 12, sizeAttenuation: false, depthTest: false })); pt.renderOrder = 13; scene.add(pt); noteOverlay.push(pt);
    }
  }
}
function showNote(n) {
  activePin = n.id; renderPins();
  if (n.camera?.position && n.camera?.target) {
    const up = n.camera.up ? new THREE.Vector3(...n.camera.up) : new THREE.Vector3(0, 0, 1);
    setOrtho(!!n.camera.ortho);
    flyTo(new THREE.Vector3(...n.camera.position), new THREE.Vector3(...n.camera.target), up);
  }
  showNoteOverlay(n);
}
async function setNoteStatus(n, status) {
  try { await api('/api/annotations/status', { id: n.id, status }); n.status = status; await loadNotes(true); } catch (e) { toast('Could not save the status', true); }
}
function showPinPop(n, anchorEl) {
  const pop = $('pinpop');
  pop.innerHTML = `<div class="row" style="margin:0"><b>#${n.number}</b><span class="badge ${n.status}">${n.status === 'done' ? 'done' : n.status === 'hidden' ? 'hidden' : 'open'}</span><span class="grow"></span><button class="icon" data-a="x">✕</button></div>
    <div class="c">${esc(n.comment)}</div>${n.statusNote ? `<div class="d muted">Claude: ${esc(n.statusNote)}</div>` : ''}
    <div class="d muted">${n.created ? fmtTime(n.created) : ''}</div>
    <div class="row"><button data-a="show">Show</button>${n.status !== 'done' ? '<button data-a="done">✓ Done</button>' : '<button data-a="open">Reopen</button>'}<button data-a="hide">Hide</button></div>`;
  const vr = view.getBoundingClientRect(), ar = anchorEl.getBoundingClientRect();
  pop.style.display = 'block';
  pop.style.left = Math.min(vr.width - 260, Math.max(6, ar.left - vr.left + 16)) + 'px';
  pop.style.top = Math.min(vr.height - pop.offsetHeight - 6, Math.max(6, ar.top - vr.top - 10)) + 'px';
  pop.querySelectorAll('button').forEach(b => b.onclick = () => {
    const a = b.dataset.a;
    if (a === 'x') { pop.style.display = 'none'; activePin = null; clearNoteOverlay(); renderPins(); }
    else if (a === 'show') showNote(n);
    else { setNoteStatus(n, a === 'done' ? 'done' : a === 'open' ? 'open' : 'hidden'); pop.style.display = 'none'; }
  });
}
function renderNotes() {
  const open = notes.filter(n => n.status === 'open').length;
  $('nNotes').textContent = open;
  const el = $('noteList');
  const list = notes.filter(n => noteFilter === 'all' || n.status === noteFilter);
  el.classList.toggle('muted', !list.length);
  el.innerHTML = list.map(n => `<div class="item ${activePin === n.id ? 'sel' : ''}"><div class="row" style="margin:0"><b>#${n.number}</b>
    <span class="badge ${n.status}">${n.status === 'done' ? 'done' : n.status === 'hidden' ? 'hidden' : 'open'}</span><span class="grow"></span><span class="muted">${n.created ? fmtTime(n.created) : ''}</span></div>
    <div>${esc(n.comment)}</div>
    <div class="d">${[n.markers?.length ? `${n.markers.length}× marker` : '', n.strokes?.length ? `${n.strokes.length}× drawing` : '', n.features?.length ? `${n.features.length}× feature` : '', n.measurements?.length ? `${n.measurements.length}× dimension` : '', n.section ? 'section' : ''].filter(Boolean).join(' · ')}</div>
    ${n.statusNote ? `<div class="d">Claude: ${esc(n.statusNote)}</div>` : ''}
    <div class="acts"><button data-id="${n.id}" data-a="show">Show</button>${n.status !== 'done' ? `<button data-id="${n.id}" data-a="done">✓ Done</button>` : `<button data-id="${n.id}" data-a="open">Reopen</button>`}
    ${n.status !== 'hidden' ? `<button data-id="${n.id}" data-a="hide">Hide</button>` : ''}</div></div>`).join('') || 'No notes match this filter.';
  el.querySelectorAll('button').forEach(b => b.onclick = () => {
    const n = notes.find(x => x.id === b.dataset.id);
    const a = b.dataset.a;
    if (a === 'show') showNote(n); else setNoteStatus(n, a === 'done' ? 'done' : a === 'open' ? 'open' : 'hidden');
  });
}

// "Delete all": notes go to inbox/_trash (kept, not erased); markers are dropped from the page (no trash).
// Confirmed by a second click on the button: the browser pane suppresses confirm(), which then returns false silently.
let clearArmed = null;
$('noteClear').onclick = async () => {
  const btn = $('noteClear');
  if (!notes.length && !markers.length) return toast('Nothing to delete.');
  if (!clearArmed) {
    btn.textContent = 'Click again to delete';
    clearArmed = setTimeout(() => { clearArmed = null; btn.textContent = 'Delete all'; }, 4000);
    return toast(`Click "Delete all" again to delete ${notes.length} note(s) and ${markers.length} marker(s). Notes go to inbox/_trash; markers cannot be restored.`);
  }
  clearTimeout(clearArmed); clearArmed = null; btn.textContent = 'Delete all';
  try {
    const r = notes.length ? await api('/api/annotations/clear', { model: model.info.path }) : { moved: 0 };
    markers = []; markDraft = null; markSel = -1; markEdit = false; storeMarkers(); drawMarkers(); hint();
    toast(`Moved ${r.moved} note(s) to inbox/_trash, markers removed.`);
    await loadNotes(true);
  } catch (e) { toast('Delete failed: ' + e.message, true); }
};
