// CAD4Ai viewer part 03-view: camera, rendering, view cube, axis triad.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ========================================================== camera, views
function updateOrthoFrustum() {
  const w = view.clientWidth || 1, h = view.clientHeight || 1;
  const dist = camera === ortho ? ortho.position.distanceTo(controls.target) : persp.position.distanceTo(controls.target);
  const halfH = dist * Math.tan(THREE.MathUtils.degToRad(persp.fov / 2));
  ortho.left = -halfH * w / h; ortho.right = halfH * w / h; ortho.top = halfH; ortho.bottom = -halfH;
  ortho.updateProjectionMatrix();
}
function setOrtho(on) {
  const from = camera, to = on ? ortho : persp;
  if (from === to) return;
  to.position.copy(from.position); to.up.copy(from.up);
  if (on) { updateOrthoFrustum(); ortho.zoom = 1; ortho.updateProjectionMatrix(); }
  else {
    const dist = from.position.distanceTo(controls.target) / (ortho.zoom || 1);
    const dir = from.position.clone().sub(controls.target).normalize();
    to.position.copy(controls.target).addScaledVector(dir, dist);
  }
  camera = to; controls.object = to; controls.update();
  $('bOrtho').classList.toggle('on', on);
}
let anim = null;
function flyTo(pos, target, up, animate = true) {
  if (!animate) { camera.position.copy(pos); controls.target.copy(target); camera.up.copy(up); controls.update(); updateOrthoFrustum(); return; }
  anim = { t0: performance.now(), p0: camera.position.clone(), q0: controls.target.clone(), u0: camera.up.clone(), p1: pos, q1: target, u1: up };
}
function visibleSphere() {
  const box = new THREE.Box3();
  for (const p of model.parts) if (p.visible) box.union(p.bbox.clone().applyMatrix4(partWorldMatrix(p.index)));
  if (!DASH && cage.group) box.union(cage.group.surf.geometry.boundingBox.clone().applyMatrix4(cage.group.matrixWorld));   // its part is hidden
  if (box.isEmpty()) return new THREE.Sphere(model.center.clone(), model.radius);
  return box.getBoundingSphere(new THREE.Sphere());
}
const VIEWS = { iso: [0.9, -1.2, 0.85], front: [0, -1, 0], back: [0, 1, 0], left: [-1, 0, 0], right: [1, 0, 0], top: [0, -1e-4, 1], bottom: [0, 1e-4, -1] };
function setView(name, animate = true, dirOverride) {
  const s = visibleSphere();
  const dir = new THREE.Vector3(...(dirOverride || VIEWS[name] || VIEWS.iso)).normalize();
  const dist = s.radius / Math.sin(THREE.MathUtils.degToRad(persp.fov / 2)) * 1.25;
  if (camera === ortho) { ortho.zoom = 1; ortho.updateProjectionMatrix(); }
  const up = Math.abs(dir.z) > 0.99 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(0, 0, 1);
  flyTo(s.center.clone().addScaledVector(dir, dist), s.center.clone(), up, animate);
}
/** Clip planes for where the camera is now, before every frame. A tab restored with the default near plane (0.01 mm) left
 *  the depth buffer steps of 25 mm at 5 m: edges shone through plates and faces flickered. */
function fitDepth() {
  const d = camera.position.distanceTo(model.center), r = model.radius, look = camera.position.distanceTo(controls.target);
  if (camera === ortho) {
    const o = d + r * 12;
    if (Math.abs(ortho.far / o - 1) > 0.1) { ortho.near = -o; ortho.far = o; ortho.updateProjectionMatrix(); }
    return;
  }
  // the nearer the plane lies before the model, the finer the depth: from afar the front and back of a 1 mm sheet fell together and the
  // fill of a section came through the roof. Room is left for a door that opens; exploded parts are anywhere.
  const gap = model.bbox && !explode && !xplan.s ? model.bbox.distanceToPoint(camera.position) - r * 0.25 : 0;
  const near = Math.max(1e-5, look / 400, (d - r * 3) * 0.3, gap * 0.8), far = Math.max(d + r * 12, look * 2);
  if (Math.abs(persp.near / near - 1) > 0.1 || Math.abs(persp.far / far - 1) > 0.1) { persp.near = near; persp.far = far; persp.updateProjectionMatrix(); }
}
function fitTo(sphere) {
  const dir = camera.position.clone().sub(controls.target).normalize();
  const dist = Math.max(sphere.radius, model.radius * 0.05) / Math.sin(THREE.MathUtils.degToRad(persp.fov / 2)) * 1.3;
  flyTo(sphere.center.clone().addScaledVector(dir, dist), sphere.center.clone(), camera.up.clone());
}

// ============================================================== rendering
let needOutline = false;
// Frames are drawn while something can change: the camera moves, an animation runs, the user touches the page
// (and a moment after), a request comes back, or a part changes (invalidate()). An idle viewer draws a few frames
// a second instead of every frame (a 700-part assembly kept the GPU busy all the time); IDLE_FRAME_MS is also
// the most a change nobody announced can wait.
const IDLE_FRAME_MS = 250;
const BATCH = { min: 120, size: 100, rest: 400, maxTris: 12e6, layer: 7, on: true, parts: null, chunks: [] };   // 19-batch.js; here, because the first frame is drawn right below
let renderUntil = 0, lastFrame = 0;
const lastCamM = new THREE.Matrix4(), lastProjM = new THREE.Matrix4();
function invalidate(ms = 500) { renderUntil = Math.max(renderUntil, performance.now() + ms); }
for (const ev of ['pointerdown', 'pointermove', 'pointerup', 'wheel', 'keydown', 'keyup', 'input', 'change', 'click', 'resize', 'focus', 'visibilitychange'])
  addEventListener(ev, () => invalidate(1000), { capture: true, passive: true });
{
  const realFetch = window.fetch.bind(window);
  // the polls (every second or so) change the view only through loadModel / apply… which invalidate themselves
  const POLL = /\/api\/(latest|wait|annotations|variants|history|job)\b/;
  window.fetch = (...a) => realFetch(...a).finally(() => { if (!POLL.test(String(a[0]?.url ?? a[0]))) invalidate(800); });
}
(function loop() {
  if (DASH) return;
  requestAnimationFrame(loop);
  if (anim) {
    const k = Math.min(1, (performance.now() - anim.t0) / 320), e = 1 - Math.pow(1 - k, 3);
    camera.position.lerpVectors(anim.p0, anim.p1, e);
    controls.target.lerpVectors(anim.q0, anim.q1, e);
    camera.up.lerpVectors(anim.u0, anim.u1, e).normalize();
    if (k >= 1) anim = null;
    updateOrthoFrustum();
    invalidate(100);
  }
  tickMotion();
  controls.update();
  fitDepth();
  camera.updateMatrixWorld();
  const now = performance.now();
  const camMoved = !lastCamM.equals(camera.matrixWorld) || !lastProjM.equals(camera.projectionMatrix);
  if (!(camMoved || needOutline || measDirty || motion.playing || xplan.playing || now < renderUntil || now - lastFrame >= IDLE_FRAME_MS)) return;
  lastFrame = now; lastCamM.copy(camera.matrixWorld); lastProjM.copy(camera.projectionMatrix);
  if (camMoved) invalidate(200);   // trackball inertia and labels settle
  if (needOutline) { needOutline = false; buildOutline(); }
  if (anim) measDirty = true;
  if (measDirty) { measDirty = false; for (const m of measurements) drawMeasurement(m); }
  batchTick(now);
  drawFrame();
})();
function drawFrame() {
  renderMain();
  renderCube();
  renderTriad();
  labelRenderer.render(scene, camera);
  if (tool === 'comment') placeCard();   // the card stays at its place while the view turns
}
function renderMain() {
  if (section.on) sectionFrame();
  if (!display.ao || display.look === 'xray') { renderer.render(scene, camera); return; }
  if (!composer || gtao.camera !== camera) setupAO();
  gtao.normalMaterial.clippingPlanes = CLIP;   // the cut-away part must not darken the rest
  composer.render();
}
function setupAO() {
  // GTAOPass bakes the camera type in, so it is rebuilt when ortho/perspective switches
  composer?.dispose(); gtao?.dispose();
  const w = view.clientWidth, h = view.clientHeight;
  composer = new EffectComposer(renderer);
  renderPass = new RenderPass(scene, camera);
  gtao = new GTAOPass(scene, camera, w, h);
  gtao.updateGtaoMaterial({ radius: model.radius * 0.06, distanceExponent: 1.5, thickness: model.radius * 0.02, scale: 1.2, samples: 16 });
  gtao.blendIntensity = 0.85;
  composer.addPass(renderPass); composer.addPass(gtao); composer.addPass(new OutputPass());
  composer.setSize(w, h);
}
function placeSun() {
  const r = model.radius, c = model.center, b = model.bbox;
  sunLight.position.set(c.x + r * 1.4, c.y - r * 0.9, b.max.z + r * 2);
  sunLight.target.position.copy(c);
  const sc = sunLight.shadow.camera;
  sc.left = sc.bottom = -r * 1.8; sc.right = sc.top = r * 1.8; sc.near = 0.01; sc.far = r * 8; sc.updateProjectionMatrix();
  sunLight.shadow.normalBias = r * 0.002;
  ground.scale.setScalar(r * 8); ground.position.set(c.x, c.y, b.min.z - r * 0.001);
}

// ============================================================== view cube
// drawn into the top-right corner of the same canvas; click a face, edge or corner to turn the view
const CUBE = { size: 96, margin: 10 };
const cubeScene = new THREE.Scene();
const cubeCam = new THREE.OrthographicCamera(-0.95, 0.95, 0.95, -0.95, 0.1, 10);
const cubeMesh = (() => {
  const face = txt => {
    const c = document.createElement('canvas'); c.width = c.height = 128;
    const g = c.getContext('2d');
    g.fillStyle = SKIN3.cube[0]; g.fillRect(0, 0, 128, 128);
    g.strokeStyle = SKIN3.cube[1]; g.lineWidth = 6; g.strokeRect(3, 3, 122, 122);
    g.fillStyle = SKIN3.cube[2]; g.font = '600 25px system-ui, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText(txt, 64, 66);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
    return new THREE.MeshBasicMaterial({ map: t });
  };
  // BoxGeometry is Y-up: turned so that its +Y is world +Z (the model is Z-up)
  const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), ['Right', 'Left', 'Top', 'Bottom', 'Front', 'Back'].map(face));
  m.rotation.x = Math.PI / 2;
  const e = new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry), new THREE.LineBasicMaterial({ color: SKIN3.cube[3] }));
  m.add(e);
  return m;
})();
cubeScene.add(cubeMesh);
const cubeHl = new THREE.Mesh(new THREE.SphereGeometry(0.12, 16, 12), new THREE.MeshBasicMaterial({ color: C_SEL, depthTest: false }));
cubeHl.visible = false; cubeHl.renderOrder = 5;
cubeScene.add(cubeHl);
function cubeRect() { const w = view.clientWidth; return { x: w - CUBE.size - CUBE.margin, y: CUBE.margin, s: CUBE.size }; }
function renderCube() {
  if (!display.cube || !model.parts.length) return;
  const r = cubeRect(), h = view.clientHeight;
  cubeCam.position.copy(camera.position).sub(controls.target).normalize().multiplyScalar(4);
  cubeCam.up.copy(camera.up); cubeCam.lookAt(0, 0, 0);
  renderer.autoClear = false; renderer.clearDepth();
  renderer.setScissorTest(true);
  renderer.setScissor(r.x, h - r.y - r.s, r.s, r.s); renderer.setViewport(r.x, h - r.y - r.s, r.s, r.s);
  renderer.render(cubeScene, cubeCam);
  renderer.setScissorTest(false); renderer.setViewport(0, 0, view.clientWidth, h);
  renderer.autoClear = true;
}
// ========================================================= axis triad
// X/Y/Z arrows in the bottom-left corner, turning with the model (same camera direction as the view cube)
const TRIAD = { size: 84, margin: 6 };
const triadScene = new THREE.Scene();
const triadCam = new THREE.OrthographicCamera(-1.25, 1.25, 1.25, -1.25, 0.1, 10);
(() => {
  const label = (txt, col) => {
    const c = document.createElement('canvas'); c.width = c.height = 64;
    const g = c.getContext('2d');
    g.fillStyle = col; g.font = '700 44px system-ui, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText(txt, 32, 34);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthTest: false })); s.scale.setScalar(0.42); s.renderOrder = 2;
    return s;
  };
  const hx = n => '#' + n.toString(16).padStart(6, '0');
  for (const [txt, col, dir] of [['X', hx(SKIN3.axes[0]), [1, 0, 0]], ['Y', hx(SKIN3.axes[1]), [0, 1, 0]], ['Z', hx(SKIN3.axes[2]), [0, 0, 1]]]) {
    const d = new THREE.Vector3(...dir);
    const arrow = new THREE.ArrowHelper(d, new THREE.Vector3(), 0.82, col, 0.22, 0.12);
    arrow.line.material.linewidth = 2;
    triadScene.add(arrow);
    const l = label(txt, col); l.position.copy(d).multiplyScalar(1.02); triadScene.add(l);
  }
  triadScene.add(new THREE.Mesh(new THREE.SphereGeometry(0.06, 12, 8), new THREE.MeshBasicMaterial({ color: SKIN3.hub })));
})();
function renderTriad() {
  if (!display.triad || !model.parts.length) return;
  const h = view.clientHeight, s = TRIAD.size, x = TRIAD.margin, y = TRIAD.margin + 22;  // above the hint line
  triadCam.position.copy(camera.position).sub(controls.target).normalize().multiplyScalar(4);
  triadCam.up.copy(camera.up); triadCam.lookAt(0, 0, 0);
  renderer.autoClear = false; renderer.clearDepth();
  renderer.setScissorTest(true);
  renderer.setScissor(x, y, s, s); renderer.setViewport(x, y, s, s);
  renderer.render(triadScene, triadCam);
  renderer.setScissorTest(false); renderer.setViewport(0, 0, view.clientWidth, h);
  renderer.autoClear = true;
}
/** Direction of the cube face/edge/corner under the pointer, or null when it is not over the cube. */
function cubeDir(ev) {
  if (!display.cube || !model.parts.length) return null;
  const px = eventPx(ev), r = cubeRect();
  if (px.x < r.x || px.x > r.x + r.s || px.y < r.y || px.y > r.y + r.s) return null;
  raycaster.setFromCamera(new THREE.Vector2((px.x - r.x) / r.s * 2 - 1, -((px.y - r.y) / r.s * 2 - 1)), cubeCam);
  const hit = raycaster.intersectObject(cubeMesh, false)[0];
  if (!hit) return null;
  return hit.point.toArray().map(c => Math.abs(c) > 0.3 ? Math.sign(c) : 0);
}
controls.addEventListener('change', () => { if (camera === ortho) return; });
