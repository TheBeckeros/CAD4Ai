// CAD4Ai viewer part 24-panels: the width of the left and the right panel, dragged at the edge towards the view.
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// The widths are the CSS variables --pw (model browser) and --sw (details beside the icon rail); viewer.html also caps
// them by the window, so a width saved on a big screen leaves room for the view on a small one.
const PANEL_MIN = 150, PANEL_VIEW_MIN = 160;   // px: the narrowest panel, and what a drag always leaves of the view
function panelGrip(panel, body, cssVar, key, dir) {
  const root = document.documentElement.style, grip = document.createElement('div');
  grip.className = 'pgrip'; grip.tabIndex = 0;
  grip.setAttribute('role', 'separator'); grip.setAttribute('aria-orientation', 'vertical');
  grip.setAttribute('aria-label', 'Panel width');
  grip.title = 'Drag to change the width · double-click for the default';
  panel.append(grip);
  const width = () => body.getBoundingClientRect().width;
  const save = v => { try { if (v) localStorage.setItem(key, v); else localStorage.removeItem(key); } catch { /* per-viewer convenience */ } };
  const set = w => {
    const over = getComputedStyle(panel).position === 'absolute';   // a phone: the panel lies over the view
    const most = over ? innerWidth * 0.88 : Math.min(innerWidth * 0.45, width() + view.clientWidth - PANEL_VIEW_MIN);
    const v = Math.round(Math.max(PANEL_MIN, Math.min(w, most)));
    root.setProperty(cssVar, `${v}px`);
    return v;
  };
  let from = null;
  grip.addEventListener('pointerdown', e => {
    if (e.button) return;
    e.preventDefault(); grip.setPointerCapture(e.pointerId);
    from = { x: e.clientX, w: width(), v: 0 }; grip.classList.add('on');
  });
  grip.addEventListener('pointermove', e => { if (from) from.v = set(from.w + dir * (e.clientX - from.x)); });
  const end = () => { if (!from) return; if (from.v) save(from.v); from = null; grip.classList.remove('on'); };
  grip.addEventListener('pointerup', end);
  grip.addEventListener('pointercancel', end);
  grip.addEventListener('lostpointercapture', end);
  grip.addEventListener('dblclick', () => { root.removeProperty(cssVar); save(0); });
  grip.addEventListener('keydown', e => {
    const d = { ArrowLeft: -16, ArrowRight: 16 }[e.key];
    if (!d) return;
    e.preventDefault(); e.stopPropagation(); save(set(width() + dir * d));
  });
  let kept = 0;
  try { kept = +localStorage.getItem(key) || 0; } catch { /* default width */ }
  if (kept >= PANEL_MIN) root.setProperty(cssVar, `${kept}px`);
}
if (!DASH) {
  panelGrip($('pside'), $('pside'), '--pw', 'cadp.width.left', 1);
  panelGrip($('side'), $('tabbody'), '--sw', 'cadp.width.right', -1);
}
