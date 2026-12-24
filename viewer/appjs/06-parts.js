// CAD4Ai viewer part 06-parts: section, parts, exploded view, parts list.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ================================================================ section
const secPlaneMesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ color: 0x8fb4ff, transparent: true, opacity: 0.1, side: THREE.DoubleSide, depthWrite: false }));
const secPlaneEdge = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(-0.5, -0.5, 0), new THREE.Vector3(0.5, -0.5, 0), new THREE.Vector3(0.5, 0.5, 0), new THREE.Vector3(-0.5, 0.5, 0)]), new THREE.LineBasicMaterial({ color: 0x8fb4ff, transparent: true, opacity: 0.6 }));
secPlaneMesh.add(secPlaneEdge);
secPlaneMesh.visible = false;
scene.add(secPlaneMesh);
const secBoxHelper = new THREE.Box3Helper(section.box, 0x7fa7d6);
secBoxHelper.visible = false;
scene.add(secBoxHelper);
let outlineObj = null;

/** Every plane that cuts right now: the main plane (or the six box faces) plus the kept ones. */
function activePlanes() {
  if (!section.on) return [];
  const out = section.extra.filter(e => e.on).map(e => e.plane);
  if (section.mode === 'box') {
    const a = section.box.min, b = section.box.max;
    out.push(new THREE.Plane(new THREE.Vector3(1, 0, 0), -a.x), new THREE.Plane(new THREE.Vector3(-1, 0, 0), b.x),
      new THREE.Plane(new THREE.Vector3(0, 1, 0), -a.y), new THREE.Plane(new THREE.Vector3(0, -1, 0), b.y),
      new THREE.Plane(new THREE.Vector3(0, 0, 1), -a.z), new THREE.Plane(new THREE.Vector3(0, 0, -1), b.z));
  } else out.push(section.plane);
  return out;
}
function planeLabel(pl) {
  const n = pl.normal, i = [0, 1, 2].find(k => Math.abs(n.getComponent(k)) > 0.9999);
  if (i === undefined) return `plane ⟂ ${fmtv(n.toArray())}`;
  const sg = Math.sign(n.getComponent(i));
  return `${'XYZ'[i]} = ${fmtn(-pl.constant * sg)} mm${sg < 0 ? ' · keeps −' : ' · keeps +'}`;
}
function renderSecExtra() {
  $('secExtra').innerHTML = section.extra.map((e, i) => `<div class="row" style="margin:3px 0"><input type="checkbox" data-i="${i}" data-a="on" ${e.on ? 'checked' : ''}>
    <span class="grow mono">${esc(planeLabel(e.plane))}</span><button class="icon ghost" data-i="${i}" data-a="flip" title="Flip">⇅</button><button class="icon ghost" data-i="${i}" data-a="rm" title="Remove">✕</button></div>`).join('');
  $('secExtra').querySelectorAll('[data-a]').forEach(el => {
    const e = section.extra[+el.dataset.i];
    if (el.dataset.a === 'on') el.onchange = () => { e.on = el.checked; updateSection(); };
    else el.onclick = () => { if (el.dataset.a === 'flip') e.plane.negate(); else section.extra.splice(+el.dataset.i, 1); renderSecExtra(); updateSection(); };
  });
}
function renderSecBox() {
  const B = model.bbox; if (!B) return;
  const pad = model.radius * 0.02;
  $('secBoxRows').innerHTML = ['x', 'y', 'z'].map(a => {
    const lo = B.min[a] - pad, hi = B.max[a] + pad, st = (hi - lo) / 500;
    return `<div class="row" style="margin:2px 0"><b style="width:12px">${a.toUpperCase()}</b>
      <input type="range" data-a="${a}" data-e="min" min="${lo}" max="${hi}" step="${st}" value="${section.box.min[a]}" class="grow" style="width:auto">
      <input type="range" data-a="${a}" data-e="max" min="${lo}" max="${hi}" step="${st}" value="${section.box.max[a]}" class="grow" style="width:auto"></div>
      <div class="muted mono" style="margin:-3px 0 4px 18px;font-size:11px" data-v="${a}"></div>`;
  }).join('');
  const label = () => { for (const a of ['x', 'y', 'z']) $('secBoxRows').querySelector(`[data-v="${a}"]`).textContent = `${fmtn(section.box.min[a])} … ${fmtn(section.box.max[a])} mm`; };
  $('secBoxRows').querySelectorAll('input').forEach(r => r.oninput = () => {
    const a = r.dataset.a, other = $('secBoxRows').querySelector(`input[data-a="${a}"][data-e="${r.dataset.e === 'min' ? 'max' : 'min'}"]`);
    if (r.dataset.e === 'min') section.box.min[a] = Math.min(+r.value, +other.value - 1e-3); else section.box.max[a] = Math.max(+r.value, +other.value + 1e-3);
    label(); updateSection();
  });
  label();
}
function fitSecBox(box) {
  if (!box || box.isEmpty()) return;
  section.box.copy(box).expandByScalar(model.radius * 0.01);
  renderSecBox(); updateSection();
}
function visibleBox() {
  const box = new THREE.Box3();
  for (const p of model.parts) if (p.visible) box.union(p.bbox.clone().translate(p.group.position));
  return box;
}

function sectionNormal() {
  if (section.mode === 'x') return new THREE.Vector3(1, 0, 0);
  if (section.mode === 'y') return new THREE.Vector3(0, 1, 0);
  if (section.mode === 'z') return new THREE.Vector3(0, 0, 1);
  if (section.mode === 'custom') {
    const az = THREE.MathUtils.degToRad(section.az), el = THREE.MathUtils.degToRad(section.el);
    return new THREE.Vector3(Math.cos(el) * Math.cos(az), Math.cos(el) * Math.sin(az), Math.sin(el));
  }
  return section.n.clone();
}
function sectionRange(n) {
  let lo = Infinity, hi = -Infinity;
  const point = new THREE.Vector3();
  for (const p of model.parts) {
    if (!p.visible) continue;
    const b = p.bbox, matrix = partWorldMatrix(p.index);
    for (const x of [b.min.x, b.max.x]) for (const y of [b.min.y, b.max.y]) for (const z of [b.min.z, b.max.z]) {
      const d = point.set(x, y, z).applyMatrix4(matrix).dot(n);
      lo = Math.min(lo, d); hi = Math.max(hi, d);
    }
  }
  if (!isFinite(lo)) { lo = -1; hi = 1; }
  return [lo, hi];
}
function updateSection(fromModel) {
  if (DASH) return;
  invalidate();
  const n = sectionNormal();
  const [lo, hi] = sectionRange(n);
  if (fromModel && section.mode !== 'face') section.d = lo + section.t * (hi - lo);
  section.d = Math.min(hi, Math.max(lo, section.d));
  section.t = hi > lo ? (section.d - lo) / (hi - lo) : 0.5;
  const nn = section.flip ? n.clone().negate() : n;
  section.plane.set(nn, section.flip ? section.d : -section.d);
  const all = activePlanes(), planes = all.length ? all : null;
  for (const m of clipMats) { if ((m.clippingPlanes?.length || 0) !== (planes?.length || 0)) m.needsUpdate = true; m.clippingPlanes = planes; }
  for (const p of model.parts) p.cap.visible = section.on && $('secCap').checked && p.visible;
  secPlaneMesh.visible = section.on && $('secPlane').checked && section.mode !== 'box';
  secBoxHelper.visible = section.on && $('secPlane').checked && section.mode === 'box';
  const s = model.radius * 2.6;
  secPlaneMesh.scale.set(s, s, 1);
  const center = model.center.clone().addScaledVector(n, section.d - n.dot(model.center));
  secPlaneMesh.position.copy(center);
  secPlaneMesh.lookAt(center.clone().add(n));
  $('secOff').value = section.t;
  $('secOffN').value = r2(section.d);
  $('secOffN').min = r2(lo); $('secOffN').max = r2(hi);
  needOutline = true;
}
function buildOutline() {
  if (outlineObj) {
    scene.remove(outlineObj);
    outlineObj.geometry.dispose();
    lineMats.delete(outlineObj.material);
    outlineObj.material.dispose();
    outlineObj = null;
  }
  $('secInfo').textContent = '';
  if (!section.on || !$('secOutline').checked) return;
  const planes = activePlanes();
  const seg = [];
  const parts = model.parts.filter(p => p.visible).map(p => {
    const matrix = partWorldMatrix(p.index);
    return { p, matrix, inverse: matrix.clone().invert() };
  });
  // each plane's cut, trimmed by the other planes so only the visible outline remains
  const trim = (a, b, others) => {
    for (const q of others) {
      const da = q.distanceToPoint(a), db = q.distanceToPoint(b);
      if (da < 0 && db < 0) return null;
      if (da < 0) a = a.clone().lerp(b, da / (da - db)); else if (db < 0) b = b.clone().lerp(a, db / (db - da));
    }
    return [a, b];
  };
  for (const pl of planes) {
    const others = planes.filter(q => q !== pl);
    for (const { p, matrix, inverse } of parts) {
      const localPlane = pl.clone().applyMatrix4(inverse);
      if (!localPlane.intersectsBox(p.bbox)) continue;
      p.geo.boundsTree.shapecast({
        intersectsBounds: box => localPlane.intersectsBox(box),
        intersectsTriangle: ({ a, b, c }) => {
          const da = localPlane.distanceToPoint(a), db = localPlane.distanceToPoint(b), dc = localPlane.distanceToPoint(c);
          if ((da > 0) === (db > 0) && (db > 0) === (dc > 0)) return false;
          const out = [];
          const edge = (p1, p2, d1, d2) => {
            if ((d1 > 0) !== (d2 > 0)) out.push(p1.clone().lerp(p2, d1 / (d1 - d2)).applyMatrix4(matrix));
          };
          edge(a, b, da, db); edge(b, c, db, dc); edge(c, a, dc, da);
          if (out.length === 2) {
            const s2 = others.length ? trim(out[0], out[1], others) : out;
            if (s2) seg.push(...s2[0].toArray(), ...s2[1].toArray());
          }
          return false;
        },
      });
    }
  }
  if (!seg.length) { $('secInfo').textContent = 'The section does not cut the model.'; return; }
  const g = new LineSegmentsGeometry(); g.setPositions(seg);
  outlineObj = new LineSegments2(g, lineMat({ color: 0xf0c27a, linewidth: 2.5, depthTest: false }));
  outlineObj.renderOrder = 9;
  scene.add(outlineObj);
  if (planes.length > 1) { $('secInfo').textContent = section.mode === 'box' ? `Box ${fmtv(section.box.min.toArray())} … ${fmtv(section.box.max.toArray())} mm` : `${planes.length} planes cut the model`; return; }
  const pl = planes[0];
  // size of the section outline in its plane
  const n = pl.normal, u = new THREE.Vector3().crossVectors(n, Math.abs(n.x) < 0.9 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0)).normalize(), w = new THREE.Vector3().crossVectors(n, u);
  let u0 = Infinity, u1 = -Infinity, w0 = Infinity, w1 = -Infinity;
  for (let i = 0; i < seg.length; i += 3) { const q = new THREE.Vector3(seg[i], seg[i + 1], seg[i + 2]); const a = q.dot(u), b = q.dot(w); u0 = Math.min(u0, a); u1 = Math.max(u1, a); w0 = Math.min(w0, b); w1 = Math.max(w1, b); }
  $('secInfo').textContent = `Section at ${section.mode === 'face' || section.mode === 'custom' ? 'plane' : section.mode.toUpperCase() + ' ='} ${fmtn(section.d)} mm · outline ${fmtn(u1 - u0)} × ${fmtn(w1 - w0)} mm`;
}
function setSectionOn(on) { section.on = on; $('secOn').checked = on; updateSection(); }

// ===================================================== parts, exploded view
/** Vertex colours back to the part's own look: STEP face colours while the part keeps its STEP colour, otherwise white (the material colour shows). */
/**
 * Vertex colours back to the part's own look. While the vertex colours carry the colour (p.vtint), the material is white:
 * STEP face colours while the part keeps its STEP colour, otherwise the part colour, and painted faces (Paint tool) on top.
 */
/** The part still has the colour it was loaded with (compared as 8-bit sRGB: a hex round trip must not count as a change). */
const ownColor = p => p.color.getHex() === p.defaultColor.getHex();
const paintSig = p => `${p.baseCol && ownColor(p) ? 'step' : p.color.getHex()}:${p.paintRev}`;
function resetVertexColors(p) {
  const arr = p.geo.attributes.color.array;
  p.faceTint = !!p.baseCol && ownColor(p);
  p.vtint = p.faceTint || p.paint.size > 0;
  if (!p.vtint) arr.fill(1);
  else {
    if (p.faceTint) arr.set(p.baseCol);
    else for (let i = 0; i < arr.length; i += 3) { arr[i] = p.color.r; arr[i + 1] = p.color.g; arr[i + 2] = p.color.b; }
    if (p.paint.size) {
      const fid = p.geo.attributes.faceId.array, cols = new Map([...p.paint].map(([f, hex]) => [f, new THREE.Color(hex)]));
      for (let v = 0; v < fid.length; v++) { const c = cols.get(fid[v]); if (c) { arr[v * 3] = c.r; arr[v * 3 + 1] = c.g; arr[v * 3 + 2] = c.b; } }
    }
  }
  p.vSig = paintSig(p);
  p.geo.attributes.color.needsUpdate = true;
}
function applyPartLook(p) {
  if (DASH) return;
  invalidate();
  p.mat = anaState.kind === 'zebra' && p.mats.zebra ? p.mats.zebra : p.mats[display.look]; p.mesh.material = p.mat;
  // part colour or paint changed: rebuild the vertex colours (a part colour replaces the STEP face colours, paint stays on top)
  if (!anaState.kind && !ghost.geo && p.vSig !== paintSig(p)) resetVertexColors(p);
  // a colour map paints vertex colours, so the base colour goes white while it is shown; so do STEP face colours and paint
  p.mat.color.copy(anaState.kind || p.vtint ? WHITE : p.color);
  if (p.alert) p.mat.color.lerp(ALERT, 0.75);
  const xr = display.look === 'xray', op = partAlpha(p);
  const clear = xr || op < 1;
  if (p.mat.transparent !== clear) p.mat.needsUpdate = true;   // only this changes the shader; the rest are uniforms
  p.mat.transparent = clear; p.mat.opacity = xr ? 0.65 * op : op; p.mat.depthWrite = !xr && op >= 1;
  const mode = p.mode || (display.wire ? 'wire' : display.edges ? 'edges' : 'shaded');
  p.mat.wireframe = mode === 'wire';
  p.edgesObj.visible = mode === 'edges' || (!p.mode && display.edges);
  p.mesh.castShadow = !xr && !p.an.open;
  p.group.visible = p.visible;
}
function setPartsVisible(fn) { for (const q of model.parts) { q.visible = fn(q); applyPartLook(q); } renderParts(); updateSection(); }
function applyExplode() {
  if (DASH) return;
  invalidate();
  const c = model.center;
  if (xplan.mode !== 'radial' && xplan.def) applyPlan();
  else for (const p of model.parts) p.group.position.copy(p.center.clone().sub(c).multiplyScalar(explode * 1.2));
  drawTrails();
  for (const m of measurements) drawMeasurement(m);
  renderPins(); drawMarkers();
  if (section.on) updateSection();
}
// ===================================================== parts list (left panel)
// row = visibility, display style, colour, transparency (yes/no); display and colour open popups
const PI = {
  eye: '<svg viewBox="0 0 16 16"><path d="M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8 12.1 12.5 8 12.5 1.5 8 1.5 8z"/><circle cx="8" cy="8" r="2"/></svg>',
  eyeOff: '<svg viewBox="0 0 16 16"><path d="M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8 12.1 12.5 8 12.5 1.5 8 1.5 8z"/><path d="M2.5 13.5l11-11"/></svg>',
  disp: m => {
    const fill = m === 'shaded' || m === 'edges' ? 'fill:currentColor;fill-opacity:.35' : 'fill:none';
    const lines = m === 'edges' || m === 'wire' ? '<path d="M2.4 4.8L8 7.8l5.6-3M8 7.8v6.4"/>' : '';
    return `<svg viewBox="0 0 16 16"><path style="${fill}" d="M8 1.8l5.6 3v6.4L8 14.2l-5.6-3V4.8z"/>${lines}</svg>`;
  },
  trans: on => on
    ? '<svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="5.8"/><path style="fill:currentColor;fill-opacity:.35;stroke:none" d="M8 2.2A5.8 5.8 0 0 1 8 13.8Z"/></svg>'
    : '<svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="5.8" style="fill:currentColor;stroke:none"/></svg>',
  focus: '<svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="4.5"/><path d="M8 1v3M8 12v3M1 8h3M12 8h3"/></svg>',
  check: '<svg viewBox="0 0 16 16"><path d="M3 8.5l3 3 7-7"/></svg>',
  modes: ['', 'shaded', 'edges', 'wire'],
  dispLabel: { '': 'As Display menu', shaded: 'Shaded', edges: 'Shaded with edges', wire: 'Wireframe' },
};
const SWATCHES = ['#d9d4cc', '#9a9a9a', '#3d3d3d', '#e0533d', '#f0a23b', '#f2d64b', '#7bc043', '#2fa39a', '#3b82f6', '#7c5cd6', '#d6469f', '#b08968'];
const partAlpha = p => (p.transp ? display.alpha : 1);
let popEl = null;
function closePop() { popEl?.remove(); popEl = null; document.querySelectorAll('.pk-picker').forEach(n => n.remove()); }
function openPop(anchor, html, bind) {
  closePop();
  const el = document.createElement('div');
  el.className = 'pop'; el.innerHTML = html; document.body.append(el); popEl = el;
  const r = anchor.getBoundingClientRect(), w = el.offsetWidth, h = el.offsetHeight;
  el.style.left = `${Math.max(8, Math.min(r.left, innerWidth - w - 8))}px`;
  el.style.top = `${r.bottom + 6 + h > innerHeight ? Math.max(8, r.top - h - 6) : r.bottom + 6}px`;
  bind(el);
}
document.addEventListener('pointerdown', e => { if (popEl && !popEl.contains(e.target)) closePop(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') closePop(); });
function showDispMenu(p, anchor) {
  const cur = p.mode || '';
  openPop(anchor, PI.modes.map(v => `<div class="it" data-v="${v}"><span class="ck">${v === cur ? PI.check : ''}</span>${PI.dispLabel[v]}</div>`).join(''), el => {
    el.querySelectorAll('.it').forEach(it => it.onclick = () => { p.mode = it.dataset.v; applyPartLook(p); closePop(); renderParts(); });
  });
}
function showColorMenu(p, anchor) {
  const cur = '#' + p.color.getHexString();
  openPop(anchor, `<div class="swatches">${SWATCHES.map(c => `<i data-c="${c}" title="${c}" class="${c === cur ? 'on' : ''}" style="background:${c}"></i>`).join('')}</div><div class="sep"></div><div class="it" data-custom><span class="ck"></span>Custom colour…</div>`, el => {
    const apply = hex => { p.color.set(hex); applyPartLook(p); };
    el.querySelectorAll('[data-c]').forEach(s => s.onclick = () => { apply(s.dataset.c); closePop(); renderParts(); });
    el.querySelector('[data-custom]').onclick = () => {
      const picker = document.createElement('input');
      picker.type = 'color'; picker.value = cur; picker.className = 'pk-picker';
      picker.style.cssText = 'position:fixed;left:0;top:0;opacity:0;width:1px;height:1px;pointer-events:none';
      document.body.append(picker);
      picker.oninput = e => apply(e.target.value);
      picker.onchange = () => { closePop(); renderParts(); };
      picker.click();
    };
  });
}
// Part properties fold away (by part name, so they survive reloads); one part starts open
const partOpen = new Set();
let partOpenModel = null;
/** The tree as wide as its widest row (long names scroll sideways together); measured while the panel is shown. */
function fitPartRows() {
  const el = $('partList'), tree = el.querySelector('.ptree');
  if (!tree) return;
  tree.style.removeProperty('min-width');
  const L = tree.getBoundingClientRect().left;
  const rows = [...tree.querySelectorAll('.prow')].filter(r => r.offsetParent);
  const w = Math.max(0, ...rows.map(r => r.getBoundingClientRect().left - L + r.scrollWidth)) + 12;   // + the row's padding and border
  if (rows.length && w > el.clientWidth) tree.style.minWidth = `${w}px`;
}
new ResizeObserver(() => fitPartRows()).observe($('pside'));
// ---- part attributes: <model>.parts.json written by Claude, otherwise guessed from the name
// {"parts": {"<part name>": {"type": "fastener", "group": "…", "subassembly": "…", "standard": "ISO 4017 M5x16", "material": "…"}}}
const PART_TYPES = { custom: 'Custom parts', fastener: 'Fasteners', bearing: 'Bearings', seal: 'Seals', spring: 'Springs', purchased: 'Purchased parts', electrical: 'Electrical', other: 'Other' };
const TYPE_GUESS = [
  ['fastener', /(screw|bolt|nut\b|washer|rivet|dowel|circlip|šroub|sroub|matice|matka|podlo[žz]k|nýt|nyt|kol[ií]k|pojistn|\b(iso|din|en|čsn|csn)[ _-]?\d{3,5}|\bm\d{1,2}([x×]\d+)?\b)/i],
  ['bearing', /(bearing|lo[žz]isk|\b6[0-4]\d{2}(-?2?rs|-?2?z)?\b)/i],
  ['seal', /(o-?ring|seal|t[ěe]sn|gufer)/i],
  ['spring', /(spring|pru[žz]in)/i],
];
let partsMeta = {};   // name -> attributes from parts.json
async function loadPartsMeta() {
  partsMeta = {};
  if (model.info?.parts) { try { partsMeta = (await api('/api/parts')).parts || {}; } catch (e) { toast('parts.json: ' + e.message, true); } }
  renderParts();
}
function partInfo(p) {
  const m = partsMeta[p.name] || {};
  const guess = TYPE_GUESS.find(([, re]) => re.test(p.name))?.[0];
  const type = PART_TYPES[m.type] ? m.type : (m.type ? 'other' : guess || 'custom');
  const sub = m.subassembly ? String(m.subassembly).split('/').map(x => x.trim()).filter(Boolean) : p.path;
  return { type, guessed: !m.type && !!guess, group: m.group || PART_TYPES[type], sub, meta: m };
}
const partGrpClosed = new Set();
let partGroupMode = (() => { try { return localStorage.getItem('cadp.partsGroup') || 'auto'; } catch { return 'auto'; } })();
function groupMode() {
  if (partGroupMode !== 'auto') return partGroupMode;
  if (model.parts.some(p => partInfo(p).sub.length)) return 'asm';
  return model.parts.some(p => partInfo(p).type !== 'custom') ? 'type' : 'flat';
}
function partRowHtml(p, q) {
  const s = p.bbox.getSize(new THREE.Vector3()), inf = partInfo(p);
  const extra = [inf.meta.standard, inf.meta.material].filter(Boolean).map(esc).join(' · ');
  return `<div class="item ${partOpen.has(p.name) ? 'open' : ''} ${DASH && dashSel.has(p.name) ? 'sel' : ''}" data-i="${p.index}" ${q && !partMatches(p, q) ? 'hidden' : ''}><div class="prow">
      <span class="t grow tog" data-a="tog" title="${esc(p.name)}">${esc(p.name)}</span>
      <span class="icons"><button class="car" data-a="tog" title="Details">▸</button>${DASH ? '' : `
      <button class="pico ${p.visible ? '' : 'off'}" data-a="vis" title="${p.visible ? 'Hide' : 'Show'}">${p.visible ? PI.eye : PI.eyeOff}</button>
      <button class="pico" data-a="disp" title="Display style: ${PI.dispLabel[p.mode || '']}">${PI.disp(p.mode)}</button>
      <button class="pico" data-a="col" title="Colour"><span class="swc" style="background:#${p.color.getHexString()}"></span></button>
      <button class="pico ${p.transp ? 'act' : ''}" data-a="tr" title="Transparent: ${p.transp ? 'yes' : 'no'}">${PI.trans(p.transp)}</button>`}</span></div>
      <div class="props"><div class="d"><span class="badge">${esc(PART_TYPES[inf.type])}${inf.guessed ? ' ?' : ''}</span>${extra ? ` ${extra}` : ''}<br>${fmtn(s.x)} × ${fmtn(s.y)} × ${fmtn(s.z)} mm · ${p.an.open ? `surface ${fmtn(p.an.area, 0)} mm²` : `${fmtn(p.an.volume, 1)} mm³`} · ${p.an.faces.length} faces${DASH ? (p.solids > 1 ? ` · ${p.solids} solids measured together` : '') : `, ${p.an.edges.length} edges`}</div></div></div>`;
}
function partMatches(p, q) {
  const inf = partInfo(p);
  return [p.name, inf.group, PART_TYPES[inf.type], ...inf.sub, inf.meta.standard, inf.meta.material].some(x => x && String(x).toLowerCase().includes(q));
}
/** Groups for the current mode: a tree of {key, label, kids: Map, parts: []}. */
function partTree(mode) {
  const root = { key: '', label: '', kids: new Map(), parts: [] };
  for (const p of model.parts) {
    const inf = partInfo(p);
    const chain = mode === 'asm' ? inf.sub : mode === 'type' ? [inf.group] : [];
    let node = root;
    for (const name of chain) {
      const key = `${mode}:${node.key}/${name}`;
      if (!node.kids.has(name)) node.kids.set(name, { key, label: name, kids: new Map(), parts: [] });
      node = node.kids.get(name);
    }
    node.parts.push(p);
  }
  if (mode === 'type') root.kids = new Map([...root.kids].sort((a, b) => (a[1].parts[0] && partInfo(a[1].parts[0]).type === 'custom' ? -1 : 0) - (b[1].parts[0] && partInfo(b[1].parts[0]).type === 'custom' ? -1 : 0)));
  return root;
}
const groupParts = g => [...g.parts, ...[...g.kids.values()].flatMap(groupParts)];
function groupHtml(g, q) {
  const all = groupParts(g), shown = q ? all.filter(p => partMatches(p, q)) : all;
  const vis = all.some(p => p.visible), tr = all.length && all.every(p => p.transp);
  const open = q || !partGrpClosed.has(g.key);
  return `<div class="pgrp ${open ? 'open' : ''}" data-g="${esc(g.key)}" ${shown.length ? '' : 'hidden'}>
    <div class="item ghead"><div class="prow">
      <span class="t grow tog" data-a="gtog" title="${esc(g.label)}"><span class="gcar">▸</span> ${esc(g.label)} <span class="muted">${all.length}</span></span>
      <span class="icons">${DASH ? '' : `<button class="pico ${vis ? '' : 'off'}" data-a="gvis" title="${vis ? 'Hide the group' : 'Show the group'}">${vis ? PI.eye : PI.eyeOff}</button>
      <button class="pico ${tr ? 'act' : ''}" data-a="gtr" title="Group transparent: ${tr ? 'yes' : 'no'}">${PI.trans(tr)}</button>`}</span></div></div>
    <div class="pgkids">${[...g.kids.values()].map(k => groupHtml(k, q)).join('')}${g.parts.map(p => partRowHtml(p, q)).join('')}</div></div>`;
}
const DASH_FOLD = 500;   // more parts than this: the dashboard shows the sub-assemblies folded
let foldedFor = '';
let partGroupEls = [];   // [{head, parts}] of the group rows renderParts() drew
/** After an eye / transparency click: only those rows' icons, the group heads and the mass change. Redrawing the
 *  whole tree took ~175 ms for 700 parts. */
function refreshPartIcons(changed) {
  const el = $('partList');
  for (const p of changed) {
    const it = el.querySelector(`.item[data-i="${p.index}"]`);
    if (!it) continue;
    const v = it.querySelector('[data-a=vis]'), t = it.querySelector('[data-a=tr]');
    v.classList.toggle('off', !p.visible); v.title = p.visible ? 'Hide' : 'Show'; v.innerHTML = p.visible ? PI.eye : PI.eyeOff;
    t.classList.toggle('act', p.transp); t.title = `Transparent: ${p.transp ? 'yes' : 'no'}`; t.innerHTML = PI.trans(p.transp);
  }
  for (const { head, parts } of partGroupEls) {
    const vis = parts.some(p => p.visible), tr = parts.length > 0 && parts.every(p => p.transp);
    const v = head.querySelector('[data-a=gvis]'), t = head.querySelector('[data-a=gtr]');
    v.classList.toggle('off', !vis); v.title = vis ? 'Hide the group' : 'Show the group'; v.innerHTML = vis ? PI.eye : PI.eyeOff;
    t.classList.toggle('act', tr); t.title = `Group transparent: ${tr ? 'yes' : 'no'}`; t.innerHTML = PI.trans(tr);
  }
  renderMass();
}
function renderParts() {
  const el = $('partList');
  if (partOpenModel !== model.info?.path) { partOpenModel = model.info?.path; partOpen.clear(); if (model.parts.length === 1) partOpen.add(model.parts[0].name); }
  const q = $('partsFilter').value.trim().toLowerCase();
  const mode = groupMode();
  document.querySelectorAll('#partsGroup button').forEach(b => b.classList.toggle('on', b.dataset.m === mode));
  $('partsGroupRow').style.display = model.parts.length > 1 ? '' : 'none';
  const tree = partTree(mode);
  if (DASH && model.parts.length > DASH_FOLD && foldedFor !== `${mode}|${model.info?.path}`) {   // a big model starts folded
    foldedFor = `${mode}|${model.info?.path}`;
    const top = tree.kids.size === 1 && !tree.parts.length ? [...tree.kids.values()][0] : tree;
    for (const g of top.kids.values()) partGrpClosed.add(g.key);
  }
  el.innerHTML = `<div class="ptree">${[...tree.kids.values()].map(g => groupHtml(g, q)).join('')}${tree.parts.map(p => partRowHtml(p, q)).join('')}</div>`;
  el.querySelectorAll('.item[data-i]').forEach(it => {
    const p = model.parts[+it.dataset.i];
    it.querySelectorAll('[data-a=tog]').forEach(t => t.onclick = () => { if (it.classList.toggle('open')) partOpen.add(p.name); else partOpen.delete(p.name); });
    if (DASH) { it.querySelector('.t').onclick = e => dashPick(p, e.ctrlKey || e.metaKey || e.shiftKey); return; }
    it.querySelector('[data-a=vis]').onclick = () => { p.visible = !p.visible; applyPartLook(p); updateSection(); refreshPartIcons([p]); };
    it.querySelector('[data-a=disp]').onclick = e => showDispMenu(p, e.currentTarget);
    it.querySelector('[data-a=col]').onclick = e => showColorMenu(p, e.currentTarget);
    it.querySelector('[data-a=tr]').onclick = () => { p.transp = !p.transp; applyPartLook(p); refreshPartIcons([p]); };
  });
  const groups = new Map();
  (function index(g) { for (const k of g.kids.values()) { groups.set(k.key, k); index(k); } })(tree);
  partGroupEls = [];
  el.querySelectorAll('.pgrp').forEach(gEl => {
    const g = groups.get(gEl.dataset.g), parts = groupParts(g), head = gEl.querySelector(':scope > .ghead');
    partGroupEls.push({ head, parts });
    head.querySelector('[data-a=gtog]').onclick = () => { if (partGrpClosed.has(g.key)) partGrpClosed.delete(g.key); else partGrpClosed.add(g.key); gEl.classList.toggle('open'); fitPartRows(); };
    if (DASH) return;
    head.querySelector('[data-a=gvis]').onclick = () => { const v = !parts.some(p => p.visible); for (const p of parts) { p.visible = v; applyPartLook(p); } updateSection(); refreshPartIcons(parts); };
    head.querySelector('[data-a=gtr]').onclick = () => { const t = !parts.every(p => p.transp); for (const p of parts) { p.transp = t; applyPartLook(p); } refreshPartIcons(parts); };
  });
  fitPartRows();
  const size = model.bbox ? model.bbox.getSize(new THREE.Vector3()) : null;
  const faces = model.parts.reduce((s, p) => s + p.an.faces.length, 0), edges = model.parts.reduce((s, p) => s + p.an.edges.length, 0);
  $('modelInfo').innerHTML = size ? `Source: ${esc(model.source)}<br>Size: ${fmtn(size.x)} × ${fmtn(size.y)} × ${fmtn(size.z)} mm<br>Faces: ${faces}${DASH ? '' : `, edges: ${edges}`}<br><span class="mono">${esc(model.info?.path)}</span>` : '';
  renderMass();
}
