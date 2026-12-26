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
let slShowClosed = false, slTab = 'ideas', slKind = '', slStatus = 'new', slQ = '', slSort = 'score';
// one labelled block per question the user asks of a card: what is it, what does it cause, the fix, the gain
const slSec = (label, html, cls = '') => html ? `<div class="slsec ${cls}"><span class="sllab">${label}</span><div>${html}</div></div>` : '';
const slHit = (...xs) => !slQ || xs.join(' ').toLowerCase().includes(slQ.toLowerCase());
/** Filter box + sort, the same in Ideas and Log; keeps the caret while typing. */
function slBar(sorts, rerender) {
  setTimeout(() => {
    const q = $('slQ'); if (!q) return;
    q.oninput = () => { slQ = q.value; const p = q.selectionStart; rerender(); const q2 = $('slQ'); q2.focus(); q2.setSelectionRange(p, p); };
    $('slSort').value = slSort in sorts ? slSort : Object.keys(sorts)[0];
    $('slSort').onchange = () => { slSort = $('slSort').value; rerender(); };
  });
  return `<input id="slQ" placeholder="Filter…" value="${esc(slQ)}" style="min-width:180px">
    <select id="slSort">${Object.entries(sorts).map(([k, t]) => `<option value="${k}">${t}</option>`).join('')}</select>`;
}
function slIdeaPrompt(list) {
  return (list.length === 1 ? 'Self-enhance idea from the CAD4Ai viewer:' : `${list.length} self-enhance ideas from the CAD4Ai viewer:`) + '\n'
    + list.slice(0, 20).map(i => `- [${i.key}] ${i.title} (${SL_KINDS[i.kind] || i.kind}, seen ${i.evidence?.count ?? '?'}×): ${i.refined || i.proposal || ''}`).join('\n')
    + '\nJudge each against the evidence (skill cad-self-enhance), sharpen the real ones into a concrete general design (refine), and tell me'
    + ' briefly what each fixes, how, the gain and the effort. Build only after my yes.';
}
function slLogPrompt(list) {
  return (list.length === 1 ? 'Self-enhance log entry from the CAD4Ai viewer:' : `${list.length} self-enhance log entries from the CAD4Ai viewer:`) + '\n'
    + list.slice(0, 20).map(e => `- #${e.id} [${e.theme || e.cat}] ${e.what}${e.cause ? ` | cause: ${e.cause}` : ''}${e.proposal ? ` | proposal: ${e.proposal}` : ''}`).join('\n')
    + '\nTreat these as one class of problem: propose the general, systemic fix of the plugin (not of one model), with what it changes,'
    + ' its benefit and effort. Build it after my yes, then mark the entries done.';
}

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
    <button class="ghost" id="slRefresh">Refresh</button><button class="primary" id="wcBack">${BACK}</button></div>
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
  const EFF = { S: 1, M: 2, L: 3 };
  const shown = ideas.filter(i => (!slKind || i.kind === slKind) && (slStatus === 'all' || i.status === slStatus) && (slStatus !== 'new' || !i.stale)
      && slHit(i.title, i.key, i.proposal, i.refined, i.target, ...(i.evidence?.examples || []).map(String)))
    .sort(slSort === 'count' ? (a, b) => (b.evidence?.count ?? 0) - (a.evidence?.count ?? 0)
      : slSort === 'effort' ? (a, b) => (EFF[a.effort] ?? 9) - (EFF[b.effort] ?? 9) || b.score - a.score
      : slSort === 'name' ? (a, b) => a.title.localeCompare(b.title) : (a, b) => b.score - a.score);
  const ev = i => {
    const e = i.evidence || {};
    const ex = [...(e.helpers ? [e.helpers.join(', ')] : []), ...(e.examples || [])].slice(0, 5);
    return ex.length ? `<details class="idev"><summary class="muted">Evidence (${ex.length} example${ex.length === 1 ? '' : 's'})</summary><ul>${ex.map(x => `<li class="mono">${esc(String(x))}</li>`).join('')}</ul></details>` : '';
  };
  const causes = i => {
    const e = i.evidence || {};
    return [`Seen ${e.count ?? '?'}×`, e.sessions ? `in ${e.sessions} session(s)/project(s)` : '', (e.projects || []).length ? `(${esc(e.projects.slice(0, 4).join(', '))})` : '',
      e.tool_uses != null ? `· the existing tool was used only ${e.tool_uses}×` : ''].filter(Boolean).join(' ')
      + ` — each time it costs hand work, tokens or a retry.`;
  };
  const gain = i => i.benefit ? esc(i.benefit) : `${({ compute: 'The PC computes it exactly, no hand scripts', tool: 'One command instead of a throwaway script', library: 'One tested function instead of copies', knowhow: 'Right the first time, no correction round', automation: 'Done automatically, nobody has to remember', workflow: 'Fewer steps and rounds', code: 'The bug stops coming back' })[i.kind] || 'Less rework'}; about ${i.evidence?.count ?? '?'} repeats saved so far.`;
  const card = i => `<div class="idea ib-${esc(i.kind)} ${['done', 'rejected'].includes(i.status) ? 'closed' : ''}">
      <div class="slrow"><span class="ik ik-${esc(i.kind)}">${esc(SL_KINDS[i.kind] || i.kind)}</span><b>${esc(i.title)}</b>${slSpark(i.trend)}
        ${i.returned ? '<span class="slst st-open" title="rejected earlier, the evidence doubled since">back</span>' : ''}
        <span class="grow"></span><span class="muted">${i.effort ? 'effort ' + esc(i.effort) + ' · ' : ''}score ${i.score}</span><span class="slst st-${esc(i.status)}">${esc(i.status)}</span>
        ${askBtn(`data-iask="${esc(i.key)}"`)}
        ${i.status === 'new' ? `<button class="ghost" data-ik="${esc(i.key)}" data-dec="accept" title="opens a proposal in the log; Claude builds it when you ask">Accept</button><button class="ghost" data-ik="${esc(i.key)}" data-dec="reject" title="comes back only if the evidence doubles">Reject</button>`
          : i.status !== 'done' ? `<button class="ghost" data-ik="${esc(i.key)}" data-dec="new">Undecide</button>` : ''}</div>
      ${slSec('What it is', `${esc(SL_KINDS[i.kind] || i.kind)} in <code>${esc(i.target || '?')}</code>${i.existing ? ` · exists already: <code>${esc(i.existing)}</code>` : ''}`)}
      ${slSec('What it causes', causes(i))}
      ${slSec('Solution', esc(i.refined || i.proposal || ''), 'slprop')}
      ${slSec('Benefit', gain(i))}
      ${i.effect ? slSec('Effect', slEffect(i.effect)) : ''}
      ${ev(i)}</div>`;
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
    <div class="sllegend">${slBar({ score: 'Best score', count: 'Seen most often', effort: 'Least effort', name: 'Name A–Z' }, () => slIdeas(d))}
      ${shown.length ? askBtn('id="slAskIdeas"', 'All ideas shown by this filter as one request').replace('→ Claude', `→ Claude (${Math.min(shown.length, 20)} shown)`) : ''}</div>
    ${shown.map(card).join('') || '<div class="muted">Nothing here. Ideas come from the transcripts of past sessions, the model scripts and the hook log; Claude sharpens them with <code>cad4ai self-enhance refine</code>.</div>'}
    <div class="muted" style="margin-top:8px">Everything is read on this computer; only short snippets are kept as evidence. Accept opens a proposal in the Log; ask Claude to build it. A rejected idea returns only if its evidence doubles.</div>`;
  $('slBody').querySelectorAll('[data-slk]').forEach(b => b.onclick = () => { slKind = b.dataset.slk; slIdeas(d); });
  $('slBody').querySelectorAll('[data-sls]').forEach(b => b.onclick = () => { slStatus = b.dataset.sls; slIdeas(d); });
  $('slBody').querySelectorAll('[data-iask]').forEach(b => b.onclick = () => askClaude(slIdeaPrompt(shown.filter(i => i.key === b.dataset.iask))));
  if ($('slAskIdeas')) $('slAskIdeas').onclick = () => askClaude(slIdeaPrompt(shown));
  $('slBody').querySelectorAll('[data-ik]').forEach(b => b.onclick = async () => {
    try { await api('/api/self-enhance', { key: b.dataset.ik, decision: b.dataset.dec }); renderSelfEnhanceWin(); } catch (e) { toast(e.message, true); }
  });
}

// e.per: a rate per piece of work (cases before / after beside it); without it a plain count
const slEffect = e => `${e.at_done}${e.per ? '' : '×'} → ${e.now}${e.per ? ` ${esc(e.per)}` : '×'} <b>${esc(e.verdict)}</b>${
  e.cases ? ` <span class="muted">(${e.cases[0]} cases in ${e.sessions[0]} sessions before, ${e.cases[1]} in ${e.sessions[1]} after)</span>` : ''}`;

function slRoadmap(d) {
  const r = d.roadmap || { steps: [], done: [] };
  const step = s => `<div class="rmstep"><span class="n">${s.step}</span><div>
      <div class="slrow"><span class="ik ik-${esc(Object.keys(SL_KINDS).find(k => SL_KINDS[k] === s.kind) || s.kind)}">${esc(s.kind)}</span><b>${esc(s.title)}</b>
        <span class="slst st-${s.status === 'accepted' ? 'open' : 'new'}">${esc(s.status)}</span></div>
      <div class="slprop">${esc(s.proposal)}</div></div>
      <div class="muted" style="text-align:right">→ ${esc(s.target || '')}<br>effort ${esc(s.effort)} · value ${s.value}</div></div>`;
  $('slBody').innerHTML = `<div class="muted" style="margin-bottom:6px">Accepted ideas first, then the strongest new ones; ordered by value per effort (Claude sets the effort S / M / L when it sharpens an idea).</div>
    ${r.steps.map(step).join('') || '<div class="muted">Nothing on the roadmap yet: accept ideas in the Ideas tab.</div>'}
    ${card('Built — did it work?', r.done.length ? `<table class="ptable"><tbody>${r.done.map(x => `<tr><td>${esc(x.title)}</td><td>${x.effect ? slEffect(x.effect) : '<span class="muted">measured from the next analysis</span>'}</td></tr>`).join('')}</tbody></table>` : '<div class="muted">Nothing built from an idea yet.</div>', false)}`;
}

function slLog(d) {
  const w = $('slBody');
  const live = e => e.status === 'open' || e.status === 'noted';
  const openN = d.entries.filter(e => e.status === 'open').length;
  const hotN = d.entries.filter(e => live(e) && (e.sev === 'critical' || e.sev === 'high')).length;
  const recN = d.groups.filter(g => g.count >= 2 && g.open).length;
  const byId = Object.fromEntries(d.entries.map(e => [e.id, e]));
  const CAT = { method: 'How the design was approached', code: 'Bug in the plugin code', check: 'A check missing or too noisy', tool: 'A tool is missing', knowledge: 'Wrong fact or standard', workflow: 'Order of steps, time, tokens' };
  const gain = e => e.benefit ? esc(e.benefit)
    : e.proposal ? `Next time right the first time: saves about ${e.cost ?? 1} extra round${(e.cost ?? 1) === 1 ? '' : 's'} each time this kind of problem would come back.` : '';
  const hit = e => slHit(e.what, e.cause, e.proposal, e.fix, e.theme, e.project, e.cat, e.target, '#' + e.id);
  const entry = e => `<div class="slentry ${live(e) ? '' : 'closed'}">
      <div class="slrow">${slSevChip(e.sev)}<b>#${e.id}</b><span class="muted">${esc(CAT[e.cat] || e.cat || '')} → ${esc(e.target || '')}</span>
        <span class="grow"></span><span class="muted">${new Date(e.t * 1000).toLocaleDateString()} · ${esc(e.project || '')}</span><span class="slst st-${esc(e.status)}">${esc(e.status)}</span>
        ${askBtn(`data-lask="${e.id}"`)}
        ${live(e) ? `<button class="ghost" data-sl="${e.id}" data-st="done" title="the proposal is built">Done</button><button class="ghost" data-sl="${e.id}" data-st="rejected" title="not worth it">Reject</button>`
                  : `<button class="ghost" data-sl="${e.id}" data-st="open">Reopen</button>`}</div>
      ${slSec('What it is', esc(e.what), 'slwhat')}
      ${slSec('What it causes', `${esc(e.cause || '')}${e.cause ? '<br>' : ''}<span class="muted">Cost ${e.cost ?? 1} extra round${(e.cost ?? 1) === 1 ? '' : 's'} · severity ${esc(SL_SEV[e.sev] || e.sev || '')}</span>`)}
      ${slSec('Solution', esc(e.proposal || ''), 'slprop')}
      ${slSec('Benefit', gain(e))}
      ${e.fix ? slSec('Done that time', esc(e.fix), 'muted') : ''}
      ${e.note ? slSec('Note', esc(e.note), 'muted') : ''}</div>`;
  const SEVN = { critical: 4, high: 3, medium: 2, low: 1 };
  const gsort = slSort === 'new' ? (a, b) => Math.max(...b.ids) - Math.max(...a.ids)
    : slSort === 'sev' ? (a, b) => (SEVN[b.sev] || 0) - (SEVN[a.sev] || 0) || b.score - a.score
    : slSort === 'count' ? (a, b) => b.count - a.count || b.score - a.score : (a, b) => b.score - a.score;
  const shownEntries = [];
  const groups = d.groups.filter(g => slShowClosed || g.open).slice().sort(gsort).map(g => {
    const es = g.ids.map(i => byId[i]).filter(e => e && (slShowClosed || live(e)) && hit(e));
    if (!es.length) return '';
    shownEntries.push(...es);
    return `<details class="slgroup sevbar-${g.sev}" ${slQ || d.groups.length <= 6 ? 'open' : ''}>
      <summary class="slhead">${slSevChip(g.sev)}${slRecChip(g.count)}<b>${esc(g.theme)}</b><span class="muted">${g.open} open of ${g.count} · score ${g.score}</span>
        <span class="grow"></span>${askBtn(`data-gask="${esc(g.theme)}"`, 'The whole theme as one request: one systemic fix')}</summary>
      ${es.map(entry).join('')}</details>`;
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
    <div class="sllegend">${slBar({ score: 'Best score', sev: 'Most severe', count: 'Most recurring', new: 'Newest' }, () => slLog(d))}</div>
    ${groups || '<div class="muted">Nothing open. Claude logs every friction with <code>cad4ai self-enhance add</code> (skill cad-self-enhance).</div>'}
    ${card(`Script failures the hooks counted <span class="muted">— model scripts that ended in a traceback, per folder</span>`, doc.length
      ? `<table class="ptable"><tbody>${doc.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v}×</td></tr>`).join('')}</tbody></table>` : '<div class="muted">None.</div>', false)}
    <div class="muted mono" style="margin-top:6px">${esc(d.log || '')}</div>`;
  $('slClosed').onchange = () => { slShowClosed = $('slClosed').checked; slLog(d); };
  w.querySelectorAll('[data-lask]').forEach(b => b.onclick = () => askClaude(slLogPrompt([byId[+b.dataset.lask]])));
  w.querySelectorAll('[data-gask]').forEach(b => b.onclick = ev => { ev.preventDefault(); askClaude(slLogPrompt(shownEntries.filter(e => (e.theme || '') === b.dataset.gask || d.groups.find(g => g.theme === b.dataset.gask)?.ids.includes(e.id)))); });
  w.querySelectorAll('[data-sl]').forEach(b => b.onclick = async () => {
    try { await api('/api/self-enhance', { id: +b.dataset.sl, status: b.dataset.st }); renderSelfEnhanceWin(); } catch (e) { toast(e.message, true); }
  });
}
