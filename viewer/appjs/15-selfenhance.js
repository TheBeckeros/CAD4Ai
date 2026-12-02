// CAD4Ai viewer part 15-selfenhance: the Self-enhance window (cad4ai self-enhance).
// Classic script (shares the global scope with the other parts); see appjs/README.md.
// Three tabs: Ideas (what the miners found in the transcripts, scripts and hook log, to accept or reject),
// Roadmap (what to build next, value per effort, and whether built ideas worked), Log (what Claude reported).
'use strict';
// Colours: severity = how bad one problem is (left bar + chip); recurrence = how often the same kind of problem
// (theme) came back (×N chip). Both together say what to fix first.
const SL_SEV = { critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low' };
const slSevChip = s => `<span class="slsev sev-${s}">${SL_SEV[s] || s}</span>`;
const slRecChip = n => `<span class="slrec rec-${n >= 3 ? 3 : n}" title="the same kind of problem ${n}× in the log">×${n}</span>`;
const SL_KINDS = { compute: 'Hand to the PC', tool: 'New tool', library: 'Library', knowhow: 'Know-how', automation: 'Automation', workflow: 'Workflow', code: 'Code fix' };
let slShowClosed = false, slTab = 'ideas', slKind = '', slStatus = 'new';

// tiny trend line of an idea's evidence count, one point per analyze day
function slSpark(trend) {
  if (!trend || trend.length < 2) return '';
  const ys = trend.map(p => p[1]), mx = Math.max(...ys, 1), w = 60, h = 16;
  const pts = ys.map((y, i) => `${(i / (ys.length - 1) * w).toFixed(1)},${(h - y / mx * (h - 2) - 1).toFixed(1)}`).join(' ');
  return `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-label="evidence trend"><polyline fill="none" stroke="currentColor" stroke-width="1.5" points="${pts}"/></svg>`;
}

async function renderSelfEnhanceWin() {
  const w = $('winBody');
  w.innerHTML = `<div class="whead"><h3>Self-enhance</h3><span class="muted">The plugin watches how we work and proposes what to improve or build next</span><span class="grow"></span>
    <button class="ghost" id="slAnalyze" title="mine the transcripts, scripts and hook log now">Analyze now</button>
    <button class="ghost" id="slRefresh">Refresh</button><button class="primary" id="wcBack">3D model</button></div>
    <div class="seg sltabs">${[['ideas', 'Ideas'], ['roadmap', 'Roadmap'], ['log', 'Log']].map(([k, t]) => `<button data-sltab="${k}" class="${slTab === k ? 'on' : ''}">${t}</button>`).join('')}</div>
    <div id="slBody" class="muted">Loading…</div>`;
  $('wcBack').onclick = back3d;
  $('slRefresh').onclick = renderSelfEnhanceWin;
  $('slAnalyze').onclick = async () => {
    $('slAnalyze').disabled = true; $('slAnalyze').textContent = 'Analyzing…';
    try { await api('/api/self-enhance', { analyze: true }); } catch (e) { toast(e.message, true); }
    renderSelfEnhanceWin();
  };
  w.querySelectorAll('[data-sltab]').forEach(b => b.onclick = () => { slTab = b.dataset.sltab; renderSelfEnhanceWin(); });
  let d;
  try { d = await api('/api/self-enhance'); } catch (e) { $('slBody').textContent = 'The server has no Self-enhance yet (restart the viewer after the plugin update): ' + e.message; return; }
  if (!$('slBody')) return;
  $('slBody').classList.remove('muted');
  ({ ideas: slIdeas, roadmap: slRoadmap, log: slLog })[slTab](d);
}

function slIdeas(d) {
  const ideas = d.ideas || [];
  const run = d.ideas_run || {}, st = run.stats || {};
  const n = s => ideas.filter(i => i.status === s && !(s === 'new' && i.stale)).length;
  const shown = ideas.filter(i => (!slKind || i.kind === slKind) && (slStatus === 'all' || i.status === slStatus) && (slStatus !== 'new' || !i.stale));
  const ev = i => {
    const e = i.evidence || {};
    const bits = [`${e.count ?? '?'}×`, e.sessions ? `${e.sessions} session(s)/project(s)` : '', (e.projects || []).length ? esc(e.projects.slice(0, 4).join(', ')) : '',
      e.tool_uses != null ? `the tool itself used ${e.tool_uses}×` : ''].filter(Boolean).join(' · ');
    const ex = [...(e.helpers ? [e.helpers.join(', ')] : []), ...(e.examples || [])].slice(0, 5);
    return `<div class="idev">${bits}${ex.length ? `<ul>${ex.map(x => `<li class="mono">${esc(String(x))}</li>`).join('')}</ul>` : ''}</div>`;
  };
  const card = i => `<div class="idea ib-${esc(i.kind)} ${['done', 'rejected'].includes(i.status) ? 'closed' : ''}">
      <div class="slrow"><span class="ik ik-${esc(i.kind)}">${esc(SL_KINDS[i.kind] || i.kind)}</span><b>${esc(i.title)}</b>
        <span class="muted">→ ${esc(i.target || '')}${i.effort ? ' · effort ' + esc(i.effort) : ''} · score ${i.score}</span>${slSpark(i.trend)}
        ${i.returned ? '<span class="slst st-open" title="rejected earlier, the evidence doubled since">back</span>' : ''}
        <span class="grow"></span><span class="slst st-${esc(i.status)}">${esc(i.status)}</span>
        ${i.status === 'new' ? `<button class="ghost" data-ik="${esc(i.key)}" data-dec="accept" title="opens a proposal in the log; Claude builds it when you ask">Accept</button><button class="ghost" data-ik="${esc(i.key)}" data-dec="reject" title="comes back only if the evidence doubles">Reject</button>`
          : i.status !== 'done' ? `<button class="ghost" data-ik="${esc(i.key)}" data-dec="new">Undecide</button>` : ''}</div>
      <div class="slprop">${esc(i.refined || i.proposal || '')}</div>
      ${i.refined ? `<div class="muted">Mined: ${esc(i.proposal || '')}</div>` : ''}
      ${ev(i)}
      ${i.existing ? `<div class="muted">Existing: <code>${esc(i.existing)}</code></div>` : ''}
      ${i.effect ? `<div><span class="muted">Effect:</span> ${i.effect.at_done}× → ${i.effect.now}× <b>${esc(i.effect.verdict)}</b></div>` : ''}
      <div class="muted mono" style="font-size:10.5px">${esc(i.key)}</div></div>`;
  $('slBody').innerHTML = `<div class="kpis">
      <div><b class="${n('new') ? 'twarn' : ''}">${n('new')}</b><span>new ideas</span></div>
      <div><b>${n('accepted')}</b><span>accepted, to build</span></div>
      <div><b class="${n('done') ? 'tok' : ''}">${n('done')}</b><span>built</span></div>
      <div><b>${st.sessions ?? '–'}</b><span>sessions read</span></div>
      <div><b>${st.throwaway_scripts ?? '–'}</b><span>throwaway scripts</span></div>
      <div><b>${st.scripts ?? '–'}</b><span>model scripts</span></div></div>
    <div class="sllegend"><span class="muted">Kind:</span>
      <span class="seg">${[['', 'All'], ...Object.entries(SL_KINDS)].map(([k, t]) => `<button data-slk="${k}" class="${slKind === k ? 'on' : ''}">${t}</button>`).join('')}</span>
      <span class="seg" style="margin-left:10px">${['new', 'accepted', 'done', 'rejected', 'all'].map(s => `<button data-sls="${s}" class="${slStatus === s ? 'on' : ''}">${s}</button>`).join('')}</span>
      <span class="muted" style="margin-left:10px">${run.t ? 'last analysis ' + new Date(run.t * 1000).toLocaleString() + (st.seconds != null ? ` (${st.seconds} s)` : '') : 'not analyzed yet: Analyze now'}</span></div>
    ${shown.map(card).join('') || '<div class="muted">Nothing here. Ideas come from the transcripts of past sessions, the model scripts and the hook log; Claude sharpens them with <code>cad4ai self-enhance refine</code>.</div>'}
    <div class="muted" style="margin-top:8px">Everything is read on this computer; only short snippets are kept as evidence. Accept opens a proposal in the Log; ask Claude to build it. A rejected idea returns only if its evidence doubles.</div>`;
  $('slBody').querySelectorAll('[data-slk]').forEach(b => b.onclick = () => { slKind = b.dataset.slk; slIdeas(d); });
  $('slBody').querySelectorAll('[data-sls]').forEach(b => b.onclick = () => { slStatus = b.dataset.sls; slIdeas(d); });
  $('slBody').querySelectorAll('[data-ik]').forEach(b => b.onclick = async () => {
    try { await api('/api/self-enhance', { key: b.dataset.ik, decision: b.dataset.dec }); renderSelfEnhanceWin(); } catch (e) { toast(e.message, true); }
  });
}

function slRoadmap(d) {
  const r = d.roadmap || { steps: [], done: [] };
  const step = s => `<div class="rmstep"><span class="n">${s.step}</span><div>
      <div class="slrow"><span class="ik ik-${esc(Object.keys(SL_KINDS).find(k => SL_KINDS[k] === s.kind) || s.kind)}">${esc(s.kind)}</span><b>${esc(s.title)}</b>
        <span class="slst st-${s.status === 'accepted' ? 'open' : 'new'}">${esc(s.status)}</span></div>
      <div class="slprop">${esc(s.proposal)}</div></div>
      <div class="muted" style="text-align:right">→ ${esc(s.target || '')}<br>effort ${esc(s.effort)} · value ${s.value}</div></div>`;
  $('slBody').innerHTML = `<div class="muted" style="margin-bottom:6px">Accepted ideas first, then the strongest new ones; ordered by value per effort (Claude sets the effort S / M / L when it sharpens an idea).</div>
    ${r.steps.map(step).join('') || '<div class="muted">Nothing on the roadmap yet: accept ideas in the Ideas tab.</div>'}
    ${card('Built — did it work?', r.done.length ? `<table class="ptable"><tbody>${r.done.map(x => `<tr><td>${esc(x.title)}</td><td>${x.effect ? `${x.effect.at_done}× → ${x.effect.now}× <b>${esc(x.effect.verdict)}</b>` : '<span class="muted">measured from the next analysis</span>'}</td></tr>`).join('')}</tbody></table>` : '<div class="muted">Nothing built from an idea yet.</div>', false)}`;
}

function slLog(d) {
  const w = $('slBody');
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
  w.innerHTML = `<div class="kpis">
      <div><b>${openN}</b><span>open proposals</span></div>
      <div><b class="${hotN ? 'tbad' : ''}">${hotN}</b><span>open critical / high</span></div>
      <div><b class="${recN ? 'twarn' : ''}">${recN}</b><span>recurring themes (×2+)</span></div>
      <div><b>${d.entries.length}</b><span>entries</span></div></div>
    <div class="sllegend"><span class="muted">Severity:</span> ${Object.keys(SL_SEV).map(slSevChip).join(' ')}
      <span class="muted" style="margin-left:14px">Recurrence of the theme:</span> ${slRecChip(1)} once ${slRecChip(2)} twice ${slRecChip(3)} 3× or more
      <span class="muted" style="margin-left:14px">Ranked by score = cost × severity, doubled when recurring.</span>
      <label class="muted" style="margin-left:14px"><input type="checkbox" id="slClosed" ${slShowClosed ? 'checked' : ''}> show closed</label></div>
    ${groups || '<div class="muted">Nothing open. Claude logs every friction with <code>cad4ai self-enhance add</code> (skill cad-self-enhance).</div>'}
    ${card(`Script failures the hooks counted <span class="muted">— model scripts that ended in a traceback, per folder</span>`, doc.length
      ? `<table class="ptable"><tbody>${doc.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v}×</td></tr>`).join('')}</tbody></table>` : '<div class="muted">None.</div>', false)}
    <div class="muted mono" style="margin-top:6px">${esc(d.log || '')}</div>`;
  $('slClosed').onchange = () => { slShowClosed = $('slClosed').checked; slLog(d); };
  w.querySelectorAll('[data-sl]').forEach(b => b.onclick = async () => {
    try { await api('/api/self-enhance', { id: +b.dataset.sl, status: b.dataset.st }); renderSelfEnhanceWin(); } catch (e) { toast(e.message, true); }
  });
}
