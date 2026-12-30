// CAD4Ai viewer part 09-modal: note modal.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// =================================================================== note
let modalOpts = {};
function sampled(points, max) { const step = Math.max(1, Math.ceil(points.length / max)); return points.filter((_, i) => i % step === 0 || i === points.length - 1).map(p => p.map(r2)); }
/** The circled place for Claude: the parts seen in the loop, most of it first, and the outline on the model. */
function strokeData() {
  if (!region) return [];
  const s = region, line = s.line.map(arr), pts = s.hits.length ? s.hits.map(h => h.local) : line;
  const b = new THREE.Box3().setFromPoints(pts.map(p => new THREE.Vector3(...p)));
  const hs = s.inside.length ? s.inside.map(x => x.h) : s.hits;
  const n = hs.reduce((a, h) => v3.add(a, h.normal), [0, 0, 0]);
  return [{
    index: 1, color: '#' + new THREE.Color(C_LOOP).getHexString(), closed: s.closed, part: s.inside.length ? model.parts[s.inside[0].part].name : null,
    inside: s.inside.map(x => ({ part: model.parts[x.part].name, share: x.share, point: x.h.local.map(r2) })),
    pointCount: pts.length, onModel: s.inside.length ? 1 : 0,
    center: s.inside.length ? s.inside[0].h.local.map(r2) : arr(s.at), bboxMin: arr(b.min), bboxMax: arr(b.max),
    avgNormal: (hs.length ? v3.norm(n) : arr(camera.position.clone().sub(controls.target).normalize())).map(r2), points: sampled(pts, 40), line,
  }];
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
  // the record for Claude: the view with the circled place, dimensions and numbered selection on it
  if (!DASH) $('mShot').src = composeShot().toDataURL('image/png');
  const rows = [];
  const only = opts.measurementOnly;
  rows.push(['strokes', region ? 1 : 0, 'Circled place', !!region && only === undefined, region ? regionWords() : '']);
  rows.push(['features', selection.length, `Selected features (${selection.length})`, selection.length > 0 && only === undefined, selection.map(s => entityInfo(s).title).join(', ')]);
  rows.push(['meas', only !== undefined ? 1 : measurements.length, only !== undefined ? `Dimension ${only}` : `Measurements (${measurements.length})`, only !== undefined || measurements.length > 0, only !== undefined ? measurements.find(m => m.id === only)?.text : measurements.map(m => `${m.id}: ${m.text}`).join(', ')]);
  const pd = paintData();
  rows.push(['paint', pd.length, `Painted faces / parts (${pd.length})`, pd.length > 0 && only === undefined, [...new Set(pd.map(x => x.color))].join(' ')]);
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
  if (!comment && !(inc('paint') && paintData().length)) { $('mText').focus(); return toast('Write a request or comment.', true); }
  const strokesD = inc('strokes') ? strokeData() : [];
  const featuresD = inc('features') ? featureData() : [];
  const measD = inc('meas') ? measureData(modalOpts.measurementOnly) : [];
  let anchor = null, anchorPart = null;
  if (featuresD.length) { anchor = featuresD[0].point || featuresD[0].centroid || featuresD[0].points?.[0]; anchorPart = featuresD[0].part; }
  else if (strokesD.length) { anchor = strokesD[0].center; anchorPart = strokesD[0].part; }
  else if (measD.length) { anchor = measD[0].from; }
  const camDir = controls.target.clone().sub(camera.position).normalize();
  const payload = {
    model: model.info.path, name: model.info.name, step: model.info.step || null, comment,
    strokes: strokesD, features: featuresD, measurements: measD, paint: inc('paint') ? paintData() : [],
    section: !(inc('section') && section.on) ? null
      : section.mode === 'box' ? { mode: 'box', min: arr(section.box.min), max: arr(section.box.max), info: $('secInfo').textContent }
      : { mode: section.mode, normal: arr(section.plane.normal.clone().multiplyScalar(section.flip ? -1 : 1)), offset: r2(section.d), flip: section.flip, info: $('secInfo').textContent,
        ...(section.extra.some(e => e.on) ? { extraPlanes: section.extra.filter(e => e.on).map(e => ({ normal: arr(e.plane.normal), constant: r2(e.plane.constant) })) } : {}) },
    camera: { position: arr(camera.position), target: arr(controls.target), up: arr(camera.up), viewDir: arr(camDir), ortho: camera === ortho },
    explode: r2(explode), anchor, anchorPart, parts: model.parts.map(p => p.name), source: model.source,
    nearParts: nearPartNames([...featuresD.map(f => f.point || f.centroid), ...strokesD.flatMap(s => (s.inside.length ? s.inside.map(x => x.point) : s.points)), ...measD.flatMap(m => [m.from, m.to]), anchor]),
    image: DASH || appSettings['note.screenshot'] === false ? '' : said ? composeShot().toDataURL('image/png') : $('mShot').src,
  };
  $('mSend').disabled = true;
  try {
    const r = await api('/api/annotate', payload);
    closeNote(); $('mText').value = '';
    if (strokesD.length) { dropRegion(); talkBar(); }
    if (featuresD.length) clearSelection();
    TK.sendFailed = false;
    toast(`Comment ${r.pin} saved ✔ · send it below, or it goes with your next chat message`);
    loadNotes(true);
    return true;
  } catch (e) { toast('Saving the note failed: ' + e.message, true); return false; }
  finally { $('mSend').disabled = false; }
}
