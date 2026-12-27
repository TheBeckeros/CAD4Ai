// CAD4Ai viewer part 09-modal: note modal.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// =================================================================== note
let modalOpts = {};
function sampled(points, max) { const step = Math.max(1, Math.ceil(points.length / max)); return points.filter((_, i) => i % step === 0 || i === points.length - 1).map(p => p.map(r2)); }
function strokeData() {
  const camDir = controls.target.clone().sub(camera.position).normalize();
  const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(camDir, controls.target);
  return strokes.map((s, i) => {
    // off-model points: where the screen ray meets the plane through the view centre
    const pts = s.hits.length ? s.hits.map(h => h.local) : s.misses.map(([x, y]) => {
      raycaster.setFromCamera(ndc.set(x * 2 - 1, -y * 2 + 1), camera);
      const p = raycaster.ray.intersectPlane(plane, new THREE.Vector3());
      return p ? [p.x, p.y, p.z] : null;
    }).filter(Boolean);
    if (!pts.length) pts.push(arr(controls.target));
    const b = new THREE.Box3().setFromPoints(pts.map(p => new THREE.Vector3(...p)));
    const n = s.hits.reduce((a, h) => [a[0] + h.normal[0], a[1] + h.normal[1], a[2] + h.normal[2]], [0, 0, 0]);
    const counts = {};
    for (const h of s.hits) counts[h.part] = (counts[h.part] || 0) + 1;
    const part = Object.keys(counts).sort((a, b) => counts[b] - counts[a])[0];
    return {
      index: i + 1, color: s.color, part: part !== undefined ? model.parts[part].name : null, pointCount: pts.length,
      onModel: r2(s.hits.length / s.screen.length),
      center: arr(b.getCenter(new THREE.Vector3())), bboxMin: arr(b.min), bboxMax: arr(b.max),
      avgNormal: (s.hits.length ? v3.norm(n) : arr(camDir.clone().negate())).map(r2), points: sampled(pts, 40),
    };
  });
}
function featureData() {
  return selection.map((s, i) => {
    const p = model.parts[s.part];
    const inf = entityInfo(s);
    const f = { index: i + 1, type: s.type, part: p.name, title: inf.title, description: inf.desc, ...talkData(s) };
    if (s.type === 'face') {
      const fa = p.an.faces[s.id];
      Object.assign(f, { surface: fa.type, centroid: fa.centroid.map(r2), normal: fa.type === 'plane' ? fa.normal.map(r2) : undefined, area: r2(fa.area), point: s.local.map(r2) });
      if (fa.type === 'cylinder') Object.assign(f, { axis: fa.axis.map(r2), center: fa.center.map(r2), diameter: r2(2 * fa.radius), inner: fa.inner });
      const pts = [], stride = Math.max(1, Math.floor(fa.tris.length / 6));
      for (let i = 0; i < fa.tris.length && pts.length < 6; i += stride) {
        const t = fa.tris[i];
        const c = [0, 1, 2].map(a => r2([0, 1, 2].reduce((s, k) => s + p.geo.attributes.position.array[p.an.index[t * 3 + k] * 3 + a], 0) / 3));
        pts.push(c);
      }
      f.samples = pts;
    } else if (s.type === 'edge') {
      const e = p.an.edges[s.id];
      Object.assign(f, { curve: e.type, length: r2(e.length), points: sampled(e.points, 24) });
      if (e.center) Object.assign(f, { center: e.center.map(r2), diameter: r2(2 * e.radius), normal: e.normal.map(r2) });
    } else if (s.type === 'vertex') f.point = p.an.verts[s.id].p.map(r2);
    else if (s.type === 'part') { const b = p.bbox; f.bboxMin = arr(b.min); f.bboxMax = arr(b.max); f.volume = r2(p.an.volume); }
    return f;
  });
}
function measureData(onlyId) {
  return measurements.filter(m => onlyId === undefined || m.id === onlyId).map(m => ({ index: m.id, kind: m.kind, value: r2(m.value), text: m.text, refs: m.refs, from: m.a.p.map(r2), to: m.b.p.map(r2), comp: m.comp?.map(r2) }));
}
function openNote(opts = {}) {
  if (!model.info) return toast('No model is loaded.', true);
  modalOpts = opts;
  if (markEdit) closeMarker(true);
  // the record for Claude: the view with the drawing, markers, dimensions and numbered selection on it
  if (!DASH) $('mShot').src = composeShot().toDataURL('image/png');
  const rows = [];
  const only = opts.measurementOnly;
  rows.push(['strokes', strokes.length, `Pen drawing (${strokes.length})`, strokes.length > 0 && only === undefined]);
  rows.push(['features', selection.length, `Selected features (${selection.length})`, selection.length > 0 && only === undefined, selection.map(s => entityInfo(s).title).join(', ')]);
  rows.push(['meas', only !== undefined ? 1 : measurements.length, only !== undefined ? `Dimension ${only}` : `Measurements (${measurements.length})`, only !== undefined || measurements.length > 0, only !== undefined ? measurements.find(m => m.id === only)?.text : measurements.map(m => `${m.id}: ${m.text}`).join(', ')]);
  const pd = paintData();
  rows.push(['paint', pd.length, `Painted faces / parts (${pd.length})`, pd.length > 0 && only === undefined, [...new Set(pd.map(x => x.color))].join(' ')]);
  rows.push(['markers', markers.length, `Markers (${markers.length})`, markers.length > 0 && only === undefined, markers.map((m, i) => `${markerLabel(i)}: ${m.note || '(no note)'}`).join(' · ')]);
  rows.push(['section', section.on ? 1 : 0, 'Current section', section.on, section.on ? $('secInfo').textContent : '']);
  $('mInc').innerHTML = rows.filter(r => r[1] > 0).map(r => `<label><input type="checkbox" data-k="${r[0]}" ${r[3] ? 'checked' : ''}><span>${esc(r[2])}${r[4] ? `<div class="d">${esc(r[4])}</div>` : ''}</span></label>`).join('')
    || '<div class="muted">No drawing or selection: the note will apply to the whole model.</div>';
  if (only !== undefined) { const m = measurements.find(x => x.id === only); $('mText').value = m ? `Dimension ${m.id} (${m.text}) should be ` : ''; }
  $('modal').classList.add('open');
  setTimeout(() => { const t = $('mText'); t.focus(); t.setSelectionRange(t.value.length, t.value.length); }, 0);
}
function closeNote() { $('modal').classList.remove('open'); }
/** From the dialog, or with the text of the bar under the model (`quick`: everything pointed at goes along). True when sent. */
async function sendNote(quick) {
  const said = typeof quick === 'string';
  const comment = said ? quick : $('mText').value.trim();
  if (said) modalOpts = {};
  const inc = k => said || !!$('mInc').querySelector(`input[data-k="${k}"]`)?.checked;
  const markD = inc('markers') ? markerRows(markers) : [];
  if (!comment && !markD.some(m => m.note) && !(inc('paint') && paintData().length)) { $('mText').focus(); return toast('Write a request or comment.', true); }
  const strokesD = inc('strokes') ? strokeData() : [];
  const featuresD = inc('features') ? featureData() : [];
  const measD = inc('meas') ? measureData(modalOpts.measurementOnly) : [];
  let anchor = null, anchorPart = null;
  if (featuresD.length) { anchor = featuresD[0].point || featuresD[0].centroid || featuresD[0].points?.[0]; anchorPart = featuresD[0].part; }
  else if (strokesD.length) { anchor = strokesD[0].center; anchorPart = strokesD[0].part; }
  else if (measD.length) { anchor = measD[0].from; }
  else if (markD.length) { anchor = markD[0].points[0]; anchorPart = markD[0].part; }
  const camDir = controls.target.clone().sub(camera.position).normalize();
  const payload = {
    model: model.info.path, name: model.info.name, step: model.info.step || null, comment,
    strokes: strokesD, features: featuresD, measurements: measD, markers: markD, paint: inc('paint') ? paintData() : [],
    section: !(inc('section') && section.on) ? null
      : section.mode === 'box' ? { mode: 'box', min: arr(section.box.min), max: arr(section.box.max), info: $('secInfo').textContent }
      : { mode: section.mode, normal: arr(section.plane.normal.clone().multiplyScalar(section.flip ? -1 : 1)), offset: r2(section.d), flip: section.flip, info: $('secInfo').textContent,
        ...(section.extra.some(e => e.on) ? { extraPlanes: section.extra.filter(e => e.on).map(e => ({ normal: arr(e.plane.normal), constant: r2(e.plane.constant) })) } : {}) },
    camera: { position: arr(camera.position), target: arr(controls.target), up: arr(camera.up), viewDir: arr(camDir), ortho: camera === ortho },
    explode: r2(explode), anchor, anchorPart, parts: model.parts.map(p => p.name), source: model.source,
    nearParts: nearPartNames([...featuresD.map(f => f.point || f.centroid), ...strokesD.flatMap(s => s.points || [s.center]), ...markD.flatMap(m => m.points || []), ...measD.flatMap(m => [m.from, m.to]), anchor]),
    image: DASH || appSettings['note.screenshot'] === false ? '' : said ? composeShot().toDataURL('image/png') : $('mShot').src,
  };
  $('mSend').disabled = true;
  try {
    const r = await api('/api/annotate', payload);
    closeNote(); $('mText').value = '';
    if (strokesD.length) clearStrokes();
    if (featuresD.length) clearSelection();
    if (markD.length) { markers = []; markSel = -1; markEdit = false; storeMarkers(); drawMarkers(); hint(); }
    toast(`Sent to Claude ✔ (pin ${r.pin})`);
    loadNotes(true);
    return true;
  } catch (e) { toast('Saving the note failed: ' + e.message, true); return false; }
  finally { $('mSend').disabled = false; }
}
