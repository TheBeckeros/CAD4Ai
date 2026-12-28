// CAD4Ai viewer part 02-model: model loading, model tabs.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ============================================================ model loading
const toThreeParts = raw => raw.map(p => ({
  ...p, color: p.color ? stepColor(p.color) : null,
  faceRanges: p.faceRanges.map(f => ({ first: f.first, last: f.last, color: f.color ? stepColor(f.color) : null })),
}));

// The server sends every model (a native one, or a STEP it converted once) in the v1 mesh pack.
// `held`: the meshes of the pack before ({tag, meshes: id -> mesh}): what the new pack only names is taken from there; it holds the new one's after.
function unpackMesh(buf, held = null) {
  const dv = new DataView(buf), hlen = dv.getUint32(0, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, hlen)));
  if (head.v === 2) return unpackMeshV2(buf, head, 4 + ((hlen + 3) & ~3), held);
  if (head.v !== 1) throw new Error('mesh cache version');
  let o = 4 + ((hlen + 3) & ~3);
  return head.parts.map(h => {
    const positions = new Float32Array(buf, o, h.np); o += 4 * h.np;
    let normals = null;
    if (h.nn >= 0) { normals = new Float32Array(buf, o, h.nn); o += 4 * h.nn; }
    const index = new Uint32Array(buf, o, h.ni); o += 4 * h.ni;
    return { name: h.name, path: h.path, color: h.color, positions, normals, index, faceRanges: h.fr.map(([first, last, color]) => ({ first, last, color })) };
  });
}
// v2: each mesh once (in its shape's frame) + parts that place it with a 3x4 matrix: copies are made here
function unpackMeshV2(buf, head, o, held) {
  const meshes = head.meshes.map(h => {
    if (h.have) {
      const g = held?.meshes.get(h.id);
      if (!g) throw new Error('a mesh of the pack is missing here');
      return { ...g, th: h.th };
    }
    const positions = new Float32Array(buf, o, h.np); o += 4 * h.np;
    const normals = h.nn >= 0 ? new Float32Array(buf, o, h.nn) : null; o += 4 * Math.max(h.nn, 0);
    const index = new Uint32Array(buf, o, h.ni); o += 4 * h.ni;
    return { id: h.id, positions, normals, index, fr: h.fr, th: h.th };
  });
  if (held) { held.tag = head.tag ?? ''; held.meshes = new Map(meshes.map(g => [g.id, g])); }
  return head.parts.map(p => {
    const g = meshes[p.mesh], m = p.m;
    return { name: p.name, path: p.path, color: p.color, mesh: g, m, sig: g.id ? JSON.stringify([g.id, m, p.color, p.fc]) : '',
      faceRanges: g.fr.map(([first, last], k) => ({ first, last, color: p.fc ? p.fc[k] : null })), place: () => placeMesh(g, m) };
  });
}
/** The vertices of a placed copy: {positions, normals, index, threads}. Made only for parts that are really built. */
function placeMesh(g, m) {
    const ident = m[0] === 1 && m[5] === 1 && m[10] === 1 && !m[1] && !m[2] && !m[3] && !m[4] && !m[6] && !m[7] && !m[8] && !m[9] && !m[11];
    // its own copy: a cable chain is bent in place (11-motion), the mesh stays for the next update of the model
    let positions = ident ? g.positions.slice() : null, normals = ident ? g.normals?.slice() ?? null : null;
    if (!ident) {
      positions = new Float32Array(g.positions.length);
      normals = g.normals ? new Float32Array(g.normals.length) : null;
      for (let i = 0; i < positions.length; i += 3) {
        const x = g.positions[i], y = g.positions[i + 1], z = g.positions[i + 2];
        positions[i] = m[0] * x + m[1] * y + m[2] * z + m[3];
        positions[i + 1] = m[4] * x + m[5] * y + m[6] * z + m[7];
        positions[i + 2] = m[8] * x + m[9] * y + m[10] * z + m[11];
        if (normals) {
          const a = g.normals[i], b = g.normals[i + 1], c = g.normals[i + 2];
          normals[i] = m[0] * a + m[1] * b + m[2] * c;
          normals[i + 1] = m[4] * a + m[5] * b + m[6] * c;
          normals[i + 2] = m[8] * a + m[9] * b + m[10] * c;
        }
      }
    }
    return { positions, normals, index: g.index, threads: placeThreads(g.th, m) };
}
// The analysis (faces, edges, corners) of each mesh in its own frame, kept over model updates: a copy only moves it.
let meshAn = new Map(), meshAnOld = new Map();
function analysisOf(src) {
  const g = src.mesh;
  if (!g?.id || !isRigid(src.m)) return analyzeMesh(src.positions, src.index, src.faceRanges);
  let an = meshAn.get(g.id) ?? meshAnOld.get(g.id);
  if (!an) an = analyzeMesh(g.positions, g.index, g.fr.map(([first, last]) => ({ first, last })));
  meshAn.set(g.id, an);
  return placeAnalysis(an, src.m);
}
const heldMeshes = { tag: '', meshes: new Map() };   // of the model on screen: an update of it brings only the new ones
async function readNativeParts(path, convert = false, held = null) {
  const q = new URLSearchParams({ path });
  if (convert) q.set('native', '1');
  if (held?.tag) q.set('have', held.tag);
  const r = await fetch('/api/meshcache?' + q, { cache: 'no-store' });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'Could not load the CAD4Ai mesh');
  const buf = await r.arrayBuffer();
  let parts;
  try { parts = unpackMesh(buf, held); }
  catch (e) {
    if (!held?.tag) throw e;
    held.tag = ''; held.meshes = new Map();     // whatever went wrong with the short way: everything anew
    return readNativeParts(path, convert, held);
  }
  if (!parts.length) throw new Error('The model has no solids');
  return toThreeParts(parts);
}

// pack colours are linear already (native.pack converts the sRGB values), three's working space
const stepColor = c => new THREE.Color(c[0], c[1], c[2]);
async function readStl(path) {
  const geo = new STLLoader().parse(await (await fetch('/api/file?path=' + encodeURIComponent(path), { cache: 'no-store' })).arrayBuffer());
  return [{ name: path.split(/[\\/]/).pop().replace(/\.stl$/i, ''), positions: Float32Array.from(geo.attributes.position.array), normals: null, index: null, faceRanges: null, color: null }];
}

/** The search tree of a mesh is made when something first asks for it: a model opens without waiting for all of them. */
function lazyBvh(geo) {
  let tree = null;
  Object.defineProperty(geo, 'boundsTree', { configurable: true, get: () => tree ??= new MeshBVH(geo), set: t => { tree = t; } });
}
const castSphere = new THREE.Sphere();
/** A ray that misses the part's sphere never makes its search tree. */
function partRaycast(rc, hits) {
  castSphere.copy(this.geometry.boundingSphere).applyMatrix4(this.matrixWorld);
  if (rc.ray.intersectsSphere(castSphere)) acceleratedRaycast.call(this, rc, hits);
}

function buildPart(src, i, count) {
  if (src.place) src = { ...src, ...src.place() };
  const an = analysisOf(src);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(src.positions, 3));
  geo.setIndex(new THREE.BufferAttribute(an.index.slice(), 1));   // its own copy: the BVH reorders it
  const nV = src.positions.length / 3;
  const faceId = new Float32Array(nV);
  for (let t = 0; t < an.nTri; t++) for (let k = 0; k < 3; k++) faceId[an.index[t * 3 + k]] = an.triFace[t];
  geo.setAttribute('faceId', new THREE.BufferAttribute(faceId, 1));
  geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(nV * 3).fill(1), 3));
  if (src.normals) geo.setAttribute('normal', new THREE.BufferAttribute(src.normals, 3));
  else geo.computeVertexNormals();
  geo.computeBoundingBox(); geo.computeBoundingSphere();
  lazyBvh(geo);

  // faces with their own STEP colour: the vertex colours carry them and the material goes white (see applyPartLook)
  const faceCols = src.faceRanges?.some(f => f.color) ? src.faceRanges.map(f => f.color) : null;
  const color = src.color ?? (faceCols ? faceCols.find(Boolean).clone() : new THREE.Color(count > 1 ? PALETTE[i % PALETTE.length] : BASE_COLOR));
  let baseCol = null;
  if (faceCols) {
    baseCol = new Float32Array(nV * 3);
    for (let t = 0; t < an.nTri; t++) {
      const c = faceCols[an.triFace[t]] ?? color;
      for (let k = 0; k < 3; k++) { const v = an.index[t * 3 + k]; baseCol[v * 3] = c.r; baseCol[v * 3 + 1] = c.g; baseCol[v * 3 + 2] = c.b; }
    }
    geo.attributes.color.array.set(baseCol);
  }
  // an open surface (a sheet) has no inside to hide its back faces: draw both sides
  const po = { stencilWrite: true, stencilZPass: THREE.ReplaceStencilOp, polygonOffset: true,   // stencil 0: no cut face here (25-section)
 polygonOffsetFactor: 1, polygonOffsetUnits: 1, ...(an.open ? { side: THREE.DoubleSide } : {}) };
  const mats = {
    shaded: new THREE.MeshStandardMaterial({ color, metalness: 0.15, roughness: 0.62, vertexColors: true, ...po }),
    matcap: new THREE.MeshMatcapMaterial({ color, matcap: MATCAP.clay, vertexColors: true, ...po }),
    xray: new THREE.MeshMatcapMaterial({ color, matcap: MATCAP.xray, vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide }),
  };
  if (src.threads) setThreads(geo, an, src.threads, Object.values(mats));
  const mat = mats[display.look] ?? mats.shaded;      // "real" gets its material in applyPartLook (30-real)
  const mesh = new THREE.Mesh(geo, mat);
  mesh.raycast = partRaycast;
  mesh.castShadow = mesh.receiveShadow = !an.open;   // a one-sided sheet shadowing itself gave dark blotches (acne)
  const cap = new THREE.Mesh(geo, capMaterial(i));   // the cut face (25-section)
  cap.onBeforeRender = () => cap.material.color.copy(mesh.material.color);
  cap.visible = false;
  // model edges
  const seg = [];
  for (const e of an.edges) for (let k = 1; k < e.points.length; k++) seg.push(...e.points[k - 1], ...e.points[k]);
  const eg = new THREE.BufferGeometry();
  eg.setAttribute('position', new THREE.Float32BufferAttribute(seg, 3));
  const edgesObj = new THREE.LineSegments(eg, new THREE.LineBasicMaterial({ color: SKIN3.edge }));
  edgesObj.renderOrder = 2;   // after the depth of the cut faces
  const group = new THREE.Group();
  group.add(mesh, cap, edgesObj);
  group.userData.part = i;
  mesh.userData.part = i;
  const pose = new THREE.Group();  // motion transform (Motion tab); identity in the home pose
  pose.matrixAutoUpdate = false;
  pose.add(group);
  const bb = geo.boundingBox;
  return {
    index: i, sig: src.sig ? partSig(src, i, count) : '', meshId: src.mesh?.id, name: src.name, threads: src.threads || null, path: src.path || [], an, geo, mesh, cap, edgesObj, group, pose, mat, mats, alert: false, baseCol, faceTint: !!baseCol, vtint: !!baseCol, paint: new Map(), paintRev: 0, vSig: '',
    // per-part display: '' follows the Display menu; a mesh without B-rep faces (STL, scan) with
    // thousands of estimated edges would be a black tangle, so it starts shaded without edges
    mode: !src.faceRanges && an.edges.length > 1500 ? 'shaded' : '',
    color: color.clone(), defaultColor: color.clone(), visible: true, transp: false,
    center: bb.getCenter(new THREE.Vector3()), bbox: bb.clone(), faceHl: new Map(),
  };
}

/** A part of the dashboard: what buildPart gives, from a row of /api/partslist, with nothing to draw. */
function buildLightPart(r, i, count) {
  const group = new THREE.Group(), bb = new THREE.Box3();
  if (r.bbox) bb.set(new THREE.Vector3(...r.bbox.slice(0, 3)), new THREE.Vector3(...r.bbox.slice(3)));
  else bb.set(new THREE.Vector3(), new THREE.Vector3());
  const color = r.color ? new THREE.Color(...r.color) : new THREE.Color(count > 1 ? PALETTE[i % PALETTE.length] : BASE_COLOR);
  const center = bb.getCenter(new THREE.Vector3());
  return {
    index: i, name: r.name, path: r.path || [], solids: r.n, an: { volume: r.vol, area: r.area, faces: { length: r.faces }, edges: [], open: false },
    group, pose: group, mesh: group, mode: '', color, defaultColor: color.clone(), visible: true, transp: false, alert: false,
    paint: new Map(), paintRev: 0, center, bbox: bb,
    massProps: { volume: r.vol, com: r.com ? new THREE.Vector3(...r.com) : center.clone(), inertia: [[0, 0, 0], [0, 0, 0], [0, 0, 0]] },
  };
}
async function readPartsList(path) {
  const r = await fetch('/api/partslist?path=' + encodeURIComponent(path), { cache: 'no-store' });
  const d = await r.json().catch(() => ({}));
  if (r.status === 415) dashNoList(path);
  if (!r.ok) throw new Error(d.error || 'Could not load the parts');
  return d.parts;
}

function partMaterials(p) { return [...Object.values(p.mats), p.cap.material, p.edgesObj.material]; }
function disposePart(p) {
  if (DASH) return;
  p.pose.removeFromParent();
  for (const g of p.faceHl.values()) g.dispose();
  p.faceHl.clear();
  p.geo.dispose(); p.edgesObj.geometry.dispose();
  for (const m of partMaterials(p)) m.dispose();
}
function disposeModel(next = []) {
  setHover(null);
  const keep = new Set(next);
  for (const p of model.parts) if (!keep.has(p)) disposePart(p);
  model.parts = [];
  model._byName = null;
}

// Keep the hierarchy in the key. Multi-solid leaves with identical paths and names
// have no persistent solid IDs in the mesh format, so use their order in that leaf.
const partSig = (src, i, count) => src.sig + (src.color || src.faceRanges?.some(f => f.color) ? '' : `|${count > 1 ? i % PALETTE.length : ''}`);
/** A part of the previous model that did not change, as if just built (the caller gives it its look and place). */
function reusePart(p, i) {
  p.index = p.group.userData.part = p.mesh.userData.part = i;
  p.color.copy(p.defaultColor);
  Object.assign(p, { visible: true, transp: false, alert: false, mode: '', vSig: '' });
  p.paint = new Map(); p.paintRev = 0;
  p.pose.matrix.identity(); p.pose.matrixWorldNeedsUpdate = true;
  p.group.position.set(0, 0, 0);
}
function stageParts(srcs) {
  const parts = [], counts = new Map(), before = new Map(DASH ? [] : model.parts.map(p => [p.stateKey, p])), kept = new Set();
  meshAnOld = meshAn; meshAn = new Map();
  try {
    for (const src of srcs) {
      const path = src.path || [], leaf = JSON.stringify([path, src.name]), ordinal = counts.get(leaf) || 0;
      const key = JSON.stringify([path, src.name, ordinal]), i = parts.length;
      counts.set(leaf, ordinal + 1);
      const old = src.sig && before.get(key);
      if (old && old.sig === partSig(src, i, srcs.length)) {
        kept.add(old); parts.push(old);
        if (src.mesh && meshAnOld.has(src.mesh.id)) meshAn.set(src.mesh.id, meshAnOld.get(src.mesh.id));
        continue;
      }
      const p = (DASH ? buildLightPart : buildPart)(src, i, srcs.length);
      p.stateKey = key;
      parts.push(p);
    }
    return parts;
  } catch (e) {
    for (const p of parts) if (!kept.has(p)) disposePart(p);
    throw e;
  }
}
function partState(saved, p) {
  // Projects saved before per-instance state used just the part name.
  return saved?.[p.stateKey] ?? (saved && Object.hasOwn(saved, p.name) ? saved[p.name] : undefined);
}

/** The page's part of a change's time line (cadtools/timeline.py): sent once the new picture is drawn. */
let pageTimes = null;
const pageMark = name => pageTimes?.push([name, Date.now()]);
function pageDrawn(info) {
  const ev = pageTimes;
  pageTimes = null;
  if (!ev || info.live || info.preview) return;
  const send = () => { ev.push([document.hidden ? 'hidden' : 'frame', Date.now()]); api('/api/timeline', { ms: info.mtimeMs, ev }).catch(() => { }); };
  if (document.hidden) send(); else requestAnimationFrame(() => requestAnimationFrame(send));   // a hidden page draws no frames
}
async function loadModel(info, keepCamera) {
  pageTimes = [['told', Date.now()]];
  if (model.info && tabKey(model.info.path) !== tabKey(info.path)) rememberTabCamera();
  $('loading').classList.add('on');
  let srcs, source, exact = false;
  // what else the server is asked for, together with the parts and not after them, one by one
  const refPath = info.path.replace(/\.(cad4ai|stl|step|stp)$/i, '.ref.stl'), hasRef = refPath !== info.path && !DASH;
  const refAnswer = hasRef ? fetch('/api/file?path=' + encodeURIComponent(refPath), { cache: 'no-store' }) : null;
  refAnswer?.catch(() => { });     // told where it is awaited
  const projectState = api('/api/project-state').catch(() => null);
  if (DASH) {
    srcs = await readPartsList(info.step || info.path);
    source = 'CAD4Ai (parts list, SolidCraft draws the model)';
    exact = true;
  } else if (info.format === 'cad4ai') {
    srcs = await readNativeParts(info.step || info.path, false, heldMeshes);
    source = 'CAD4Ai (exact faces and edges)';
    exact = true;
  } else try {
    if (info.step && info.stepMtimeMs >= info.mtimeMs - 120000) {
      srcs = await readNativeParts(info.step, true);   // the server converts the STEP once
      source = 'STEP (exact faces and edges)';
      exact = true;
    } else throw new Error('bez STEP');
  } catch (e) {
    srcs = await readStl(info.path); source = info.step ? 'STL (STEP failed to load)' : 'STL (estimated faces)';
  }
  // reference mesh (e.g. a scan) shown as an extra part: <model>.ref.stl next to the model
  if (hasRef) {
    const r = await refAnswer;
    if (r.ok) {
      const geo = new STLLoader().parse(await r.arrayBuffer());
      srcs = srcs.concat([{ name: refPath.split(/[\\/]/).pop().replace(/\.stl$/i, ''), positions: Float32Array.from(geo.attributes.position.array), normals: null, index: null, faceRanges: null, color: new THREE.Color(0x8fb4ff) }]);
    }
  }
  pageMark('fetched');
  const next = stageParts(srcs);  // the current scene stays intact if any part fails
  pageMark('staged');
  await seedProjectState(info, projectState);
  if (ghost.id && model.info && tabKey(model.info.path) !== tabKey(info.path)) clearGhost();
  if (!keepCamera) isolated = null;
  const keepVis = new Map(keepCamera ? model.parts.map(p => [p.stateKey, { visible: p.visible, color: p.color, transp: p.transp, mode: p.mode }]) : []);
  // a live build starts with few parts: the look of those not built yet waits for them
  // (a part first seen in it has no final colour yet: that comes with the saved model)
  if (keepCamera && model.keepLook) {
    for (const [n, k] of keepVis) if (!model.keepLook.get(n)?.color) k.color = null;
    for (const [n, k] of model.keepLook) if (!keepVis.has(n)) keepVis.set(n, k);
  }
  model.keepLook = info.live ? keepVis : null;
  const heldSel = keepCamera && !DASH && model.info?.path === info.path ? holdSelection() : [];
  clearSelection(); clearStrokes(true); clearMeasurements(true);
  const kept = new Set(model.parts);
  disposeModel(next);
  model.parts = next;
  model.reused = DASH ? 0 : next.reduce((n, p, i) => (kept.has(p) ? (reusePart(p, i), n + 1) : n), 0);
  if (!DASH) for (const p of model.parts) {
    for (const m of partMaterials(p)) clipMat(m);
    p.uncut = false;
    const k = keepVis.get(p.stateKey);
    if (k && keepCamera) { p.visible = k.visible; if (k.color) p.color.copy(k.color); p.transp = k.transp; p.mode = k.mode; applyPartLook(p); }
    scene.add(p.pose);
  }
  const box = new THREE.Box3();
  for (const p of model.parts) box.union(p.bbox);
  model.bbox = box;
  model.center = box.getCenter(new THREE.Vector3());
  model.radius = box.getBoundingSphere(new THREE.Sphere()).radius || 10;
  model.info = info; model.source = source; model.exact = exact;
  const size = box.getSize(new THREE.Vector3());
  const g = Math.pow(10, Math.ceil(Math.log10(Math.max(size.x, size.y, 1) * 2)));
  grid.scale.setScalar(g); grid.position.set(0, 0, box.min.z);
  axes.scale.setScalar(model.radius * 0.5);
  placeSun();
  anaState.thick.clear(); anaState.colliding = null; anaState.homeContacts = null;   // results of the previous model do not carry over
  anaState.livePairs = null;
  clearTimeout(anaState.liveTimer); anaState.liveTimer = null;
  applyExplode(); applyDisplay();
  if (!tabLoaded(info, keepCamera) && !keepCamera) setView('iso', false);
  if (pendingScene) { const s = pendingScene; pendingScene = null; applySceneState(keepCamera ? { scene: s.scene } : s); }
  updateSection(true);
  $('overlay').style.display = 'none';
  const vol = model.parts.reduce((s, p) => s + p.an.volume, 0);
  $('title').innerHTML = `<b>${esc(info.name)}</b><div class="d">${fmtn(size.x)} × ${fmtn(size.y)} × ${fmtn(size.z)} mm · volume ${fmtn(vol, 1)} mm³${model.parts.length > 1 ? ` · ${model.parts.length} parts` : ''}</div>`;
  $('src').textContent = (info.live ? (info.live.over != null ? `REBUILDING, ${info.live.over} part${info.live.over === 1 ? '' : 's'} changed so far, not saved · ` : `LIVE, ${info.live.n} parts, not saved · `) : info.preview ? 'PREVIEW, not saved · ' : '') + source;
  $('loading').classList.remove('on');
  if (!DASH) renderParts();   // loadPartsMeta draws them as well, in a moment
  renderSelection(); restoreSelection(heldSel); noteChanges(info); loadParams(); loadVersions(); loadNotes(true); loadMotion(); loadVariants(); loadExplode(); loadMarkers(); loadPartsMeta(); loadLooks(true);
  if (ghost.id) loadGhost(ghost.id);
  renderSavedViews(); restoreMeas(); restorePaint();
  if (!DASH) renderCuts();
  homeAfterLoad(info, keepCamera); thumbLater(); loadCages();
  invalidate(1500);
  pageMark('placed'); pageDrawn(info);
  if (paramT) {
    const tot = (performance.now() - paramT.t0 + paramT.script) / 1000;
    renderParamsState(`${paramT.preview ? 'Preview, not saved. ' : ''}Done in ${tot.toFixed(1)} s (script ${(paramT.script / 1000).toFixed(2)} s${paramT.warm === false ? ', cold start' : ''}, model reload ${((performance.now() - paramT.t0) / 1000).toFixed(1)} s): ${paramT.changes.join(', ')}`);
    if (!paramT.preview) afterRebuildChecks();   // the checks read the saved files
    paramT = null;
  }
  if (anaState.kind === 'collide') runCollisions(); else if (anaState.kind) runAnalysis();
}

// ============================================================== model tabs
// Open models as tabs along the bottom. A tab is just the model's path: switching calls /api/open, so
// parameters, notes, versions and paint go to that model's own files. The camera is kept per tab.
// Variants (name@label.cad4ai) share one tab that follows the variant picked.
const TABS_KEY = 'cadp.mtabs';
const tabKey = path => path.replace(/@[^\\/]*(\.(cad4ai|step|stp|stl))$/i, '$1').toLowerCase();
let mtabs = (() => { try { return JSON.parse(localStorage.getItem(TABS_KEY) || '[]'); } catch { return []; } })();
const saveTabs = () => { try { localStorage.setItem(TABS_KEY, JSON.stringify(mtabs)); } catch { /* per-viewer convenience */ } };
function tabCamera() {
  return { p: camera.position.toArray(), t: controls.target.toArray(), u: camera.up.toArray(), z: ortho.zoom };
}
function rememberTabCamera() {
  if (DASH) return;   // the tabs are shared with the 3D page: its cameras stay
  const t = model.info && mtabs.find(x => x.key === tabKey(model.info.path));
  if (t) { t.cam = tabCamera(); saveTabs(); }
}
/** After a model loaded: make sure it has a tab, mark it active; true when that tab had a camera to restore. */
function tabLoaded(info, keepCamera) {
  const key = tabKey(info.path);
  let t = mtabs.find(x => x.key === key);
  if (!t) { t = { key }; mtabs.push(t); if (mtabs.length > 20) mtabs.splice(0, mtabs.length - 20); }
  t.path = info.path; t.name = info.name.replace(/\.(cad4ai|step|stp|stl)$/i, '');
  let restored = false;
  if (!keepCamera && t.cam) {
    ortho.zoom = t.cam.z || 1; ortho.updateProjectionMatrix();
    flyTo(new THREE.Vector3(...t.cam.p), new THREE.Vector3(...t.cam.t), new THREE.Vector3(...t.cam.u), false);
    restored = true;
  }
  saveTabs(); renderTabs();
  return restored;
}
function renderTabs() {
  const el = $('mtabs'), cur = model.info && tabKey(model.info.path);
  el.innerHTML = mtabs.length < 2 && !cur ? '' : mtabs.map((t, i) => `<div class="mt ${t.key === cur ? 'on' : ''}" role="tab" aria-selected="${t.key === cur}" data-i="${i}" title="${esc(t.path)}"><span>${esc(t.name)}</span><button data-a="x" title="Close tab" aria-label="Close ${esc(t.name)}">✕</button></div>`).join('');
  el.querySelectorAll('.mt').forEach(d => {
    const t = mtabs[+d.dataset.i];
    d.onclick = e => { if (e.target.dataset.a === 'x') closeTab(t); else switchTab(t); };
    d.onauxclick = e => { if (e.button === 1) closeTab(t); };
  });
  el.querySelector('.mt.on')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}
async function switchTab(t) {
  if (model.info && tabKey(model.info.path) === t.key) return;
  rememberTabCamera();
  try { await api('/api/open', { path: t.path }); await checkLatest(); }
  catch (e) {
    toast('Could not open ' + t.name + ': ' + e.message, true);
    mtabs = mtabs.filter(x => x !== t); saveTabs(); renderTabs();
  }
}
function closeTab(t) {
  const i = mtabs.indexOf(t), active = model.info && tabKey(model.info.path) === t.key;
  mtabs.splice(i, 1); saveTabs();
  if (active && mtabs.length) switchTab(mtabs[Math.min(i, mtabs.length - 1)]);
  else renderTabs();
}
addEventListener('beforeunload', rememberTabCamera);

const LOAD_RETRY_MS = 15000;   // a state that failed to load is tried again after this long
let checking = null;
/** Look for a new model or changed side files now (also called right after a parameter rebuild). */
function checkLatest() { return checking ??= checkLatestOnce().finally(() => { checking = null; }); }
/** The server answers /api/wait the moment something changes, so a change shows at once and an idle page asks rarely.
 *  A hidden page only looks now and then (a browser keeps few connections per server), a headless one too: its virtual
 *  clock stands still while an answer is open. */
let waitSig = '';
async function poll() {
  await checkLatest();
  if (document.hidden || /Headless/.test(navigator.userAgent)) { setTimeout(poll, model.info?.live ? 250 : 1200); return; }
  try { waitSig = (await api('/api/wait?ms=3000&sig=' + waitSig)).sig; setTimeout(poll, 20); }
  catch { setTimeout(poll, 1200); }   // the server is restarting
}
async function checkLatestOnce() {
  try {
    const info = await api('/api/latest');
    const cur = model.info, said = info.said;
    delete info.said;
    const stamp = info.path + '|' + info.mtimeMs + '|' + info.stepMtimeMs, failed = model.failed;
    const waiting = !!failed && failed.stamp === stamp && Date.now() - failed.at < LOAD_RETRY_MS;   // this state failed a moment ago
    if (info.path && (!cur || info.path !== cur.path || info.mtimeMs !== cur.mtimeMs || info.stepMtimeMs !== cur.stepMtimeMs) && !waiting) {
      const same = !!cur && (info.path === cur.path || variantBase(info.path) === variantBase(cur.path));  // variants keep the camera
      try {
        await loadModel(info, same);
        model.failed = null;
        if (info.live) toast(info.live.over != null ? `Rebuilding: ${info.live.over} part${info.live.over === 1 ? '' : 's'} changed so far` : `LIVE: ${info.live.part ?? ''} (${info.live.n})`);
        else if (same && info.path === cur.path) toast('Model updated');
      } catch (err) {
        // model.info stays what is drawn: the scene still shows the previous model, so its identity (tabs, markers,
        // save, version history) must not jump to the one that failed. The failed state is tried again later.
        console.error(err);
        $('loading').classList.remove('on');
        model.failed = { stamp, at: Date.now() };
        if (!failed || failed.stamp !== stamp) toast('Could not load the model: ' + err.message, true);
      }
    } else if (cur && info.path === cur.path && (info.motionMtimeMs !== cur.motionMtimeMs || info.explodeMtimeMs !== cur.explodeMtimeMs || info.partsMtimeMs !== cur.partsMtimeMs)) {
      const m = info.motionMtimeMs !== cur.motionMtimeMs, x = info.explodeMtimeMs !== cur.explodeMtimeMs, pm = info.partsMtimeMs !== cur.partsMtimeMs;
      model.info = info; if (m) loadMotion(); if (x) loadExplode(); if (pm) { loadPartsMeta(); loadLooks(true); }
    }
    if (model.info?.path === info.path) try { showSaid(info.live ? null : said); } catch (e) { console.error(e); }
  } catch (e) { /* server is restarting */ }
}
