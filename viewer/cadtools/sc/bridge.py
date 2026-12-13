"""A CAD4Ai model in SolidCraft: <model>_sc/<model>.sc links the parts files the writer makes.

    show(model)       write the parts, open the design in the running app (start the app when it is not running)
    sync(model)       after an export: rewrite what changed and update the design if it is open
    notes(model)      the review notes pinned in SolidCraft, with the part and the point each one is on
    selection(model)  what is selected in the design now

The design file belongs to the person: looks, hidden parts, notes, views, sections and joints live there and are kept.
Only the linked parts are ours. Every command names the design's own tab, so no other open design can be touched."""
import json
import os
import subprocess
import sys
import time
import uuid

from .. import fsutil, native
from . import client, motion, serve, writer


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
        jointed = bool(r["chunks"][name].get("joints"))
        if f not in have:
            c.call("component.insert_design", {"path": f, "name": name, "structure": True, "flexible": jointed}, doc)
            out["inserted"].append(name)
        elif jointed != bool(have[f].get("flexible")):   # the model got (or lost) its moving parts since
            c.call("component.link_mode", {"component": have[f]["component"], "flexible": jointed}, doc)
    _explode(c, r["folder"], doc)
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
        serve.publish(key, model)
    except (OSError, ValueError, SyntaxError):
        pass   # a script that does not parse now: the panel keeps the last state
    os.makedirs(os.path.join(serve.ROOT, serve.ANY), exist_ok=True)
    serve.ensure()


def _create(r, path):
    """The design file, made once without a window."""
    with client.Client(headless=True, allow=[r["folder"]]) as c:
        done = _reconcile(c, r)
        c.call("document.metadata.set", {"key": META, "value": {"key": key_of(r["folder"])}})
        c.call("file.save", {"path": path})
    return done


pool = None   # client.Shared in the panel's process (serve.main), which keeps one connection for everything


def _connect(folder):
    os.makedirs(serve.ROOT, exist_ok=True)
    allow = [folder, serve.ROOT]   # (the panel's own folder: refresh_panel)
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
    if any(done[k] for k in ("inserted", "deleted", "updated")):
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
                if tab and tab.get("dirty") and _revision(c, tab["document_id"]) == rev:
                    c.call("file.save", {}, tab["document_id"])
                    saved = True
        except client.Busy:
            return False   # still ours and unsaved: the next change saves it
        except client.ScError:
            pass   # closed meanwhile: opening it reads the changed parts again
        _set_pending(folder, None)
        return saved


def start_sync(model):
    """`sync` and `settle` in a process of their own; nothing is waited for."""
    flags = (0x00000008 | 0x08000000) if os.name == "nt" else 0   # DETACHED_PROCESS | CREATE_NO_WINDOW
    try:
        subprocess.Popen([sys.executable, "-B", os.path.join(serve.VIEWER, "cad4ai.py"), "sc", "sync",
                          os.path.abspath(native.folder_of(model))], creationflags=flags, close_fds=True,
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
    if serve and not res["open"]:
        _publish(model, r["folder"])
    if not res["open"] and (r["removed"] or any(n for n in r["changed"])) and os.path.isfile(path):
        res.setdefault("note", "the design is not open; it reads the new parts when it is opened")
    if not r["removed"] or res["open"]:
        _drop_files(r)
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
