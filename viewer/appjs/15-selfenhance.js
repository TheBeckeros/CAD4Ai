// CAD4Ai viewer part 15-selfenhance: the Self-enhance window (Claude's own debugging log, cad4ai self-enhance).
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// Colours: severity = how bad one problem is (left bar + chip); recurrence = how often the same kind of problem
// (theme) came back (×N chip). Both together say what to fix first.
const SL_SEV = { critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low' };
const slSevChip = s => `<span class="slsev sev-${s}">${SL_SEV[s] || s}</span>`;
const slRecChip = n => `<span class="slrec rec-${n >= 3 ? 3 : n}" title="the same kind of problem ${n}× in the log">×${n}</span>`;
let slShowClosed = false;

async function renderSelfEnhanceWin() {
  const w = $('winBody');
  w.innerHTML = `<div class="whead"><h3>Self-enhance</h3><span class="muted">Claude's own debugging log: what went wrong, why, and what to change so it does not come back</span><span class="grow"></span>
    <label class="muted" style="margin-right:8px"><input type="checkbox" id="slClosed" ${slShowClosed ? 'checked' : ''}> show closed</label>
    <button class="ghost" id="slRefresh">Refresh</button><button class="primary" id="wcBack">3D model</button></div><div id="slBody" class="muted">Loading…</div>`;
  $('wcBack').onclick = back3d;
  $('slRefresh').onclick = renderSelfEnhanceWin;
  $('slClosed').onchange = () => { slShowClosed = $('slClosed').checked; renderSelfEnhanceWin(); };
  let d;
  try { d = await api('/api/self-enhance'); } catch (e) { $('slBody').textContent = 'The server has no Self-enhance yet (restart the viewer after the plugin update): ' + e.message; return; }
  if (!$('slBody')) return;
  const live = e => e.status === 'open' || e.status === 'noted';
  const openN = d.entries.filter(e => e.status === 'open').length;
  const hotN = d.entries.filter(e => live(e) && (e.sev === 'critical' || e.sev === 'high')).length;
  const recN = d.groups.filter(g => g.count >= 2 && g.open).length;
  const byId = Object.fromEntries(d.entries.map(e => [e.id, e]));
  const entry = e => `<div class="slentry ${live(e) ? '' : 'closed'}">
      <div class="slrow">${slSevChip(e.sev)}<b>#${e.id}</b><span class="muted">${new Date(e.t * 1000).toLocaleString()} · ${esc(e.project || '')} · ${esc(e.cat || '')} → ${esc(e.target || '')} · cost ${e.cost ?? 1}</span>
        <span class="grow"></span><span class="slst st-${esc(e.status)}">${esc(e.status)}</span>
        ${live(e) ? `<button class="ghost" data-sl="${e.id}" data-st="done" title="the proposal is built">Done</button><button class="ghost" data-sl="${e.id}" data-st="rejected" title="not worth it">Reject</button>`
                  : `<button class="ghost" data-sl="${e.id}" data-st="open">Reopen</button>`}</div>
      <div class="slwhat">${esc(e.what)}</div>
      ${e.cause ? `<div><span class="muted">Cause:</span> ${esc(e.cause)}</div>` : ''}
      ${e.fix ? `<div><span class="muted">Fixed now:</span> ${esc(e.fix)}</div>` : ''}
      ${e.proposal ? `<div class="slprop"><span class="muted">Proposal:</span> ${esc(e.proposal)}</div>` : ''}
      ${e.note ? `<div class="muted">Note: ${esc(e.note)}</div>` : ''}</div>`;
  const groups = d.groups.filter(g => slShowClosed || g.open).map(g => {
    const es = g.ids.map(i => byId[i]).filter(e => slShowClosed || live(e));
    return `<div class="slgroup sevbar-${g.sev}">
      <div class="slhead">${slSevChip(g.sev)}${slRecChip(g.count)}<b>${esc(g.theme)}</b><span class="muted">${g.open} open of ${g.count} · score ${g.score}</span></div>
      ${es.map(entry).join('')}</div>`;
  }).join('');
  const doc = Object.entries(d.doctor_failures_by_project || {}).sort((a, b) => b[1] - a[1]);
  $('slBody').classList.remove('muted');
  $('slBody').innerHTML = `<div class="kpis">
      <div><b>${openN}</b><span>open proposals</span></div>
      <div><b class="${hotN ? 'tbad' : ''}">${hotN}</b><span>open critical / high</span></div>
      <div><b class="${recN ? 'twarn' : ''}">${recN}</b><span>recurring themes (×2+)</span></div>
      <div><b>${d.entries.length}</b><span>entries</span></div></div>
    <div class="sllegend"><span class="muted">Severity:</span> ${Object.keys(SL_SEV).map(slSevChip).join(' ')}
      <span class="muted" style="margin-left:14px">Recurrence of the theme:</span> ${slRecChip(1)} once ${slRecChip(2)} twice ${slRecChip(3)} 3× or more
      <span class="muted" style="margin-left:14px">Ranked by score = cost × severity, doubled when recurring.</span></div>
    ${groups || '<div class="muted">Nothing open. Claude logs every friction with <code>cad4ai self-enhance add</code> (skill cad-self-enhance).</div>'}
    ${card(`Script failures the hooks counted <span class="muted">— model scripts that ended in a traceback, per folder</span>`, doc.length
      ? `<table class="ptable"><tbody>${doc.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v}×</td></tr>`).join('')}</tbody></table>` : '<div class="muted">None.</div>', false)}
    <div class="muted mono" style="margin-top:6px">${esc(d.log || '')}</div>`;
  $('slBody').querySelectorAll('[data-sl]').forEach(b => b.onclick = async () => {
    try { await api('/api/self-enhance', { id: +b.dataset.sl, status: b.dataset.st }); renderSelfEnhanceWin(); } catch (e) { toast(e.message, true); }
  });
}
