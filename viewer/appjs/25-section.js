// CAD4Ai viewer part 25-section: the cut face (fill, hatching), the handle that drags the plane, saved cuts.
// Classic script (shares the global scope with the other parts); see appjs/README.md. The planes themselves: 06-parts.
'use strict';
// ---- the cut face. A back face of a closed part seen through the cut is where its material was cut. The shader follows the view ray of such
// a pixel back to the plane that cut it (colour and hatching are those of the plane), so nothing is computed when the plane moves,
// and big models draw it from the merged chunks (19-batch) like everything else. Which back face is seen is decided at its own depth: moved to
// the plane first, the fill came through closed walls. The stencil keeps the pixels that show a cut (parts write 0, cuts 1), capDepth then
// puts the plane's depth there, and the edges drawn after it (renderOrder 2) disappear behind the cut.
const CAP = { uCapColor: { value: new THREE.Color('#d97757') }, uCapPart: { value: 1 }, uHatch: { value: 0 } };
const CAP_CODE = `
  vec3 capV = -vClipPosition, capDir = isOrthographic ? vec3(0., 0., -1.) : capV;
  float capS = -1e30; vec3 capN = vec3(0., 0., 1.);
  for (int i = 0; i < NUM_CLIPPING_PLANES; i++) {
    vec4 pl = clippingPlanes[i];
    float along = dot(pl.xyz, capDir);
    if (along > 1e-9) { float s = -(dot(pl.xyz, capV) + pl.w) / along; if (s > capS) { capS = s; capN = pl.xyz; } }
  }
  capS = capS < -1e29 ? 0. : min(capS, 0.);
  diffuseColor.rgb = uCapPart > .5 ? diffuseColor.rgb * vColor * .86 : uCapColor;
  if (uHatch > 0.) {
    vec3 dirW = isOrthographic ? -vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]) : vCapW - cameraPosition;
    vec3 q = vCapW + capS * dirW, n = normalize(capN * mat3(viewMatrix));
    vec3 u = normalize(cross(abs(n.z) > .9 ? vec3(1., 0., 0.) : vec3(0., 0., 1.), n)), w = cross(n, u);
    float id = floor((uCapK < 0. ? vCapK : uCapK) + .5), k = mod(id, 6.);
    float ang = k < 1. ? .7854 : k < 2. ? 2.3562 : k < 3. ? .5236 : k < 4. ? 2.0944 : k < 5. ? 1.0472 : 2.618;
    float c = (dot(q, u) * cos(ang) + dot(q, w) * sin(ang)) / uHatch, fw = fwidth(c);
    float d = abs(fract(c) - .5) / max(fw, 1e-6);
    diffuseColor.rgb *= mix(1., .55, (1. - smoothstep(.45, 1.25, d)) * (1. - smoothstep(.3, .6, fw)));
  }`;
/** k: number of the part (its hatching angle), -1 = every vertex carries its own (merged chunks). */
function capShader(s, k) {
  Object.assign(s.uniforms, CAP, { uCapK: { value: k } });
  s.vertexShader = 'attribute float capK; varying float vCapK; varying vec3 vCapW;\n' + s.vertexShader.replace('#include <project_vertex>',
    '#include <project_vertex>\n vCapK = capK; vCapW = (modelMatrix * vec4(transformed, 1.)).xyz;');
  s.fragmentShader = 'uniform vec3 uCapColor; uniform float uCapPart, uHatch, uCapK; varying float vCapK; varying vec3 vCapW;\n'
    + s.fragmentShader.replace('#include <color_fragment>', '#if NUM_CLIPPING_PLANES > 0\n' + CAP_CODE + '\n#endif');
}
function capMaterial(k) {
  const m = clipMat(new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, stencilWrite: true, stencilRef: 1, stencilZPass: THREE.ReplaceStencilOp,
    polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: -4 }));   // as the parts, a hair before the front of a part that touches it
  m.onBeforeCompile = s => capShader(s, k);
  m.customProgramCacheKey = () => 'cad4ai-cap';
  return m;
}
const capMerged = capMaterial(-1);   // one for all chunks
capMerged.visible = false;
/** The cut faces of a merged chunk: the same mesh once more. */
function capOf(geo) { return new THREE.Mesh(geo, capMerged); }
const CAP_PLANES = 16;
const capDepth = new THREE.Mesh(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3)), new THREE.ShaderMaterial({
  uniforms: { uPl: { value: Array.from({ length: CAP_PLANES }, () => new THREE.Vector4()) }, uN: { value: 0 }, uP: { value: new THREE.Matrix4() } },
  vertexShader: 'varying vec2 vNdc; void main() { vNdc = position.xy; gl_Position = vec4(position.xy, 0., 1.); }',
  fragmentShader: `uniform vec4 uPl[${CAP_PLANES}]; uniform int uN; uniform mat4 uP; varying vec2 vNdc;
    void main() {
      bool flat_ = uP[3][3] > .5;
      vec3 o = flat_ ? vec3((vNdc.x - uP[3][0]) / uP[0][0], (vNdc.y - uP[3][1]) / uP[1][1], 0.) : vec3(0.);
      vec3 d = flat_ ? vec3(0., 0., -1.) : vec3((vNdc.x + uP[2][0]) / uP[0][0], (vNdc.y + uP[2][1]) / uP[1][1], -1.);
      float s = -1e30;
      for (int i = 0; i < ${CAP_PLANES}; i++) { if (i >= uN) break; float k = dot(uPl[i].xyz, d); if (k > 1e-9) s = max(s, -(dot(uPl[i].xyz, o) + uPl[i].w) / k); }
      if (s < (flat_ ? -1e29 : 1e-6)) discard;
      vec4 c = uP * vec4(o + s * d, 1.);
      gl_FragDepth = clamp(c.z / c.w * .5 + .5, 0., 1.);
      gl_FragColor = vec4(0.);
    }`,
  colorWrite: false, depthFunc: THREE.AlwaysDepth, stencilWrite: true, stencilRef: 1, stencilFunc: THREE.EqualStencilFunc }));
capDepth.frustumCulled = false; capDepth.renderOrder = 1; capDepth.visible = false; capDepth.raycast = () => {};
scene.add(capDepth);
const capPl = new THREE.Plane();
function capDepthFrame() {
  capDepth.visible = capMerged.visible && (!display.ao || display.look === 'xray') && CLIP.length <= CAP_PLANES;   // the buffers of ambient occlusion have no stencil
  if (!capDepth.visible) return;
  const u = capDepth.material.uniforms;
  u.uN.value = CLIP.length; u.uP.value.copy(camera.projectionMatrix);
  CLIP.forEach((pl, i) => { capPl.copy(pl).applyMatrix4(camera.matrixWorldInverse); u.uPl.value[i].set(capPl.normal.x, capPl.normal.y, capPl.normal.z, capPl.constant); });
}

const secLook = { fill: 'part', hatch: true, plane: true, outline: true, cap: true, color: '#d97757' };
try { Object.assign(secLook, JSON.parse(localStorage.getItem('cadp.secLook') || '{}')); } catch { /* defaults */ }
function applySecLook(save) {
  if (save) {
    Object.assign(secLook, { fill: $('secFill').value, hatch: $('secHatch').checked, plane: $('secPlane').checked, outline: $('secOutline').checked, cap: $('secCap').checked, color: $('secCapColor').value });
    try { localStorage.setItem('cadp.secLook', JSON.stringify(secLook)); } catch { /* per-viewer convenience */ }
  } else {
    $('secFill').value = secLook.fill; $('secHatch').checked = secLook.hatch; $('secPlane').checked = secLook.plane;
    $('secOutline').checked = secLook.outline; $('secCap').checked = secLook.cap; $('secCapColor').value = secLook.color;
  }
  CAP.uCapPart.value = secLook.fill === 'part' ? 1 : 0;
  CAP.uCapColor.value.set(secLook.color);
  $('secCapColor').style.display = secLook.fill === 'part' ? 'none' : '';
}

// ---- parts the plane leaves whole (a drawing never cuts bolts, shafts and pins lengthwise)
const isWhole = p => section.whole.has(p.stateKey) || (section.wholeFast && partInfo(p).type === 'fastener');
function applyWhole() {
  for (const p of model.parts) {
    const on = isWhole(p);
    if (!!p.uncut === on) continue;
    p.uncut = on;
    for (const m of partMaterials(p)) m.clippingPlanes = on ? null : CLIP;
  }
  const n = section.whole.size;
  $('secWholeN').textContent = n ? `${n} part${n === 1 ? '' : 's'} left whole` : '';
  $('secWholeClear').style.display = n ? '' : 'none';
}

// ---- side: the half towards the camera goes, so the cut face is what one sees
function faceCut() { section.flip = sectionNormal().dot(camera.getWorldDirection(new THREE.Vector3())) < 0; $('secFlip').classList.toggle('on', section.flip); }

// ---- handle in the view: an arrow on the plane, six of them on the box
const secHandles = [];
{
  const line = new THREE.CylinderGeometry(0.05, 0.05, 0.9, 10).translate(0, 0.45, 0), tip = new THREE.ConeGeometry(0.17, 0.42, 18).translate(0, 1.05, 0), ball = new THREE.SphereGeometry(0.15, 18, 12);
  for (let i = 0; i < 6; i++) {
    const m = new THREE.MeshBasicMaterial({ color: 0x8fb4ff, depthTest: false, transparent: true, opacity: 0.95 }), g = new THREE.Group();
    for (const geo of [line, tip, ball]) { const o = new THREE.Mesh(geo, m); o.renderOrder = 11; g.add(o); }
    g.visible = false; scene.add(g);
    secHandles.push({ g, m, n: new THREE.Vector3(), key: null });
  }
}
let secGrab = null, secHot = null;
const pxSize = at => (camera === ortho ? (ortho.top - ortho.bottom) / ortho.zoom : 2 * Math.max(1e-6, viewDepth(at)) * Math.tan(THREE.MathUtils.degToRad(persp.fov / 2))) / Math.max(1, view.clientHeight);
/** Before a frame, while the section is on. */
function sectionFrame() {
  capDepthFrame();
  const size = pxSize(controls.target);
  CAP.uHatch.value = secLook.hatch ? Math.pow(2, Math.round(Math.log2(size * 9))) : 0;   // the same density at any zoom, in steps: it does not crawl
  const show = secLook.plane && model.parts.length > 0, box = section.mode === 'box', c = section.box.getCenter(new THREE.Vector3());
  secHandles.forEach((h, i) => {
    h.g.visible = show && (box || i === 0);
    if (!h.g.visible) return;
    if (box) {
      const a = 'xyz'[i >> 1], e = i & 1 ? 'max' : 'min';
      h.key = { a, e }; h.n.set(0, 0, 0)[a] = i & 1 ? 1 : -1;
      h.g.position.copy(c)[a] = section.box[e][a];
    } else {
      h.key = null; h.n.copy(section.plane.normal).negate();
      const at = secPlaneMesh.position, s = at.clone().project(camera);
      h.g.position.copy(at);
      if (Math.abs(s.x) > 0.85 || Math.abs(s.y) > 0.85 || s.z > 1) section.plane.projectPoint(controls.target, h.g.position);   // zoomed in: where one looks
    }
    h.g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), h.n);
    h.g.scale.setScalar(pxSize(h.g.position) * 46);
    h.m.color.set(h === secGrab?.h || h === secHot ? 0xf0c27a : 0x8fb4ff);
  });
}
function secHandleAt(ev) {
  if (!section.on || !secLook.plane || tool !== 'select') return null;
  const px = eventPx(ev), a = new THREE.Vector3();
  for (const h of secHandles) {
    if (!h.g.visible) continue;
    const s0 = toScreen(h.g.position, px), s1 = toScreen(a.set(0, 1.25, 0).applyMatrix4(h.g.matrixWorld), px);
    if (s0.z > 1) continue;
    const dx = s1.x - s0.x, dy = s1.y - s0.y, t = THREE.MathUtils.clamp(((px.x - s0.x) * dx + (px.y - s0.y) * dy) / (dx * dx + dy * dy || 1), 0, 1);
    if (Math.hypot(s0.x + t * dx - px.x, s0.y + t * dy - px.y) < 11) return h;
  }
  return null;
}
function startSecDrag(ev) {
  const h = ev.button === 0 && secHandleAt(ev);
  if (!h) return false;
  const px = eventPx(ev), size = pxSize(h.g.position), p0 = toScreen(h.g.position, px), p1 = toScreen(h.g.position.clone().addScaledVector(h.n, size * 40), px);
  let sx = (p1.x - p0.x) / (size * 40), sy = (p1.y - p0.y) / (size * 40);   // px per mm along the arrow
  if (Math.hypot(sx, sy) < 0.25 / size) { sx = 0; sy = -1 / size; }        // it points at the viewer: up = along it
  secGrab = { h, id: ev.pointerId, x: px.x, y: px.y, sx, sy, step: Math.pow(10, Math.floor(Math.log10(size * 2))), from: h.key ? section.box[h.key.e][h.key.a] : section.d, sign: h.key ? h.n[h.key.a] : h.n.dot(sectionNormal()) };
  try { cvs.setPointerCapture(ev.pointerId); } catch { /* synthetic pointer */ }
  return true;
}
function moveSecDrag(ev) {
  const g = secGrab;
  if (!g || ev.pointerId !== g.id) return false;
  const px = eventPx(ev), mm = ((px.x - g.x) * g.sx + (px.y - g.y) * g.sy) / (g.sx * g.sx + g.sy * g.sy) * g.sign;
  const step = ev.shiftKey ? g.step * 10 : g.step, v = Math.round((g.from + mm) / step) * step;
  if (g.h.key) {
    const { a, e } = g.h.key, b = section.box;
    b[e][a] = e === 'min' ? Math.min(v, b.max[a] - 1e-3) : Math.max(v, b.min[a] + 1e-3);
  } else section.d = v;
  updateSection();
  return true;
}
function endSecDrag(ev) {
  if (!secGrab || ev.pointerId !== secGrab.id) return false;
  secGrab = null;
  if (section.mode === 'box') renderSecBox();
  invalidate();
  return true;
}
// on the element around the canvas: before the drag of a joint and the camera controls
view.addEventListener('pointerdown', ev => { if (ev.target === cvs && model.parts.length && !cubeDir(ev) && startSecDrag(ev)) ev.stopPropagation(); }, true);
view.addEventListener('pointermove', ev => {
  if (ev.target !== cvs) return;
  if (moveSecDrag(ev)) { ev.stopPropagation(); return; }
  if (ev.buttons || !section.on) { secHot = null; return; }
  secHot = secHandleAt(ev);
  if (secHot) { ev.stopPropagation(); setHover(null); cvs.style.cursor = 'grab'; $('hover').textContent = 'Drag to move the cut · Shift = bigger steps'; }
}, true);
for (const t of ['pointerup', 'pointercancel']) view.addEventListener(t, ev => { if (endSecDrag(ev)) ev.stopPropagation(); }, true);

// ---- the state of a cut as data: saved cuts, saved views, projects, reload of the page
function sectionState() {
  return { on: section.on, mode: section.mode, flip: section.flip, d: section.d, n: section.n.toArray(), az: section.az, el: section.el, slab: section.slab,
    box: section.box.isEmpty() ? null : [section.box.min.toArray(), section.box.max.toArray()], extra: section.extra.map(e => ({ n: e.plane.normal.toArray(), c: e.plane.constant, on: e.on })),
    whole: [...section.whole], wholeFast: section.wholeFast };
}
function applySectionState(s) {
  if (!s) return;
  Object.assign(section, { mode: s.mode || 'z', flip: !!s.flip, d: +s.d || 0, az: +s.az || 0, el: s.el ?? 90, slab: +s.slab || 0, wholeFast: !!s.wholeFast, whole: new Set(s.whole || []) });
  section.n.fromArray(s.n || [0, 0, 1]);
  if (s.box) { section.box.min.fromArray(s.box[0]); section.box.max.fromArray(s.box[1]); }
  section.extra = (s.extra || []).map(e => ({ plane: new THREE.Plane(new THREE.Vector3(...e.n), e.c), on: e.on !== false }));
  syncSecMode(); renderSecExtra(); if (section.mode === 'box') renderSecBox();
  setSectionOn(!!s.on);
}
const cutsKey = () => 'cadp.cuts:' + (model.info?.path || '');
function savedCuts() { try { return JSON.parse(localStorage.getItem(cutsKey()) || '[]'); } catch { return []; } }
function storeCuts(v) { try { localStorage.setItem(cutsKey(), JSON.stringify(v)); } catch { toast('This browser does not allow saving cuts.', true); } renderCuts(); }
function renderCuts() {
  $('secCuts').innerHTML = savedCuts().map((c, i) => `<div class="row" style="margin:2px 0"><button class="grow" data-i="${i}" data-a="go" style="justify-content:flex-start">${esc(c.name)}</button><button class="icon" data-i="${i}" data-a="rm" title="Delete" aria-label="Delete ${esc(c.name)}">✕</button></div>`).join('');
  $('secCuts').querySelectorAll('button').forEach(b => b.onclick = () => {
    const all = savedCuts(), c = all[+b.dataset.i];
    if (b.dataset.a === 'rm') { all.splice(+b.dataset.i, 1); storeCuts(all); } else applySectionState({ ...c.cut, on: true });
  });
}
$('secSave').onclick = () => {
  if (!section.on) return toast('Turn the section on first.', true);
  const all = savedCuts(), at = section.mode === 'box' ? 'Box' : section.mode === 'face' || section.mode === 'custom' ? `Plane ${fmtn(section.d)}` : `${section.mode.toUpperCase()} ${fmtn(section.d)}`;
  storeCuts([...all, { name: $('secName').value.trim() || at + (section.slab ? ` · slice ${fmtn(section.slab)}` : ''), cut: sectionState() }]);
  $('secName').value = '';
};
$('secName').onkeydown = e => { if (e.key === 'Enter') $('secSave').click(); };

// ---- controls
/** One step: the chosen one, or a round number near 1/200 of the range. */
function secStep() {
  const v = $('secStep').value;
  if (v !== 'auto') return +v;
  const [lo, hi] = sectionRange(sectionNormal()), x = Math.max(1e-3, (hi - lo) / 200), p = Math.pow(10, Math.floor(Math.log10(x)));
  return p * (x / p < 2 ? 1 : x / p < 5 ? 2 : 5);
}
function moveCut(k) { if (!section.on || section.mode === 'box') return; section.d += k * secStep(); updateSection(); }
$('secMinus').onclick = () => moveCut(-1);
$('secPlus').onclick = () => moveCut(1);
$('secLook').onclick = () => {
  if (!section.on) return toast('Turn the section on first.', true);
  setView('', true, section.plane.normal.clone().negate().toArray());
};
$('secMid').onclick = () => {
  if (!selection.length) return toast('Select a part, face or edge first (S).', true);
  const n = sectionNormal(), c = selection.map(s => pickSphere(s).center.dot(n));
  section.d = c.reduce((a, b) => a + b, 0) / c.length;
  if (section.on) updateSection(); else setSectionOn(true);
};
$('secSlabOn').onchange = $('secSlab').onchange = () => { section.slab = $('secSlabOn').checked ? Math.max(1e-3, +$('secSlab').value || 1) : 0; if (section.on) updateSection(); else setSectionOn(true); };
$('secWholeFast').onchange = e => { section.wholeFast = e.target.checked; updateSection(true); };
$('secWholeSel').onclick = () => {
  if (!selection.length) return toast('Select the parts first (S, Shift adds more).', true);
  for (const s of selection) section.whole.add(model.parts[s.part].stateKey);
  updateSection(true);
};
$('secWholeClear').onclick = () => { section.whole.clear(); updateSection(true); };
for (const id of ['secPlane', 'secOutline', 'secCap', 'secHatch', 'secFill']) $(id).onchange = () => { applySecLook(true); updateSection(); };
$('secCapColor').oninput = () => { applySecLook(true); invalidate(); };
applySecLook();
