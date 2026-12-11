"""Rows laid out like a craftsman would (plan part contracts, P3 / T5): from the decisive edges, no senseless pieces.

    from cadtools.layout import layout, even, check_pieces

    layout(span, module, anchors=(), min_piece=None, joint=0.0, mode="split")
        Pieces of a row (boards, tiles, battens, sheets) over [0, span]. `anchors` are positions where a joint must
        fall (an opening edge, a corner, a support): the row is laid out separately between them. In every segment
        whole modules are laid; a leftover narrower than `min_piece` (default module / 2) is never left: mode
        "split" shares it between both end pieces (symmetric), "end" widens / narrows the last piece, "even" makes
        all pieces of the segment equal. `joint` is the gap between pieces.
        -> [(x0, x1), ...]   (also .report: number, smallest piece, leftovers)
    even(span, member, max_gap=None, max_pitch=None, ends=True)
        Positions (centres) of n equal members (balusters, ribs, screws, posts) over [0, span] with every clear gap
        <= max_gap (or pitch <= max_pitch); `ends` puts a member at both ends. -> [x, ...]
    check_pieces(shape, expect=None, min_size=None, name="part")
        The post-condition after a boolean (cut, split, pocket): the number of solids, and no piece whose
        thinnest side is below min_size. Returns a list of problems ([] = fine); raise or report them, never add a
        failing piece silently.
"""
import math


class Pieces(list):
    report = None


def _segment(a, b, module, min_piece, joint, mode):
    L = b - a
    if L <= 1e-9:
        return []
    pitch = module + joint
    n = int((L + joint + 1e-9) // pitch)
    rest = L - (n * pitch - joint) if n else L
    widths = [module] * n
    if rest > 1e-6:
        if n == 0:
            widths = [L]                                  # shorter than one module: one cut piece
        elif rest - joint >= min_piece:
            widths.append(rest - joint)                   # the leftover is a sensible piece
        elif mode == "end":
            widths[-1] += rest                            # the last piece takes the leftover
        elif mode == "even":
            widths = [(L - (n - 1) * joint) / n] * n      # n equal pieces, a little wider than the module
        else:
            # split: n - 1 whole modules in the middle, the rest shared by two equal end pieces
            w = (L - n * joint - (n - 1) * module) / 2
            widths = [w] + [module] * (n - 1) + [w]
    out, x = [], a
    for w in widths:
        out.append((round(x, 6), round(x + w, 6)))
        x += w + joint
    return out


def layout(span, module, anchors=(), min_piece=None, joint=0.0, mode="split"):
    if module <= 0 or span <= 0:
        raise ValueError("layout: span and module must be > 0")
    min_piece = module / 2 if min_piece is None else min_piece
    cuts = sorted({0.0, float(span)} | {float(x) for x in anchors if 0 < float(x) < span})
    out = Pieces()
    for a, b in zip(cuts, cuts[1:]):
        if out:
            a += joint
        out += _segment(a, b, module, min_piece, joint, mode)
    ws = [b - a for a, b in out]
    out.report = {"pieces": len(out), "smallest": round(min(ws), 3) if ws else 0, "module": module,
                  "below_min": [i for i, w in enumerate(ws) if w < min_piece - 1e-6]}
    return out


def even(span, member, max_gap=None, max_pitch=None, ends=True):
    """Centres of equal members with every clear gap <= max_gap (or pitch <= max_pitch)."""
    if max_gap is None and max_pitch is None:
        raise ValueError("even: give max_gap or max_pitch")
    free = span - member if ends else span
    pitch_max = max_pitch if max_pitch is not None else max_gap + member
    k = max(1, math.ceil(free / pitch_max - 1e-9))
    pitch = free / k
    if ends:
        return [round(member / 2 + i * pitch, 6) for i in range(k + 1)]
    return [round(pitch / 2 + i * pitch, 6) for i in range(k)]


def check_pieces(shape, expect=None, min_size=None, name="part"):
    """Problems of a boolean's result: number of solids != expect, a piece thinner than min_size."""
    sh = getattr(shape, "val", None)
    sh = sh() if callable(sh) else shape
    solids = sh.Solids() if hasattr(sh, "Solids") else [sh]
    out = []
    if expect is not None and len(solids) != expect:
        out.append(f"{name}: {len(solids)} solid(s) after the cut, {expect} expected")
    if min_size is not None:
        for i, s in enumerate(solids):
            bb = s.BoundingBox()
            t = min(bb.xlen, bb.ylen, bb.zlen)
            if t < min_size:
                out.append(f"{name}: piece {i + 1} is only {t:.1f} mm thick (< {min_size} mm): a sliver")
    return out
