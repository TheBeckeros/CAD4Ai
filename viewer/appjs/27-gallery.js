// CAD4Ai viewer part 27-gallery: the design variants of a model side by side, turned together, each with a line for what one
// thinks of it. One message goes to Claude: which one, and what to take from the others. Opened by the button beside the
// variants or by Claude (`cad4ai point M --variants --say "..."`).
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
var GAL = { on: false, tiles: [], dir: null, up: null, zoom: 1, same: true, r: null, raf: 0, words: {}, pick: null, title: '' };
const GAL_MAX = 12, GAL_EDGES = 150000;

/** One variant as a light scene: its parts in their colours, sharp edges drawn, nothing to pick. */
function galleryScene(srcs) {
  const sc = new THREE.Scene(), box = new THREE.Box3(), v = new THREE.Vector3();
  sc.background = scene.background.clone().lerp(new THREE.Color(0xffffff), 0.08);   // a black shade on the black ground was a hole
  let tris = 0;
  for (const src of srcs) tris += (src.mesh?.index ?? src.index).length / 3;
  srcs.forEach((src, i) => {
    const { positions, normals, index } = src.place ? src.place() : src;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    g.setIndex(new THREE.BufferAttribute(index, 1));
    if (normals) g.setAttribute('normal', new THREE.BufferAttribute(normals, 3)); else g.computeVertexNormals();
    const base = src.color || new THREE.Color(PALETTE[i % PALETTE.length]);
    const tinted = src.faceRanges?.some(f => f.color);
    if (tinted) {
      const col = new Float32Array(positions.length);
      for (const f of src.faceRanges) { const c = f.color || base; for (let t = f.first * 3; t < (f.last + 1) * 3; t++) { const k = index[t] * 3; col[k] = c.r; col[k + 1] = c.g; col[k + 2] = c.b; } }
      g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    }
    sc.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: tinted ? 0xffffff : base, vertexColors: tinted, roughness: 0.62, metalness: 0.05, side: THREE.DoubleSide })));
    if (tris < GAL_EDGES) sc.add(new THREE.LineSegments(new THREE.EdgesGeometry(g, 28), new THREE.LineBasicMaterial({ color: 0x16181a, transparent: true, opacity: 0.55 })));
    for (let k = 0; k < positions.length; k += 3) box.expandByPoint(v.fromArray(positions, k));
  });
  sc.add(new THREE.HemisphereLight(0xffffff, 0x3d3c38, 1.05));
  const light = new THREE.DirectionalLight(0xffffff, 1.7);
  sc.add(light, light.target);
  return { sc, light, box, tris, sphere: box.getBoundingSphere(new THREE.Sphere()) };
}
function galleryFree(t) { t.s?.sc.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); }); }

async function openGallery(title = '') {
  if (DASH || !model.info) return;
  await loadVariants();
  const items = (variants.items || []).slice(0, GAL_MAX);
  if (items.length < 2) return toast('There is only one design. Ask Claude for variants.', true);
  if (GAL.on) closeGallery();
  GAL.on = true; GAL.title = title; GAL.zoom = 1;
  GAL.pick = items.find(v => v.path === variants.chosen)?.label ?? null;
  GAL.dir = camera.position.clone().sub(controls.target).normalize(); GAL.up = camera.up.clone();
  const cols = Math.min(items.length, view.clientWidth < 620 ? 1 : items.length <= 4 ? 2 : items.length <= 9 ? 3 : 4);
  $('gal').style.display = 'flex';
  $('galTitle').textContent = title || `${items.length} variants of ${variants.base}`;
  $('galGrid').style.gridTemplateColumns = `repeat(${items.length === 3 ? 3 : cols}, minmax(0, 1fr))`;
  $('galGrid').querySelectorAll('.gt').forEach(e => e.remove());
  GAL.tiles = items.map((v, i) => {
    const el = document.createElement('div');
    el.className = 'gt';
    el.innerHTML = `<div class="gv" title="Drag turns all of them · wheel zooms · double click opens this one"><span class="gl">${'ABCDEFGHIJKL'[i]}</span><span class="gs muted">loading…</span></div>
      <div class="gf"><b title="${esc(v.name)}">${esc(v.label)}</b><span class="gd muted"></span><span class="grow"></span><button class="gp" title="This is the one to go on with">Take this one</button></div>
      <input class="gw" autocomplete="off" placeholder="What is good or bad about it?" value="${esc(GAL.words[v.path] || '')}">`;
    $('galGrid').append(el);
    const t = { v, el, letter: 'ABCDEFGHIJKL'[i], s: null };
    el.querySelector('.gw').oninput = e => { GAL.words[v.path] = e.target.value; };
    el.querySelector('.gw').onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') sendGallery(); if (e.key === 'Escape') e.target.blur(); };
    el.querySelector('.gp').onclick = () => { GAL.pick = GAL.pick === v.label ? null : v.label; galleryPicks(); };
    el.querySelector('.gv').ondblclick = () => { closeGallery(); openVariant(variants.items.indexOf(v)); };
    return t;
  });
  galleryPicks();
  if (!GAL.r) {
    GAL.r = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    GAL.r.domElement.className = 'gc';
    $('galGrid').prepend(GAL.r.domElement);
  }
  const mine = GAL.tiles;
  for (const t of mine) {     // one after the other: each picture shows as soon as it is there
    try {
      const srcs = /\.stl$/i.test(t.v.path) ? await readStl(t.v.path) : await readNativeParts(t.v.path, !/\.cad4ai$/i.test(t.v.path));
      if (GAL.tiles !== mine) return;
      t.s = galleryScene(srcs);
      const d = t.s.box.getSize(new THREE.Vector3());
      t.el.querySelector('.gs').textContent = '';
      t.el.querySelector('.gd').textContent = `${fmtn(d.x, 0)} × ${fmtn(d.y, 0)} × ${fmtn(d.z, 0)} mm · ${srcs.length} part${srcs.length > 1 ? 's' : ''}`;
    } catch (e) { t.el.querySelector('.gs').textContent = 'could not be loaded: ' + e.message; }
    galleryDraw();
  }
}
function closeGallery() {
  GAL.on = false;
  for (const t of GAL.tiles) galleryFree(t);
  GAL.tiles = [];
  $('gal').style.display = 'none';
  invalidate();
}
function galleryPicks() {
  for (const t of GAL.tiles) {
    const on = t.v.label === GAL.pick;
    t.el.classList.toggle('on', on);
    t.el.querySelector('.gp').textContent = on ? '★ This one' : 'Take this one';
  }
}
function galleryDraw() {
  if (!GAL.on || GAL.raf) return;
  GAL.raf = requestAnimationFrame(() => {
    GAL.raf = 0;
    if (!GAL.on) return;
    const grid = $('galGrid'), r = GAL.r, w = grid.scrollWidth, h = grid.scrollHeight, g0 = grid.getBoundingClientRect();
    r.setPixelRatio(devicePixelRatio); r.setSize(w, h);
    r.setScissorTest(false); r.setClearColor(0, 0); r.clear(); r.setScissorTest(true);
    const big = Math.max(...GAL.tiles.map(t => t.s?.sphere.radius || 0));
    for (const t of GAL.tiles) {
      if (!t.s) continue;
      const b = t.el.querySelector('.gv').getBoundingClientRect(), x = b.left - g0.left + grid.scrollLeft, y = h - (b.top - g0.top + grid.scrollTop) - b.height;
      const cam = new THREE.PerspectiveCamera(28, b.width / b.height, 1, 1e6), R = (GAL.same ? big : t.s.sphere.radius) || 1;
      const dist = R / Math.sin(THREE.MathUtils.degToRad(14)) / Math.min(1, b.width / b.height) * 1.02 / GAL.zoom;
      cam.position.copy(t.s.sphere.center).addScaledVector(GAL.dir, dist); cam.up.copy(GAL.up); cam.lookAt(t.s.sphere.center);
      cam.near = Math.max(dist - 3 * R, dist / 200); cam.far = dist + 3 * R; cam.updateProjectionMatrix();
      const side = new THREE.Vector3().crossVectors(GAL.up, GAL.dir).normalize();
      t.s.light.position.copy(cam.position).addScaledVector(side, -0.5 * dist).addScaledVector(GAL.up, 0.6 * dist); t.s.light.target.position.copy(t.s.sphere.center);
      r.setViewport(x, y, b.width, b.height); r.setScissor(x, y, b.width, b.height);
      r.render(t.s.sc, cam);
    }
  });
}
async function sendGallery() {
  const words = GAL.tiles.filter(t => (GAL.words[t.v.path] || '').trim()), all = $('galAll').value.trim(), pick = GAL.tiles.find(t => t.v.label === GAL.pick);
  if (!words.length && !all && !pick) return toast('Take one, or write what you like about them.', true);
  const lines = [`About the design variants of ${variants.base}, seen side by side${GAL.title ? ` ("${GAL.title}")` : ''}:`];
  if (pick) lines.push(`I take ${pick.letter} = ${pick.v.label} (${pick.v.path})${words.length ? ', with what is said about the others worked in' : ''}.`);
  else lines.push('None is taken yet; the next ones should follow from this:');
  for (const t of words) lines.push(`- ${t.letter} = ${t.v.label}: ${GAL.words[t.v.path].trim()}`);
  if (all) lines.push(`To all: ${all}`);
  const silent = GAL.tiles.filter(t => t !== pick && !words.includes(t)).map(t => t.v.label);
  if (silent.length) lines.push(`Nothing said about: ${silent.join(', ')}.`);
  $('galSend').disabled = true;
  try {
    if (pick && pick.v.path !== variants.chosen) await api('/api/variants/choose', { path: pick.v.path, quiet: true });
    await api('/api/ask', { text: lines.join('\n') });
    for (const t of GAL.tiles) delete GAL.words[t.v.path];
    $('galAll').value = '';
    toast('Sent to Claude ✔'); closeGallery(); loadVariants();
  } catch (e) { toast('Sending failed: ' + e.message, true); }
  finally { $('galSend').disabled = false; }
}
if (!DASH) {
  let drag = null;
  const grid = $('galGrid');
  grid.addEventListener('pointerdown', e => {
    if (!e.target.closest('.gv')) return;
    drag = { x: e.clientX, y: e.clientY }; grid.setPointerCapture?.(e.pointerId); e.preventDefault();
  });
  grid.addEventListener('pointermove', e => {
    if (!drag) return;
    const dx = (e.clientX - drag.x) * 0.008, dy = (e.clientY - drag.y) * 0.008;
    drag = { x: e.clientX, y: e.clientY };
    // about the vertical and the screen's horizontal, so that a product stays standing
    const z = new THREE.Vector3(0, 0, 1), side = new THREE.Vector3().crossVectors(GAL.up, GAL.dir).normalize();
    const turn = new THREE.Quaternion().setFromAxisAngle(z, -dx), tilt = new THREE.Quaternion().setFromAxisAngle(side, -dy);
    const next = GAL.dir.clone().applyQuaternion(tilt);
    if (Math.abs(next.z) < 0.995) GAL.dir.copy(next);
    GAL.dir.applyQuaternion(turn).normalize(); GAL.up.copy(z);
    galleryDraw();
  });
  for (const ev of ['pointerup', 'pointercancel']) grid.addEventListener(ev, () => { drag = null; });
  grid.addEventListener('wheel', e => { if (!e.target.closest('.gv')) return; e.preventDefault(); GAL.zoom = Math.min(8, Math.max(0.5, GAL.zoom * Math.exp(-e.deltaY * 0.0012))); galleryDraw(); }, { passive: false });
  grid.addEventListener('scroll', galleryDraw);
  new ResizeObserver(galleryDraw).observe(grid);
  $('varSide').onclick = () => openGallery();
  $('galX').onclick = closeGallery;
  $('galSend').onclick = sendGallery;
  $('galSame').onchange = e => { GAL.same = e.target.checked; galleryDraw(); };
  $('galAll').onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') sendGallery(); if (e.key === 'Escape') e.target.blur(); };
  addEventListener('keydown', e => { if (GAL.on && !/^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName)) { if (e.key === 'Escape') closeGallery(); e.stopImmediatePropagation(); } }, true);
}
