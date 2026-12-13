// --- Insight tab: the inspector's findings (grouped by cause), the understanding and the intent of the model.
// Data: GET /api/insight (<model>.inspect.json, .understanding.md, .intent.md). A click on a finding shows only its
// parts; "Show all" brings the rest back.
let insightKey = '';
const SEV_LABEL = { 3: 'falls / fails', 2: 'fault', 1: 'note' };
const SEV_COLOR = { 3: '#c0392b', 2: '#d68910', 1: '#7f8c8d' };

function insEsc(s) { return String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }

function showOnlyParts(names) {
  if (!model.parts?.length) return;
  const set = new Set(names);
  const hit = model.parts.filter(q => set.has(q.name) || set.has(String(q.name).replace(/#\d+$/, '')));
  if (!hit.length) { toast('These parts are not in the loaded model', true); return; }
  if (DASH) { openTab('parts'); revealPart(hit[0].index); return; }
  setPartsVisible(q => hit.includes(q));
}

async function loadInsight(force) {
  if (!model.info) return;
  let d;
  try { d = await api('/api/insight'); } catch (e) { return; }
  const key = JSON.stringify([d.inspect?.seconds, d.inspect?.findings?.length, (d.understanding || '').length, (d.intent || '').length]);
  if (!force && key === insightKey) return;
  insightKey = key;
  const fs = d.inspect?.findings || [];
  $('nInsight').textContent = String(fs.filter(x => x.severity >= 2).length);
  $('insHead').textContent = d.inspect
    ? `Level ${d.inspect.level}: ${fs.length} cause(s), ${d.inspect.solids} solids, ${d.inspect.seconds} s` + (d.inspect.waived ? `, ${d.inspect.waived} accepted` : '')
    : 'No inspection yet: Claude runs cad4ai inspect.';
  $('insList').innerHTML = fs.map((x, i) => `<div class="item ins" data-i="${i}" style="border-left:3px solid ${SEV_COLOR[x.severity] || '#999'};padding:3px 6px;margin:3px 0;cursor:pointer">
      <div><b>${insEsc(x.id)}</b> <span class="muted">${insEsc(SEV_LABEL[x.severity] || '')} · ${insEsc(x.kind)}${x.count > 1 ? ' ×' + x.count : ''}</span></div>
      <div>${insEsc(x.cause)}</div>
      <div class="muted" style="font-size:11px">${insEsc(x.fix)}${x.origin ? ' · ' + insEsc(x.origin) : ''}</div></div>`).join('')
    || '<div class="muted">Nothing found.</div>';
  document.querySelectorAll('#insList .ins').forEach(el => el.onclick = () => showOnlyParts(fs[+el.dataset.i].parts || []));
  $('insUnd').textContent = d.understanding || 'No understanding yet (cad4ai understand M --prepare / --ingest).';
  $('insIntent').textContent = d.intent || 'No intent file (<model>.intent.md).';
}

$('insReload').onclick = () => loadInsight(true);
$('insAll').onclick = () => setPartsVisible(() => true);
setTimeout(() => loadInsight(true), 1500);
setInterval(() => { if (model.info && document.querySelector('#tabs button[data-tab="insight"]').classList.contains('on')) loadInsight(); }, 4000);
