// CAD4Ai viewer part 20-browser: the model browser (left panel): the tree of the document, as in SolidCraft or Fusion.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// Rows of a group are written only when it opens (a machine of 1100 parts had 28 000 elements before it was looked at),
// equal parts of one group stand together as "name x16", and one listener on the tree serves all rows.
// Rows keep the classes .pgrp / .item[data-i] / .prow / .icons: the dashboard (18-dash) and refreshPartIcons use them.
const TREE_BIG = 60;      // a model with more parts opens with its sub-assemblies folded
const TREE_ROWS = 400;    // the most rows a filter shows
const TREE_ICON = {
  doc: '<svg viewBox="0 0 16 16"><path d="M8 1.5l6 3.2v6.6L8 14.5l-6-3.2V4.7z"/><path d="M2 4.7l6 3.3 6-3.3M8 8v6.5"/></svg>',
  asm: '<svg viewBox="0 0 16 16"><path d="M5.500 2l3.500 2v3.500L5.500 9.500 2 7.500V4z"/><path d="M10.500 7l3.500 2v3l-3.500 2L7 12v-1.500"/></svg>',
  rep: '<svg viewBox="0 0 16 16"><rect x="2" y="2" width="5" height="5" rx="1"/><rect x="9" y="2" width="5" height="5" rx="1"/><rect x="2" y="9" width="5" height="5" rx="1"/><rect x="9" y="9" width="5" height="5" rx="1"/></svg>',
  views: '<svg viewBox="0 0 16 16"><path d="M1.500 5h3l1.500-2h4l1.500 2h3v8.500h-13z"/><circle cx="8" cy="9" r="2.500"/></svg>',
};
let treeNodes = new Map(), treeQ = '', treeRoot = null;
const treeSeen = new Set();

function partMatches(p, q) {
  const inf = partInfo(p);
  return [p.name, inf.group, PART_TYPES[inf.type], ...inf.sub, inf.meta.standard, inf.meta.material].some(x => x && String(x).toLowerCase().includes(q));
}
/** The common beginning of the names of equal parts: FOOT_PAD_FL, FOOT_PAD_FR ... -> FOOT_PAD. */
function commonName(names) {
  let s = names[0];
  for (const n of names) while (!n.startsWith(s)) s = s.slice(0, -1);
  s = s.replace(/[\s_\-.#(]+$/, '');
  return s.length >= 3 ? s : names[0];
}
/** Groups for the current mode: a tree of {key, label, kids: Map, parts: []}. */
function partTree(mode, q = '') {
  const root = { key: `${mode}:`, label: '', kids: new Map(), parts: [] };
  for (const p of model.parts) {
    if (q && !partMatches(p, q)) continue;
    const inf = partInfo(p);
    let node = root;
    for (const name of mode === 'asm' ? inf.sub : mode === 'type' ? [inf.group] : []) {
      if (!node.kids.has(name)) node.kids.set(name, { key: `${node.key}/${name}`, label: name, kids: new Map(), parts: [] });
      node = node.kids.get(name);
    }
    node.parts.push(p);
  }
  if (mode === 'type') root.kids = new Map([...root.kids].sort((a, b) => (a[1].parts[0] && partInfo(a[1].parts[0]).type === 'custom' ? -1 : 0) - (b[1].parts[0] && partInfo(b[1].parts[0]).type === 'custom' ? -1 : 0)));
  return root;
}
/** Three or more parts of one group with the same mesh become a group of their own. */
function gatherEqual(g) {
  for (const k of g.kids.values()) gatherEqual(k);
  const by = new Map();
  for (const p of g.parts) if (p.meshId) by.set(p.meshId, [...by.get(p.meshId) || [], p]);
  const rest = [], put = new Set();
  g.reps = [];
  for (const p of g.parts) {
    const same = by.get(p.meshId);
    if (!same || same.length < 3 || same.length === g.parts.length && !g.kids.size) { rest.push(p); continue; }
    if (put.has(p.meshId)) continue;
    put.add(p.meshId);
    const label = commonName(same.map(x => x.name));
    g.reps.push({ key: `${g.key}#${label}`, label, rep: true, kids: new Map(), reps: [], parts: same });
  }
  g.parts = rest;
}
const groupKids = g => [...g.kids.values(), ...g.reps || []];
const groupParts = g => [...g.parts, ...groupKids(g).flatMap(groupParts)];

function partProps(p) {
  const s = p.bbox.getSize(new THREE.Vector3()), inf = partInfo(p);
  const extra = [inf.meta.standard, inf.meta.material].filter(Boolean).map(esc).join(' · ');
  return `<div class="d"><span class="badge">${esc(PART_TYPES[inf.type])}${inf.guessed ? ' ?' : ''}</span>${extra ? ` ${extra}` : ''}<br>${fmtn(s.x)} × ${fmtn(s.y)} × ${fmtn(s.z)} mm · ${p.an.open ? `surface ${fmtn(p.an.area, 0)} mm²` : `${fmtn(p.an.volume, 1)} mm³`} · ${p.an.faces.length} faces${DASH ? (p.solids > 1 ? ` · ${p.solids} solids measured together` : '') : `, ${p.an.edges.length} edges`}</div>`;
}
const eyeHtml = (a, on, what) => `<button class="pico eye ${on ? '' : 'off'}" data-a="${a}" title="${on ? 'Hide' : 'Show'}${what}">${on ? PI.eye : PI.eyeOff}</button>`;
function partRowHtml(p) {
  const open = partOpen.has(p.name);
  return `<div class="item ${open ? 'open' : ''} ${rowSelected(p) ? 'sel' : ''}" data-i="${p.index}"><div class="prow">
      <button class="car" data-a="tog" title="Details">▸</button>${DASH ? '' : `${eyeHtml('vis', p.visible, '')}
      <button class="pico col" data-a="col" title="Colour"><span class="swc" style="background:#${p.color.getHexString()}"></span></button>`}
      <span class="t tog" data-a="pick" title="${esc(p.name)}">${esc(p.name)}</span>${DASH ? '' : `<span class="icons">
      <button class="pico" data-a="disp" title="Display style: ${PI.dispLabel[p.mode || '']}">${PI.disp(p.mode)}</button>
      <button class="pico ${p.transp ? 'act' : ''}" data-a="tr" title="Transparent: ${p.transp ? 'yes' : 'no'}">${PI.trans(p.transp)}</button></span>`}</div>
      <div class="props">${open ? partProps(p) : ''}</div></div>`;
}
/** The display style all the parts share, null when they differ. */
const dispOf = parts => (parts.every(p => (p.mode || '') === (parts[0].mode || '')) ? parts[0]?.mode || '' : null);
const groupOpen = g => !!treeQ || !partGrpClosed.has(g.key);
function groupHtml(g) {
  const all = groupParts(g), vis = all.some(p => p.visible), tr = all.length > 0 && all.every(p => p.transp), open = groupOpen(g);
  treeNodes.set(g.key, g);
  return `<div class="pgrp ${open ? 'open' : ''} ${g.doc ? 'doc' : ''}" data-g="${esc(g.key)}">
    <div class="item ghead"><div class="prow"><button class="car" data-a="gtog" title="Open or fold">▸</button>${DASH ? '' : eyeHtml('gvis', vis, ' the group')}
      <span class="tic">${g.doc ? TREE_ICON.doc : g.rep ? TREE_ICON.rep : TREE_ICON.asm}</span>
      <span class="t tog" data-a="${DASH ? 'gtog' : 'gpick'}" title="${esc(g.label)}">${esc(g.label)}<span class="muted cnt">${g.rep ? '×' : ''}${all.length}</span></span>
      ${DASH ? '' : `<span class="icons"><button class="pico" data-a="gdisp" title="Display style of the group: ${dispOf(all) === null ? 'mixed' : PI.dispLabel[dispOf(all)]}">${PI.disp(dispOf(all) || '')}</button><button class="pico ${tr ? 'act' : ''}" data-a="gtr" title="Group transparent: ${tr ? 'yes' : 'no'}">${PI.trans(tr)}</button></span>`}</div></div>
    <div class="pgkids">${open ? kidsHtml(g) : ''}</div></div>`;
}
const kidsHtml = g => { g.drawn = true; return groupKids(g).map(groupHtml).join('') + g.parts.map(partRowHtml).join(''); };

function viewsHtml() {
  const vs = DASH || treeQ ? [] : savedViews();
  if (!vs.length) return '';
  const open = !partGrpClosed.has('views');
  return `<div class="pgrp ${open ? 'open' : ''}" data-g="views"><div class="item ghead"><div class="prow"><button class="car" data-a="gtog">▸</button><span class="tic">${TREE_ICON.views}</span>
    <span class="t tog" data-a="gtog">Named views<span class="muted cnt">${vs.length}</span></span></div></div>
    <div class="pgkids">${vs.map((v, i) => `<div class="item" data-view="${i}"><div class="prow"><span class="car"></span><span class="tic">${TREE_ICON.views}</span><span class="t tog" data-a="view" title="${esc(v.name)}">${esc(v.name)}</span></div></div>`).join('')}</div></div>`;
}

function renderParts() {
  const el = $('partList');
  if (partOpenModel !== model.info?.path) { partOpenModel = model.info?.path; partOpen.clear(); treeSeen.clear(); if (model.parts.length === 1) partOpen.add(model.parts[0].name); }
  treeQ = $('partsFilter').value.trim().toLowerCase();
  const mode = groupMode(), many = model.parts.length > 1;
  document.querySelectorAll('#partsGroup button').forEach(b => b.classList.toggle('on', b.dataset.m === mode));
  $('partsGroupRow').style.display = many ? '' : 'none';
  let doc = partTree(mode, treeQ);
  if (!treeQ) gatherEqual(doc);
  doc.doc = true;
  doc.label = (model.info?.name || '').replace(/\.(cad4ai|step|stp|stl)$/i, '') || 'Model';
  if (!treeQ) (function fold(g) {   // groups seen for the first time: equal parts folded, in a big model everything
    if (!treeSeen.has(g.key)) { treeSeen.add(g.key); if (g.rep || (!g.doc && model.parts.length > TREE_BIG)) partGrpClosed.add(g.key); }
    groupKids(g).forEach(fold);
  })(doc);
  if (!treeQ) treeRoot = doc;
  treeNodes = new Map();
  const found = treeQ ? groupParts(doc) : [];
  let note = '';
  if (treeQ && !found.length) note = '<div class="d muted" style="padding:6px">Nothing matches.</div>';
  else if (found.length > TREE_ROWS) {
    note = `<div class="d muted" style="padding:6px">The first ${TREE_ROWS} of ${found.length} parts; write more to narrow it down.</div>`;
    doc = { ...doc, kids: new Map(), parts: found.slice(0, TREE_ROWS) };
  }
  const at = el.scrollTop, pb = $('pbody').scrollTop;
  el.innerHTML = model.parts.length ? `<div class="ptree">${viewsHtml()}${many ? groupHtml(doc) : model.parts.map(partRowHtml).join('')}</div>${note}` : '';
  el.scrollTop = at; $('pbody').scrollTop = pb;
  fitPartRows();
  const size = model.bbox ? model.bbox.getSize(new THREE.Vector3()) : null;
  const faces = model.parts.reduce((s, p) => s + p.an.faces.length, 0), edges = model.parts.reduce((s, p) => s + p.an.edges.length, 0);
  $('modelInfo').innerHTML = size ? `Source: ${esc(model.source)}<br>Size: ${fmtn(size.x)} × ${fmtn(size.y)} × ${fmtn(size.z)} mm<br>Faces: ${faces}${DASH ? '' : `, edges: ${edges}`}<br><span class="mono">${esc(model.info?.path)}</span>` : '';
  renderMass();
}

/** Fold every assembly and sub-assembly, also those not drawn yet; the document itself stays open. A filter is cleared (it holds groups open). */
function collapseTree() {
  if ($('partsFilter').value) { $('partsFilter').value = ''; renderParts(); }
  partOpen.clear();
  if (treeRoot) (function fold(g) { for (const k of groupKids(g)) { partGrpClosed.add(k.key); fold(k); } })(treeRoot);
  renderParts();
  $('pbody').scrollTop = 0; $('partList').scrollLeft = 0;
}

/** After an eye / transparency click: only those rows' icons, the group heads and the mass change. */
function refreshPartIcons(changed) {
  const el = $('partList');
  const set = (b, off, title, html) => { if (!b) return; b.classList.toggle('off', off); b.title = title; b.innerHTML = html; };
  const tran = (b, on, title) => { if (!b) return; b.classList.toggle('act', on); b.title = title + (on ? 'yes' : 'no'); b.innerHTML = PI.trans(on); };
  for (const p of changed) {
    const it = el.querySelector(`.item[data-i="${p.index}"]`);
    if (!it) continue;   // its group is folded: written with the right icons when it opens
    set(it.querySelector('[data-a=vis]'), !p.visible, p.visible ? 'Hide' : 'Show', p.visible ? PI.eye : PI.eyeOff);
    tran(it.querySelector('[data-a=tr]'), p.transp, 'Transparent: ');
  }
  for (const gEl of el.querySelectorAll('.pgrp')) {
    const g = treeNodes.get(gEl.dataset.g);
    if (!g) continue;
    const parts = groupParts(g), vis = parts.some(p => p.visible), head = gEl.querySelector(':scope > .ghead');
    set(head.querySelector('[data-a=gvis]'), !vis, vis ? 'Hide the group' : 'Show the group', vis ? PI.eye : PI.eyeOff);
    tran(head.querySelector('[data-a=gtr]'), parts.length > 0 && parts.every(p => p.transp), 'Group transparent: ');
  }
  renderMass();
}

// ---- one listener for the whole tree
function toggleGroup(gEl, open = !gEl.classList.contains('open')) {
  const g = treeNodes.get(gEl.dataset.g);
  gEl.classList.toggle('open', open);
  if (open) partGrpClosed.delete(gEl.dataset.g); else partGrpClosed.add(gEl.dataset.g);
  if (g && open && !g.drawn) gEl.querySelector(':scope > .pgkids').innerHTML = kidsHtml(g);
  fitPartRows();
}
/** A click on a name selects the part in the view too; Shift or Ctrl adds. */
function pickParts(parts, add) {
  if (!add && selection.length === parts.length && parts.every(p => rowSelected(p))) { clearSelection(); return; }
  if (!add) clearSelection();
  for (const p of parts) {
    if (selection.some(s => s.type === 'part' && s.part === p.index)) { if (add && parts.length === 1) toggleSelect(selection.find(s => s.type === 'part' && s.part === p.index), true); continue; }
    toggleSelect({ type: 'part', part: p.index, id: 0, local: p.center.toArray() }, true);
  }
}
$('partList').addEventListener('click', e => {
  const b = e.target.closest('[data-a]'), it = e.target.closest('.item');
  if (!b || !it) return;
  const a = b.dataset.a, add = e.shiftKey || e.ctrlKey || e.metaKey, p = it.dataset.i !== undefined ? model.parts[+it.dataset.i] : null;
  if (p) {
    if (a === 'tog') {
      const open = it.classList.toggle('open');
      if (open) partOpen.add(p.name); else partOpen.delete(p.name);
      it.querySelector('.props').innerHTML = open ? partProps(p) : '';
    } else if (a === 'pick') { if (DASH) dashPick(p, add); else pickParts([p], add); }
    else if (a === 'vis') { p.visible = !p.visible; applyPartLook(p); updateSection(); refreshPartIcons([p]); }
    else if (a === 'disp') showDispMenu([p], b);
    else if (a === 'col') showColorMenu(p, b);
    else if (a === 'tr') { p.transp = !p.transp; applyPartLook(p); refreshPartIcons([p]); }
    return;
  }
  if (a === 'view') { restoreView(savedViews()[+it.dataset.view]); return; }
  const gEl = it.closest('.pgrp'), g = treeNodes.get(gEl.dataset.g);
  if (a === 'gtog') { toggleGroup(gEl); return; }
  const parts = groupParts(g);
  if (a === 'gvis') { const v = !parts.some(q => q.visible); for (const q of parts) { q.visible = v; applyPartLook(q); } updateSection(); refreshPartIcons(parts); }
  else if (a === 'gtr') { const t = !parts.every(q => q.transp); for (const q of parts) { q.transp = t; applyPartLook(q); } refreshPartIcons(parts); }
  else if (a === 'gdisp') showDispMenu(parts, b);
  else if (a === 'gpick') { if (g.doc || parts.length > 300) toggleGroup(gEl); else pickParts(parts, add); }
});
$('partList').addEventListener('dblclick', e => {
  const it = e.target.closest('.item');
  if (DASH || !it || !e.target.closest('.t')) return;
  if (it.dataset.i !== undefined) { fitTo(pickSphere({ type: 'part', part: +it.dataset.i })); return; }
  const gEl = it.closest('.pgrp');
  if (treeNodes.has(gEl.dataset.g)) toggleGroup(gEl);
});
/** The row under the pointer lights its part in the view. */
$('partList').addEventListener('pointerover', e => {
  const it = e.target.closest('.item[data-i]');
  if (!DASH) setHover(it ? { type: 'part', part: +it.dataset.i, id: 0 } : null);
});
$('partList').addEventListener('pointerleave', () => { if (!DASH) setHover(null); });

// ---- the selection of the view, in the tree
const rowSelected = p => (DASH ? dashSel.has(p.name) : selection.some(s => s.part === p.index));
function markPartRows() {
  if (DASH) return;
  const on = new Set(selection.map(s => String(s.part)));
  for (const it of $('partList').querySelectorAll('.item[data-i]')) it.classList.toggle('sel', on.has(it.dataset.i));
}
/** Find a part in the tree: open its groups, scroll to it and flash it. */
function revealPart(i) {
  if ($('partsFilter').value) { $('partsFilter').value = ''; renderParts(); }
  const p = model.parts[i], row = () => $('partList').querySelector(`.item[data-i="${i}"]`);
  if (!p) return;
  for (let guard = 0; guard < 40; guard++) {
    const shut = [...$('partList').querySelectorAll('.pgrp:not(.open)')].find(gEl => { const g = treeNodes.get(gEl.dataset.g); return g && gEl.offsetParent !== null && groupParts(g).includes(p); });
    if (!shut) break;
    toggleGroup(shut, true);
  }
  const it = row();
  if (!it) return;
  it.scrollIntoView({ block: 'center', inline: 'start', behavior: 'smooth' });
  it.classList.remove('flash'); void it.offsetWidth; it.classList.add('flash');
}
