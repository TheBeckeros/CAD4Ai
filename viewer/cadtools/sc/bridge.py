"""A CAD4Ai model in SolidCraft: <model>_sc/<model>.sc links the parts files the writer makes.

    show(model)       write the parts, open the design in the running app (start the app when it is not running)
    sync(model)       after an export: rewrite what changed and update the design if it is open
    notes(model)      the review notes pinned in SolidCraft, with the part and the point each one is on
    selection(model)  what is selected in the design now

The design file belongs to the person: looks, hidden parts, notes, views, sections and joints live there and are kept.
Only the linked parts are ours. Every command names the design's own tab, so no other open design can be touched."""
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid

from .. import fsutil, native
from . import carry, client, motion, serve, transfer, writer


def design_path(model):
    """<model>_sc/<model>.sc"""
    folder = writer.sc_folder(model)
    return os.path.join(folder, os.path.basename(folder)[:-3] + ".sc")


def enabled(model):
    """The model has been shown in SolidCraft once: its exports keep the design up to date."""
    return os.path.isfile(os.path.join(writer.sc_folder(model), writer.STATE))


def _same(a, b):
    return bool(a and b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _tab(c, path):
    return next((d for d in c.call("document.list")["documents"] if _same(d.get("path"), path)), None)


def _reconcile(c, r, doc=None):
    """Make the design link exactly the chunks of `r` and read the changed ones. Returns what happened."""
    out = {"inserted": [], "deleted": [], "updated": [], "problems": []}
    joints = _release(c, r, doc)
    moved = writer.read_state(r["folder"]).get("moved")
    kept = carry.take(c, moved, doc) if moved else None
    whole = _whole(c, r, doc)
    want = {os.path.normcase(os.path.abspath(os.path.join(r["folder"], v["file"]))): n for n, v in r["chunks"].items()}
    have = {}
    for link in c.call("component.links", {}, doc)["links"]:
        f = os.path.normcase(os.path.abspath(link.get("file") or ""))
        if f in want and f not in have:
            have[f] = link
        elif os.path.dirname(f) == os.path.normcase(os.path.abspath(os.path.join(r["folder"], "parts"))):
            c.call("component.delete", {"component": link["component"]}, doc)   # a chunk the model no longer has
            out["deleted"].append(link["name"])
    stale = [link["component"] for link in have.values() if link.get("changed")]
    if stale:
        u = c.call("component.update_links", {"components": stale}, doc)
        out["updated"] = u.get("updated", [])
        out["problems"] += [f"{x.get('name')}: {x.get('error')}" for x in u.get("failed", [])]
    for f, name in want.items():
        if f not in have:
            c.call("component.insert_design", {"path": f, "name": name, "structure": name not in whole, "flexible": False}, doc)
            out["inserted"].append(name)
        elif have[f].get("flexible"):   # up to 3.2.0 the joints of a small model were inside its one parts file
            c.call("component.link_mode", {"component": have[f]["component"], "flexible": False}, doc)
    out["problems"] += _set_whole(c, r, whole, doc)
    if joints:
        done = _join(c, r, joints, doc)
        out["problems"] += done.pop("problems")
        out.update(done)
    if kept:
        out["problems"] += carry.give(c, kept, doc)
    _explode(c, r["folder"], doc)
    with fsutil.locked(r["folder"]):
        state = writer.read_state(r["folder"])
        if moved or state.get("linked") != _structure(r):
            for b in moved or ():
                state.get("moved", {}).pop(b, None)
            state["linked"] = _structure(r)
            writer.write_state(r["folder"], state)
        missing = transfer.quick(c, r, doc)
        transfer.remember(r, missing)
    out["problems"] += missing
    return out


def _structure(r):
    """Which files the design links and how they are joined. While this stays, a design that is not open needs nothing:
    it reads the changed files when it is opened."""
    return hashlib.sha1(json.dumps([sorted(v["file"] for v in r["chunks"].values()), _mark(r), "whole"]).encode()).hexdigest()


# ---------------------------------------------------------------- what moves is one component

def _links(c, r, doc=None):
    """{chunk: its link in the design}."""
    files = {os.path.normcase(os.path.abspath(os.path.join(r["folder"], v["file"]))): n for n, v in r["chunks"].items()}
    at = {files.get(os.path.normcase(os.path.abspath(x.get("file") or ""))): x for x in
          c.call("component.links", {}, doc)["links"]}
    at.pop(None, None)
    return at


def _whole(c, r, doc=None):
    """The chunks linked as one component with many bodies. A part inside a link that keeps its structure is dragged by
    running `joint.reach` on the whole design at every frame (SolidCraft 0.62 to 0.63, joint_drag.rs: `Frames::Applied`):
    a milling machine took 440 ms a frame, a house 800. Grabbed as a body of the link itself it is only moved on the
    graphics card: 18 and 29 ms. An exploded view needs the parts as components, so a file it takes apart keeps them."""
    moving = {n for n, v in r["chunks"].items() if v["group"]}
    if not moving:
        return set()
    state = writer.read_state(r["folder"])
    apart = {n.split("#")[0] for n, _ in motion.explode(state["model"])}
    views = [v for v in c.call("explode.list", {}, doc)["views"] if v["name"] != motion.VIEW]
    if views:
        names = carry.parts(c, doc)
        apart |= {names.get(o) for v in views for o, _ in v["moves"]}
    return {n for n in moving if not any(k.split("/")[-1] in apart for k in state["place"][n]["parts"])}


def _set_whole(c, r, whole, doc=None):
    """Link the moving chunks in `whole` as one component each, the others with their parts. Returns the problems."""
    at = _links(c, r, doc)
    todo = [n for n, v in r["chunks"].items() if v["group"] and n in at and bool(at[n].get("structure")) == (n in whole)]
    if not todo:
        return []
    kept = carry.take(c, writer.looks(r["folder"], todo), doc)
    _batch(c, [{"command": "component.link_mode", "params": {"component": at[n]["component"], "structure": n not in whole}}
               for n in todo], doc)
    return carry.give(c, kept, doc)


def _mark(r):
    """What the model's motion says, or None: the joints and the files they join."""
    if not r["joints"]:
        return None
    files = [[n, v["group"]] for n, v in r["chunks"].items() if v["group"]]
    return hashlib.sha1(json.dumps([r["joints"], files], sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------- joints

HELPERS = "CAD4Ai energy chain helpers"   # the bodiless components the links of energy chains roll on
MOTION = "io.github.cad4ai.motion"   # document.metadata key: which joints in the design are ours and what they say.
# It is kept in the design, not beside it: a design closed without saving goes back to its old joints and its old mark


def _release(c, r, doc=None):
    """Take our joints out of the design when the model's motion says something else now, before any file is read again.
    None: the joints in the design are right (nothing is asked or changed then). Else what `_join` needs: the pose."""
    mark = _mark(r)
    had = c.call("document.metadata", {}, doc)["metadata"].get(MOTION) or {}
    if had.get("mark") == mark and not had.get("open"):
        return None
    pose = had.get("pose") or {}   # left by an update that did not get to its end
    if had.get("ids"):
        at = c.call("joint.list", {"quiet": True}, doc)
        ours = [j for j in at["joints"] if j["id"] in had["ids"]]
        follow = {x["b"] for x in at["links"]}
        for j in ours:
            v = [x["value"] for x in j["values"]]
            if any(abs(x) > 1e-9 for x in v) and j["id"] not in follow:
                pose[j["name"]] = v
        for n, t in _placed(c, r, doc).items():   # a loose part stays where the person put it
            if t["matrix"] and n in had.get("free", []):
                pose["free " + n] = t["matrix"]
        c.call("document.metadata.set", {"key": MOTION, "value": {**had, "open": True, "pose": pose}}, doc)
        gone = {j["id"] for j in ours}
        steps = [{"command": "joint.delete", "params": {"link": k, "quiet": True}} for k, x in
                 reversed(list(enumerate(at["links"]))) if x["a"] in gone or x["b"] in gone]
        steps += [{"command": "joint.delete", "params": {"joint": j["id"], "quiet": True}} for j in ours]
        _batch(c, steps, doc)
    if had.get("helpers"):   # the bodiless components the links of energy chains roll on
        known = {k["id"] for k in c.call("component.list", {"compact": True}, doc)["components"]}
        if had["helpers"] in known:
            c.call("component.delete", {"component": had["helpers"]}, doc)
    return {"mark": mark, "pose": pose}


def _batch(c, steps, doc=None):
    """All of the steps or none; their results."""
    if not steps:
        return []
    return c.tool("batch", {"commands": steps, "verbose": False, **({"document": doc} if doc is not None else {})})["results"]


def _placed(c, r, doc=None):
    """{chunk: {"occurrence": id, "matrix": its 3x4 placement by rows, None where it was made}}."""
    parts = os.path.normcase(os.path.abspath(r["folder"]))
    files = {os.path.normcase(os.path.join(parts, os.path.normpath(v["file"]))): n for n, v in r["chunks"].items()}
    comp = {x["component"]: files.get(os.path.normcase(os.path.abspath(x.get("file") or ""))) for x in
            c.call("component.links", {}, doc)["links"]}
    out = {}
    for k in c.call("component.list", {"compact": True}, doc)["components"]:
        n = comp.get(k["id"])
        if n and k["occurrences"]:
            o = k["occurrences"][0]
            t = o.get("transform")
            out[n] = {"occurrence": o["id"], "grounded": o.get("grounded"),
                      "matrix": [t[col][row] for row in range(3) for col in range(4)] if t else None}
    return out


UNMOVED = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]


def _join(c, r, was, doc=None):
    """Make the joints of `r` between the files of the design, then put it back into the pose it was in. What stands
    still is grounded, so no part of a frame comes loose under the mouse either."""
    at = _placed(c, r, doc)
    files = {}
    for n, v in r["chunks"].items():
        files.setdefault(v["group"], []).append(at[n]["occurrence"])
    place = {v["occurrence"]: v for v in at.values()}
    still = files.get(None, [])
    moving = [o for g, v in files.items() if g for o in v]
    steps = [{"command": "occurrence.ground", "params": {"occurrence": o, "grounded": False}} for o in moving
             if place[o]["grounded"]]
    # every file is made in model coordinates: a joint's zero is all of them unmoved
    steps += [{"command": "occurrence.move", "params": {"occurrence": o, "to_matrix": UNMOVED, "move_grounded": True}}
              for o in moving + still[:1] if place[o]["matrix"]]
    if r["joints"]:
        steps += [{"command": "occurrence.ground", "params": {"occurrence": o, "grounded": True}} for o in still
                  if not place[o]["grounded"]]

    def joint(name, kind, a, b, frame, limits=None):
        return {"command": "joint.as_built", "params": {"type": kind, "a": a, "b": b, "name": name, "quiet": True,
                                                        "at": {"occurrence": a, "frame": frame},
                                                        **({"limits": limits if isinstance(limits[0], list) else [limits]}
                                                           if limits else {})}}
    helpers = None
    virtual = [j["group"] for j in r["joints"] if j.get("virtual")]
    if virtual:   # bodiless components under one of their own, made in one batch
        top = c.call("component.create", {"name": HELPERS, "parent": "root", "activate": False}, doc)
        helpers = top.get("component", top.get("id"))
        made_v = _batch(c, [{"command": "component.create", "params": {"name": g, "parent": helpers, "activate": False}}
                            for g in virtual], doc)
        for g, x in zip(virtual, made_v):
            files[g] = [x.get("occurrence") or f"{g}:1"]
        _batch(c, [{"command": "occurrence.bom_type", "params": {"occurrence": files[g][0], "bom_type": "reference"}}
                   for g in virtual], doc)   # in no bill of materials
    made = []
    for j in r["joints"]:
        own = files[j["group"]]
        zero = motion.frame([0.0, 0.0, 0.0], [0.0, 0.0, 1.0])
        if j["kind"] != "pin":   # the files of one group hold together; a loose part has nothing but this
            made += [joint(f"{j['name']}: {k}", "rigid", own[0], o, zero) for k, o in enumerate(own[1:], 2)]
        if j["kind"] != "free":
            a = files[j["parent"]][0] if j["parent"] else still[0]
            made.append(joint(j["name"], "revolute" if j["kind"] == "pin" else j["kind"], a, own[0], j["at"], j["limits"]))
    links = [{"command": "joint.motion_link", "params": {"a": j["link"][0], "b": j["name"], "ratio": j["link"][1],
                                                         "offset": j["link"][2], "quiet": True}}
             for j in r["joints"] if j.get("link")]
    links += [{"command": "joint.motion_link", "params": {"a": a, "b": j["name"], "ratio": k, "offset": o, "ib": i,
                                                          "quiet": True}}
              for j in r["joints"] for a, k, o, i in j.get("links") or []]
    ids = [x["joint"] for x in _batch(c, steps + made, doc)[len(steps):]]
    if links:   # by id: the person may have a joint of the same name
        by = {s["params"]["name"]: i for s, i in zip(made, ids)}
        for s in links:
            s["params"].update(a=by[s["params"]["a"]], b=by[s["params"]["b"]])
        _batch(c, links, doc)
    out = {"joints": sum(j["kind"] != "pin" and not j.get("virtual") for j in r["joints"]), "problems": []}
    free = [n for n, v in r["chunks"].items() if v["group"] in {j["name"] for j in r["joints"] if j["kind"] == "free"}]
    own = {j["name"] for j in r["joints"] if j["kind"] not in ("pin", "free") and not j.get("loop") and not j.get("link")
           and not j.get("links")}
    back = [{"command": "joint.drive", "params": {"joint": i, "values": was["pose"][s["params"]["name"]], "quiet": True}}
            for s, i in zip(made, ids) if s["params"]["name"] in own & set(was["pose"])]
    back += [{"command": "occurrence.move", "params": {"occurrence": at[n]["occurrence"], "to_matrix": was["pose"]["free " + n]}}
             for n in free if "free " + n in was["pose"]]
    try:
        _batch(c, back, doc)
    except client.ScError as e:   # the motion is another one now: the model stands in its saved pose
        out["problems"] = [f"pose not restored: {str(e)[:200]}"]
    c.call("document.metadata.set", {"key": MOTION, "value": {"mark": was["mark"], "ids": ids, "free": free,
                                                              **({"helpers": helpers} if helpers is not None else {})}}, doc)
    bad = c.call("joint.list", {"quiet": True, "moving_only": True}, doc)
    if bad.get("conflicts") or bad.get("errors"):
        out["problems"] += [f"joints: {json.dumps((bad['conflicts'] + bad['errors'])[:3])[:400]}"]
    return out


def _explode(c, folder, doc=None):
    """<model>.explode.json as the exploded view `motion.VIEW`; made again only when the file says something else."""
    state = writer.read_state(folder)
    moves = motion.explode(state["model"])
    mark = json.dumps(moves) if moves else None
    if state.get("explode") == mark:
        return
    for v in c.call("explode.list", {}, doc)["views"]:
        if v["name"] == motion.VIEW:
            c.call("explode.delete", {"view": v["id"]}, doc)
    found = occurrence_moves(c, moves, doc)
    if found:
        c.call("explode.create", {"name": motion.VIEW, "moves": found}, doc)
    with fsutil.locked(folder):
        state = writer.read_state(folder)
        state["explode"] = mark
        writer.write_state(folder, state)


def occurrence_moves(c, moves, doc=None):
    """[(part name, [x, y, z])] as the moves of an exploded view; parts the design does not have are left out."""
    occ = {}
    for k in c.call("component.list", {"compact": True}, doc)["components"]:
        for o in k["occurrences"]:
            occ.setdefault(k["name"], o["id"])
    return [{"occurrence": occ[n.split("#")[0]], "translate": t} for n, t in moves if n.split("#")[0] in occ]


def _drop_files(r):
    """Delete the parts files of chunks the model no longer has (after the design let them go)."""
    for n in r["removed"]:
        try:
            os.remove(os.path.join(r["folder"], "parts", writer._safe(n) + ".sc"))
        except OSError:
            pass   # still open in SolidCraft, or never written


META = "io.github.cad4ai.bridge"   # document.metadata key of the design: {"key": ...}, read by the panel


def key_of(folder):
    """The design's name in the panel's exchange folder, made once per <model>_sc."""
    with fsutil.locked(folder):
        s = writer.read_state(folder)
        if not s.get("key"):
            s["key"] = uuid.uuid4().hex[:12]
            writer.write_state(folder, s)
        return s["key"]


def _publish(model, folder):
    """The panel's state for this model, and the process that serves the panel."""
    key, model = key_of(folder), os.path.abspath(native.folder_of(model))
    serve.register(key, model)
    try:
        serve.publish(key, model, status=_said(folder))
    except (OSError, ValueError, SyntaxError):
        pass   # a script that does not parse now: the panel keeps the last state
    os.makedirs(os.path.join(serve.ROOT, serve.ANY), exist_ok=True)
    serve.ensure()


def _said(folder):
    """The panel's status line when the last update left something out, "" when that is over, None: keep the line."""
    bad = (writer.read_state(folder).get("transfer") or {}).get("problems")
    if bad:
        return WARN + "; ".join(bad)
    old = (serve._read(os.path.join(serve.ROOT, key_of(folder), "state.json"), {}) or {}).get("status", "")
    return "" if old.startswith(WARN) else None


WARN = "not all of the model arrived: "


def _create(r, path):
    """The design file, made once without a window."""
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        done = _reconcile(c, r)
        c.call("document.metadata.set", {"key": META, "value": {"key": key_of(r["folder"])}})
        c.call("file.save", {"path": path})
    return done


def _opened(path):
    """Some SolidCraft has the design open now: its lock file is renewed every minute and left behind by a crash."""
    try:
        with open(os.path.join(os.path.dirname(path), f".~{os.path.basename(path)}.lock"), encoding="utf-8") as f:
            return time.time() - json.load(f).get("refreshed", 0) < 180
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def stale(model):
    """The design links its files or joints otherwise than this version would. Until the model's next export it stays
    so: a milling machine saved before 3.6.1 kept dragging at 440 ms a frame, in place of 13, for days."""
    path = design_path(model)
    if not os.path.isfile(path):
        return False
    with fsutil.locked(path):
        r = writer.write_parts(model)
    return writer.read_state(r["folder"]).get("linked") != _structure(r)


def _closed(r, path):
    """Bring a design that is not open up to date, without a window: SolidCraft reads changed files by itself when it
    opens the design, but not new files or joints. None when there is nothing of that, or the design is open after all."""
    if not os.path.isfile(path) or writer.read_state(r["folder"]).get("linked") == _structure(r) or _opened(path):
        return None
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        c.tool("open", {"path": path})
        done = _reconcile(c, r)
        c.call("file.save", {"path": path})
    return done


pool = None   # client.Shared in the panel's process (serve.main), which keeps one connection for everything


def _connect(folder):
    os.makedirs(serve.ROOT, exist_ok=True)
    return connect([folder, serve.ROOT])   # (the panel's own folder: refresh_panel)


def connect(allow):
    """The window, for work in the folders `allow`: the kept connection, or one of its own."""
    return pool.use(allow) if pool else client.Client(allow=allow)


def _hand_over(folder, do, e):
    """What to report when there is no window; a full SolidCraft is left to the panel's process, which tries again."""
    if not isinstance(e, client.Busy):
        return {"note": str(e)}
    if pool is not None:
        return {"busy": True, "note": str(e)}
    serve.request(key_of(folder), do)
    return {"busy": True, "note": f"{e}. CAD4Ai keeps trying and then updates the design by itself."}


def refresh_panel(c, tab):
    """Let the CAD4Ai panel read its state again. It shows the design in front, so only that one is refreshed. The
    plugin's own tool is called: it runs with what the person approved at install, within this connection's folders."""
    if tab and tab.get("active"):
        try:
            c.tool("cad4ai.refresh")
        except client.ScError:
            pass   # the plugin is not installed or is turned off


def _revision(c, doc):
    return c.call("document.revision", {}, doc).get("revision")


def _set_pending(folder, value):
    with fsutil.locked(folder):
        s = writer.read_state(folder)
        if s.get("unsaved") != value:
            s["unsaved"] = value
            writer.write_state(folder, s)


def _update_tab(c, r, tab):
    """Bring the open design up to date. It is not saved here: the change is on screen at once, and a save of a big
    model (a house: 6 s, in SolidCraft's background) would keep the next change waiting. `settle` saves it."""
    doc = tab["document_id"]
    ours = not tab.get("dirty") or writer.read_state(r["folder"]).get("unsaved") == _revision(c, doc)
    done = _reconcile(c, r, doc)
    if any(done[k] for k in ("inserted", "deleted", "updated")) or "joints" in done:
        # unsaved work of the person's in it: saving is theirs
        _set_pending(r["folder"], _revision(c, doc) if ours else None)
    return done


SETTLE = 15.0   # [s] without another change before the design is saved


def settle(model, wait=None):
    """Save the open design after our last change, once things are quiet and if nobody touched it since."""
    path = design_path(model)
    folder = os.path.dirname(path)
    rev = writer.read_state(folder).get("unsaved")
    if rev is None:
        return False
    time.sleep(SETTLE if wait is None else wait)
    with fsutil.locked(path):
        if writer.read_state(folder).get("unsaved") != rev:
            return False   # a newer change: its own process saves
        saved = False
        try:
            with _connect(folder) as c:
                tab = _tab(c, path)
                if not tab:   # closed without our change: the next one looks into the file itself (_closed)
                    with fsutil.locked(folder):
                        s = writer.read_state(folder)
                        s.pop("linked", None)
                        writer.write_state(folder, s)
                if tab and tab.get("dirty") and _revision(c, tab["document_id"]) == rev:
                    c.call("file.save", {}, tab["document_id"])
                    saved = True
        except client.Busy:
            return False   # still ours and unsaved: the next change saves it
        except client.ScError:
            pass   # closed meanwhile: opening it reads the changed parts again
        _set_pending(folder, None)
        return saved


def start_sync(model, motion=False):
    """`sync` and `settle` in a process of their own; nothing is waited for. `motion`: derive the joints of the new
    geometry first (up to a minute on a house) and do the rest only when they are other ones."""
    flags = (0x00000008 | 0x08000000) if os.name == "nt" else 0   # DETACHED_PROCESS | CREATE_NO_WINDOW
    try:
        subprocess.Popen([sys.executable, "-B", os.path.join(serve.VIEWER, "cad4ai.py"), "sc", "sync",
                          os.path.abspath(native.folder_of(model))] + ["--motion"] * motion, creationflags=flags, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def sync(model, serve=True):
    """Write the parts; update the design where it is open. Never opens or activates anything in SolidCraft. The caller
    runs `settle` afterwards. `serve=False`: called by the panel's own process."""
    t = time.time()
    path = design_path(model)
    with fsutil.locked(path):   # one at a time, the files and the design together: the script's save starts one, the hook another
        r = writer.write_parts(model)
        res = {"model": os.path.basename(native.folder_of(model)), "parts": r["parts"], "changed": r["changed"],
               "removed": r["removed"], "open": False}
        if os.path.isfile(path):
            try:
                with _connect(r["folder"]) as c:
                    tab = _tab(c, path)
                    if tab:
                        res.update(open=True, **_update_tab(c, r, tab))
                        res["shown_s"] = round(time.time() - t, 2)
                        if serve:
                            _publish(model, r["folder"])
                            refresh_panel(c, tab)
            except client.Unavailable as e:
                res.update(_hand_over(r["folder"], "sync", e))
            if not res["open"] and not res.get("busy") and client.find_cli():
                done = _closed(r, path)
                res.update(done or {}, closed_updated=done is not None)
        if r["removed"] and writer.read_state(r["folder"]).get("linked") == _structure(r):
            _drop_files(r)   # no design links them any more
    if r["joints"]:
        res["joints"] = sum(j["kind"] != "pin" and not j.get("virtual") for j in r["joints"])
    if r["still"]:
        res["not_moving"] = r["still"]
    if serve and not res["open"]:
        _publish(model, r["folder"])
    if not res["open"] and r["changed"] and os.path.isfile(path):
        res.setdefault("note", "the design is not open; it reads the new parts when it is opened")
    res["s"] = round(time.time() - t, 2)
    return res


def show(model, start=True):
    """Open the model's design in SolidCraft, up to date."""
    t = time.time()
    r = writer.write_parts(model)
    path = design_path(model)
    res = {"design": path, "parts": r["parts"], "files": len(r["chunks"])}
    with fsutil.locked(path):
        if not os.path.isfile(path):
            res["created"] = True
            res.update(_create(r, path))
        _publish(model, r["folder"])
        try:
            with _connect(r["folder"]) as c:
                if not _tab(c, path):
                    c.tool("open", {"path": path, "new_tab": True})
                tab = _tab(c, path)
                if not tab:
                    raise client.ScError("SolidCraft did not open the design")
                done = _update_tab(c, r, tab)
                c.call("document.activate", {"document_id": tab["document_id"]})
                refresh_panel(c, {**tab, "active": True})
                res.update({k: v for k, v in done.items() if v}, shown=True)
                _drop_files(r)
        except client.Unavailable as e:
            exe = app()
            if isinstance(e, client.Busy):
                res.update(shown=False, **_hand_over(r["folder"], "show", e))
            elif start and exe:
                _closed(r, path)
                subprocess.Popen([exe, path], close_fds=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                res.update(shown=True, started=True)
            else:
                res.update(shown=False, note=str(e))
    res["s"] = round(time.time() - t, 2)
    return res


def app():
    """Path of the desktop app beside the command line tool, or None."""
    cli = client.find_cli()
    if not cli:
        return None
    p = os.path.join(os.path.dirname(cli), "solidcraft.exe" if os.name == "nt" else "solidcraft")
    return p if os.path.isfile(p) else None


# ---------------------------------------------------------------- back to Claude

def notes(model, status="open"):
    """Review notes of the design: id, text, part, point and whether the place still exists. Read from the file
    SolidCraft keeps beside the design, so the app need not run."""
    p = design_path(model) + ".markups.json"
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for m in data.get("markups", []):
        if status and m.get("status") != status:
            continue
        a = m.get("anchor") or {}
        n = {"id": m.get("id"), "status": m.get("status"), "text": (m.get("thread") or [{}])[0].get("text", ""),
             "on": a.get("kind"), "part": a.get("body"), "at": a.get("at"), "face": a.get("face")}
        replies = [x.get("text", "") for x in (m.get("thread") or [])[1:]]
        if replies:
            n["replies"] = replies
        out.append({k: v for k, v in n.items() if v not in (None, "")})
    return out


def resolve(model, note, reason):
    """Close a review note as done; `reason` shows in its thread."""
    path = design_path(model)
    params = {"markup": int(note), "reason": reason, "by": "Claude", "set": path + ".markups.json"}
    try:
        with _connect(os.path.dirname(path)) as c:
            tab = _tab(c, path)
            if tab:
                return c.call("markup.resolve", params, tab["document_id"])
    except client.Busy:
        raise   # the design may be open there: its notes are not written behind its back
    except client.Unavailable:
        pass
    with client.Client(headless=True, allow=[os.path.dirname(path)]) as c:
        c.tool("open", {"path": path})
        return c.call("markup.resolve", params)


def selection(model):
    """The selection in the model's open design: [{type, body, point, ...}]."""
    path = design_path(model)
    with _connect(os.path.dirname(path)) as c:
        tab = _tab(c, path)
        if not tab:
            raise client.ScError("the model's design is not open in SolidCraft")
        items = c.call("selection.get", {}, tab["document_id"])["items"]
    keep = ("type", "point", "surface", "radius", "normal", "length", "area")
    out = []
    for i in items:
        part = i.get("body") or (i.get("name") if i.get("type") == "body" else None)
        out.append({"type": i.get("type"), **({"part": part} if part else {}),
                    **{k: i[k] for k in keep[1:] if i.get(k) not in (None, "")}})
    return out
