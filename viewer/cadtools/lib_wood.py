"""Fasteners for wood and boards (Dřevo): countersunk chipboard screws, confirmat screws, dowels. Head on top at Z=0, the shank to -Z; a dowel stands from
Z=0 up. Sizes as makers sell them (they differ by a few tenths), typed from general knowledge."""
import cadquery as cq

from . import famreg as F
from .famreg import Family, register

SRC = "usual maker's sizes (EN 14592 leaves them to the maker), typed from general knowledge"
# d: (head dk, core of the thread, pilot in softwood and boards, in hardwood)
WOODSCREW = {3: (6.0, 2.0, 2.0, 2.2), 3.5: (7.0, 2.2, 2.2, 2.5), 4: (8.0, 2.5, 2.5, 2.8), 4.5: (8.8, 2.8, 2.8, 3.2), 5: (9.7, 3.2, 3.2, 3.6), 6: (11.6, 3.9, 3.9, 4.3),
             8: (15.0, 5.3, 5.3, 5.8)}
LENGTHS = {3: (12, 16, 20, 25, 30, 35, 40, 45), 3.5: (16, 20, 25, 30, 35, 40, 45, 50), 4: (16, 20, 25, 30, 35, 40, 45, 50, 60, 70), 4.5: (20, 25, 30, 35, 40, 45, 50, 60, 70, 80),
           5: (25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100, 120), 6: (40, 50, 60, 70, 80, 90, 100, 120, 140, 160, 180, 200), 8: (80, 100, 120, 140, 160, 180, 200, 240, 300)}
# confirmat d: (head dk, neck, its length, pilot, lengths)
CONFIRMAT = {5: (7.0, 5.0, 9.0, 4.0, (40, 50)), 7: (10.0, 7.0, 11.0, 5.0, (40, 50, 60, 70))}
DOWEL = {6: (25, 30, 35), 8: (25, 30, 35, 40, 50), 10: (30, 35, 40, 50, 60), 12: (40, 50, 60)}
DL = r"(?P<d>\d+(?:\.\d+)?)\s*x\s*(?P<L>\d+(?:\.\d+)?)"


def _parse(tab, fid):
    def parse(g, token, kw):
        d, L = float(g["d"]), float(g["L"])
        row = F.table(tab, int(d) if d.is_integer() else d, fid)
        bite = {"WOODSCREW": (d, row[2]), "CONFIRMAT": (row[3] + 1.2, row[3])}.get(fid) if fid != "DOWEL" else None      # its thread in its pilot
        return {"d": d, "L": L, "size": f"{d:g}x{L:g}", "row": row, "std_code": f"{fid} {d:g}x{L:g}", **({"outer_d": bite[0], "hole_d": bite[1]} if bite else {})}
    return parse


def threaded(d, L):
    """Length of the thread from the tip: all of a short screw, 0.6 of a long one (the smooth neck lets the outer board be pulled down)."""
    return L - 0.6 * d if L <= 40 else round(0.6 * L)


def _screw(d):
    dk, core, _, _ = d["row"]
    r, L, k = d["d"] / 2, d["L"], (dk - d["d"]) / 2
    s = cq.Workplane("XZ").polyline([(0, 0), (dk / 2, 0), (r, -k), (r, -L + d["d"]), (0.2, -L), (0, -L)]).close().revolve(360, (0, 0, 0), (0, 1, 0))
    return s.cut(cq.Workplane("XY").rect(.18 * dk, .5 * dk).extrude(-.45 * k)).cut(cq.Workplane("XY").rect(.5 * dk, .18 * dk).extrude(-.45 * k))


def _confirmat(d):
    dk, neck, ln, core, _ = d["row"]
    k = (dk - neck) / 2 + 1
    return (cq.Workplane("XZ").polyline([(0, 0), (dk / 2, 0), (dk / 2, -1), (neck / 2, -k), (neck / 2, -ln), (core / 2 + .6, -ln - .8), (core / 2 + .6, -d["L"] + 3), (.8, -d["L"]), (0, -d["L"])]).close()
            .revolve(360, (0, 0, 0), (0, 1, 0)).cut(cq.Workplane("XY").polygon(6, 4 / .866).extrude(-3)))


def _dowel(d):
    return cq.Workplane("XY").circle(d["d"] / 2).extrude(d["L"]).faces("<Z or >Z").chamfer(min(1.0, .12 * d["d"]))


def _pilot(dia, deep=lambda d: d["L"] + 3):
    return lambda d: F.ring(dia(d) / 2, 0, deep(d), -deep(d))


def _sink(d):
    """The way through the outer board: the shank's play and the cone of the head, flush with the face."""
    dk = d["row"][0]
    r = d["d"] / 2 + .25
    return cq.Workplane("XZ").polyline([(0, .01), (dk / 2 + .2, .01), (dk / 2 + .2, 0), (r, -(dk / 2 + .2 - r)), (r, -d["L"]), (0, -d["L"])]).close().revolve(360, (0, 0, 0), (0, 1, 0))


top = lambda d: {"head": (0, 0, 0), "tip": (0, 0, -d["L"]), "axis": "+Z = head"}  # noqa: E731
register(Family("WOODSCREW", "Vrut do dřeva a dřevotřísky, zápustná hlava", "Dřevo/Vruty", words=["WOODSCREW", "VRUT"], regex=DL, parse=_parse(WOODSCREW, "WOODSCREW"),
                build=lambda d: F.body_color(_screw(d), (.85, .72, .38)), rows=[[k, *v] for k, v in WOODSCREW.items()], columns=["d", "dk", "core", "pilot soft", "pilot hard"],
                example="WOODSCREW 4x40", aliases="vrut do dřeva dřevotřískový univerzální šroub do dřeva překližka chipboard wood screw countersunk torx", source=SRC, anchors=top,
                note="Stock lengths: cadtools.lib_wood.LENGTHS. The joint in one call: cadtools.wood.screw().",
                tools={"clearance": _sink, "tapped": _pilot(lambda d: d["row"][2])}))
register(Family("CONFIRMAT", "Konfirmát (nábytkový šroub do hrany desky)", "Dřevo/Vruty", words=["CONFIRMAT", "KONFIRMAT"], regex=DL, parse=_parse(CONFIRMAT, "CONFIRMAT"),
                build=lambda d: F.body_color(_confirmat(d), (.75, .76, .78)), rows=[[k, *v[:4], " ".join(map(str, v[4]))] for k, v in CONFIRMAT.items()],
                columns=["d", "dk", "neck", "neck length", "pilot", "L"], example="CONFIRMAT 7x50", aliases="konfirmát nábytkový šroub korpus skříň lamino confirmat cabinet screw", source=SRC, anchors=top,
                tools={"clearance": lambda d: F.ring(d["row"][1] / 2 + .1, 0, d["L"], -d["L"]).union(F.ring(d["row"][0] / 2 + .1, 0, 1.0, -1.0)).union(
                    cq.Workplane("XY").add(cq.Solid.makeCone(d["row"][0] / 2 + .1, d["row"][1] / 2 + .1, (d["row"][0] - d["row"][1]) / 2, cq.Vector(0, 0, -1), cq.Vector(0, 0, -1)))),
                    "tapped": _pilot(lambda d: d["row"][3])}))
register(Family("DOWEL", "Kolík dřevěný (bukový, rýhovaný)", "Dřevo/Kolíky", words=["DOWEL", "KOLIK_DREVO"], regex=DL, parse=_parse(DOWEL, "DOWEL"),
                build=lambda d: F.body_color(_dowel(d), (.8, .65, .45)), rows=[[k, " ".join(map(str, v))] for k, v in DOWEL.items()], columns=["d", "L"], example="DOWEL 8x35",
                aliases="kolík dřevěný bukový lepený spoj desek dowel wooden", source=SRC, anchors=lambda d: {"bottom": (0, 0, 0), "top": (0, 0, d["L"]), "axis": "+Z"},
                tools={"hole": lambda d: F.ring(d["d"] / 2, 0, d["L"] + 2, -1)}))
