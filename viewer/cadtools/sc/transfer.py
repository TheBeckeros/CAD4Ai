"""Did the model arrive in SolidCraft as it is? Nothing may go missing there without a word: up to 3.3.0 the motion of a
model over 200 parts did, and nobody was told.

    quick(c, r, doc)   after every update (0.1 s on 1130 parts): every part, file and joint is in the design.
                       Returns the problems as texts; they go into bridge.json ("transfer"), the panel's status line and
                       the report after an export (`line`)
    full(model)        `cad4ai sc check M`: also the volume of every part and the place of those that stand still"""
import os

from .. import core, native
from . import client, writer

MOTION = "io.github.cad4ai.motion"   # (bridge.MOTION)


def _some(names, n=6):
    names = list(names)
    return ", ".join(names[:n]) + (f" and {len(names) - n} more" if len(names) > n else "")


def quick(c, r, doc=None):
    out = []
    have = {b["name"] for b in c.call("inspect.measure", {"names_only": True}, doc)["bodies"]}
    gone = [n for n in r["names"] if n not in have]
    if gone:
        out.append(f"{len(gone)} of {len(r['names'])} parts are missing: {_some(gone)}")
    ours = {os.path.normcase(os.path.abspath(os.path.join(r["folder"], v["file"]))): n for n, v in r["chunks"].items()}
    for x in c.call("component.links", {}, doc)["links"]:
        n = ours.get(os.path.normcase(os.path.abspath(x.get("file") or "")))
        if n and (x.get("state") or x.get("changed")):
            out.append(f"the file of {n} is {x.get('state') or 'not the newest'}")
    want = [j["name"] for j in r["joints"] if j["kind"] != "free"]
    if want:
        ids = (c.call("document.metadata", {}, doc)["metadata"].get(MOTION) or {}).get("ids") or []
        at = {j["name"] for j in c.call("joint.list", {"quiet": True}, doc)["joints"] if j["id"] in ids}
        lost = [n for n in want if n not in at]
        if lost:
            out.append(f"{len(lost)} of {len(want)} joints are missing: {_some(lost)}")
    if r["still"]:
        out.append(f"these joints of motion.json do not move there: {_some(r['still'])}")
    return out


def remember(r, problems):
    """Into bridge.json, for the panel and the report; written only when it says something else than before."""
    state, now = writer.read_state(r["folder"]), {"saved": r["saved"], "parts": len(r["names"]), "problems": problems,
                                                  "joints": sum(j["kind"] not in ("free", "pin") for j in r["joints"])}
    if state.get("transfer") != now:
        writer.write_state(r["folder"], {**state, "transfer": now})


def line(model):
    """What the last update of this very model found, as one line; None when there was none yet."""
    t = writer.read_state(writer.sc_folder(model)).get("transfer")
    if not t or t.get("saved") != native._model_manifest(native.folder_of(model)).get("saved"):
        return None
    if t["problems"]:
        return "SolidCraft does not show all of it: " + "; ".join(t["problems"])
    return f"SolidCraft: all {t['parts']} parts" + (f" and {t['joints']} joints" if t["joints"] else "") + " arrived"


def full(model):
    """The saved design against the model, in a hidden SolidCraft (the open window is not touched)."""
    from . import bridge
    path = bridge.design_path(model)
    if not os.path.isfile(path):
        raise ValueError("the model was never shown in SolidCraft (cad4ai sc show)")
    r = writer.write_parts(model)
    still = {n for n, v in r["chunks"].items() if not v["group"]}
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": path})
        bad = quick(c, r)
        got = {b["name"]: b for b in c.tool("measure", {"summary": True})["bodies"]}
        links = {x["component"]: os.path.normcase(os.path.abspath(x.get("file") or "")) for x in c.call("component.links")["links"]}
        files = {os.path.normcase(os.path.abspath(os.path.join(r["folder"], v["file"]))): n for n, v in r["chunks"].items()}
        comps = {k["id"]: k for k in c.call("component.list", {"compact": True})["components"]}
    fixed = set()   # parts of the files that stand still: the others may be in any pose
    for k in comps.values():
        top = k
        while top["id"] not in links and top.get("parent") in comps:
            top = comps[top["parent"]]
        if files.get(links.get(top["id"])) in still:
            fixed.add(k["name"])
    vols, boxes = [], []
    for i in core.load(model):
        b = got.get(i.name)
        if not b:
            continue
        v = _volume(i)
        if not b.get("closed") or abs(b["volume_mm3"] - v) > 2e-3 * max(1.0, abs(v)):
            vols.append(f"{i.name} ({b.get('volume_mm3') or 0:.1f} instead of {v:.1f} mm3)")
        box, bb = core.bbox(i.shape), b["bbox"]
        if i.name.split("#")[0] in fixed and box:
            off = max(abs(x - y) for x, y in zip(box, list(bb["min"]) + list(bb["max"])))
            if off > max(0.05, 2e-3 * max(box[k + 3] - box[k] for k in range(3))):
                boxes.append(f"{i.name} ({off:.2f} mm)")
    if vols:
        bad.append(f"{len(vols)} parts have another volume: {_some(vols)}")
    if boxes:
        bad.append(f"{len(boxes)} parts stand or reach elsewhere: {_some(boxes)}")
    return {"design": path, "parts": len(r["names"]), "joints": sum(j["kind"] not in ("free", "pin") for j in r["joints"]),
            "complete": not bad, "problems": bad}


def _volume(inst):
    """Volume by adaptive integration: OCCT's plain one is up to 2 % off on offset surfaces."""
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(inst.shape, g, 1e-5)
    return g.Mass()
