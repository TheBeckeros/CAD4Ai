// CAD4Ai viewer part 13-settings: app settings, token savers.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// ============================================================= settings (whole app) and token savers
// Stored by the server in ~/.CAD4Ai-settings.json, so they apply to every model, project and browser.
let appSettings = {}, appDefaults = {};
const SETTINGS_UI = [
  { sec: 'Notes for Claude (what one note costs)' },
  { k: 'note.parts', label: 'Part names in a note', opts: [['nearby', 'Only near the marked place'], ['all', 'All parts'], ['none', 'None']],
    t: { nearby: 'ok:Recommended. Saves 5–8k tokens in big assemblies, quality practically the same.', all: 'warn:Quality +0–2 %, cost up to +8k tokens per note. Only if Claude keeps missing distant parts.', none: 'bad:Saves a bit more, but quality −15 %: Claude must guess which parts exist.' },
    x: 'A note lists the assembly’s part names so Claude knows what exists. In a big assembly that is the most expensive line: the panel with ~700 parts costs <em>5–8 thousand tokens</em> per note. “Only near the marked place” keeps the parts around your drawing, selection or markers (max 40) and says how many others exist. Small models (≤ 25 parts) always get all names.' },
  { k: 'note.params', label: 'Parameters in a note', opts: [['related', 'Only related ones'], ['all', 'All'], ['none', 'None']],
    t: { related: 'ok:Recommended. Small, and Claude still sees what matters.', all: 'warn:Quality +0–3 %, cost +0.5–3k tokens per note on big scripts.', none: 'bad:Saves ~0.5k tokens, quality −10 %: Claude reads values from the script itself (often costs more).' },
    x: 'The values of the script parameters. “Only related ones” sends the parameters that drive the marked part or place (found in the script, the same as <em>Show related parameters</em>), at most as many as set below, and says how many more there are.' },
  { k: 'note.scriptMap', label: 'Script map', bool: true,
    t: { true: 'ok:Recommended. Saves 8–10k tokens per change, no quality loss.', false: 'bad:Costs 8–10k tokens more per change, quality the same or worse. No reason to turn off.' },
    x: 'Adds the script lines (file:from-to) where the marked parts are built, also in imported modules. Claude reads those few dozen lines instead of the whole script: on the panel (812 lines) that saves roughly <em>8–10 thousand tokens</em> per change.' },
  { k: 'note.screenshot', label: 'Screenshot in a note', bool: true,
    t: { true: 'ok:Recommended. Claude sees what you mean.', false: 'warn:Saves ~1.5k tokens, quality −5 to −20 % for notes without a clicked or circled place.' },
    x: 'The picture shows Claude what you mean (about <em>1.5 thousand tokens</em>). Turn it off if your notes always have a selection or measurements that say precisely where.' },
  { k: 'note.modelHint', label: 'Model suggestion', bool: true,
    t: { true: 'ok:Recommended. One line (~30 tokens), helps you pick a cheaper model.', false: 'warn:Saves ~30 tokens, you lose the hint. Quality unaffected.' },
    x: 'One line in the note with the cheapest Claude model and effort that should do the request on the first try (from the request text, the script size and the part count). A guide only: you switch the model yourself.' },
  { k: 'note.contextFile', label: 'Project context file', bool: true,
    t: { true: 'ok:Recommended. First note +1–2k tokens, every next one −3–6k tokens. No quality loss.', false: 'warn:Each note on a big script costs 3–6k tokens more (Claude explores again).' },
    x: 'For scripts over 300 lines Claude writes a short <span class="mono">&lt;model&gt;.context.md</span> once (what each function builds, line ranges) and reads it in later notes instead of exploring the script. The first note costs a bit more, the following ones less.' },
  { sec: 'How Claude works' },
  { k: 'work.style', label: 'Working style', bool: true,
    t: { true: 'ok:Recommended. ~200 tokens once per session.', false: 'warn:Saves ~200 tokens per session; Claude follows only your own instructions.' },
    x: 'In a CAD session Claude gets four short rules: real mechanisms instead of stacked boxes, question proposals, match the checks to the change, ask before deleting. Your own instructions always win. Applies from the next session.' },
  { sec: 'Related parameters' },
  { k: 'related.byValue', label: 'Match by dimension', bool: true,
    t: { true: 'ok:Recommended. Finds more right parameters, costs nothing.', false: 'warn:Some related parameters missed, quality −3 %. No tokens saved.' },
    x: 'Besides tracing the script, a parameter whose value equals the clicked size (a Ø11 hole → <span class="mono">FL_HOLE_D = 11</span>, also 2× and ½×) counts as related.' },
  { k: 'related.max', label: 'How many in a note', num: [3, 40],
    t: n => n === 12 ? 'ok:Recommended (12). Enough for nearly every change.' : n < 12 ? `warn:Saves ~${(12 - n) * 25} tokens, quality −${Math.min(15, (12 - n) * 2)} %: the right parameter may be cut off.` : `warn:Costs ~${(n - 12) * 25} tokens more, quality +0–1 %.`,
    x: 'Upper limit of related parameters sent with a note.' },
  { sec: 'After a rebuild (Params tab)' },
  { k: 'checks.afterRebuild', label: 'Checks', opts: [['basic', 'Validity and volume'], ['full', '+ collisions'], ['off', 'Off']],
    t: { basic: 'ok:Recommended. Catches broken solids in ~5 s, no tokens.', full: 'warn:No tokens, just slower (+5–30 s). Worth it when parts move.', off: 'bad:Faster, but broken geometry goes unnoticed. Saves no tokens.' },
    x: 'Runs on this computer, <em>no tokens</em>. “Validity and volume” checks every solid (BRepCheck) and the volume change against the last rebuild (about 5 s for the panel). “+ collisions” also runs the collision analysis of the Analyze tab and colours the touching places.' },
  { sec: 'While a script runs' },
  { k: 'live.steps', label: 'Live geometry steps', opts: [['new', 'New models'], ['always', 'Rebuilds from zero'], ['off', 'Parts only']],
    t: { new: 'ok:Recommended. No tokens, at most about 8 % of the run.', always: 'ok:No tokens. During a rebuild the saved model gives way to the steps.', off: 'ok:Only finished parts appear. No tokens either way.' },
    x: 'Every extrusion, loft, cut or fillet appears the moment it is computed. Very quick steps come several at once.' },
  { sec: 'Storage' },
  { k: 'history.keep', label: 'Versions kept per model', num: [5, 500],
    t: n => n === 30 ? 'ok:Recommended (30). Does not affect tokens.' : n < 30 ? 'warn:Less disk space, fewer versions to go back to. Tokens unaffected.' : 'warn:More versions to go back to, more disk space. Tokens unaffected.',
    x: 'Every model save stores a version with its script in <span class="mono">~/.CAD4Ai/history</span>. Native versions share unchanged shapes. Older versions beyond this limit are removed.' },
  { sec: 'Quick change (right-click menu)' },
  { k: 'quick.screenshot', label: 'Screenshot with a quick change', bool: true,
    t: { false: 'ok:Recommended. The clicked face says where; ~1.5k tokens saved.', true: 'warn:Cost +1.5k tokens, quality +0–5 % (only helps for vague sentences).' },
    x: 'A quick change sends the clicked face, the related parameters and your sentence. Without the picture it is the cheapest way to ask Claude for a small edit.' },
];
async function loadSettings() {
  try { const r = await api('/api/settings'); appSettings = r.values || {}; appDefaults = r.defaults || {}; } catch { /* older server */ }
}
async function saveSetting(k, v) {
  appSettings[k] = v;
  try { appSettings = (await api('/api/settings', { values: { [k]: v } })).values; } catch (e) { toast('Saving the setting failed: ' + e.message, true); }
}
/** Coloured line under a setting: recommended, or what you trade (quality vs. tokens). */
function tradeNote(o, v) {
  if (!o.t) return '';
  const raw = typeof o.t === 'function' ? o.t(+v) : o.t[String(v)];
  if (!raw) return '';
  const [cls, ...rest] = raw.split(':');
  return `<div class="t ${cls}">${cls === 'ok' ? '✓ ' : '⚠ '}${esc(rest.join(':'))}</div>`;
}
function renderSettings() {
  $('setList').innerHTML = SETTINGS_UI.map(o => {
    if (o.sec) return `<div class="set-sec">${esc(o.sec)}</div>`;
    const v = appSettings[o.k], id = 'set_' + o.k.replace('.', '_');
    const ctl = o.bool ? `<input type="checkbox" id="${id}" data-k="${o.k}" ${v ? 'checked' : ''}>`
      : o.num ? `<input type="number" id="${id}" data-k="${o.k}" min="${o.num[0]}" max="${o.num[1]}" value="${v}" style="width:70px">`
      : `<select id="${id}" data-k="${o.k}">${o.opts.map(([val, t]) => `<option value="${val}" ${v === val ? 'selected' : ''}>${esc(t)}${appDefaults[o.k] === val ? ' (recommended)' : ''}</option>`).join('')}</select>`;
    return `<div class="set"><div class="h"><label for="${id}"><b>${esc(o.label)}</b></label>${ctl}</div>${tradeNote(o, v)}<div class="x">${o.x}</div></div>`;
  }).join('');
  $('setList').querySelectorAll('[data-k]').forEach(c => c.onchange = () => {
    const o = SETTINGS_UI.find(x => x.k === c.dataset.k);
    saveSetting(o.k, o.bool ? c.checked : o.num ? Math.max(o.num[0], Math.min(o.num[1], Math.round(+c.value || 0))) : c.value).then(renderSettings);
  });
}
$('bSettings').onclick = async () => { await loadSettings(); renderSettings(); $('settings').classList.add('open'); loadCatalog().catch(() => {}); };
$('plUpdate').onclick = async () => {
  const b = $('plUpdate'), o = $('plUpdateOut');
  b.disabled = true; o.style.display = ''; o.textContent = 'Aktualizuji…';
  try {
    const r = await api('/api/plugin/action', { action: 'update' });
    o.textContent = r.ok ? r.output + '\n\nNová verze se načte po /reload-plugins nebo v nové session; potom restartuj viewer.' : 'Chyba: ' + r.error;
  } catch (e) { o.textContent = 'Chyba: ' + e.message; }
  b.disabled = false;
};

// ---- Settings tabs: everything the plugin contains (libraries, candidates, rules, tools, skills, data)
let plugCat = null, libSel = null;
const libOpen = new Set();   // open categories of the library tree
const stBadge = st => `<span class="badge ${({ verified: 'ok', 'two sources': 'ok', formula: 'info', vendor: 'warn', unverified: 'warn' })[st] || ''}">${esc(st || '?')}</span>`;
const lvBadge = lv => `<span class="badge ${({ mandatory: 'bad', check: 'info', default: 'ok', convention: 'warn' })[lv] || ''}">${esc(lv)}</span>`;
async function loadCatalog(force) {
  if (plugCat && !force) return plugCat;
  plugCat = await api('/api/plugin/catalog');
  $('plVersion').textContent = plugCat.version ? 'CAD4Ai ' + plugCat.version : '';
  const n = (plugCat.candidates || []).filter(c => c.status === 'suggested' || c.status === 'new').length;
  $('nCands').textContent = n ? n : '';
  return plugCat;
}
async function plugAct(body) {
  const r = await api('/api/plugin/action', body);
  if (!r.ok) throw new Error(r.error || 'failed');
  return r;
}
const SET_RENDER = { libs: () => renderLibs(), cands: () => renderCands(), rules: () => renderRules(), tools: () => renderTools(), skills: () => renderSkills(), data: () => renderData() };
document.querySelectorAll('#setTabs button').forEach(b => b.onclick = async () => {
  document.querySelectorAll('#setTabs button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.spane').forEach(x => x.classList.toggle('on', x.id === 'sp-' + b.dataset.st));
  $('setReset').style.display = b.dataset.st === 'presets' ? '' : 'none';
  if (b.dataset.st === 'presets') return;
  try { await loadCatalog(); SET_RENDER[b.dataset.st](); }
  catch (e) { $('sp-' + b.dataset.st).innerHTML = `<div class="muted">Could not load: ${esc(e.message)}</div>`; }
});
function famCode(f, row, i) {
  if (f.codes) return f.codes[i ?? f.rows.indexOf(row)] || null;   // registry families: the server checked each code
  const k = String(row[0]);
  if (/^M\d/.test(k) && /M\d/.test(f.example)) return f.example.replace(/M\d+(\.\d+)?/, k);
  if (f.id === 'bearing') return k;
  if (f.id === 'NEMA') return `${k} x40`;
  if (f.id === 'profile') return `${k}x200`;
  if (f.id === 'DIN 471' || f.id === 'DIN 472') return `${f.id} ${k}`;
  if (f.id === 'key' || f.id === 'thread') return null;
  return f.example || null;
}
function renderLibs() {
  const q = ($('libQ').value || '').toLowerCase();
  const norm = s => String(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  const words = norm(q).split(/\s+/).filter(Boolean);
  const fams = plugCat.libraries.filter(f => {
    const hay = norm([f.title, f.id, f.path || '', f.aliases, f.example, f.rows.map(r => r[0]).join(' ')].join(' '));
    return words.every(w => hay.includes(w));
  });
  // tree: category (first path segment) > sub-folder > families, as in CAD part libraries
  const groups = new Map();
  for (const f of fams) {
    const [top, ...rest] = String(f.path || 'Ostatní').split('/');
    const sub = rest.join(' / ');
    if (!groups.has(top)) groups.set(top, new Map());
    const g = groups.get(top);
    if (!g.has(sub)) g.set(sub, []);
    g.get(sub).push(f);
  }
  const item = f => `<div class="libitem ${libSel === f.id ? 'on' : ''}" data-id="${esc(f.id)}" style="padding-left:18px"><span class="t">${esc(f.title)}</span>${f.origin === 'user' ? '<span class="badge info">own</span>' : ''}${stBadge(f.status)}</div>`;
  $('libList').innerHTML = [...groups].map(([top, subs]) => {
    const n = [...subs.values()].reduce((a, l) => a + l.length, 0);
    const open = words.length || libOpen.has(top) || [...subs.values()].some(l => l.some(f => f.id === libSel));
    return `<details class="libcat" data-top="${esc(top)}" ${open ? 'open' : ''}><summary style="cursor:pointer;font-weight:600;padding:4px 2px">${esc(top)} <span class="muted">(${n})</span></summary>`
      + [...subs].map(([sub, list]) => (sub ? `<div class="muted" style="padding:4px 2px 2px 8px;font-size:11px">${esc(sub)}</div>` : '') + list.map(item).join('')).join('')
      + `</details>`;
  }).join('') + `<div style="margin-top:10px"><button class="ghost" id="libNew">+ Own family…</button></div>`;
  $('libList').querySelectorAll('details.libcat').forEach(el => el.ontoggle = () => { if (el.open) libOpen.add(el.dataset.top); else libOpen.delete(el.dataset.top); });
  $('libList').querySelectorAll('.libitem').forEach(el => el.onclick = () => { libSel = el.dataset.id; renderLibs(); });
  $('libNew').onclick = async () => {
    const id = prompt('Id of the new family (e.g. alu30, hinge_small):'); if (!id) return;
    try { const r = await plugAct({ action: 'new-family', id, title: id }); toast('Created ' + r.file + ' - ask Claude to fill it in.'); await loadCatalog(true); renderLibs(); } catch (e) { toast(e.message, true); }
  };
  const f = plugCat.libraries.find(x => x.id === libSel);
  if (!f) { $('libMain').innerHTML = `<div class="muted">${plugCat.libraries.length} families. Pick one on the left, or search. Claude calls them by code, e.g. <span class="mono">place("ISO 4762 M5x16", at=…)</span>.</div>`; return; }
  const code3d = f.codes ? f.example : (f.rows.length ? famCode(f, f.rows[0], 0) : f.example);
  $('libMain').innerHTML = `<div class="row" style="margin:0;gap:8px;align-items:center"><b>${esc(f.title)}</b>${stBadge(f.status)}${f.origin === 'user' ? '<span class="badge info">own family</span>' : ''}</div>
    ${f.path ? `<div class="muted" style="margin-top:2px">${esc(f.path.replace(/\//g, ' › '))}</div>` : ''}
    <div class="mono" style="margin-top:6px;font-size:11.5px">part("${esc(f.example)}")${f.tools?.length ? ` · tools: ${f.tools.map(esc).join(', ')}` : ''}</div>
    <div class="muted" style="margin-top:4px">Source: ${esc(f.source || '—')}</div>
    ${f.note ? `<div class="muted" style="margin-top:4px">${esc(f.note)}</div>` : ''}
    ${f.file ? `<div class="muted mono" style="margin-top:4px">${esc(f.file)}</div>` : ''}
    <div class="row" style="margin:8px 0 0;gap:6px"><input id="libCode" value="${esc(code3d || '')}" style="flex:1" placeholder="code, e.g. ${esc(f.example)}"><button class="ghost" id="libInfo">Info</button><button class="primary" id="libOpen">Open in 3D</button></div>
    <div id="libOut"></div>
    <table class="ptable"><thead><tr>${f.columns.map(c => `<th>${esc(c)}</th>`).join('')}<th></th></tr></thead><tbody>
    ${f.rows.map((r, i) => `<tr>${r.map(v => `<td>${esc(v)}</td>`).join('')}<td>${famCode(f, r, i) ? `<button class="ghost" data-row="${i}">3D</button>` : ''}</td></tr>`).join('')}</tbody></table>`;
  const open = async code => { try { await plugAct({ action: 'open-part', code }); toast('Opened ' + code + ' as a model tab.'); } catch (e) { toast(e.message, true); } };
  $('libOpen').onclick = () => open($('libCode').value.trim());
  $('libInfo').onclick = async () => {
    try { const r = await plugAct({ action: 'part-info', code: $('libCode').value.trim() }); $('libOut').innerHTML = `<div class="pinfo">${esc(JSON.stringify(r.info, null, 1))}</div>`; }
    catch (e) { $('libOut').innerHTML = `<div class="pinfo">${esc(e.message)}</div>`; }
  };
  $('libMain').querySelectorAll('[data-row]').forEach(b => b.onclick = () => open(famCode(f, f.rows[+b.dataset.row], +b.dataset.row)));
}
$('libQ').oninput = () => { if (plugCat) renderLibs(); };
/** "Ask Claude" buttons: the text lands in the chat's message box, ready to send with Enter. */
async function askClaude(text) {
  try { await api('/api/ask', { text }); toast('Added to your message in the chat: press Enter to send.'); }
  catch (e) { toast(e.message, true); }
}
const askBtn = (attr, title = 'Put a ready request into the chat message box') => `<button class="ghost askc" ${attr} title="${esc(title)}">→ Claude</button>`;

let candQ = '', candKind = '', candSt = 'open', candSort = 'count';
const CAND_KIND = { keyword: 'By name', repeated: 'Repeated shape' };
function candPrompt(list) {
  const line = c => `- ${c.title} (${CAND_KIND[c.kind] || c.kind}, ${c.count}× in ${c.models.length} model(s), e.g. ${c.examples.slice(0, 3).join(', ')}; id ${c.id})`;
  return (list.length === 1 ? 'Library candidate from the CAD4Ai viewer:' : `${list.length} library candidates from the CAD4Ai viewer:`) + '\n'
    + list.slice(0, 40).map(line).join('\n') + (list.length > 40 ? `\n- … and ${list.length - 40} more of the same filter` : '')
    + '\nJudge whether each is worth a cadtools library family (real standard or a part I reuse). For the good ones accept the candidate'
    + ' and fill the family in ~/.CAD4Ai/library/families with real sizes; dismiss the rest with a one-line reason. Give me a short summary.';
}
function renderCands() {
  const live = c => c.status === 'suggested' || c.status === 'new';
  const all = plugCat.candidates || [];
  const q = candQ.toLowerCase();
  const cs = all.filter(c => (!candKind || c.kind === candKind)
      && (candSt === 'all' || (candSt === 'open' ? live(c) : c.status === candSt))
      && (!q || [c.title, c.id, ...c.examples].join(' ').toLowerCase().includes(q)))
    .sort(candSort === 'models' ? (a, b) => b.models.length - a.models.length || b.count - a.count
      : candSort === 'name' ? (a, b) => a.title.localeCompare(b.title) : (a, b) => b.count - a.count);
  const n = st => all.filter(c => st === 'open' ? live(c) : st === 'all' || c.status === st).length;
  const seg = (vals, cur, attr) => `<span class="seg">${vals.map(([k, t]) => `<button ${attr}="${k}" class="${cur === k ? 'on' : ''}">${t}</button>`).join('')}</span>`;
  $('sp-cands').innerHTML = `<div class="muted">Parts in your models that could become a library family (found locally after each export, no tokens). <b>Accept</b> creates a family skeleton; <b>→ Claude</b> puts a ready request into the chat.</div>
    <div class="row candbar" style="gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0">
      <input id="candQ" placeholder="Filter: name, example part…" value="${esc(candQ)}" style="flex:1;min-width:160px">
      ${seg([['open', `Open ${n('open')}`], ['accepted', `Accepted ${n('accepted')}`], ['dismissed', `Dismissed ${n('dismissed')}`], ['all', 'All']], candSt, 'data-cst')}
      ${seg([['', 'Any kind'], ...Object.entries(CAND_KIND)], candKind, 'data-ckind')}
      <select id="candSort"><option value="count">Most uses</option><option value="models">In most models</option><option value="name">Name A–Z</option></select>
      ${cs.length ? askBtn('id="candAskAll"', 'All candidates shown by this filter as one request') .replace('→ Claude', `→ Claude (${Math.min(cs.length, 40)} shown)`) : ''}</div>`
    + (cs.length ? `<table class="ptable"><thead><tr><th>Candidate</th><th>Found</th><th>Examples</th><th></th></tr></thead><tbody>${cs.map(c => `<tr>
      <td><b>${esc(c.title)}</b> <span class="badge ${c.kind === 'keyword' ? 'info' : ''}">${esc(CAND_KIND[c.kind] || c.kind)}</span>${live(c) ? '' : ` <span class="badge ${c.status === 'accepted' ? 'ok' : ''}">${esc(c.status)}</span>`}</td>
      <td style="white-space:nowrap">${c.count}× · ${c.models.length} model${c.models.length === 1 ? '' : 's'}</td><td class="muted">${esc(c.examples.slice(0, 3).join(', '))}</td>
      <td style="white-space:nowrap">${askBtn(`data-cask="${esc(c.id)}"`)} ${live(c) ? `<button class="primary" data-c="${esc(c.id)}" data-d="accept">Accept</button> <button class="ghost" data-c="${esc(c.id)}" data-d="dismiss">Dismiss</button>` : `<button class="ghost" data-c="${esc(c.id)}" data-d="reset">Reset</button>`}</td></tr>`).join('')}</tbody></table>`
      : `<div class="muted" style="margin-top:10px">${all.length ? 'Nothing matches the filter.' : 'Nothing yet. Candidates appear after models are exported.'}</div>`);
  const el = $('sp-cands');
  $('candSort').value = candSort;
  $('candSort').onchange = () => { candSort = $('candSort').value; renderCands(); };
  $('candQ').oninput = () => { candQ = $('candQ').value; const p = $('candQ').selectionStart; renderCands(); $('candQ').focus(); $('candQ').setSelectionRange(p, p); };
  el.querySelectorAll('[data-cst]').forEach(b => b.onclick = () => { candSt = b.dataset.cst; renderCands(); });
  el.querySelectorAll('[data-ckind]').forEach(b => b.onclick = () => { candKind = b.dataset.ckind; renderCands(); });
  el.querySelectorAll('[data-cask]').forEach(b => b.onclick = () => askClaude(candPrompt(cs.filter(c => c.id === b.dataset.cask))));
  if ($('candAskAll')) $('candAskAll').onclick = () => askClaude(candPrompt(cs));
  el.querySelectorAll('[data-c]').forEach(b => b.onclick = async () => {
    try { const r = await plugAct({ action: 'candidate', id: b.dataset.c, decision: b.dataset.d }); if (r.family_file) toast('Family skeleton: ' + r.family_file); await loadCatalog(true); renderCands(); }
    catch (e) { toast(e.message, true); }
  });
}
function renderRules() {
  const groups = [...new Set(plugCat.rules.map(r => r.group))];
  $('sp-rules').innerHTML = `<div class="muted">Rules and conventions the tools apply locally. <span class="badge bad">mandatory</span> must hold · <span class="badge info">check</span> verified automatically · <span class="badge ok">default</span> used unless you say otherwise · <span class="badge warn">convention</span> how things are represented.</div>`
    + groups.map(g => `<div class="rulegrp">${esc(g)}</div>` + plugCat.rules.filter(r => r.group === g).map(r => `<div class="rule"><div class="row" style="margin:0;gap:8px"><b>${esc(r.title)}</b>${lvBadge(r.level)}</div><div>${esc(r.text)}</div><div class="w mono">${esc(r.where)}</div></div>`).join('')).join('');
}
function renderTools() {
  $('sp-tools').innerHTML = `<div class="muted">Local tools Claude calls instead of writing scripts: <span class="mono">python …/viewer/cad4ai.py &lt;command&gt;</span>. Heavy work on this PC, a few lines of JSON back.</div>
    <table class="ptable"><thead><tr><th>Command</th><th>Arguments</th><th>What it does</th></tr></thead><tbody>${plugCat.tools.map(t => `<tr><td class="mono">${esc(t.cmd)}</td><td class="mono">${esc(t.args)}</td><td>${esc(t.what)}</td></tr>`).join('')}</tbody></table>`;
}
function renderSkills() {
  $('sp-skills').innerHTML = `<div class="rulegrp">Skills (instructions Claude loads only when the task needs them)</div>`
    + plugCat.skills.map(k => `<details class="skill"><summary><b>${esc(k.name)}</b> — <span class="muted">${esc(k.description.slice(0, 160))}${k.description.length > 160 ? '…' : ''}</span></summary>${k.scripts.length ? `<div class="muted mono">scripts: ${esc(k.scripts.join(', '))}</div>` : ''}<pre>${esc(k.body)}</pre></details>`).join('')
    + `<div class="rulegrp">Hooks (run automatically around Claude's tool calls)</div><table class="ptable"><thead><tr><th>Event</th><th>On</th><th>What</th><th>Timeout</th></tr></thead><tbody>${plugCat.hooks.map(h => `<tr><td>${esc(h.event)}</td><td class="mono">${esc(h.matcher)}</td><td>${esc(h.what)}</td><td>${h.timeout ?? ''} s</td></tr>`).join('')}</tbody></table>`;
}
function renderData() {
  const d = plugCat.data;
  $('sp-data').innerHTML = `<div class="muted">Everything CAD4Ai keeps lives in <span class="mono">${esc(d.home)}</span>. The app folder (<span class="mono">${esc(d.app_folder)}</span>) holds no project data.</div>
    <table class="ptable"><thead><tr><th>Folder</th><th>Size</th><th>Files</th><th>What</th><th></th></tr></thead><tbody>${d.folders.map(f => `<tr><td class="mono">${esc(f.name)}</td><td>${f.mb} MB</td><td>${f.files}</td><td>${esc(f.what)}</td><td><button class="ghost" data-rev="${esc(f.path)}">Open</button></td></tr>`).join('')}</tbody></table>
    <div class="row" style="margin-top:10px;gap:6px"><button class="ghost" id="dTrim">Trim cache now</button><button class="ghost" id="dIndex">Rebuild script index</button><button class="ghost" id="dReload">Refresh</button></div>`;
  $('sp-data').querySelectorAll('[data-rev]').forEach(b => b.onclick = () => plugAct({ action: 'reveal', path: b.dataset.rev }).catch(e => toast(e.message, true)));
  $('dTrim').onclick = async () => { try { const r = await plugAct({ action: 'trim-cache' }); toast(`Cache trimmed: ${r.removed} files removed.`); await loadCatalog(true); renderData(); } catch (e) { toast(e.message, true); } };
  $('dIndex').onclick = async () => { try { await plugAct({ action: 'rebuild-index' }); toast('Script index is being rebuilt in the background.'); } catch (e) { toast(e.message, true); } };
  $('dReload').onclick = async () => { await loadCatalog(true); renderData(); };
}

$('setClose').onclick = $('setOk').onclick = () => $('settings').classList.remove('open');
$('settings').onclick = e => { if (e.target.id === 'settings') $('settings').classList.remove('open'); };
$('setReset').onclick = async () => {
  try { appSettings = (await api('/api/settings', { values: appDefaults })).values; renderSettings(); toast('Settings back to defaults.'); } catch (e) { toast(e.message, true); }
};
loadSettings();

/** Parts near some points (bounding boxes, exploded positions included): what a note is about. */
function nearPartNames(points) {
  const pts = points.filter(p => Array.isArray(p) && p.length === 3).map(p => new THREE.Vector3(...p));
  if (!pts.length || model.parts.length <= 25) return null;
  const r = Math.max(model.radius * 0.08, 30);
  const scored = model.parts.map(p => {
    const b = p.bbox.clone().translate(p.group.position);
    return { p, d: Math.min(...pts.map(q => b.distanceToPoint(q))) };
  }).filter(x => x.d <= r).sort((a, b) => a.d - b.d);
  return [...new Set(scored.map(x => x.p.name))].slice(0, 40);
}

/** Sizes of the clicked face that may equal a parameter (Ø, R, length). */
function faceValues(h) {
  const fa = model.parts[h.part]?.an.faces[h.faceId];
  if (!fa || fa.type !== 'cylinder') return [];
  return [2 * fa.radius, fa.radius, fa.length].map(r2);
}
function fetchRelated(h) {
  return api('/api/related', { parts: [model.parts[h.part].name], values: faceValues(h) });
}
async function showRelated(h) {
  const p = model.parts[h.part];
  try {
    const r = await fetchRelated(h);
    if (r.error && !r.params.length) return toast('Related parameters: ' + r.error, true);
    const known = new Set(params.map(x => x.name));
    const list = r.params.filter(x => known.has(x.name) && x.score >= 0.15).slice(0, 30);
    if (!list.length) return toast(`No parameter found that drives ${p.name}.`);
    relState = { label: p.name, list };
    paramGrpClosed.delete(REL_G);
    $('paramSearch').value = '';
    paramFilter = 'all';
    openTab('params'); renderParams();
    $('paramList').scrollIntoView({ block: 'start' });
  } catch (e) { toast('Related parameters failed: ' + e.message, true); }
}

// ---- quick change: one face, related parameters, one sentence; few tokens
let quickCtx = null;
async function openQuick(h) {
  const p = model.parts[h.part], fa = p.an.faces[h.faceId];
  quickCtx = { h, part: p.name, desc: fa ? describeFace(fa) : '', rel: [] };
  $('qWhere').textContent = `${p.name}${fa ? ` · face #${h.faceId}: ${quickCtx.desc}` : ''}`;
  $('qChips').innerHTML = '<span class="muted">Looking for related parameters…</span>';
  $('qText').value = '';
  $('qInfo').textContent = appSettings['quick.screenshot'] ? 'A screenshot is sent too (Settings).' : 'No screenshot: the face, the point and the parameters say where (cheapest).';
  $('quick').classList.add('open'); $('qText').focus();
  try {
    const r = await fetchRelated(h);
    const known = new Map(params.map(x => [x.name, x]));
    quickCtx.rel = r.params.filter(x => known.has(x.name)).slice(0, 8);
    $('qChips').innerHTML = quickCtx.rel.length
      ? quickCtx.rel.map(x => `<button class="ghost" data-n="${x.name}" title="${esc(x.why)} · click to add it to the request">${esc(x.name)} = ${esc(String(known.get(x.name).value))}</button>`).join('')
      : '<span class="muted">No related parameter found.</span>';
    $('qChips').querySelectorAll('[data-n]').forEach(b => b.onclick = () => {
      const t = $('qText'); t.value = (t.value ? t.value.replace(/\s*$/, ' ') : '') + b.dataset.n + ' '; t.focus();
    });
  } catch { $('qChips').innerHTML = ''; }
}
function closeQuick() { $('quick').classList.remove('open'); quickCtx = null; }
$('qCancel').onclick = closeQuick;
$('quick').onclick = e => { if (e.target.id === 'quick') closeQuick(); };
$('qText').onkeydown = e => {
  e.stopPropagation();
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('qSend').click(); } else if (e.key === 'Escape') closeQuick();
};
$('qSend').onclick = async () => {
  const comment = $('qText').value.trim();
  if (!comment) { $('qText').focus(); return toast('Write what should change.', true); }
  const { h, part, desc } = quickCtx;
  const point = h.local.map(r2);
  const payload = {
    kind: 'quick', model: model.info.path, name: model.info.name, step: model.info.step || null, comment,
    features: [{ index: 1, type: 'face', part, title: `Face #${h.faceId} of ${part}`, description: desc, point }],
    strokes: [], measurements: [], paint: [], anchor: point, anchorPart: part,
    parts: model.parts.map(p => p.name), nearParts: nearPartNames([h.world.toArray()]) || [part], source: model.source,
    image: appSettings['quick.screenshot'] ? composeShot().toDataURL('image/png') : '',
  };
  $('qSend').disabled = true;
  try { await api('/api/annotate', payload); closeQuick(); toast('Saved ✔ · it goes with your next message in the chat'); loadNotes(true); }
  catch (e) { toast('Sending failed: ' + e.message, true); }
  finally { $('qSend').disabled = false; }
};

// ---- checks after a parameter rebuild (on this computer, no tokens)
let lastCheck = null;
async function afterRebuildChecks() {
  const mode = appSettings['checks.afterRebuild'] || 'basic';
  const el = $('paramCheck');
  if (mode === 'off') { el.textContent = ''; return; }
  el.style.color = ''; el.textContent = 'Checking the model…';
  const out = [];
  try {
    const r = await api('/api/check');
    if (!r.ok) out.push(`✗ check failed: ${r.error || '?'}`);
    else {
      out.push(r.invalid.length ? `✗ invalid B-rep: ${r.invalid.slice(0, 6).join(', ')}${r.invalid.length > 6 ? '…' : ''}` : `✓ all ${r.parts} solids valid`);
      if (lastCheck && lastCheck.path === model.info.path) {
        const dv = r.volume - lastCheck.volume;
        const changed = Object.keys(r.vols).filter(k => Math.abs((lastCheck.vols[k] ?? 0) - r.vols[k]) > Math.max(1, r.vols[k] * 1e-4));
        out.push(`volume ${fmtn(r.volume / 1000, 1)} cm³ (${dv >= 0 ? '+' : ''}${fmtn(dv / 1000, 2)})${changed.length ? ` · changed: ${changed.slice(0, 5).join(', ')}${changed.length > 5 ? ` +${changed.length - 5}` : ''}` : ''}`);
      } else out.push(`volume ${fmtn(r.volume / 1000, 1)} cm³`);
      lastCheck = { path: model.info.path, volume: r.volume, vols: r.vols };
      out.push(`${r.seconds} s`);
    }
    if (mode === 'full' && model.parts.length > 1) {
      runCollisions();  // mesh check: highlights pairs in the Analyze tab
      el.textContent = out.join(' · ') + ' · exact collisions…';
      try {
        const c = await api('/api/collide');  // exact B-rep check (cad4ai collide, all cores)
        if (!c.ok) out.push(`✗ collision check failed: ${c.error || '?'}`);
        else {
          const n = c.collisions.length;
          out.push(n ? `✗ ${n} colliding pair${n > 1 ? 's' : ''}: ${c.collisions.slice(0, 3).map(x => `${x.a}×${x.b} ${fmtn(x.overlap_mm3, 1)} mm³`).join(', ')}`
                     : `${c.unverified_n ? 'no collisions found' : '✓ no collisions'} (${c.pairs_checked} pairs, B-rep)`);
          if (c.unverified_n) out.push(`✗ ${c.unverified_n} pair${c.unverified_n > 1 ? 's' : ''} not verified: ${c.unverified.slice(0, 3).map(x => `${x.a}×${x.b}`).join(', ')}`);
          if (c.expected_fastener_overlaps) out.push(`${c.expected_fastener_overlaps} fastener overlaps ignored`);
        }
      } catch (e) {
        const n = anaState.colliding?.length ?? 0;
        out.push(n ? `✗ ${n} colliding pair${n > 1 ? 's' : ''} (Analyze tab)` : '✓ no collisions');
      }
    }
    el.textContent = out.join(' · ');
    el.style.color = el.textContent.includes('✗') ? 'var(--bad)' : '';
  } catch (e) { el.textContent = 'Check failed: ' + e.message; }
}

// ---- variants from one parameter (no Claude)
function renderSweep() {
  const nums = params.filter(p => p.type !== 'bool');
  $('sweepBox').style.display = nums.length ? '' : 'none';
  const cur = $('swName').value;
  $('swName').innerHTML = nums.map(p => `<option value="${p.name}">${esc(p.name)} = ${p.value}${p.unit ? ' ' + esc(p.unit) : ''}</option>`).join('');
  if (nums.some(p => p.name === cur)) $('swName').value = cur;
  swFill();
}
function swFill() {
  const p = params.find(x => x.name === $('swName').value);
  if (!p) return;
  const st = p.type === 'int' ? 1 : paramStep(p) * 10;
  $('swFrom').value = r2(p.value - 2 * st); $('swTo').value = r2(p.value + 2 * st); $('swStep').value = r2(st);
  swCount();
}
function swValues() {
  const a = +$('swFrom').value, b = +$('swTo').value, st = Math.abs(+$('swStep').value);
  if (!isFinite(a) || !isFinite(b) || !st) return [];
  const out = [];
  for (let v = Math.min(a, b); v <= Math.max(a, b) + 1e-9 && out.length < 13; v += st) out.push(r2(v));
  return out;
}
function swCount() { const n = swValues().length; $('swInfo').textContent = n > 12 ? 'too many values (max 12)' : `${n} variant${n === 1 ? '' : 's'}`; $('swRun').disabled = !n || n > 12; }
$('swName').onchange = swFill;
for (const id of ['swFrom', 'swTo', 'swStep']) $(id).oninput = swCount;
$('swRun').onclick = async () => {
  const vals = swValues(), name = $('swName').value;
  if (!confirm(`Rebuild the model ${vals.length}× (${name} = ${vals.join(', ')}) and save each as a variant next to the model?`)) return;
  $('swRun').disabled = true; $('swInfo').textContent = 'Rebuilding…';
  try {
    const r = await api('/api/sweep', { name, values: vals });
    $('swInfo').textContent = `${r.made.length} variant${r.made.length === 1 ? '' : 's'} saved${r.errors.length ? `, ${r.errors.length} failed` : ''}`;
    if (r.errors.length) toast('Some values failed: ' + r.errors.join(' | '), true);
    loadVariants();
  } catch (e) { $('swInfo').textContent = 'Failed: ' + e.message; }
  finally { $('swRun').disabled = false; }
};
