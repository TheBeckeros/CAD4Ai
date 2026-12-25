// CAD4Ai viewer part 23-build: the Build window: what to buy, what to cut from bars, what to make, what is still open.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
const buildOpt = { stock: 6000, kerf: 3, sets: 1, lang: (navigator.language || 'en').startsWith('cs') ? 'cs' : 'en' };
const buildQ = extra => '?' + new URLSearchParams({ stock: buildOpt.stock, kerf: buildOpt.kerf, sets: buildOpt.sets, lang: buildOpt.lang, ...extra });
/** The parts a line stands for, by the beginning of the names or the designation. */
function buildShow(names, code) {
  const has = names.replace(/ …$/, '');
  const hit = model.parts.filter(p => (code ? (partsMeta[p.name.replace(/#\d+$/, '')] || partsMeta[p.name] || {}).standard === code : p.name === has || p.name.startsWith(has)));
  if (!hit.length) { toast('These parts are not in the view under this name.', true); return; }
  back3d(); if (!$('home').classList.contains('on')) pickParts(hit.slice(0, 200), false);
  fitTo(hit.map(p => pickSphere({ type: 'part', part: p.index })).reduce((a, b) => a.union(b)));
  toast(`${hit.length} part${hit.length === 1 ? '' : 's'}: ${code || names}`);
}
async function renderBuildWin() {
  const w = $('winBody');
  if (!model.info) { w.innerHTML = '<div class="muted">No model open.</div>'; return; }
  w.innerHTML = `<div class="whead"><h3>Build it</h3><span class="muted">${esc(model.info.name || '')}</span><span class="grow"></span>
      <label class="muted">Sets <input type="number" id="bwSets" min="1" max="999" value="${buildOpt.sets}" style="width:56px"></label>
      <label class="muted">Bar <input type="number" id="bwStock" min="100" value="${buildOpt.stock}" style="width:72px"> mm</label>
      <select id="bwLang" title="Language of the files"><option value="en">English</option><option value="cs">Česky</option></select>
      <a class="btn" id="bwCsv" download>Spreadsheet (CSV)</a><a class="btn" id="bwPage" target="_blank">Page to print</a><button class="primary" id="wcBack">${BACK}</button></div><div id="bwOut"><div class="muted">Counting… <span class="spin"></span></div></div>`;
  $('wcBack').onclick = back3d;
  $('bwLang').value = buildOpt.lang;
  const again = () => { buildOpt.sets = Math.max(1, +$('bwSets').value || 1); buildOpt.stock = Math.max(100, +$('bwStock').value || 6000); buildOpt.lang = $('bwLang').value; renderBuildWin(); };
  for (const id of ['bwSets', 'bwStock', 'bwLang']) $(id).onchange = again;
  $('bwCsv').href = '/api/bom/file' + buildQ({ as: 'csv' }); $('bwCsv').download = (model.info.name || 'model').replace(/\.\w+$/, '') + '.csv';
  $('bwPage').href = '/api/bom/file' + buildQ({ as: 'html' });
  let r;
  try { r = await api('/api/bom' + buildQ({})); } catch (e) { if ($('bwOut')) $('bwOut').innerHTML = `<div class="muted">${esc(e.message)}</div>`; return; }
  if (!$('bwOut')) return;   // another window meanwhile
  const where = x => Object.entries(x || {}).filter(([k]) => k !== '-').map(([k, n]) => `${esc(k)}${Object.keys(x).length > 1 ? ` ${n}×` : ''}`).join(', ');
  const show = (n, c) => (DASH ? '' : `<button class="ghost" data-n="${esc(n)}" data-c="${esc(c || '')}">Show</button>`), size = s => (s ? s.map(v => fmtn(v, 1).replace(/\.0$/, '')).join(' × ') : '');
  const table = (head, rows) => `<table class="ptable"><thead><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(c => `<tr>${c.map(x => `<td>${x}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  const t = r.totals, whole = (x, as) => '/api/drawing?' + new URLSearchParams({ assembly: x, as, lang: buildOpt.lang });
  let html = `<div class="kpis"><div><b>${t.bought}</b><span>pieces to buy, ${r.buy.length} kinds</span></div><div><b>${t.bars}</b><span>bars to cut</span></div><div><b>${t.made}</b><span>pieces to make, ${r.make.length} kinds</span></div>
    <div><b>${fmtn(t.made_kg, 1)}</b><span>kg made parts</span></div><div><b class="${r.open.length ? 'twarn' : 'tok'}">${r.open.length}</b><span>still to decide</span></div></div>`;
  if (model.parts.length > 1) html += `<div class="row"><a class="btn" target="_blank" href="${whole('1', 'html')}">Assembly drawing with item numbers</a><a class="btn" target="_blank" href="${whole('exploded', 'html')}">Exploded drawing</a><span class="muted">about half a minute, minutes for a thousand parts</span></div>`;
  if (r.open.length) html += card(`Still to decide <span class="badge warn">${r.open.length}</span>`, `<ul style="margin:0;padding-left:18px">${r.open.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`, r.open.length < 12);
  if (r.buy.length) html += card('Buy', table(['Pieces', 'Designation', 'Parts', 'Used in', ''], r.buy.map(x => [x.n, x.code ? `<b>${esc(x.code)}</b>${x.size ? `<div class="muted">${size(x.size)} mm</div>` : ''}` : '<span class="badge warn">no designation</span>',
    esc(x.name) + (x.with ? `<div class="muted">with ${esc(x.with.join(', '))}</div>` : ''), where(x.where), show(x.name, x.size ? '' : x.code)])));
  for (const c of r.cut) {
    const bars = c.plan.map((b, i) => `<div class="cbar" title="rest ${fmtn(b.rest, 1)} mm"><span>${i + 1}</span><div>${b.cuts.map(x => `<i style="flex:${x}">${fmtn(x, 1).replace(/\.0$/, '')}</i>`).join('')}<em style="flex:${Math.max(b.rest, 0)}"></em></div></div>`).join('');
    html += card(`Cut ${esc(c.section)} <span class="muted">· ${c.bars} × ${c.bar} mm, ${c.m} m${c.kg ? `, ${c.kg} kg` : ''}, ${c.waste_pct} % left over</span>`, table(['Pieces', 'Length', 'Parts', ''], c.pieces.map(p => [p.n, `${p.len} mm`, esc(p.name), show(p.name)])) + bars);
  }
  const draw = (n, as) => '/api/drawing?' + new URLSearchParams({ ...(n ? { part: n } : {}), as, lang: buildOpt.lang });
  if (r.make.length) html += card('Make', `<div class="row"><a class="btn" target="_blank" href="${draw('', 'html')}">Drawings of all made parts</a><span class="muted">about 2 s a part</span></div>` + table(['Pieces', 'Part', 'Material', 'Size [mm]', 'kg each', 'How', ''], r.make.map(x => [x.n, `<b>${esc(x.name)}</b><div class="muted">${where(x.where)}</div>`, x.material ? esc(x.material) : '<span class="badge warn">?</span>', size(x.size), x.kg_each,
    esc(x.how || '') + (x.blank ? `<div class="muted">t ${x.blank.t}, blank ${x.blank.flat.map(v => fmtn(v, 1)).join(' × ')}, ${x.blank.bends} bends</div>` : ''),
    `${show(x.name)} <a class="btn" target="_blank" href="${draw(x.all[0], 'html')}">Drawing</a> <a class="btn" download="${esc(x.name)}.dxf" href="${draw(x.all[0], 'dxf')}">DXF</a>${x.bent || x.blank ? ` <a class="btn" download="${esc(x.name)}_blank.dxf" title="Flat blank with bend lines, when it is a bent sheet" href="${draw(x.all[0], 'blank')}">Blank</a>` : ''}`])));
  if (r.steps) html += card('Order of assembly', table(['', 'Step', 'Parts', ''], r.steps.map((s, i) => [i + 1, `<b>${esc(s.note)}</b>`, `<span class="muted">${esc(s.parts.slice(0, 6).join(', '))}${s.parts.length > 6 ? ' …' : ''}</span>`, show(s.parts[0])])));
  else if (model.parts.length > 1) html += card('Order of assembly', '<div class="d muted">This computer finds in what order the parts go together, which of them form sub-assemblies, and what cannot be put together as modelled. No tokens; a thousand parts take about two minutes.</div><div class="row"><button id="bwOrder" class="primary">Work out the order</button></div><div id="bwJob"></div>');
  $('bwOut').innerHTML = html;
  if ($('bwOrder')) $('bwOrder').onclick = async () => { $('bwOrder').disabled = true; if (await computePlan($('bwJob')) && $('bwOut')) renderBuildWin(); };
  $('bwOut').querySelectorAll('button[data-n]').forEach(b => b.onclick = () => buildShow(b.dataset.n, b.dataset.c));
}
