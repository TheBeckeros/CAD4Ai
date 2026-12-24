// CAD4Ai viewer part 21-home: the start page (recent projects) and the pictures it and the Versions tab show.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
const HOME_ICON = {
  open: '<svg viewBox="0 0 16 16"><path d="M1.5 13V3h5L8 4.500h5V7"/><path d="M1.500 13L4 7h11l-2.500 6z"/></svg>',
  canvas: '<svg viewBox="0 0 16 16"><rect x="2" y="2" width="12" height="12" rx="1.500"/><path d="M4.500 11l2.500-4 2 2 2.500-4"/></svg>',
  back: '<svg viewBox="0 0 16 16"><path d="M7 3L2.500 8 7 13M3 8h10.500"/></svg>',
  pin: '<svg viewBox="0 0 16 16"><path d="M8 1.800l1.900 3.900 4.300.6-3.100 3 .7 4.300L8 11.600l-3.800 2 .7-4.300-3.100-3 4.300-.6z"/></svg>',
  doc: '<svg viewBox="0 0 16 16"><path d="M8 1.500l6 3.200v6.600L8 14.500l-6-3.200V4.700z"/><path d="M2 4.700l6 3.300 6-3.300M8 8v6.500"/></svg>',
};
let homeItems = [];
let homeHold = !DASH && location.hash === '#home';   // `cad4ai app` opens here: the last model loads behind the page
/** Another model, or one being built, takes the start page away; a new state of the model behind it does not. */
function homeAfterLoad(info, same) {
  if (DASH) return;
  if (homeHold && !info.live) { homeHold = false; $('homeBack').style.display = ''; return; }
  homeHold = false;
  if (!same || info.live) showHome(false);
}
const homeOpen = () => $('home').classList.contains('on');
function agoText(t) {
  const s = Date.now() / 1000 - t;
  return s < 90 ? 'just now' : s < 5400 ? `${Math.round(s / 60)} min ago` : s < 129600 ? `${Math.round(s / 3600)} h ago` : s < 45 * 86400 ? `${Math.round(s / 86400)} days ago` : fmtTime(t).split(',')[0];
}
function homeCard(e, i) {
  const pic = e.thumb ? `<img loading="lazy" alt="" src="/api/recent/thumb?path=${encodeURIComponent(e.path)}&v=${e.thumb}">` : `<span class="nopic">${HOME_ICON.doc}</span>`;
  const on = model.info && tabKey(model.info.path) === tabKey(e.path);
  return `<div class="hcard ${on ? 'cur' : ''}" data-i="${i}" tabindex="0" role="button" title="${esc(e.path)}">
    <div class="hpic">${pic}<button class="pico hpin ${e.pinned ? 'act' : ''}" data-a="pin" title="${e.pinned ? 'Unpin' : 'Keep at the top'}">${HOME_ICON.pin}</button><button class="pico hx" data-a="x" title="Take out of this list (the files stay)">✕</button></div>
    <div class="hname">${esc(e.name)}</div>
    <div class="hsub">${e.parts ? `${e.parts} part${e.parts === 1 ? '' : 's'} · ` : ''}${agoText(e.opened)}</div>
    <div class="hdir">${esc(e.folder.split(/[\\/]/).slice(-2).join(' / '))}</div></div>`;
}
function drawHome() {
  const q = $('homeQ').value.trim().toLowerCase();
  const shown = homeItems.map((e, i) => [e, i]).filter(([e]) => !q || `${e.name} ${e.folder}`.toLowerCase().includes(q));
  $('homeGrid').innerHTML = shown.map(([e, i]) => homeCard(e, i)).join('')
    || `<div class="muted" style="padding:20px 4px">${homeItems.length ? 'Nothing matches.' : 'No models yet. Ask Claude to design something, or open a .cad4ai, STEP or STL file; it will be here next time.'}</div>`;
}
async function showHome(on = true) {
  $('home').classList.toggle('on', on);
  $('bHome').classList.toggle('on', on);
  if (!on) return;
  $('homeBack').style.display = model.info ? '' : 'none';
  try { homeItems = (await api('/api/recent')).items; }
  catch { $('homeGrid').innerHTML = '<div class="muted" style="padding:20px 4px">The CAD4Ai server does not answer. It starts again with the next model Claude builds.</div>'; return; }
  drawHome();
  pictureMissing();
}
async function openRecent(e) {
  try { rememberTabCamera(); await api('/api/open', { path: e.path }); showHome(false); await checkLatest(); }
  catch (err) { toast('Could not open ' + e.name + ': ' + err.message, true); }
}
if (!DASH) {
  $('home').innerHTML = `<div class="hside"><div class="hlogo">CAD4Ai</div><div class="muted hver"></div>
      <button id="homeBack">${HOME_ICON.back} Back to the model</button>
      <button id="homeFile">${HOME_ICON.open} Open a file…</button>
      <button id="homeCanvas">${HOME_ICON.canvas} Construction canvas</button>
      <div class="d muted hhint">A new model starts in the chat: tell Claude what you need. It appears here while it is being built.</div></div>
    <div class="hmain"><div class="row"><h3>Recent projects</h3><span class="grow"></span><input type="text" id="homeQ" placeholder="Search…"></div><div id="homeGrid"></div></div>`;
  $('bHome').onclick = () => showHome(!homeOpen());
  $('homeBack').onclick = () => showHome(false);
  $('homeFile').onclick = () => $('bOpen').click();
  $('homeCanvas').onclick = () => { location.href = '/canvas'; };
  $('homeQ').oninput = drawHome;
  $('homeGrid').onclick = async ev => {
    const card = ev.target.closest('.hcard'); if (!card) return;
    const e = homeItems[+card.dataset.i], a = ev.target.closest('[data-a]')?.dataset.a;
    if (!a) return openRecent(e);
    await api('/api/recent/change', a === 'pin' ? { path: e.path, pinned: !e.pinned } : { path: e.path, forget: true }).catch(err => toast(err.message, true));
    showHome();
  };
  $('homeGrid').onkeydown = ev => { if (ev.key === 'Enter' && ev.target.classList.contains('hcard')) openRecent(homeItems[+ev.target.dataset.i]); };
  if (homeHold) showHome();
  setTimeout(() => { if (!model.info && !homeOpen()) api('/api/latest').then(i => { if (!i.path) showHome(); }).catch(() => {}); }, 400);
} else $('bHome').style.display = 'none';

// ---- pictures: the model from the front right above, drawn between two frames, sent once per saved state
let thumbTimer = 0, thumbDone = '';
/** A camera on the direction of the iso view from which the box just fills a picture of the shape w x h. */
function thumbCamera(box, w, h) {
  const cam = new THREE.PerspectiveCamera(28, w / h, 1, 1e6), c = box.getCenter(new THREE.Vector3()), dir = new THREE.Vector3(...VIEWS.iso).normalize();
  const r = box.getSize(new THREE.Vector3()).length() / 2 || 1, v = new THREE.Vector3(), t = Math.tan(THREE.MathUtils.degToRad(14)) * 0.92;
  cam.up.set(0, 0, 1);
  let d = 0;
  cam.position.copy(c).add(dir); cam.lookAt(c); cam.updateMatrixWorld();
  const q = cam.quaternion.clone().invert();
  for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) {
    v.set(x, y, z).sub(c).applyQuaternion(q);   // needed distance of this corner: its offset over the opening, plus how near it comes
    d = Math.max(d, v.z + Math.max(Math.abs(v.y) / t, Math.abs(v.x) / (t * cam.aspect)));
  }
  cam.position.copy(c).addScaledVector(dir, d);
  cam.near = Math.max(d - r * 1.2, d / 100); cam.far = d + r * 2; cam.updateProjectionMatrix(); cam.updateMatrixWorld();
  return cam;
}
function shootThumb(sc, box, w = 360, h = 240) {
  const cam = thumbCamera(box, w, h), full = renderer.domElement;
  // the drawing area is the window's: the picture takes a corner of its own shape out of it
  const k = Math.min(full.width / w, full.height / h), cw = Math.round(w * k), ch = Math.round(h * k), pr = renderer.getPixelRatio();
  renderer.setViewport(0, 0, cw / pr, ch / pr); renderer.setScissor(0, 0, cw / pr, ch / pr); renderer.setScissorTest(true);
  renderer.render(sc, cam);
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const g = c.getContext('2d'); g.imageSmoothingQuality = 'high';
  g.drawImage(full, 0, full.height - ch, cw, ch, 0, 0, w, h);
  renderer.setScissorTest(false); renderer.setViewport(0, 0, full.width / pr, full.height / pr);
  renderMain(); invalidate();
  return c.toDataURL('image/jpeg', 0.86);
}
function thumbImage() {
  const hide = [grid, axes, secPlaneMesh, secBoxHelper].filter(o => o.visible);
  for (const o of hide) o.visible = false;
  const lights = camLight.position.clone();
  const out = shootThumb(scene, model.bbox);
  for (const o of hide) o.visible = true;
  camLight.position.copy(lights);
  return out;
}
/** Models of the list that were never on screen here get their picture too, one after another while the page is open. */
let picturing = false;
async function pictureMissing() {
  if (picturing) return;
  picturing = true;
  try {
    for (const e of [...homeItems]) {
      if (!homeOpen() || document.hidden) break;
      if (e.thumb || e.tried || !/\.cad4ai$/i.test(e.path)) continue;
      e.tried = true;
      let parts;
      try { parts = await readNativeParts(e.path); } catch { continue; }
      const sc = new THREE.Scene(), box = new THREE.Box3(), own = [];
      sc.background = scene.background;
      sc.add(new THREE.AmbientLight(0xffffff, 0.9));
      for (const [x, y, z, i] of [[1, -1.4, 2, 2], [-1.5, -0.6, 0.6, 0.9]]) { const l = new THREE.DirectionalLight(0xffffff, i); l.position.set(x, y, z); sc.add(l); }
      parts.forEach((p, i) => {
        const m = p.place ? p.place() : p, geo = new THREE.BufferGeometry();
        geo.setAttribute('position', new THREE.BufferAttribute(m.positions, 3));
        geo.setIndex(new THREE.BufferAttribute(m.index, 1));
        if (m.normals) geo.setAttribute('normal', new THREE.BufferAttribute(m.normals, 3)); else geo.computeVertexNormals();
        geo.computeBoundingBox(); box.union(geo.boundingBox);
        const color = p.color ?? p.faceRanges?.find(f => f.color)?.color ?? new THREE.Color(parts.length > 1 ? PALETTE[i % PALETTE.length] : BASE_COLOR);
        const mat = new THREE.MeshStandardMaterial({ color, metalness: 0.15, roughness: 0.6 });
        own.push(geo, mat); sc.add(new THREE.Mesh(geo, mat));
      });
      const image = shootThumb(sc, box);
      for (const o of own) o.dispose();
      await api('/api/thumb', { image, parts: parts.length, path: e.path }).catch(() => {});
      Object.assign(e, { thumb: Date.now(), parts: parts.length });
      if (homeOpen()) drawHome();
    }
  } finally { picturing = false; }
}
/** After a model came to rest on screen. Not for a running script or a parameter preview. */
function thumbLater() {
  clearTimeout(thumbTimer);
  if (DASH) return;
  thumbTimer = setTimeout(() => {
    const i = model.info, state = i && `${i.path}|${i.mtimeMs}`;
    if (!i || i.live || i.preview || state === thumbDone || document.hidden || selection.length || section.on || explode || anaState.kind || motion.playing || model.parts.some(p => !p.visible)) return;
    thumbDone = state;
    api('/api/thumb', { image: thumbImage(), parts: model.parts.length, version: i.version }).catch(() => {});
  }, 2500);
}

// ---- the Versions tab: a picture, a name, what changed, kept for good
const CHANGE_WORD = { added: 'added', removed: 'removed', reshaped: 'reshaped', moved: 'moved' };
function changeText(v) {
  if (!v.changes) return '';
  const c = Object.entries(v.changes).map(([k, x]) => `<span class="chg ${k}" title="${esc(x.names.join(', '))}${x.n > x.names.length ? ' …' : ''}">${x.n} ${CHANGE_WORD[k]}</span>`);
  const only = Object.values(v.changes);
  return (c.join(' ') || '<span class="muted">same geometry</span>') + (only.length === 1 && only[0].names.length <= 2 ? ` <span class="muted">${esc(only[0].names.join(', '))}</span>` : '');
}
function paramChanges(v, before) {
  if (!v.params?.length) return '';
  const old = new Map((before?.params || []).map(p => [p.name, p.value]));
  return before ? v.params.filter(p => old.has(p.name) && old.get(p.name) !== p.value).map(p => `${p.name} ${old.get(p.name)} → ${p.value}`).join(', ') : '';
}
function versionHtml(v, before) {
  const cur = v.id === model.info?.version, par = paramChanges(v, before);
  return `<div class="item ver ${v.id === ghost.id ? 'sel' : ''}" data-id="${v.id}">
    <div class="vpic">${v.thumb ? `<img loading="lazy" alt="" src="/api/history/thumb?id=${v.id}">` : HOME_ICON.doc}</div>
    <div class="vtxt"><div class="t">${esc(v.name || fmtTime(v.time))}${cur ? ' <span class="badge done">current</span>' : ''}</div>
      <div class="d">${v.name ? `${fmtTime(v.time)} · ` : ''}${v.label && v.label !== 'export' ? `${esc(v.label)} · ` : ''}${v.parts ? `${v.parts} parts` : ''}</div>
      <div class="d">${changeText(v)}</div>${par ? `<div class="d mono">${esc(par)}</div>` : ''}
      <div class="acts">${cur ? '' : `<button data-a="ghost">${v.id === ghost.id ? 'Compared ✓' : 'Compare'}</button><button data-a="restore">Restore</button>`}<button data-a="name">Name…</button>
        <button class="pico ${v.keep ? 'act' : ''}" data-a="keep" title="${v.keep ? 'Kept for good; click to let it go with the old ones' : 'Keep for good: not deleted when the history is trimmed'}">${HOME_ICON.pin}</button></div></div></div>`;
}
function renderVersions() {
  const el = $('versList');
  el.classList.remove('muted');
  const only = $('versKept')?.checked, list = versions.map((v, i) => [v, versions[i - 1]]).reverse().filter(([v]) => !only || v.keep || v.id === model.info?.version);
  el.innerHTML = list.map(([v, b]) => versionHtml(v, b)).join('') || '<div class="muted">Only one version of the model so far.</div>';
}
async function versionAct(b, v) {
  const a = b.dataset.a;
  if (a === 'ghost') { if (ghost.id === v.id) clearGhost(); else loadGhost(v.id); return; }
  if (a === 'restore') {
    if (b.dataset.confirm !== '1') { b.dataset.confirm = '1'; b.textContent = 'Sure?'; b.classList.add('danger'); setTimeout(() => { b.dataset.confirm = ''; b.textContent = 'Restore'; b.classList.remove('danger'); }, 3000); return; }
    try { await api('/api/history/restore', { id: v.id }); toast('Version restored; the state before it is a version too'); } catch (e) { toast('Restore failed: ' + e.message, true); }
    return;
  }
  if (a === 'keep') { await api('/api/history/name', { id: v.id, keep: !v.keep }).catch(e => toast(e.message, true)); loadVersions(); return; }
  if (a === 'name') {
    const t = b.closest('.ver').querySelector('.t');
    t.innerHTML = `<input type="text" maxlength="80" placeholder="Name of this version" value="${esc(v.name || '')}" style="width:100%">`;
    const inp = t.firstChild; let done = false;
    const save = async ok => { if (done) return; done = true; if (ok) await api('/api/history/name', { id: v.id, name: inp.value }).catch(e => toast(e.message, true)); loadVersions(); };
    inp.focus(); inp.select();
    inp.onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') save(true); else if (e.key === 'Escape') save(false); };
    inp.onblur = () => save(true);
  }
}
$('versList').addEventListener('click', e => {
  const b = e.target.closest('[data-a]'), v = b && versions.find(x => x.id === b.closest('.ver')?.dataset.id);
  if (v) versionAct(b, v);
});
if ($('versKept')) $('versKept').onchange = renderVersions;
