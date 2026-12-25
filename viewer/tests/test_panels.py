"""The left tree and the side panels in a real (headless) browser: the display and transparency buttons of every row are
visible without a mouse, also in a narrow panel; "Collapse all" folds every (sub-)assembly, also one never opened; both
panels change their width by dragging the edge and keep it after a reload."""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ["CAD4AI_HOME"] = tempfile.mkdtemp()

PAGE = """<!doctype html><meta charset="utf-8"><body><iframe id="f" src="/" style="width:900px;height:700px;border:0"></iframe>
<pre id="res">running</pre><script>
const f = document.getElementById('f'), out = {}, wait = ms => new Promise(r => setTimeout(r, ms));
const until = async t => { for (let i = 0; i < 200; i++) { try { if (t()) return; } catch {} await wait(50); } throw new Error('timeout ' + t); };
const d = () => f.contentDocument, q = s => d().querySelector(s), all = s => [...d().querySelectorAll(s)];
const w = s => Math.round(q(s).getBoundingClientRect().width);
const ready = () => until(() => q('#partList .item[data-i]') && q('#pside>.pgrip') && q('#side>.pgrip'));
const drag = (s, dx) => {
  const g = q(s), r = g.getBoundingClientRect(), P = f.contentWindow.PointerEvent; g.setPointerCapture = () => {};
  const ev = (t, x) => g.dispatchEvent(new P(t, { bubbles: true, cancelable: true, clientX: x, clientY: 300, pointerId: 1, button: 0 }));
  ev('pointerdown', r.x + 4); ev('pointermove', r.x + 4 + dx / 2); ev('pointermove', r.x + 4 + dx); ev('pointerup', r.x + 4 + dx);
};
const icons = () => {   // rows whose two buttons are not wholly visible inside the panel
  const p = q('#partList').getBoundingClientRect();
  return all('#partList .item').filter(i => i.offsetParent && !['disp,tr', 'gdisp,gtr'].some(k => k.split(',').every(a => {
    const b = i.querySelector(`[data-a=${a}]`); if (!b) return false;
    const r = b.getBoundingClientRect(); return f.contentWindow.getComputedStyle(b.parentElement).opacity === '1' && r.width > 10 && r.left >= p.left && r.right <= p.right + .5; }))).length;
};
(async () => {
  await ready();
  out.rows = all('#partList .item').length; out.hidden = icons(); out.left0 = w('#pside');
  drag('#pside>.pgrip', -140); await wait(100); out.left1 = w('#pside'); out.hiddenNarrow = icons();
  const bar = q('#treeX').getBoundingClientRect(), pan = q('#pbody').getBoundingClientRect();
  out.bar = bar.height > 5 && bar.bottom <= pan.bottom + 1; q('#treeX').scrollLeft = 60; q('#treeX').dispatchEvent(new f.contentWindow.Event('scroll'));   // headless draws no frames, so it sends no scroll event
  out.scrolled = Math.round(q('#partList').scrollLeft); out.hiddenScrolled = icons();
  drag('#pside>.pgrip', -900); out.leftMin = w('#pside'); drag('#pside>.pgrip', 900); await wait(50); out.leftMax = w('#pside'); out.view = w('#view');
  drag('#pside>.pgrip', 190 - out.leftMax);
  q('#tabs button[data-tab=vers]').click(); await wait(50); out.right0 = w('#tabbody');
  drag('#side>.pgrip', 80); out.right1 = w('#tabbody');
  q('#partsCollapse').click(); out.openAfter = all('#partList .pgrp.open').length; out.partsAfter = all('#partList .item[data-i]').length;
  all('#partList .pgrp:not(.doc)>.ghead .car')[0].click();   // the sub-assembly inside must be folded too
  out.openInside = all('#partList .pgrp:not(.doc).open').length; out.insideFolded = all('#partList .pgrp:not(.doc) .pgrp').length;
  q('#partsExpand').click(); out.partsExpanded = all('#partList .item[data-i]').length;
  const g = q('#partList .doc>.ghead [data-a=gdisp]'); g.click(); q('.pop [data-v=wire]').click();
  out.wire = all('#partList .item[data-i] [data-a=disp]').filter(b => b.title.includes('Wireframe')).length;
  f.contentWindow.location.reload(); await wait(300); await ready();
  q('#tabs button[data-tab=vers]').click(); await wait(50); out.left2 = w('#pside'); out.right2 = w('#tabbody');
  q('#pside>.pgrip').dispatchEvent(new f.contentWindow.MouseEvent('dblclick', { bubbles: true })); out.leftReset = w('#pside');
})().catch(e => { out.error = String(e && e.stack || e); }).finally(() => { document.getElementById('res').textContent = 'DONE' + JSON.stringify(out) + 'END'; });
</script>"""



def find_browser():
    own = [os.environ.get(k, "") for k in ("CAD4AI_BROWSER", "CHROME", "CHROME_BIN")]
    known = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    return next((p for p in own + known if os.path.isfile(p)), None) or shutil.which("google-chrome") or shutil.which("chromium")


def main():
    browser = find_browser()
    if not browser:
        print("test_panels: skipped (no Chrome / Edge on this computer)")
        return
    import cadquery as cq
    from cadtools import native
    import server as S
    inner, outer, root = cq.Assembly(name="INNER"), cq.Assembly(name="OUTER"), cq.Assembly(name="m")
    for i, name in enumerate(("PLATE_WITH_A_REALLY_LONG_NAME_THAT_DOES_NOT_FIT", "BLOCK")):
        inner.add(cq.Workplane("XY").box(10 + i, 10, 5).translate((0, 0, 10 * i)), name=name)
    outer.add(inner, name="INNER")
    outer.add(cq.Workplane("XY").box(8, 8, 8).translate((30, 0, 0)), name="CUBE")
    root.add(outer, name="OUTER")
    root.add(cq.Workplane("XY").box(6, 9, 8).translate((60, 0, 0)), name="LOOSE")
    S.STATE["data"] = tempfile.mkdtemp()
    S.PROJ.vendor([], offline=True)
    S.STATE["vendor_ok"] = True
    S.open_model(native.save(root, os.path.join(tempfile.mkdtemp(), "panels.cad4ai")))
    keep = S.Handler.do_GET

    def do_get(self):
        if self.path == "/_panels":
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        else:
            keep(self)

    S.Handler.do_GET = do_get
    srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    p = subprocess.run([browser, "--headless=new", "--disable-gpu", "--enable-unsafe-swiftshader", "--use-angle=swiftshader", "--no-sandbox",
                        "--window-size=1000,800", "--virtual-time-budget=30000", "--user-data-dir=" + tempfile.mkdtemp(), "--dump-dom",
                        f"http://127.0.0.1:{srv.server_address[1]}/_panels"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    srv.shutdown()
    m = re.search(r"DONE(\{.*\})END", p.stdout, re.S)
    assert m, (p.returncode, p.stdout[-300:], p.stderr[-400:])
    r = json.loads(html.unescape(m.group(1)))
    print(r)
    assert "error" not in r, r["error"]
    assert r["rows"] >= 7 and r["hidden"] == 0 and r["hiddenNarrow"] == 0, "the buttons of a row are hidden"
    assert r["bar"] and r["scrolled"] == 60 and r["hiddenScrolled"] == 0, "long names cannot be scrolled sideways"
    assert r["left1"] == r["left0"] - 140 and r["leftMin"] == 150 and r["leftMax"] > r["left0"] and r["view"] >= 160, "left width"
    assert r["right1"] == r["right0"] - 80, "right width"
    assert r["openAfter"] == 1 and r["partsAfter"] == 1, "Collapse all leaves only the document open"
    assert r["openInside"] == 1 and r["insideFolded"] == 1, "the sub-assembly inside a folded one stayed open"
    assert r["partsExpanded"] == 4 and r["wire"] == 4, "display style of a group"
    assert r["left2"] == 190 and r["right2"] == r["right1"], "the widths are not kept after a reload"
    assert r["leftReset"] == r["left0"], "double-click gives the default width"
    print("OK")


if __name__ == "__main__":
    main()
