"""Manufacturing sense (plan part contracts, P3): would a craftsman make, fix and carry this piece?

pieces   T5 a senseless piece: (a) in a part made of pieces, a piece far smaller than the biggest one (a strip left
         by a cut); (b) in a row of identical members, one member far narrower than the module (a sliver at the end
         of a row of boards, tiles, battens, ribs)
The script side of the same rule is cadtools.layout (layout() lays a row out from its anchors, check_pieces() is the
post-condition after a boolean). Geometry only, no trade words.
"""
import re

from .. import core
from .honest import N_SAMPLES, _f, _size

PIECE_VOL = 0.1      # [-] a piece below this share of the biggest piece's volume is suspicious ...
PIECE_THIN = 0.6     # [-] ... when its thinnest side is below this share of the biggest piece's thinnest side
PIECE_NARROW = 0.1   # [-] ... or its middle side below this share of the biggest piece's middle side
ROW_MIN = 3          # members of a row before its module counts
ROW_SAME = 0.6       # share of members that must have the module's sizes
ROW_HALF = 0.5       # a member narrower than this share of the module is a sliver


STANDARD = {"fastener", "bearing", "seal", "spring", "purchased", "electrical"}
DESIGNATION = re.compile(r"(?:^|[^A-Za-z])(?:ISO|DIN|EN|CSN|ČSN|ANSI|JIS)[ _]?\d{3,5}", re.I)


def _standard(s):
    """A bought / standard part (a nut modelled of several solids, a bearing, a part named by its standard): never
    cut, so never a sliver."""
    from .. import core
    o = s["owner"] or ""
    return (s.get("info") or {}).get("type") in STANDARD or bool(core.FASTENER.search(o) and core.METRIC.search(o)) \
        or bool(DESIGNATION.search(o))


def pieces(f, info, samples):
    S = f["solids"]
    out, rows = [], []
    by_owner = {}
    for n, s in S.items():
        by_owner.setdefault(s["owner"], []).append(n)
    for o, sols in by_owner.items():
        if len(sols) < 2 or _standard(S[sols[0]]):
            continue
        big = max(sols, key=lambda n: S[n]["volume"])
        db = sorted(_size(S[big]))
        for n in sols:
            if n == big:
                continue
            ds = sorted(_size(S[n]))
            rows.append({"part": o, "piece": n, "dims": core.r(ds, 1)})
            small = S[n]["volume"] < PIECE_VOL * S[big]["volume"]
            if small and (ds[0] < PIECE_THIN * db[0] or ds[1] < PIECE_NARROW * db[1]):
                out.append(_f("sliver", "C", 2, f"{o}: a piece {ds[0]:.1f} x {ds[1]:.1f} mm is left beside the main "
                              f"piece ({db[0]:.0f} x {db[1]:.0f} mm)", [o], "a cut must not leave a strip or a "
                              "sliver: it cannot be made, fixed or carried", "move the cut so the piece goes away or "
                              "is at least half a module wide (cadtools.layout.check_pieces after the cut)",
                              S[n]["com"], 0.8))
    fam = {}
    for n, s in S.items():
        if not _standard(s):
            fam.setdefault(re.sub(r"\d+", "#", s["owner"]), []).append(n)
    for stem, mem in fam.items():
        if len(mem) < ROW_MIN or "#" not in stem:
            continue
        dims = [sorted(_size(S[n])) for n in mem]
        med = [sorted(d[i] for d in dims)[len(dims) // 2] for i in range(3)]
        same = sum(1 for d in dims if all(abs(d[i] - med[i]) <= 0.01 * med[i] + 0.1 for i in range(3)))
        if same < ROW_SAME * len(mem):
            continue   # not a row of one module
        for n, d in zip(mem, dims):
            short = [i for i in range(3) if d[i] < ROW_HALF * med[i] - 0.1]
            if not short:
                continue
            rows.append({"part": S[n]["owner"], "module": core.r(med, 1), "dims": core.r(d, 1)})
            out.append(_f("sliver", "C", 2, f"{S[n]['owner']} is {' x '.join(f'{x:.0f}' for x in d)} mm where its "
                          f"row's module is {' x '.join(f'{x:.0f}' for x in med)} mm", [S[n]["owner"]], "a row of boards, tiles, battens or ribs is laid out "
                          "from its anchors; a leftover narrower than half a module is a senseless piece",
                          "lay the row out with cadtools.layout.layout(span, module, anchors, min_piece) "
                          "(redistributes the leftover)", S[n]["com"], 0.8))
    samples["pieces"] = rows[:N_SAMPLES]
    return out
