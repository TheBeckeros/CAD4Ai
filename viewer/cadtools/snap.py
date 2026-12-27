"""Snap fits: a cantilever hook with its window, sized so that it bends in, holds and does not crack - on a tight, a usual and a loose printer.

    from cadtools import snap
    s = snap.hook(undercut=1.5, width=8, material="PETG")          # length and thickness are worked out; s.report says the forces
    lid  = lid.union(s.body.translate((x, y, z)))                  # root at the origin, grows along +Z, the hook points to +X
    wall = wall.cut(s.window(wall=2.0).translate((x, y, z)))       # the opening it catches in, with its play
    print(s.text())

Beam theory for a straight arm of constant section (strain 1.5 t y / l2, force b t2 E strain / 6 l), stiff only where it is bent: with a soft wall the
real forces are lower, with a sharp root the strain is higher. The forces may be off by half. Nobody has tried it until it is printed.
"""
import math

from . import core

# [share] stretch a printed arm takes again and again, along its layers; across them half of it (Anthropic's 3D Builds guide "fits")
STRAIN = {"pla": 0.015, "petg": 0.025}
ONCE = 1.67                                    # closed once or a few times: repeated use takes 60 % of that (Bayer, Snap-Fit Joints for Plastics)
PRINTERS = (("tight", 0.10), ("usual", 0.05), ("loose", -0.05))      # [mm] how far a printed surface lands outside the drawing, the same guide
MU = 0.35                                      # plastic on plastic
FINGERS = 40.0                                 # [N] a comfortable push


def _limit(material, across, often):
    k = next((x for x in STRAIN if x in (material or "").lower()), None)
    return None if k is None else STRAIN[k] * (0.5 if across else 1) * (1 if often else ONCE)


def judge(length, thick, width, undercut, material="PETG", gap=0.2, lead=30.0, catch=90.0, across=False, often=True):
    """[{printer, bends_mm, strain, in_N, out_N (None = does not come out by pulling), holds_mm}], with "ok" and "why" for all three."""
    E = core.mech_of(material)[0]
    lim, rows, why = _limit(material, across, often), [], []
    for name, e in PRINTERS:
        t, b, y = thick + 2 * e, width + 2 * e, undercut - gap + 2 * e
        if y <= 0:
            rows.append({"printer": name, "bends_mm": 0.0, "strain": 0.0, "in_N": 0.0, "out_N": 0.0, "holds_mm": round(y, 2)})
            continue
        s = 1.5 * t * y / length ** 2
        P = b * t * t * E * s / (6 * length)

        def push(a):
            q = 1 - MU * math.tan(math.radians(a))
            return P * (MU + math.tan(math.radians(a))) / q if a < 89 and q > 0.02 else None
        rows.append({"printer": name, "bends_mm": round(y, 2), "strain": round(s, 4), "in_N": round(push(lead) or 0, 1),
                     "out_N": None if push(catch) is None else round(push(catch), 1), "holds_mm": round(y, 2)})
    if lim is None:
        why.append(f"no stretch limit known for {material}: judge {100 * rows[0]['strain']:.2g} % yourself")
    elif rows[0]["strain"] > lim:
        why.append(f"cracks on a tight printer: stretched {100 * rows[0]['strain']:.2g} %, {material} takes {100 * lim:.2g} %{' across its layers' if across else ''}: longer or thinner")
    if rows[2]["holds_mm"] < 0.4 * undercut or rows[2]["holds_mm"] < 0.3:
        why.append(f"hardly holds on a loose printer: {rows[2]['holds_mm']:g} mm of the hook behind the edge: a deeper hook or less play")
    if rows[0]["in_N"] > FINGERS:
        why.append(f"hard to press in: {rows[0]['in_N']:g} N on a tight printer (fingers push {FINGERS:g})")
    if across:
        why.append("the arm stands across the layers, where it is weakest: lay the part so that the arm lies on the bed")
    return {"rows": rows, "ok": not [w for w in why if not w.startswith("the arm stands")], "why": why}


class Hook:
    def __init__(self, **k):
        self.__dict__.update(k)
        self.report = judge(self.length, self.thick, self.width, self.undercut, self.material, self.gap, self.lead, self.catch, self.across, self.often)
        self.body = self._body()

    @property
    def head(self):
        """Height of the head over the catch [mm]."""
        return self.undercut / math.tan(math.radians(self.lead)) + self.flat

    @property
    def root(self):
        """Radius at the foot of the arm [mm]."""
        return min(0.6 * self.thick, self.length / 6)

    def _body(self):
        import cadquery as cq
        L, t, y = self.length, self.thick, self.undercut
        back = 0.0 if self.catch >= 89 else y / math.tan(math.radians(self.catch))
        pts = [(-t, 0), (0, 0), (0, L - back), (y, L), (y, L + self.flat), (0, L + self.head), (-t, L + self.head)]
        w = cq.Workplane("XZ").polyline(pts).close().extrude(self.width / 2, both=True)
        r = self.root                                          # a round root: a sharp one starts the crack
        for s in (1, -1):
            x = 0 if s > 0 else -t
            foot = cq.Workplane("XZ").moveTo(x, 0).lineTo(x + s * r, 0).radiusArc((x, r), s * r).close().extrude(self.width / 2, both=True)
            w = w.union(foot)
        return w

    def window(self, wall, play=0.2):
        """The opening in a wall that stands `gap` in front of the arm: the hook's catch rests on its lower edge. With room for the root."""
        import cadquery as cq
        z0, z1 = self.length - play, self.length + self.head + 2 * play
        if self.catch < 89:
            z0 -= self.undercut / math.tan(math.radians(self.catch))
        w, r = self.width + 4 * play, self.root + play
        hole = cq.Workplane("XY").box(wall + 0.02, w, z1 - z0, centered=(False, True, False)).translate((self.gap - 0.01, 0, z0))
        if r <= self.gap:
            return hole
        return hole.union(cq.Workplane("XY").box(min(r - self.gap, wall) + 0.01, w, r, centered=(False, True, False)).translate((self.gap - 0.01, 0, 0)))      # room for the round root

    def text(self):
        r = self.report
        L = [f"snap: hook {self.length:g} long, {self.thick:g} thick, {self.width:g} wide, undercut {self.undercut:g}, {self.material}: "
             + ("works on all three printers by calculation" if r["ok"] else "; ".join(r["why"]))]
        for q in r["rows"]:
            out = "does not come out by pulling" if q["out_N"] is None else f"out {q['out_N']:g} N"
            L.append(f"snap: {q['printer']} printer: bends {q['bends_mm']:g} mm, stretch {100 * q['strain']:.2g} %, in {q['in_N']:g} N, {out}")
        return "\n".join(L + ["snap: forces may be off by half: print one hook and try it before the whole part"])


def hook(undercut=1.5, width=8.0, material="PETG", length=None, thick=None, gap=0.2, lead=30.0, catch=90.0, across=False, often=True, flat=0.6):
    """A hook and what it does. Without length or thick they are chosen: thick enough to print (1.2 or more), long enough not to crack on a tight printer.
    lead / catch: angle of the way in and of the holding face against the arm [deg]; catch 90 stays shut, 45 comes out again by hand."""
    if min(undercut, width) <= 0 or undercut <= gap:
        raise ValueError("the undercut has to be larger than the gap beside the arm")
    t = thick or max(1.2, min(0.8 * undercut + 0.4, 3.0))
    if length is None:
        lim = _limit(material, across, often)
        if lim is None:
            raise ValueError(f"no stretch limit known for {material}: give the length, and judge the stretch in s.report")
        e = PRINTERS[0][1]
        length = math.ceil(math.sqrt(1.5 * (t + 2 * e) * (undercut - gap + 2 * e) / (0.8 * lim)) * 2) / 2
    return Hook(undercut=undercut, width=width, material=material, length=float(length), thick=float(t), gap=gap, lead=lead, catch=catch, across=across, often=often, flat=flat)
