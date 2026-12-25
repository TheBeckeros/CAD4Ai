"""The section of the viewer in a real (headless) browser, read from the pixels: the cut face has the colour of its part and stands on
the plane, nothing of it shines through a closed or a thin part in front, parts left whole stay whole; a slice, the arrow that drags the
plane, the side towards the camera, picking on the cut face, saved cuts and the state of a saved view. And turning it on or moving it
breaks no merged chunk (a house of 4608 parts: 43 -> 9 ms a frame, 530 -> 150 ms to turn it on)."""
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

PAGE = """<!doctype html><meta charset="utf-8"><body><iframe id="f" src="/" style="width:620px;height:420px;border:0"></iframe>
<pre id="res">running</pre><script>
const f = document.getElementById('f'), wait = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  for (let i = 0; i < 300; i++) { try { if (f.contentWindow.eval('model.parts.length > 0 && !!model.info')) break; } catch {} await wait(50); }
  return await f.contentWindow.eval(`(async () => { ${document.getElementById('code').textContent} })()`);
})().catch(e => ({ error: String(e && e.stack || e) })).then(o => { document.getElementById('res').textContent = 'DONE' + JSON.stringify(o) + 'END'; });
</script><script type="text/plain" id="code">
const out = {}, W = ms => new Promise(r => setTimeout(r, ms)), P = n => model.parts.find(p => p.name === n), gl = renderer.getContext();
const at = (x, y, z) => new THREE.Vector3(x, y, z);
const draw = () => { batchTick(performance.now()); controls.update(); fitDepth(); camera.updateMatrixWorld(); renderMain(); };
const rgb = v => { const s = v.clone().project(camera), px = new Uint8Array(4), w = gl.drawingBufferWidth, h = gl.drawingBufferHeight;
  draw(); gl.readPixels(Math.round((s.x + 1) / 2 * w), Math.round((s.y + 1) / 2 * h), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); return [...px.slice(0, 3)]; };
const kind = c => c[0] > 1.6 * Math.max(c[1], c[2]) ? 'red' : c[2] > 1.6 * Math.max(c[0], c[1]) ? 'blue' : c[1] > 1.4 * Math.max(c[0], c[2]) ? 'green' : 'none';
const ev = v => { const r = cvs.getBoundingClientRect(), s = v.clone().project(camera); return { clientX: r.left + (s.x + 1) / 2 * r.width, clientY: r.top + (1 - s.y) / 2 * r.height }; };
$('secPlane').checked = $('secOutline').checked = $('secHatch').checked = false; applySecLook(true);
setView('iso', false); draw();
$('secAxis').querySelector('[data-a=x]').click();                                   // the red block is 100 long about 0, the blue pin stands in its hole
out.on = section.on; out.d = section.d; out.keeps = section.plane.normal.x;     // iso looks from +x: the -x half stays
out.block = kind(rgb(at(0, 30, 0))); out.pin = kind(rgb(at(0, 0, 0))); out.closed = kind(rgb(at(-20, -40, 0)));
out.sheet = kind(rgb(at(-30, 0, 60.5)));                // a green sheet 0.5 thick lies above, seen from outside: never the fill
CAP.uCapColor.value.set('#ff0000'); CAP.uCapPart.value = 0; out.sheetOne = kind(rgb(at(-30, 0, 60.5))); out.pinOne = kind(rgb(at(0, 0, 0))); applySecLook();
// pick on the cut face
const h = faceHit(ev(at(0, 30, 0))), pk = pickAt(ev(at(0, 30, 0)), 'auto');
out.pick = [model.parts[h.part].name, h.cut, h.local.map(v => Math.round(v)), pk.type, h.normal.map(Math.round)];
// parts left whole
section.whole.add(P('PIN').stateKey); updateSection(true); draw();
out.whole = faceHit(ev(at(5, 0, 10)))?.part === P('PIN').index; out.wholeN = $('secWholeN').textContent;
$('secWholeClear').click(); out.wholeOff = !P('PIN').uncut;
// flip shows the other half, slice keeps 10 mm
$('secFlip').click(); out.flip = section.plane.normal.x; $('secFlip').click();
$('secSlab').value = 10; $('secSlabOn').click(); out.planes = CLIP.length; out.slab = [isClipped(at(-5, 0, 0)), isClipped(at(-15, 0, 0)), isClipped(at(5, 0, 0))]; $('secSlabOn').click();
// the arrow drags the plane
$('secPlane').checked = true; $('secPlane').onchange(); draw(); scene.updateMatrixWorld();
const tip = at(0, 1.2, 0).applyMatrix4(secHandles[0].g.matrixWorld), a = ev(tip), b = ev(tip.clone().add(at(-20, 0, 0)));
const pe = (t, p) => cvs.dispatchEvent(new PointerEvent(t, { bubbles: true, cancelable: true, pointerId: 1, button: 0, buttons: t === 'pointerup' ? 0 : 1, ...p }));
pe('pointerdown', a); pe('pointermove', b); pe('pointerup', b); out.drag = section.d; out.selected = selection.length;
// ambient occlusion has no stencil: it draws and leaves no depth of a cut behind
display.ao = true; draw(); out.ao = capDepth.visible; display.ao = false;
// saved cuts and views
$('secName').value = 'mine'; $('secSave').click(); const state = JSON.stringify(sectionState());
section.mode = 'box'; section.extra.push({ plane: new THREE.Plane(at(0, 0, 1), 5), on: true }); setSectionOn(false); draw(); out.off = CLIP.length;
$('secCuts').querySelector('[data-a=go]').click(); out.back = JSON.stringify(sectionState()) === state; out.cutName = $('secCuts').textContent.includes('mine');
$('svSave').click(); setSectionOn(false); section.d = 1; restoreView(savedViews().at(-1)); out.view = JSON.stringify(sectionState()) === state;
$('secStep').value = 'auto'; const d0 = section.d; moveCut(1); out.step = Math.round((section.d - d0) * 1000) / 1000;
// chunks: a section on, moved and off breaks none
setSectionOn(false); BATCH.min = 1; BATCH.parts = null; await W(100); draw(); await W(700); draw(); draw(); const chunk = BATCH.chunks[0]?.objs; out.merged = !!chunk;
setSectionOn(true); draw(); section.d += 3; updateSection(); draw(); out.kept = BATCH.chunks[0].objs === chunk; out.blockMerged = kind(rgb(at(section.d, 30, 0)));
return out;
</script>"""


def browser():
    for p in (os.environ.get("CAD4AI_BROWSER"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if p and os.path.isfile(p):
            return p
    return shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chrome")


exe = browser()
if not exe:
    print("test_section: skipped (no Chrome / Edge on this computer)")
    sys.exit(0)
import cadquery as cq  # noqa: E402
import server as S  # noqa: E402
from cadtools import native  # noqa: E402

tmp = tempfile.mkdtemp()
a = cq.Assembly(name="m")
a.add(cq.Workplane("XY").box(100, 100, 60).faces(">Z").workplane().hole(30), name="BLOCK", color=cq.Color(0.8, 0.05, 0.05))
a.add(cq.Workplane("XY").cylinder(70, 14), name="PIN", color=cq.Color(0.05, 0.05, 0.9))
a.add(cq.Workplane("XY").box(100, 100, 0.5).translate((0, 0, 60.25)), name="SHEET", color=cq.Color(0.05, 0.7, 0.05))
S.STATE["data"] = tempfile.mkdtemp()
S.PROJ.vendor([], offline=True)
S.STATE["vendor_ok"] = True
S.open_model(native.save(a, os.path.join(tmp, "cut.cad4ai")))
keep = S.Handler.do_GET


def do_get(self):
    if self.path != "/sectest":
        return keep(self)
    body = PAGE.encode()
    self.send_response(200)
    self.send_header("Content-Type", "text/html; charset=utf-8")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)


S.Handler.do_GET = do_get
srv = S.ViewerServer(("127.0.0.1", 0), S.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
p = subprocess.run([exe, "--headless=new", "--disable-gpu", "--enable-unsafe-swiftshader", "--use-angle=swiftshader", "--no-sandbox",
                    "--enable-logging=stderr", "--v=0", "--window-size=700,500", "--virtual-time-budget=8000", "--user-data-dir=" + tempfile.mkdtemp(),
                    "--dump-dom", f"http://127.0.0.1:{srv.server_address[1]}/sectest"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=150)
srv.shutdown()
m = re.search(r"DONE(.*?)END</pre>", p.stdout, re.S)
assert m, (p.stdout[-600:], p.stderr[-1500:])
r = json.loads(html.unescape(m.group(1)))
print(json.dumps(r))
errs = [x for x in p.stderr.splitlines() if "CONSOLE" in x and re.search(r"Uncaught|is not defined|TypeError|THREE.WebGLProgram|SyntaxError", x)]
assert not errs, errs[:3]
assert not r.get("error"), r["error"]
assert r["on"] and abs(r["d"]) < 1e-6 and r["keeps"] == -1, "the half towards the camera is cut away"
assert (r["block"], r["pin"], r["closed"]) == ("red", "blue", "red"), "the cut face has the colours of the parts"
assert r["sheet"] == "green" and r["sheetOne"] == "green" and r["pinOne"] == "red", "the fill does not shine through a thin part"
assert r["pick"] == ["BLOCK", True, [0, 30, 0], "part", [1, 0, 0]], "a click on the cut face is a click on its part"
assert r["whole"] and r["wholeN"].startswith("1 part") and r["wholeOff"]
assert r["flip"] == 1 and r["planes"] == 2 and r["slab"] == [False, True, True]
assert abs(r["drag"] + 20) <= 2 and r["selected"] == 0, "the plane follows the arrow"
assert r["ao"] is False and r["off"] == 0
assert r["back"] and r["cutName"] and r["view"], "a saved cut and a saved view bring the section back"
assert r["step"] == 0.5
assert r["merged"] and r["kept"] and r["blockMerged"] == "red", "a section breaks no merged chunk and is drawn from it"
print("OK")
