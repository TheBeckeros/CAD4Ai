// CAD4Ai viewer part 18-dash: the dashboard beside SolidCraft (viewer.html?dash=1).
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// The same page without the 3D view: SolidCraft draws the model, this narrow window keeps the parts, parameters,
// versions, notes, checks and computations. DASH (01-core) switches off the renderer and the mesh; here the page is
// rearranged into one column with the icon rail, and what only makes sense over a drawn model is hidden (viewer.html,
// body.dash).
/** A model without a list of its parts (an STL): say so and offer the 3D page. */
function dashNoList(path) {
  disposeModel();
  model.info = model.bbox = null;   // nothing is shown now: the previous model must load again when it comes back
  renderParts(); renderTabs();
  $('title').innerHTML = $('src').textContent = '';
  $('loading').classList.remove('on');
  $('overlay').innerHTML = `<div>${esc(path.split(/[\\/]/).pop())} has no list of parts.<br><a href="/" target="_blank">Open it in the 3D preview</a></div>`;
  $('overlay').style.display = '';
}
// ---- SolidCraft: the design in front and its selection (/api/sc/state, cadtools/sc/dash.py), asked every second
let scModel = '', scPickAt = 0;
const SC_SETTLE = 2500;   // [ms] after a click here: SolidCraft's answer still carries the old selection
function dashMarks() {
  for (const it of document.querySelectorAll('#partList .item[data-i]')) it.classList.toggle('sel', dashSel.has(model.parts[+it.dataset.i]?.name));
}
/** A click on a part's name selects it in SolidCraft; with Ctrl or Shift it is added or taken away. */
function dashPick(p, add) {
  if (add) { if (dashSel.has(p.name)) dashSel.delete(p.name); else dashSel.add(p.name); }
  else dashSel = new Set(dashSel.size === 1 && dashSel.has(p.name) ? [] : [p.name]);
  scPickAt = performance.now();
  dashMarks();
  api('/api/sc/select', { parts: [...dashSel] }).catch(e => toast('Could not select in SolidCraft: ' + e.message, true));
}
const samePath = (a, b) => (a || '').replace(/\\/g, '/').toLowerCase() === (b || '').replace(/\\/g, '/').toLowerCase();
async function dashFollow() {
  let s;
  try { s = await api('/api/sc/state'); } catch { s = { ok: false, reason: 'the viewer server does not answer', selected: [] }; }
  const el = $('scState'), foreign = s.ok && !s.model;
  el.className = s.ok ? (foreign ? 'idle' : 'ok') : 'off';
  el.textContent = s.ok ? (foreign ? `SolidCraft shows ${s.design || 'no design'}, not a CAD4Ai model` : 'SolidCraft') : s.reason || 'no connection to SolidCraft';
  // only a change over there moves this window: a model opened here stays until then
  if (s.ok && s.model && !samePath(s.model, scModel)) {
    scModel = s.model;
    if (!samePath(s.model, model.info?.path)) {
      try { await api('/api/sc/follow', { path: s.model }); await checkLatest(); } catch (e) { toast('Could not follow SolidCraft: ' + e.message, true); }
    }
  }
  if (s.ok && samePath(s.model, model.info?.path) && performance.now() - scPickAt > SC_SETTLE) {
    const now = s.selected || [];
    if (now.length !== dashSel.size || now.some(n => !dashSel.has(n))) {
      const fresh = now.find(n => !dashSel.has(n));
      dashSel = new Set(now);
      dashMarks();
      const i = fresh === undefined ? -1 : model.parts.findIndex(p => p.name === fresh);
      if (i >= 0 && $('tab-parts').classList.contains('on')) revealPart(i);
    }
  }
  setTimeout(dashFollow, 1000);
}
/** Save changes: there is no preview to look at, so one click builds the values and saves them. */
async function dashSave() {
  if (!$('paramApply').disabled) {
    await applyParams();
    if (!paramPreview) return;   // the script failed (its message stays in view), or the values were the saved ones
  }
  await saveProject(false);
}
if (DASH) {
  document.body.classList.add('dash');
  $('view').insertAdjacentHTML('beforeend', '<div id="scState" class="off">connecting to SolidCraft …</div>');
  $('paramSave').onclick = dashSave;
  $('bProject').onclick = dashSave;
  dashFollow();
  document.title = 'CAD4Ai dashboard';
  labelRenderer.domElement.remove();
  // the parts panel is the first tab of the rail
  const tab = $('tab-parts');
  tab.classList.add('tab');
  $('tabbody').prepend(tab);
  const b = document.createElement('button');
  b.dataset.tab = 'parts'; b.title = 'Parts';
  b.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 1.5l6 3.2v6.6L8 14.5l-6-3.2V4.7z"/><path d="M2 4.7l6 3.3 6-3.3M8 8v6.5"/></svg>Parts';
  $('tabs').prepend(b);
  for (const t of document.querySelectorAll('#tabs button')) t.onclick = () => { openTab(t.dataset.tab); fitPartRows(); };
  $('side').classList.remove('hidden', 'rail');
  new ResizeObserver(() => fitPartRows()).observe($('tabbody'));
  // the mass of the model goes with its parts, the surface analysis around it is SolidCraft's
  const mat = $('massMat').closest('.row');
  tab.append(mat.previousElementSibling, mat, $('massOut'));
  $('overlay').innerHTML = 'Waiting for a model…';
  // messages and the spinner over the whole window, not over the missing view
  $('app').append($('toast'), $('loading'));
  const home = document.querySelector('.pages a[href="/"]');
  home.title = 'Parts, parameters, versions and notes of the model';
  home.addEventListener('click', e => e.preventDefault());
  home.insertAdjacentHTML('afterend', '<a href="/" target="_blank" class="full" title="Open the 3D preview in a new window"><svg viewBox="0 0 16 16"><path d="M6.5 2.5h-4v11h11v-4"/><path d="M9.5 2.5h4v4M13.5 2.5L7.500 8.500"/></svg></a>');
  for (const a of document.querySelectorAll('.pages a[href="/canvas"]')) a.target = '_blank';
  $('mShot').nextElementSibling.nextElementSibling.textContent = 'Claude gets your text with the model, its script and parameters.';
  setXMode('dis');
  openTab('parts');
}
