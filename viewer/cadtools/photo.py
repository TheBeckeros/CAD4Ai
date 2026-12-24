"""A studio photograph of a model (Blender Cycles, headless): what a product looks like, not how it measures.

    cad4ai photo M.cad4ai [--view hero|front|back|left|right|top|low|AZ,EL] [--look studio|dark|warm] [--size 1400]
                          [--finish "BODY=gloss #c8442b" "KNOB=rubber"] [--focus PART] [--samples 96]

Finish of a part: --finish, else `"finish"` in parts.json, else from its material (S235, 6082 -> metal, ABS -> plastic, NBR -> rubber,
glass, wood) and its colour in the model. Words: matte, satin, gloss, metal, brushed, chrome, rubber, glass, wood, plus a #rrggbb.
Normals come from the exact surfaces, so highlights show the real curvature, not triangles. Pictures are cached per model version."""
import hashlib
import json
import os
import re
import subprocess
import tempfile

import numpy as np

from . import core

VIEWS = {"hero": (-38, 20), "front": (-90, 6), "back": (90, 6), "left": (180, 6), "right": (0, 6), "top": (-90, 80), "low": (-50, 4)}
#           roughness, metallic, transmission, coat
FINISH = {"matte": (.62, 0, 0, 0), "satin": (.38, 0, 0, .1), "gloss": (.16, 0, 0, .6), "metal": (.32, 1, 0, 0), "brushed": (.42, 1, 0, 0),
          "chrome": (.05, 1, 0, 0), "rubber": (.85, 0, 0, 0), "glass": (.03, 0, 1, 0), "wood": (.5, 0, 0, .15)}
BY_MATERIAL = [(r"glass|sklo|pmma|plexi", "glass", None), (r"nbr|epdm|rubber|pryž|guma|silik|tpu", "rubber", (.03, .03, .032)),
               (r"wood|dřev|buk|dub|smrk|překliž", "wood", (.42, .24, .11)), (r"brass|mosaz", "metal", (.78, .57, .24)),
               (r"copper|měď|bronz", "metal", (.80, .42, .26)), (r"alu|60[68]\d|7075|en aw", "brushed", (.80, .81, .83)),
               (r"s\d{3}|c\d{2}\b|steel|ocel|1\.\d{4}|16mn|42crmo|100cr|\b8\.8", "metal", (.56, .57, .59)),
               (r"abs|pla\b|petg|pc\b|pp\b|pa\d|asa|pom|plast", "satin", None)]


def _finish(words, material, rgb, purchased):
    """(kind, linear rgb)"""
    t = (words or "").lower()
    kind = next((k for k in FINISH if k in t), None)
    m = re.search(r"#([0-9a-f]{6})", t)
    col = tuple((int(m.group(1)[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) if m else None
    if not kind:
        for rx, k, c in BY_MATERIAL:
            if material and re.search(rx, material.lower()):
                kind, col = k, col or (c if rgb is None or c is not None and k in ("metal", "brushed") else rgb)
                break
    if not kind and purchased:
        kind, col = "metal", col or (.55, .56, .58)
    return kind or "satin", tuple(col or rgb or (.55, .57, .6))


def _mesh(shape, defl):
    """Triangles with the normals of the exact surface: (points, normals, faces)."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt, gp_Vec
    BRepMesh_IncrementalMesh(shape, defl, False, 0.12, True)
    P, N, F, n = [], [], [], 0
    e = TopExp_Explorer(shape, TopAbs_FACE)
    while e.More():
        f = TopoDS.Face_s(e.Current())
        e.Next()
        loc = TopLoc_Location()
        t = BRep_Tool.Triangulation_s(f, loc)
        if t is None:
            continue
        tr, g, rev = loc.Transformation(), BRepGProp_Face(f), f.Orientation() == TopAbs_REVERSED
        p, v = gp_Pnt(), gp_Vec()
        for i in range(1, t.NbNodes() + 1):
            q = t.Node(i).Transformed(tr)
            P.append((q.X(), q.Y(), q.Z()))
            try:
                uv = t.UVNode(i)
                g.Normal(uv.X(), uv.Y(), p, v)
                m = v.Magnitude()
                N.append((v.X() / m, v.Y() / m, v.Z() / m) if m > 1e-12 else (0, 0, 0))
            except Exception:  # noqa: BLE001 - a pole without a normal
                N.append((0, 0, 0))
        for i in range(1, t.NbTriangles() + 1):
            a, b, c = t.Triangle(i).Get()
            F.append((n + a - 1, n + c - 1, n + b - 1) if rev else (n + a - 1, n + b - 1, n + c - 1))
        n += t.NbNodes()
    return np.array(P, np.float32), np.array(N, np.float32), np.array(F, np.int32)


SCENE = r'''
import bpy, json, math, sys, os
import numpy as np
from mathutils import Vector
job = json.load(open(sys.argv[sys.argv.index("--") + 1]))
D = np.load(job["npz"])
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
k, c, lo = job["scale"], job["center"], job["low"]
mats = {}
def material(kind, rgb, rough, metal, trans, coat, bevel):
    m = bpy.data.materials.new(kind); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    b.inputs["Transmission Weight"].default_value = trans; b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = .08
    if trans: b.inputs["IOR"].default_value = 1.47
    if bevel > 0 and not trans:
        n = nt.nodes.new("ShaderNodeBevel"); n.samples = 4; n.inputs["Radius"].default_value = bevel; nt.links.new(n.outputs["Normal"], b.inputs["Normal"])
    if kind == "wood":
        w = nt.nodes.new("ShaderNodeTexNoise"); w.inputs["Scale"].default_value = 3; w.inputs["Detail"].default_value = 8
        t = nt.nodes.new("ShaderNodeTexCoord"); s = nt.nodes.new("ShaderNodeMapping"); s.inputs["Scale"].default_value = (1.5, 14, 14)
        r = nt.nodes.new("ShaderNodeValToRGB"); r.color_ramp.elements[0].color = (*[x * .55 for x in rgb], 1); r.color_ramp.elements[1].color = (*[min(1, x * 1.5) for x in rgb], 1)
        nt.links.new(t.outputs["Object"], s.inputs[0]); nt.links.new(s.outputs[0], w.inputs[0]); nt.links.new(w.outputs[0], r.inputs[0]); nt.links.new(r.outputs[0], b.inputs["Base Color"])
    return m
for i, p in enumerate(job["parts"]):
    V = (D[f"p{i}"] - np.array([c[0], c[1], lo])) * k
    F, N = D[f"f{i}"], D[f"n{i}"]
    me = bpy.data.meshes.new(p["name"]); me.from_pydata(V.tolist(), [], F.tolist()); me.polygons.foreach_set("use_smooth", [True] * len(F))
    me.normals_split_custom_set_from_vertices(N.tolist())
    key = json.dumps(p["mat"])
    if key not in mats: mats[key] = material(*p["mat"], job["bevel"] * k)
    me.materials.append(mats[key]); sc.collection.objects.link(bpy.data.objects.new(p["name"], me))
L = job["look"]
W = bpy.data.worlds.new("w"); sc.world = W; W.use_nodes = True
W.node_tree.nodes["Background"].inputs[0].default_value = (*L["sky"], 1); W.node_tree.nodes["Background"].inputs[1].default_value = L["ambient"]
# floor that runs up into the background without a corner
R, H, dep, wid, seg = 2.0, 9.0, 7.0, 16.0, 24
prof = [(-dep, 0)] + [(4 + R * math.sin(a), R - R * math.cos(a)) for a in [math.pi / 2 * j / seg for j in range(seg + 1)]] + [(4 + R, H)]
az = math.radians(job["az"]); fw = Vector((-math.cos(az), -math.sin(az), 0)); rt = Vector((-fw.y, fw.x, 0))
vs = [tuple(fw * a + rt * s * wid + Vector((0, 0, z))) for a, z in prof for s in (-1, 1)]
fl = bpy.data.meshes.new("floor"); fl.from_pydata(vs, [], [(2 * j, 2 * j + 1, 2 * j + 3, 2 * j + 2) for j in range(len(prof) - 1)]); fl.polygons.foreach_set("use_smooth", [True] * (len(prof) - 1))
fl.materials.append(material("floor", L["floor"], .55, 0, 0, 0, 0)); sc.collection.objects.link(bpy.data.objects.new("floor", fl))
mid = Vector((0, 0, job["height"] * k / 2))
def light(a, el, dist, size, power, col=(1, 1, 1)):
    a = az + math.radians(a); e = math.radians(el)
    d = bpy.data.lights.new("l", "AREA"); d.shape = "RECTANGLE"; d.size = size[0]; d.size_y = size[1]; d.energy = power; d.color = col
    o = bpy.data.objects.new("l", d); o.location = mid + dist * Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
    o.rotation_euler = (mid - o.location).to_track_quat("-Z", "Y").to_euler(); sc.collection.objects.link(o)
for l in L["lights"]: light(*l)
cam = bpy.data.cameras.new("c"); cam.lens = 85; cam.sensor_width = 36; co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
el = math.radians(job["el"]); d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
sc.render.resolution_x, sc.render.resolution_y = job["size"]
q = (-d).to_track_quat("-Z", "Y"); co.rotation_euler = q.to_euler()
tg = [Vector((np.array(p) - np.array([c[0], c[1], lo])) * k) for p in job["corners"]]
loc = [q.inverted() @ (p - mid) for p in tg]
ta = 18 / 85; tb = ta * job["size"][1] / job["size"][0]
x0 = (min(p.x for p in loc) + max(p.x for p in loc)) / 2; y0 = (min(p.y for p in loc) + max(p.y for p in loc)) / 2
dist = max(max(abs(p.x - x0) / ta, abs(p.y - y0) / tb) + p.z for p in loc) * 1.16
co.location = mid + q @ Vector((x0, y0, 0)) + d * dist
sc.render.engine = "CYCLES"; cy = sc.cycles; cy.samples = job["samples"]; cy.use_denoising = True; cy.max_bounces = 8
try:
    pr = bpy.context.preferences.addons["cycles"].preferences; pr.refresh_devices()
    for t in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        if any(x.type == t for x in pr.devices):
            pr.compute_device_type = t
            for x in pr.devices: x.use = x.type == t
            cy.device = "GPU"; break
except Exception as e: print("CPU", e)
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = L.get("exposure", 0)
sc.render.filepath = job["out"]; sc.render.image_settings.file_format = "PNG"
bpy.ops.render.render(write_still=True); print("PHOTO", os.path.exists(job["out"]))
'''
LOOKS = {
    "studio": {"sky": (.9, .93, 1), "ambient": .35, "floor": (.62, .63, .65), "exposure": .1,
               "lights": [[-55, 48, 5, [3.2, 3.2], 330], [70, 25, 5, [1.2, 4], 150], [170, 40, 5, [4, 1], 260]]},
    "dark": {"sky": (.5, .6, 1), "ambient": .03, "floor": (.018, .019, .022), "exposure": .2,
             "lights": [[-80, 35, 5, [.8, 4.5], 420], [95, 25, 5, [.6, 4.5], 380], [175, 60, 5, [4, .8], 420], [0, 80, 5, [2, 2], 60]]},
    "warm": {"sky": (1, .9, .78), "ambient": .45, "floor": (.62, .5, .38), "exposure": 0,
             "lights": [[-60, 32, 5, [1.6, 1.6], 420, [1, .84, .66]], [80, 30, 5, [4, 4], 90, [.75, .86, 1]], [165, 45, 5, [3, 1], 160]]}}


def photo(step, view="hero", look="studio", size=1400, samples=96, finish=(), focus=None, out=None, bevel=0.35):
    from . import native, subd
    az, el = VIEWS[view] if view in VIEWS else map(float, view.split(","))
    model = core.load(step)
    try:
        col = native.colors(step)["colors"]
    except Exception:  # noqa: BLE001 - a STEP read without colours
        col = {}
    want = dict(x.split("=", 1) for x in finish)
    info = core.parts_info(step)
    key = hashlib.sha1(json.dumps([core.file_key(step), view, look, size, samples, sorted(want.items()), focus, bevel, info, SCENE, LOOKS],
                                  sort_keys=True, default=str).encode()).hexdigest()[:14]
    d = os.path.join(core.CACHE, "photo")
    os.makedirs(d, exist_ok=True)
    png = out or os.path.join(d, f"{os.path.splitext(os.path.basename(step))[0]}_{key}.png")
    if not out and os.path.isfile(png):
        return {"ok": True, "image": png, "cached": True}
    ins = [i for i in model if not focus or i.owner.startswith(focus)]
    if not ins:
        raise ValueError(f"no part begins with {focus}")
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    for i in ins:
        BRepBndLib.AddOptimal_s(i.shape, b, False, False)
    x = b.Get()
    diag = float(np.linalg.norm(np.subtract(x[3:], x[:3])))
    tmp = tempfile.mkdtemp()
    data, parts, pts = {}, [], []
    for n, i in enumerate(ins):
        P, N, F = _mesh(i.shape, diag / 6000)
        data.update({f"p{n}": P, f"n{n}": N, f"f{n}": F})
        pts.append(P[:: max(1, len(P) // 400)])
        inf = i.info or {}
        w = next((v for k, v in sorted(want.items(), key=lambda q: -len(q[0])) if i.owner.startswith(k)), inf.get("finish"))
        kind, rgb = _finish(w, i.material, col.get(i.name) or col.get(i.owner), inf.get("type") in ("fastener", "bearing"))
        parts.append({"name": i.name, "mat": [kind, [float(v) for v in rgb[:3]], *FINISH[kind]]})
    np.savez(os.path.join(tmp, "m.npz"), **data)
    job = {"npz": os.path.join(tmp, "m.npz"), "parts": parts, "scale": 2.0 / diag, "center": [(x[0] + x[3]) / 2, (x[1] + x[4]) / 2], "low": x[2],
           "height": x[5] - x[2], "corners": np.concatenate(pts).tolist(), "az": az, "el": el, "look": LOOKS[look], "size": [size, int(size * .75)],
           "samples": samples, "bevel": bevel, "out": os.path.abspath(png)}
    for n, t in (("job.json", json.dumps(job)), ("scene.py", SCENE)):
        with open(os.path.join(tmp, n), "w", encoding="utf-8") as f:
            f.write(t)
    r = subprocess.run([subd._blender(), "-b", "--factory-startup", "--python", os.path.join(tmp, "scene.py"), "--", os.path.join(tmp, "job.json")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    if not os.path.isfile(png):
        raise RuntimeError("Blender made no picture: " + " | ".join((r.stderr + r.stdout).strip().splitlines()[-5:])[:500])
    return {"ok": True, "image": png, "parts": len(parts)}
