// CAD4Ai viewer part 26-talk: the person and Claude meaning the same place.
// The bar under the model: what is selected in plain words, its sizes and parameters, one line to write in; the places
// Claude points at or asks about; what the last change changed. Server side: cadtools/talk.py, srv_notes.py.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// `var`: renderSelection() may run before this part has been reached
var TK = {
  page: Math.random().toString(36).slice(2, 10), seq: 0, touched: false, sig: '', sent: '', told: false,
  twins: [], rel: { key: '', list: [] }, said: null, saidObjs: [], changed: null, changedObjs: [], saved: null, noteWords: null, open: false,
};
const C_SAID = 0x4c9be8, C_CHANGED = 0x5fc46b;
const SAID_COLORS = ['#4c9be8', '#e0a03c', '#5fc46b', '#c77be0', '#e06c6c', '#4cc7c0'];

// ---------------------------------------------------------------- what is selected, in words
/** The other things the same words could mean: equal holes of the part, equal parts of the assembly. */
function twinsOf(s) {
  const p = model.parts[s.part];
  if (s.type === 'face') return sameFaces(p.an, s.id).map(id => ({ type: 'face', part: s.part, id }));
  if (s.type === 'edge' && rimOf(p.an, s.id) >= 0) return sameFaces(p.an, rimOf(p.an, s.id)).map(id => ({ type: 'face', part: s.part, id }));
  if (s.type !== 'part') return [s];
  const stem = p.name.replace(/[_ -]?\d+$/, '');
  const same = model.parts.filter(q => q !== p && ((p.meshId !== undefined && q.meshId === p.meshId)
    || q.name.replace(/[_ -]?\d+$/, '') === stem && Math.abs(q.an.volume - p.an.volume) <= 1e-3 * Math.max(1, p.an.volume)));
  return [s, ...same.map(q => ({ type: 'part', part: q.index, id: q.index }))];
}
function wordsOf(s) { const p = model.parts[s.part]; return featureWords(p.an, s.type, s.id, p.bbox); }
/** What a note and the chat context carry on top of the geometry: the words, how many are equal and which are meant. */
function talkData(s) {
  const p = model.parts[s.part], same = twinsOf(s).length;
  const f = s.type === 'face' ? p.an.faces[s.id] : null, e = s.type === 'edge' ? p.an.edges[s.id] : null;
  const values = f?.type === 'cylinder' ? [2 * f.radius, f.radius, f.length] : e?.radius ? [2 * e.radius, e.radius] : e ? [e.length] : [];
  const group = (p.path || []).slice(1).join(' / ');
  return { words: wordsOf(s), ...(group ? { group } : {}), same, scope: same > 1 ? s.scope || '' : '', values: values.map(r2) };
}

// ---------------------------------------------------------------- the bar
function talkBar() {
  if (!TK || DASH) return;
  const s = selection[0], one = selection.length === 1;
  for (const o of TK.twins) dropObj(o);
  TK.twins = [];
  const more = [measurements.length && `${measurements.length} dimension${measurements.length > 1 ? 's' : ''}`].filter(Boolean);
  if (region) more.unshift(regionWords());
  const on = !!model.info && (!!s || !!region || TK.open || !!paramPreview);
  $('tkSel').style.display = on ? '' : 'none';
  if (on) {
    const what = s ? `<b>${esc(wordsOf(s))}</b>${model.parts.length > 1 ? ` <span class="muted">of ${esc(model.parts[s.part].name)}</span>` : ''}${one ? '' : ` <span class="muted">and ${selection.length - 1} more</span>`}`
      : more.length ? '' : '<b>the whole model</b>';
    $('tkWhat').innerHTML = [what, ...more.map(m => `<span class="muted">${esc(m)}</span>`)].filter(Boolean).join(' · ');
    const tw = s && one ? twinsOf(s) : [];
    $('tkScope').innerHTML = tw.length > 1 ? `<button data-s="one" class="${s.scope === 'one' ? 'on' : ''}" title="Only the one you clicked">Only this</button><button data-s="all" class="${s.scope === 'all' ? 'on' : ''}" title="All that are the same">All ${tw.length} the same</button>` : '';
    $('tkScope').style.display = tw.length > 1 ? '' : 'none';
    $('tkScope').querySelectorAll('button').forEach(b => b.onclick = () => { s.scope = s.scope === b.dataset.s ? '' : b.dataset.s; talkBar(); });
    if (s?.scope === 'all') TK.twins = tw.slice(1, 200).map(t => highlight(t, C_SEL, true)).filter(Boolean);
  }
  talkChips();
  $('talk').style.display = on || TK.said || TK.waiting ? '' : 'none';
  placeCard();
  invalidate();
}
/** The circled place in words: the part most of the loop shows, and how many more. */
function regionWords() {
  const names = region.inside.map(x => model.parts[x.part]?.name).filter(Boolean);
  if (!names.length) return region.closed ? 'circled beside the model' : 'a line beside the model';
  return `${region.closed ? 'circled' : 'line over'}: ${names.slice(0, 2).join(', ')}${names.length > 2 ? ` and ${names.length - 2} more part${names.length > 3 ? 's' : ''}` : ''}`;
}
/** With the Comment tool the card stands beside the place it is about; otherwise it is the bar under the model. */
function placeCard() {
  if (!TK || DASH) return;
  const el = $('tkSel'), at = tool === 'comment';
  if (el.classList.contains('at') !== at) {
    el.classList.toggle('at', at); (at ? view : $('talk')).append(el);
    if (!at) el.style.left = el.style.top = '';
  }
  if (!at || el.style.display === 'none') return;
  const s = selection.at(-1), px = { w: view.clientWidth, h: view.clientHeight }, w = el.offsetWidth, h = el.offsetHeight;
  const p = region ? region.edge : s ? (s.local && s.type !== 'part' ? toWorld(s.part, s.local) : pickSphere(s).center) : null;
  const q = p && toScreen(p, px), seen = q && viewDepth(p) > 0;   // not q.z: at the far plane it is a hair over 1
  let x = seen ? q.x + 20 : (px.w - w) / 2;
  if (seen && x + w > px.w - 8) x = q.x - w - 20;
  const y = seen ? q.y - 24 : px.h - h - 40, fit = (v, hi) => Math.round(Math.max(8, Math.min(hi, v)));
  el.style.left = fit(x, px.w - w - 8) + 'px'; el.style.top = fit(y, px.h - h - 8) + 'px';
}
/** Comments no message has carried to Claude yet: say what is needed for it, instead of claiming they were sent. */
function renderWaiting() {
  if (DASH) return;
  const n = notes.filter(x => x.status === 'open' && x.reached === '').length, el = $('tkWait');
  TK.waiting = n;
  el.style.display = n ? '' : 'none';
  if (!n) TK.sending = 0;
  const say = TK.sending ? 'Sending to Claude…'
    : TK.sendFailed && n ? `The chat did not answer. Write anything there (“do it”) and ${n === 1 ? 'the comment goes' : 'the comments go'} along.`
      : `${n === 1 ? 'A comment waits' : `${n} comments wait`} for Claude. ${n === 1 ? 'It goes' : 'They go'} with your next chat message, or`;
  const html = n ? `<div class="row" style="margin:0"><span class="grow">${say}</span><button class="primary" id="tkNow"${TK.sending ? ' disabled' : ''}>Send to Claude now</button></div>` : '';
  if (el.dataset.html !== html) { el.innerHTML = html; el.dataset.html = html; if (n) $('tkNow').onclick = sendWaiting; }
  $('talk').style.display = n || TK.said || $('tkSel').style.display !== 'none' ? '' : 'none';
}
/** Sent is only what the chat has taken (its receipt); when nothing comes back, say so. */
async function sendWaiting() {
  TK.sending = 1; TK.sendFailed = false; renderWaiting();
  try {
    await api('/api/annotations/send', {});
    for (let t = 0; t < 15 && TK.sending; t++) { await new Promise(r => setTimeout(r, 1000)); await loadNotes(false); }
  } catch { /* the server is gone: the same words fit */ }
  TK.sendFailed = !!TK.sending; TK.sending = 0; renderWaiting();
}
/** Sizes that can be typed over: a size goes to Claude as a wish, a parameter rebuilds the model right here. */
function talkChips() {
  const s = selection.length === 1 ? selection[0] : null, el = $('tkChips'), chips = [];
  if (s) {
    const p = model.parts[s.part], f = s.type === 'face' ? p.an.faces[s.id] : null, e = s.type === 'edge' ? p.an.edges[s.id] : null;
    if (f?.type === 'cylinder') chips.push(['Ø', 2 * f.radius], ['length', f.length]);
    else if (e?.type === 'circle') chips.push(['Ø', 2 * e.radius]);
    else if (e?.type === 'line') chips.push(['length', e.length]);
  }
  const m = measurements[measurements.length - 1];
  if (m && !s) chips.push([`dimension ${m.id}`, m.value]);
  const key = s ? selKey(s) + model.info.mtimeMs : '';
  const rel = TK.rel.key === key ? TK.rel.list : [];
  const html = chips.map(([n, v]) => `<label class="tkc" title="Type the size it should have, Enter sends it to Claude">${n} <input data-size="${n}" data-v="${r2(v)}" value="${r2(v)}" inputmode="decimal"></label>`).join('')
    + rel.map(x => ({ ...x, value: r2(paramPreview?.[x.name] ?? params.find(p => p.name === x.name)?.value) })).map(x => `<label class="tkc par" title="${esc(x.why || '')} · Enter rebuilds the model with this value (a preview, nothing is saved yet)">${esc(x.name)} <input data-par="${esc(x.name)}" data-v="${x.value}" value="${x.value}" inputmode="decimal"></label>`).join('')
    + (paramPreview ? '<span class="tkp">Preview <button class="primary" id="tkSave">Save</button><button class="ghost" id="tkUndo">Undo</button></span>' : '');
  if (el.dataset.html !== html) {
    el.innerHTML = html; el.dataset.html = html;
    el.querySelectorAll('input').forEach(i => {
      i.onfocus = () => i.select();
      i.onkeydown = ev => {
        ev.stopPropagation();
        if (ev.key === 'Escape') { i.value = i.dataset.v; i.blur(); }
        if (ev.key === 'Enter') { ev.preventDefault(); talkSize(i); }
      };
    });
    if ($('tkSave')) { $('tkSave').onclick = () => $('paramSave').click(); $('tkUndo').onclick = () => discardParams(); }
  }
  el.style.display = html ? '' : 'none';
  if (s && paramScript && TK.rel.key !== key) {
    TK.rel = { key, list: [] };
    clearTimeout(TK.relT);
    TK.relT = setTimeout(async () => {   // the next click may come at once
      try {
        const r = await api('/api/related', { parts: [model.parts[s.part].name], values: talkData(s).values });
        if (TK.rel.key !== key) return;
        const known = new Map(params.map(x => [x.name, x]));
        TK.rel.list = r.params.filter(x => r.fitting.includes(x.name) && known.has(x.name) && typeof known.get(x.name).value === 'number' && x.score >= 0.3).slice(0, 4).map(x => ({ name: x.name, why: x.why }));
        talkChips();
      } catch { /* the bar works without them */ }
    }, 150);
  }
}
function talkSize(i) {
  const v = +String(i.value).trim().replace(',', '.');
  if (!String(i.value).trim() || !isFinite(v)) return toast('Type a number.', true);
  if (v === +i.dataset.v) return i.blur();
  if (i.dataset.par) {
    const p = params.find(x => x.name === i.dataset.par);
    if (!p) return;
    paramEdits[p.name] = p.type === 'int' ? Math.round(v) : v;
    updateParamButtons(); renderParams(); applyParams();
    toast(`${p.name} = ${v}: rebuilding…`);
    return;
  }
  const s = selection[0];
  sendNote(s ? `${i.dataset.size} of the ${wordsOf(s)} should be ${v} mm (now ${i.dataset.v})` : `${i.dataset.size[0].toUpperCase()}${i.dataset.size.slice(1)} should be ${v} mm (now ${i.dataset.v})`);
}
function talkFocus() { TK.open = true; talkBar(); $('tkText').focus(); }
function talkClose() {
  TK.open = false; $('tkText').blur();
  dropRegion();
  clearSelection();
  talkBar();
}
$('tkText').onkeydown = e => {
  e.stopPropagation();
  if (e.key === 'Escape') { if (tool === 'comment') return talkClose(); e.target.blur(); if (!e.target.value) { TK.open = false; talkBar(); } }
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('tkSend').click(); }
};
$('tkSend').onclick = async () => {
  const t = $('tkText').value.trim();
  if (!t) { $('tkText').focus(); return toast('Write what should change here.', true); }
  if (await sendNote(t)) { $('tkText').value = ''; TK.open = false; talkBar(); }
};
$('tkMore').onclick = () => { const t = $('tkText').value; openNote(); if (t) $('mText').value = t; };
$('tkClose').onclick = talkClose;

// ---------------------------------------------------------------- the chat knows what is pointed at
function pointingNow() {
  const hidden = model.parts.filter(p => !p.visible).map(p => p.name);
  const camDir = controls.target.clone().sub(camera.position).normalize();
  return {
    page: TK.page, model: model.info.path, features: featureData(), measurements: measureData(), strokes: strokeData().map(s => ({ closed: s.closed, inside: s.inside, center: s.center })),
    section: section.on ? $('secInfo').textContent : '', hidden: hidden.slice(0, 5), hiddenCount: hidden.length,
    camera: { viewDir: arr(camDir), up: arr(camera.up) },
  };
}
function pointingSig() {
  const any = selection.length || measurements.length || region || section.on || model.parts.some(p => !p.visible);
  if (!any) return '';
  const d = controls.target.clone().sub(camera.position).normalize();
  let hid = 0;
  for (const p of model.parts) if (!p.visible) hid += p.index + 1;
  return [model.info.path, model.info.mtimeMs, selection.map(s => selKey(s) + (s.scope || '')).join(), measurements.map(m => m.id + m.text).join(),
    region ? arr(region.at).join() + region.line.length : '', section.on && $('secInfo').textContent, hid, [d.x, d.y, d.z].map(c => c.toFixed(1)).join()].join('|');
}
addEventListener('pointerdown', () => { TK.touched = true; }, true);
addEventListener('keydown', () => { TK.touched = true; }, true);
if (!DASH) setInterval(async () => {
  if (!model.info || model.info.live || !TK.touched) return;
  const sig = pointingSig(), still = sig === TK.sig;
  TK.sig = sig;
  if (!still || sig === TK.sent) return;   // wait until the hand rests
  TK.sent = sig;
  try { const r = await api('/api/pointing', sig ? { ...pointingNow(), seq: ++TK.seq } : { page: TK.page, seq: ++TK.seq, model: model.info.path }); TK.told = !!r.text; } catch { TK.sent = ''; }
  $('tkTold').style.display = TK.told && selection.length ? '' : 'none';
}, 300);
addEventListener('pagehide', () => { if (TK.sent) navigator.sendBeacon('/api/pointing', new Blob([JSON.stringify({ page: TK.page, gone: true })], { type: 'application/json' })); });

// ---------------------------------------------------------------- a selection outlives the rebuild
function holdSelection() {
  return selection.map(s => {
    const p = model.parts[s.part], f = s.type === 'face' && p.an.faces[s.id], e = s.type === 'edge' && p.an.edges[s.id];
    return { type: s.type, key: p.stateKey, local: s.local, scope: s.scope, kind: f?.type || e?.type, inner: f?.inner, normal: f?.type === 'plane' ? f.normal : null, size: Math.max(p.bbox.getSize(new THREE.Vector3()).length(), 1) };
  });
}
/** The same feature in the rebuilt part: of the same kind and facing the same way, nearest to where the person clicked
 *  (a lid 3 mm thicker: its new top face, not the bottom face that is now closer). */
function restoreSelection(held) {
  for (const h of held) {
    const i = model.parts.findIndex(p => p.stateKey === h.key);
    if (i < 0) continue;
    const p = model.parts[i], at = h.local ? new THREE.Vector3(...h.local) : null;
    let id = -1, best = h.size * 0.35, spot = null;
    if (h.type === 'part') id = i;
    else if (!at) continue;
    else if (h.type === 'face') {
      p.an.faces.forEach((f, k) => {
        if (f.type !== h.kind || f.inner !== h.inner || (h.normal && v3.dot(f.normal, h.normal) < 0.99)) return;
        let d = Infinity, q = null;
        if (f.type === 'cylinder') {
          const t = v3.dot(v3.sub(h.local, f.center), f.axis), foot = f.center.map((c, a) => c + f.axis[a] * t);
          const out = v3.sub(h.local, foot), r = Math.hypot(...out) || 1;
          d = Math.abs(r - f.radius) + Math.max(0, Math.abs(t) - f.length / 2);
          q = foot.map((c, a) => c + out[a] / r * f.radius);
        } else {
          const T = p.an.index, P = p.geo.attributes.position, tri = new THREE.Triangle(), c = new THREE.Vector3();
          for (const t of f.tris) { tri.setFromAttributeAndIndices(P, T[t * 3], T[t * 3 + 1], T[t * 3 + 2]); const e = tri.closestPointToPoint(at, c).distanceTo(at); if (e < d) { d = e; q = c.toArray(); } }
        }
        if (d < best - 1e-6) { best = d; id = k; spot = q; }
      });
    } else if (h.type === 'edge') p.an.edges.forEach((e, k) => { if (e.type !== h.kind) return; for (const q of e.points) { const d = at.distanceTo(new THREE.Vector3(...q)); if (d < best) { best = d; id = k; spot = [...q]; } } });
    else p.an.verts.forEach((v, k) => { const d = at.distanceTo(new THREE.Vector3(...v.p)); if (d < best) { best = d; id = k; spot = [...v.p]; } });
    if (id < 0) continue;
    const s = { type: h.type, part: i, id: h.type === 'edge' ? p.an.edges[id].id : h.type === 'vertex' ? p.an.verts[id].id : id, local: spot || h.local, scope: h.scope };
    s.obj = highlight(s, C_SEL, true);
    selection.push(s);
  }
  if (held.length) renderSelection();
}

// ---------------------------------------------------------------- what the last save changed
function dropChanged() { for (const o of TK.changedObjs) dropObj(o); TK.changedObjs = []; }
/** Shape, place and colour of a part. Not its mesh id: the fineness of the mesh follows the size of the whole model. */
const shapeSig = p => { const [id, m, color] = JSON.parse(p.sig.slice(0, p.sig.lastIndexOf(']') + 1)); return JSON.stringify([id.split('-')[0], m, color]); };
function noteChanges(info) {
  if (DASH || info.live || info.preview) return;
  dropChanged();
  const now = new Map(model.parts.filter(p => p.sig).map(p => [p.stateKey, shapeSig(p)])), was = TK.saved;
  TK.saved = { path: info.path, mtime: info.mtimeMs, now, names: new Map(model.parts.map(p => [p.stateKey, p.name])) };
  if (!was || was.path !== info.path) { TK.changed = null; return talkBar(); }
  if (was.mtime === info.mtimeMs) return;
  const parts = model.parts.filter(p => p.sig && was.now.get(p.stateKey) !== now.get(p.stateKey));
  const added = parts.filter(p => !was.now.has(p.stateKey)), gone = [...was.now.keys()].filter(k => !now.has(k)).map(k => was.names.get(k));
  TK.changed = parts.length || gone.length ? { parts: parts.map(p => p.stateKey), added: added.length, gone, before: false } : null;
  renderChanged(); talkBar();
  if (parts.length <= 60) flashChanged();
}
function changedParts() { const k = new Set(TK.changed?.parts); return model.parts.filter(p => k.has(p.stateKey)); }
function flashChanged() {
  dropChanged();
  TK.changedObjs = changedParts().slice(0, 200).map(p => highlight({ type: 'part', part: p.index }, C_CHANGED, true)).filter(Boolean);
  const t0 = performance.now(), objs = TK.changedObjs;
  const step = () => {
    if (TK.changedObjs !== objs) return;
    const t = (performance.now() - t0) / 3500;
    if (t >= 1) { dropChanged(); invalidate(); return; }
    for (const o of objs) o.material.opacity = 0.45 * (1 - t) * (0.65 + 0.35 * Math.cos(t * 6 * Math.PI));
    invalidate(); requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function renderChanged() {
  const c = TK.changed, el = $('tkChanged');
  el.style.display = c ? '' : 'none';
  if (!c) return;
  const names = changedParts().map(p => p.name), n = names.length - c.added;
  const say = [n && `${n} part${n > 1 ? 's' : ''} changed`, c.added && `${c.added} new`, c.gone.length && `${c.gone.length} gone`].filter(Boolean).join(', ');
  const tris = model.parts.reduce((a, p) => a + p.an.nTri, 0);
  el.innerHTML = `<span class="dot"></span><span class="grow" title="${esc([...names, ...c.gone.map(g => 'gone: ' + g)].slice(0, 40).join('\n'))}"><b>${say}</b> <span class="muted">${esc(names.concat(c.gone).slice(0, 3).join(', '))}${names.length + c.gone.length > 3 ? ' …' : ''}</span></span>
    ${names.length ? '<button class="ghost" data-a="show">Show</button>' : ''}${tris < 600000 ? `<button class="ghost ${c.before ? 'on' : ''}" data-a="before" title="Green = new surface, red = what is gone">Compare with before</button>` : ''}<button class="icon" data-a="x" title="Close">✕</button>`;
  el.querySelectorAll('button').forEach(b => b.onclick = () => {
    if (b.dataset.a === 'show') {
      const box = new THREE.Box3();
      for (const p of changedParts()) box.union(p.bbox);
      const sp = box.getBoundingSphere(new THREE.Sphere()); sp.radius = Math.max(sp.radius, model.radius * 0.08);
      fitTo(sp); flashChanged();
    } else if (b.dataset.a === 'before') compareBefore();
    else { if (c.before) clearGhost(); dropChanged(); TK.changed = null; renderChanged(); talkBar(); }
  });
}
async function compareBefore() {
  const c = TK.changed;
  if (c.before) { clearGhost(); c.before = false; return renderChanged(); }
  await loadVersions();
  const prev = versions.filter(v => v.id !== model.info.version).sort((a, b) => b.time - a.time)[0];
  if (!prev) return toast('The version before is not stored yet.', true);
  $('diffOn').checked = true;
  await loadGhost(prev.id);
  c.before = ghost.id === prev.id; renderChanged();
}

// ---------------------------------------------------------------- Claude points at places
function dropSaid() { for (const o of TK.saidObjs) { if (o.isCSS2DObject) { o.element.remove(); o.parent?.remove(o); } else dropObj(o); } TK.saidObjs = []; }
function saidParts(m) { const k = new Set(m.parts); return model.parts.filter(p => k.has(p.name)); }
function saidAt(m) {
  if (m.at) return new THREE.Vector3(...m.at);
  const ps = saidParts(m);
  if (!ps.length) return null;
  // on the first part itself, not at the middle of many: the label has to touch what it means
  return ps[0].bbox.getCenter(new THREE.Vector3()).applyMatrix4(partWorldMatrix(ps[0].index));
}
function showSaid(said) {
  if (DASH || !model.info) return;
  const key = said ? said.id + '|' + model.info.mtimeMs + '|' + model.parts.length : '';
  if (key === (TK.saidKey || '')) return;
  const fresh = !!said && said.id !== TK.said?.id;
  TK.saidKey = key; TK.said = said || null;
  dropSaid();
  const el = $('tkSaid');
  el.style.display = said ? '' : 'none';
  if (!said) { el.innerHTML = ''; return talkBar(); }
  said.marks.forEach((m, i) => {
    const css = SAID_COLORS[i % SAID_COLORS.length], color = new THREE.Color(css);
    for (const p of saidParts(m).slice(0, 200)) {
      const o = highlight({ type: 'part', part: p.index }, color, true);
      if (o) { o.material.depthTest = false; o.material.opacity = 0.35; o.renderOrder = 9; TK.saidObjs.push(o); }   // also inside a housing
    }
    const at = saidAt(m);
    if (!at) return;
    const div = document.createElement('div');
    div.className = `lbl said${said.ask ? ' ask' : ''}`;
    div.style.borderColor = css;
    div.innerHTML = `<b style="color:${css}">${esc(m.label)}</b> ${esc(m.text || (m.parts.length > 1 ? `${m.parts.length} parts` : m.parts[0] || ''))}`;
    if (said.ask) div.addEventListener('pointerdown', e => { e.stopPropagation(); answerSaid(m.label); });
    const o = new CSS2DObject(div);
    o.position.copy(at); o.center.set(0.5, 1.35); scene.add(o); TK.saidObjs.push(o);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(at.toArray(), 3));
    const dot = new THREE.Points(g, new THREE.PointsMaterial({ color, size: 13, sizeAttenuation: false, depthTest: false }));
    dot.renderOrder = 14; scene.add(dot); TK.saidObjs.push(dot);
  });
  if (said.variants) {
    if (fresh) openGallery(said.title);
    el.innerHTML = `<div class="row" style="margin:0"><b>Claude:</b><span class="grow">${esc(said.title || 'the variants')}</span><button class="primary" data-a="gal">Side by side</button><button class="icon" data-a="x" title="Close">✕</button></div>`;
    el.querySelector('[data-a=gal]').onclick = () => openGallery(said.title);
    el.querySelector('[data-a=x]').onclick = () => { api('/api/said/clear', {}).catch(() => {}); showSaid(null); };
    return talkBar();
  }
  el.innerHTML = `<div class="row" style="margin:0"><b>Claude${said.ask ? ' asks' : ''}:</b><span class="grow">${esc(said.title || (said.ask ? 'which one?' : 'look here'))}</span><button class="ghost" data-a="show">Show</button><button class="icon" data-a="x" title="Close">✕</button></div>
    <div class="tkopts">${said.marks.map((m, i) => `<button data-l="${esc(m.label)}" style="border-color:${SAID_COLORS[i % SAID_COLORS.length]}"><b>${esc(m.label)}</b> ${esc(m.text || m.parts[0] || 'this place')}</button>`).join('')}</div>`;
  el.querySelector('[data-a=show]').onclick = () => lookAtSaid();
  el.querySelector('[data-a=x]').onclick = () => { api('/api/said/clear', {}).catch(() => {}); showSaid(null); };
  el.querySelectorAll('[data-l]').forEach(b => {
    const m = said.marks.find(x => x.label === b.dataset.l);
    b.onclick = () => (said.ask ? answerSaid(m.label) : lookAtSaid(m));
  });
  talkBar();
  if (fresh) toast(said.ask ? 'Claude asks: click a place' : 'Claude points at something');
}
function lookAtSaid(only) {
  const box = new THREE.Box3();
  for (const m of only ? [only] : TK.said.marks) {
    if (m.at) box.expandByPoint(new THREE.Vector3(...m.at));
    for (const p of saidParts(m)) box.union(p.bbox.clone().applyMatrix4(partWorldMatrix(p.index)));
  }
  if (box.isEmpty()) return;
  const sp = box.getBoundingSphere(new THREE.Sphere()); sp.radius = Math.max(sp.radius, model.radius * 0.12);
  fitTo(sp);
}
async function answerSaid(label) {
  try { await api('/api/said/answer', { label, text: $('tkText').value.trim() }); $('tkText').value = ''; toast(`Answer ${label} sent to Claude ✔`); showSaid(null); }
  catch (e) { toast('Sending the answer failed: ' + e.message, true); }
}

// ---------------------------------------------------------------- talk on a pin
const noteWaits = n => ['open', 'doing', 'question'].includes(n.status);
const noteRecent = n => (n.thread?.at(-1)?.time || n.created || 0) > Date.now() / 1000 - 86400;
const noteState = n => ({ done: 'done', hidden: 'hidden', doing: 'working on it', question: 'Claude asks' })[n.status]
  || ({ '': 'waits for your message', box: 'in your message, not sent', claude: 'Claude has it' })[n.reached] || 'open';
function threadHtml(n) {
  const t = n.thread?.length ? n.thread : n.statusNote ? [{ who: 'claude', text: n.statusNote }] : [];
  return t.slice(-6).map(x => `<div class="say ${x.who === 'claude' ? 'cl' : 'me'}"><b>${x.who === 'claude' ? 'Claude' : 'You'}:</b> ${esc(x.text)}</div>`).join('');
}
/** Claude wrote on a pin: say so once, wherever the person looks. */
function noteNews(list) {
  const words = new Map(list.map(n => [n.id, n.statusNote || ''])), got = new Map(list.map(n => [n.id, n.reached]));
  const now = TK.reached ? list.filter(n => n.reached === 'claude' && TK.reached.has(n.id) && TK.reached.get(n.id) !== 'claude') : [];
  TK.reached = got;
  if (now.length) toast(`Claude has comment ${now.map(n => n.number).join(', ')} ✔`);
  if (TK.noteWords) for (const n of list) if (n.statusNote && TK.noteWords.get(n.id) !== n.statusNote) toast(`Pin ${n.number}, Claude: ${n.statusNote.slice(0, 140)}`);
  TK.noteWords = words;
}
async function replyNote(n, text) {
  if (!text.trim()) return false;
  try { await api('/api/annotations/reply', { id: n.id, text: text.trim() }); toast('Saved ✔ · it goes with your next message in the chat'); await loadNotes(true); return true; }
  catch (e) { toast('Sending failed: ' + e.message, true); return false; }
}
