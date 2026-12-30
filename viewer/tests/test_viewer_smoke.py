"""Smoke test of the viewer in a real (headless) browser: the page and the windows load a model without an uncaught
error in the console. Born from the app.js split (log 7): the split passed every syntax check and the viewer was dead.
Skipped when no Chrome / Edge is installed. Run: python tests/test_viewer_smoke.py"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HOME = tempfile.mkdtemp()
os.environ["CAD4AI_HOME"] = HOME          # the Self-enhance window must read a scratch log, not the real one
os.environ["CAD4AI_SC_SERVE"] = "0"       # the dashboard starts no process that looks for SolidCraft
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def find_browser():
    for k in ("CAD4AI_BROWSER", "CHROME", "CHROME_BIN"):
        if os.environ.get(k) and os.path.isfile(os.environ[k]):
            return os.environ[k]
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium",
              "/usr/bin/chromium-browser", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if os.path.isfile(p):
            return p
    return shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chrome")


browser = find_browser()
if not browser:
    print("test_viewer_smoke: skipped (no Chrome / Edge on this computer)")
    sys.exit(0)

import cadquery as cq  # noqa: E402
from cadtools import native, selfenhance, talk  # noqa: E402
import server as S  # noqa: E402

selfenhance.add("check", "smoke entry", cause="c", proposal="p", target="check", cost=3, sev="high", theme="smoke")
selfenhance.add("method", "smoke entry 2", proposal="p", target="lint", theme="smoke")
tmp = tempfile.mkdtemp()
a = cq.Assembly(name="m")
a.add(cq.Workplane("XY").box(20, 20, 5), name="PLATE")
a.add(cq.Workplane("XY").cylinder(10, 3).translate((0, 0, 8)), name="PIN_M6x10")
S.STATE["data"] = tempfile.mkdtemp()
S.PROJ.vendor([], offline=True)
S.STATE["vendor_ok"] = True
S.open_model(native.save(a, os.path.join(tmp, "smoke.cad4ai")))
srv = S.ViewerServer(("127.0.0.1", 0), S.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}/"


def load(hash_):
    p = subprocess.run([browser, "--headless=new", "--disable-gpu", "--enable-unsafe-swiftshader", "--use-angle=swiftshader",
                        "--no-sandbox", "--enable-logging=stderr", "--v=0", "--virtual-time-budget=12000",
                        "--user-data-dir=" + tempfile.mkdtemp(), "--dump-dom", base + hash_],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    console = [l for l in p.stderr.splitlines() if "CONSOLE" in l and "GL Driver Message" not in l]
    return p, console


asked, inject = [], []
keep_get = S.Handler.do_GET


def do_get(self):
    asked.append(self.path)
    if self.path == "/test/thicker":   # the model is saved again while the page is open
        b = cq.Assembly(name="m")
        b.add(cq.Workplane("XY").box(20, 20, 9).faces(">Z").workplane().rarray(12, 12, 2, 2).hole(3), name="PLATE")
        b.add(cq.Workplane("XY").cylinder(10, 3).translate((0, 0, 8)), name="PIN_M6x10")
        native.save(b, os.path.join(tmp, "smoke.cad4ai"))
        return self._send(200, {"ok": True})
    if self.path == "/test/receipt":   # the chat took the waiting comments (hooks/register.tsx)
        box = os.path.join(S.STATE["data"], "inbox")
        S.write_json(os.path.join(S.STATE["data"], "delivered.json"), {n[:-5]: "claude" for n in os.listdir(box)})
        return self._send(200, {"ok": True})
    if self.path == "/test/variants":  # Claude shows two designs side by side
        native.save(cq.Assembly(name="m").add(cq.Workplane("XY").box(30, 20, 5), name="PLATE"), os.path.join(tmp, "smoke@wide.cad4ai"))
        talk.say(os.path.join(tmp, "smoke.cad4ai"), [], "Which way?", variants=True)
        return self._send(200, {"ok": True})
    if self.path == "/test/point":     # Claude asks about a place
        talk.say(os.path.join(tmp, "smoke.cad4ai"), ["PLATE: this one", "PIN_*: or this"], "Which one?", ask=True)
        return self._send(200, {"ok": True})
    if inject and self.path.startswith("/appjs.js"):
        send = self._send
        self._send = lambda code, body, *a: send(code, body + inject[0], *a)
    keep_get(self)


S.Handler.do_GET = do_get
# ?dash=1: the dashboard beside SolidCraft, the same page without 3D: parts and parameters, and never the mesh
for hash_, expect in (("", "PLATE"), ("#selfenhance", "new ideas"), ("#system", "This computer and the plugin"),
                      ("?dash=1", "PIN_M6x10"), ("?dash=1#system", "This computer and the plugin")):
    asked.clear()
    p, console = load(hash_)
    assert p.returncode == 0 and len(p.stdout) > 5000, (hash_, p.returncode, p.stderr[-400:])
    errs = [l for l in console if "Uncaught" in l or "is not defined" in l or "SyntaxError" in l or "TypeError" in l]
    assert not errs, (hash_, errs[:3])
    drawn = any(a.startswith("/api/meshcache") for a in asked)
    assert drawn != hash_.startswith("?dash"), (hash_, "mesh asked for: " + str(drawn), console[:3])
    assert ("<body class=\"dash\">" in p.stdout) == hash_.startswith("?dash"), hash_
    assert expect in p.stdout, (hash_, "not in the page: " + expect)
    print(f"{hash_ or '/'}: ok")

# the bar under the model, a selection that outlives a rebuild, what changed, a question on the model (appjs/26-talk.js)
inject.append(r"""
;(async () => {
  const out = {}, wait = async f => { for (let i = 0; i < 80; i++) { if (f()) return true; await new Promise(r => setTimeout(r, 100)); } return false; };
  try {
    await wait(() => model.info);
    const top = () => model.parts[0].an.faces.findIndex(f => f.type === 'plane' && f.normal[2] > 0.99);
    TK.touched = true;
    toggleSelect({ type: 'face', part: 0, id: top(), local: [5, 5, 2.5] }, false);
    out.bar = $('tkWhat').textContent;
    out.told = await wait(() => TK.told);
    await fetch('/test/thicker'); await checkLatest();
    out.kept = selection.map(s => [s.type, s.id === top(), s.local[2]]);
    out.changed = $('tkChanged').textContent;
    const p = model.parts[0], hole = p.an.faces.findIndex(f => f.type === 'cylinder');
    const rim = p.an.edges.findIndex(e => e.type === 'circle');
    toggleSelect({ type: 'edge', part: 0, id: rim, local: p.an.edges[rim].points[0] }, false);
    out.rim = $('tkWhat').textContent; out.scope = $('tkScope').textContent;
    $('tkScope').querySelector('[data-s=all]').click(); out.twins = TK.twins.length;
    out.sent = await sendNote('make them M4');
    await loadNotes(true); out.pins = pinGroup.children.length; out.note = notes.map(n => [n.number, n.features[0].scope, n.features[0].same]);
    out.waits = [$('tkWait').style.display, noteState(notes[0])];
    // the Comment tool: a click is a place, a line round something is all that is seen in it
    setView('top', false); drawFrame();
    const r = cvs.getBoundingClientRect(), send = (t, x, y, b = 1) => cvs.dispatchEvent(new PointerEvent(t, { clientX: r.left + x, clientY: r.top + y, button: t === 'pointermove' ? -1 : 0, buttons: b, pointerId: 1, bubbles: true }));
    setTool('comment');
    const mid = toScreen(new THREE.Vector3(0, 0, 18), { w: r.width, h: r.height }), side = toScreen(new THREE.Vector3(8, 0, 4.5), { w: r.width, h: r.height }), R = 0.8 * Math.abs(side.x - mid.x);
    send('pointerdown', side.x, side.y); send('pointerup', side.x, side.y, 0);
    out.click = [selection.length, $('tkSel').classList.contains('at'), document.activeElement === $('tkText'), !!region];
    send('pointerdown', mid.x + R, mid.y);
    for (let i = 1; i <= 40; i++) send('pointermove', mid.x + R * Math.cos(i / 40 * 6.2), mid.y + R * Math.sin(i / 40 * 6.2));
    send('pointerup', mid.x + R, mid.y, 0);
    out.loop = [region?.closed, region?.inside.map(x => model.parts[x.part].name).sort(), selection.length, controls.enabled, $('tkWhat').textContent];
    const card = $('tkSel').getBoundingClientRect(), v = view.getBoundingClientRect();
    out.card = card.left >= v.left && card.right <= v.right && card.top >= v.top && card.bottom <= v.bottom;
    $('tkText').value = 'one piece'; await $('tkSend').onclick(); await loadNotes(true);
    out.after2 = [!!region, notes.length, notes.at(-1).strokes[0].inside.length, notes.at(-1).comment];
    setTool('select'); out.home = $('tkSel').parentNode.id;
    // Send now: "sending" until the chat's receipt is there, not before
    $('tkNow').click(); out.sending = [$('tkNow').disabled, $('tkWait').textContent.includes('Sending')];
    await fetch('/test/receipt'); out.taken = await wait(() => $('tkWait').style.display === 'none'); out.has = notes.map(noteState);
    await fetch('/test/point'); await checkLatest();
    out.ask = $('tkSaid').textContent; out.labels = TK.saidObjs.filter(o => o.element?.classList.contains('ask')).length;
    await answerSaid('B'); out.after = [TK.said, TK.saidObjs.length];
    await fetch('/test/variants'); await checkLatest();
    out.gallery = await wait(() => GAL.on && GAL.tiles.length === 2 && GAL.tiles.every(t => t.s));
    out.tiles = GAL.tiles.map(t => [t.letter, t.v.label, t.s?.tris > 0]); out.title = $('galTitle').textContent;
    GAL.words[GAL.tiles[0].v.path] = 'the holes'; GAL.tiles[1].el.querySelector('.gp').click();
    await sendGallery(); out.closed = !GAL.on;
    display.look = 'real'; applyDisplay(); await loadLooks();                      // every part in its material; one of them wood, so that its shader is built too
    out.looks = [Object.keys(REAL.looks).length, model.parts.length];
    const q = model.parts[0]; q.mats.real.dispose(); delete q.mats.real; REAL.looks[q.name] = { rgb: [.6, .4, .2], rough: .5, metal: 0, glass: 0, wood: 2 };
    applyPartLook(q); renderer.render(scene, camera);
    out.real = model.parts.every(p => p.mat === p.mats.real && p.mat.envMap); out.broken = renderer.info.programs.filter(p => p.diagnostics && !p.diagnostics.runnable).length;
    out.wood = renderer.info.programs.some(p => p.cacheKey.includes('wood'));
    display.look = 'shaded'; applyDisplay(); out.back = model.parts.every(p => p.mat === p.mats.shaded);
  } catch (e) { out.error = String(e.stack || e); }
  const d = document.createElement('pre'); d.id = 'talktest'; d.textContent = JSON.stringify(out); document.body.append(d);
})();
""")
p, console = load("")
m = re.search(r'<pre id="talktest">(.*?)</pre>', p.stdout, re.S)
assert m, ("the talk script did not finish", console[-3:])
r = json.loads(html.unescape(m.group(1)))
assert "error" not in r, r["error"]
assert r["bar"].startswith("top face (+Z)") and r["told"], r
assert r["kept"] == [["face", True, 4.5]], ("the top face of the thicker plate stays selected, not the nearer bottom", r["kept"])
assert "1 part changed" in r["changed"] and "PLATE" in r["changed"], ("the pin's mesh got finer, its shape did not change", r["changed"])
assert r["rim"].startswith("rim of hole Ø3, 9 long") and "All 4 the same" in r["scope"] and r["twins"] == 3, r
assert r["sent"] is True and r["pins"] == 1 and r["note"] == [[1, "all", 4]], r
assert r["waits"] == ["", "waits for your message"], ("a comment no message carried must not look sent", r["waits"])
assert r["click"] == [1, True, True, False], r["click"]
assert r["loop"][:4] == [True, ["PIN_M6x10", "PLATE"], 0, True] and "circled:" in r["loop"][4] and r["card"], r
assert r["after2"] == [False, 2, 2, "one piece"] and r["home"] == "talk", r
assert r["sending"] == [True, True] and r["taken"] and r["has"] == ["Claude has it"] * 2, r
assert abs(json.load(open(os.path.join(S.STATE["data"], "send.json"), encoding="utf-8"))["time"] - time.time()) < 120
print("comment tool: ok")
assert "Which one?" in r["ask"] and r["labels"] == 2 and r["after"] == [None, 0], r
said = [json.load(open(os.path.join(S.STATE["data"], "inbox", n), encoding="utf-8")) for n in os.listdir(os.path.join(S.STATE["data"], "inbox"))]
assert any("B = PIN_M6x10" in x["comment"] for x in said), said
print("talk bar: ok")
assert r["gallery"] and r["tiles"] == [["A", "base", True], ["B", "wide", True]] and r["title"] == "Which way?" and r["closed"], r
both = [x["comment"] for x in said if x["comment"].startswith("About the design variants")]
assert len(both) == 1 and "I take B = wide" in both[0] and "- A = base: the holes" in both[0], both
assert not any(x.get("kind") == "variant" for x in said), "one message, not two"
print("gallery of variants: ok")
assert r["looks"][0] >= r["looks"][1] > 0 and r["real"] and r["wood"] and not r["broken"] and r["back"], r
print("look Real: ok")
srv.shutdown()
print("OK")
