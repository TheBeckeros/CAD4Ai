// The look of the whole CAD4Ai environment (3D viewer, the dashboard beside SolidCraft, the construction canvas):
// "claude" (warm greys, clay accent) or "solidcraft" (the SolidCraft window: cool slate panels, blue accent; colours
// measured from its window 2026-12-14, tests/test_skin.py). Loaded in <head> of every page, before the first paint.
// The choice is the setting "ui.skin" (~/.CAD4Ai-settings.json), shared by every page and browser; localStorage only
// keeps the first paint right until the server answers.
(() => {
  const KEY = 'cad4ai.skin';
  const root = document.documentElement;
  const SC = {
    // window parts, measured: title bar, ribbon / panels, viewport, inputs, hover row, dividers
    titlebar: '#1a1f23', panel: '#262a33', viewport: '#2d333f', input: '#20242d', hov: '#323845', row: '#2d313c',
    line: '#2d313c', divider: '#3f434e', text: '#e8ecf4', dim: '#9fa3ae', faint: '#787d89',
    accent: '#3689ef', accentH: '#2f78d6', activeBg: 'rgba(54,137,239,.30)', activeText: '#b0d5fe', icon: '#91aaca',
  };
  const THREE_COLORS = {
    claude: { bg: 0x262624, grid1: 0x55524b, grid2: 0x33322f, base: 0xa9a49a, hover: 0x7fa7d6, sel: 0xd97757,
              edge: 0x101210, axes: [0xe5655a, 0x7cbf8a, 0x7fa7d6], hub: 0xc2c0b6,
              cube: ['#33322f', '#4d4b46', '#faf9f5', 0x8e8c84] },
    solidcraft: { bg: 0x2d333f, grid1: 0x4a5160, grid2: 0x363c48, base: 0xb4bac4, hover: 0x7fb4ff, sel: 0x3689ef,
                  edge: 0x0e1014, axes: [0xe03a3a, 0x3fae4a, 0x3a6ae6], hub: 0xc9ced8,
                  cube: [SC.panel, SC.divider, SC.text, 0x5a6170] },
  };
  const css = `
:root[data-skin=solidcraft]{
  --bg:${SC.viewport};--bg2:${SC.input};--panel:${SC.panel};--panel2:${SC.row};--hov:${SC.hov};--line:${SC.line};--line2:${SC.divider};
  --text:${SC.text};--dim:${SC.dim};--faint:${SC.faint};--accent:${SC.accent};--accent-h:${SC.accentH};--accent-bg:${SC.activeBg};
  --accent2:${SC.icon};--ok:#4cc38a;--warn:#f0b354;--bad:#f7898b;--on:${SC.activeText};--shadow:rgba(0,0,0,.55);
  --r:6px;--fs:12.5px;color-scheme:dark}
:root[data-skin=solidcraft] body{font-family:"Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,sans-serif}
/* the top bar is SolidCraft's ribbon: one slate band, captions under the groups, dividers between them */
:root[data-skin=solidcraft] #bar{background:${SC.panel};border-bottom:1px solid ${SC.row};box-shadow:inset 0 3px 0 ${SC.titlebar}}
:root[data-skin=solidcraft] #bar .grp{border-right-color:${SC.divider};flex-direction:column-reverse}
:root[data-skin=solidcraft] #bar .grp.end{border-left-color:${SC.divider}}
:root[data-skin=solidcraft] #bar .cap{text-transform:none;letter-spacing:0;font-size:11px;color:${SC.dim};text-align:center;padding:1px 3px 0}
:root[data-skin=solidcraft] #bar .cap::after{content:" \\25BE";font-size:9px;opacity:.8}
:root[data-skin=solidcraft] #bar button.icon svg{stroke:${SC.icon};width:17px;height:17px}
:root[data-skin=solidcraft] #bar button.icon:hover svg,:root[data-skin=solidcraft] #bar button.on svg{stroke:${SC.activeText}}
/* buttons, active states and primary actions in SolidCraft's blue */
:root[data-skin=solidcraft] button{border-radius:6px}
:root[data-skin=solidcraft] button.on{background:${SC.activeBg};border-color:transparent;color:${SC.activeText}}
:root[data-skin=solidcraft] button.primary,:root[data-skin=solidcraft] #bar #bFit,:root[data-skin=solidcraft] #bar #bPoseReset,
:root[data-skin=solidcraft] #bar #fileGrp button.file{background:${SC.accent};border-color:${SC.accent};color:#fff}
:root[data-skin=solidcraft] .pages{border-color:${SC.divider};border-radius:6px;background:${SC.input}}
:root[data-skin=solidcraft] .pages a.on{background:${SC.activeBg};color:${SC.activeText}}
:root[data-skin=solidcraft] select,:root[data-skin=solidcraft] input[type=number],:root[data-skin=solidcraft] input[type=text],
:root[data-skin=solidcraft] textarea{background:${SC.input};border-color:${SC.divider};border-radius:5px}
:root[data-skin=solidcraft] input:focus,:root[data-skin=solidcraft] select:focus,:root[data-skin=solidcraft] textarea:focus{outline:1px solid ${SC.accent};outline-offset:-1px}
/* side panels, tabs and menus are the Browser panel: slate, flat, thin dividers, small radii */
:root[data-skin=solidcraft] .menu,:root[data-skin=solidcraft] #menuLib{background:${SC.panel};border-color:${SC.divider};border-radius:8px;box-shadow:0 10px 28px rgba(0,0,0,.55)}
:root[data-skin=solidcraft] #status{background:${SC.panel};border-top:1px solid ${SC.row};color:${SC.dim}}
:root[data-skin=solidcraft] ::-webkit-scrollbar-thumb{background:${SC.divider};border-color:${SC.panel}}
:root[data-skin=solidcraft] *{scrollbar-color:${SC.divider} transparent}
:root[data-skin=solidcraft] kbd{background:${SC.input};border-color:${SC.divider}}
/* the parts list is SolidCraft's Browser tree: flat rows, no cards, a blue row for the selection */
:root[data-skin=solidcraft] #partList .item{background:transparent;border-color:transparent;border-radius:4px;margin:0;padding:3px 6px}
:root[data-skin=solidcraft] #partList .item:hover{background:${SC.row}}
:root[data-skin=solidcraft] #partList .item.sel{background:${SC.activeBg};border-color:transparent}
:root[data-skin=solidcraft] #partList .item .t{font-weight:400}
:root[data-skin=solidcraft] #partList .prow .icons{background:transparent;box-shadow:none}
:root[data-skin=solidcraft] .item{border-radius:6px;border-color:${SC.row}}
:root[data-skin=solidcraft] #mtabs{background:${SC.panel};border-top-color:${SC.row}}
/* overlays in the 3D view: SolidCraft's HUD boxes (the Pitch / Yaw box) */
:root[data-skin=solidcraft] #legend,:root[data-skin=solidcraft] #variants{background:rgba(34,38,47,.94);border-color:${SC.divider};border-radius:6px}
:root[data-skin=solidcraft] .lbl,:root[data-skin=solidcraft] .lbl.meas.comp{background:rgba(34,38,47,.92);border-color:${SC.accent}}
:root[data-skin=solidcraft] .lbl.meas{background:${SC.input}}
:root[data-skin=solidcraft] #loading{background:rgba(29,33,41,.6)}
/* the switch itself */
#bSkin .dot{width:9px;height:9px;border-radius:50%;background:#d97757;display:inline-block}
:root[data-skin=solidcraft] #bSkin .dot{background:${SC.accent}}
`;
  const valid = s => (s === 'solidcraft' ? 'solidcraft' : 'claude');
  let skin = valid(localStorage.getItem(KEY));
  root.dataset.skin = skin;
  if (skin === 'solidcraft') root.dataset.theme = 'dark';   // the SolidCraft look is dark like its window
  const style = document.createElement('style');
  style.id = 'cad4aiSkin';
  style.textContent = css;
  document.head.append(style);
  window.CAD4AI_SKIN = { name: skin, three: THREE_COLORS[skin], palette: SC };

  async function setSkin(s, persist = true) {
    s = valid(s);
    localStorage.setItem(KEY, s);
    if (persist) {
      try {
        await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                       body: JSON.stringify({ values: { 'ui.skin': s } }) });
      } catch { /* the server is away: this browser keeps it */ }
    }
    if (s !== skin) location.reload();   // the 3D scene takes its colours at start
  }
  window.setSkin = setSkin;

  // the server's setting wins (the same look in the viewer, the dashboard in SolidCraft and on a tablet)
  fetch('/api/settings').then(r => r.json()).then(j => {
    const s = valid(j && j.values && j.values['ui.skin']);
    if (s !== skin) setSkin(s, false);
  }).catch(() => {});

  // the switch: in the status bar of every page, one click toggles Claude / SolidCraft
  function addSwitch() {
    const host = document.getElementById('status');
    if (!host || document.getElementById('bSkin')) return;
    const b = document.createElement('button');
    b.id = 'bSkin';
    b.title = 'Vzhled celého CAD4Ai: Claude nebo SolidCraft (platí pro prohlížeč, panel u SolidCraftu i plátno)';
    b.innerHTML = `<span class="dot"></span>Vzhled: ${skin === 'solidcraft' ? 'SolidCraft' : 'Claude'}`;
    b.onclick = () => setSkin(skin === 'solidcraft' ? 'claude' : 'solidcraft');
    const before = document.getElementById('bSettings');
    before ? host.insertBefore(b, before) : host.append(b);
  }
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', addSwitch) : addSwitch();
})();
