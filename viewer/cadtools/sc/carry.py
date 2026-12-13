"""What the person gave a part in SolidCraft, when the part goes over into another parts file (it starts to move, or the
model outgrows its one file) or its file is linked in another way (bridge._set_whole). SolidCraft keeps a hidden body by its name, but a look, a review note and a place in an
exploded view hang on numbers of the file the part was in.

    kept = take(c, moved, doc)    before the changed files are read; `moved` {body: the look the model gave it}
    give(c, kept, doc)            after: the same things on the same parts in their new file"""
from . import client


def parts(c, doc):
    """{occurrence id: part name} of the design."""
    return {o["id"]: k["name"] for k in c.call("component.list", {"compact": True}, doc)["components"]
            for o in k["occurrences"]}


def take(c, moved, doc=None):
    looks = {}
    for b, look in c.call("appearance.list", {}, doc).get("bodies", {}).items():
        ours = moved.get(b) or {}
        if b in moved and _rgb(look.get("color")) != _rgb(ours.get("color")):
            looks[b] = {"color": look["color"], "opacity": look.get("opacity", 1.0)}
    notes = [m for m in c.call("markup.list", {}, doc)["markups"] if (m.get("anchor") or {}).get("body") in moved]
    names = parts(c, doc)
    labels = {b.split("#")[0] for b in moved}
    views = []
    for v in c.call("explode.list", {}, doc)["views"]:
        moves = [(names.get(o), t) for o, t in v["moves"]]
        if any(n in labels for n, _ in moves):
            views.append({"id": v["id"], "name": v["name"], "moves": [m for m in moves if m[0]]})
    return {"looks": looks, "notes": notes, "views": views}


def _rgb(c):
    """A colour as SolidCraft writes it ("#rrggbb") or as our parts files do ([r, g, b])."""
    return c.lower() if isinstance(c, str) else "#%02x%02x%02x" % tuple(c) if c else None


def give(c, kept, doc=None):
    """Put back what `take` found. Returns the problems: none of them may stop the update."""
    bad = []

    def do(what, command, params):
        try:
            c.call(command, params, doc)
        except client.ScError as e:
            bad.append(f"{what}: {str(e)[:150]}")
    for b, look in kept["looks"].items():
        do(f"colour of {b}", "appearance.assign", {"bodies": [b], **look})
    for m in kept["notes"]:
        a = m["anchor"]
        pin = {"body": a["body"]}
        at = (m.get("found") or {}).get("at") or a.get("at")
        if at:   # SolidCraft finds the face at that point again
            pin["at"] = at
        do(f"note {m['id']}", "markup.edit", {"markup": m["id"], **pin})
    if kept["views"]:
        occ = {}
        for o, n in parts(c, doc).items():
            occ.setdefault(n, o)
        for v in kept["views"]:
            moves = [{"occurrence": occ[n], "translate": t} for n, t in v["moves"] if n in occ]
            do(f"exploded view {v['name']}", "explode.delete", {"view": v["id"]})
            if moves:
                do(f"exploded view {v['name']}", "explode.create", {"name": v["name"], "moves": moves})
    return bad
