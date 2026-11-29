"""Zaoblení a zkosení hran (ČSN 01 0211, kniha str. 155) a zápichy (ČSN 01 4960, str. 156-157).

Undercut forms:
  D  shallow round groove between two cylinders of the same nominal diameter (different fits / finish).
  E  for 55° dovetail guides (by guide height v).
  F  at a shoulder, cut into BOTH the cylinder (depth h) and the shoulder face (depth h1)  -> two ground faces.
  G  at a shoulder, cut only into the cylinder (depth h1 in the book's figure)              -> cylinder ground.
  F/G: b width along the axis, g length of the 8° flank at the face (F), R groove radius,
  h2_min minimum shoulder height, mate_chamfer = chamfer/round the MATING part needs to clear the undercut.
  'alternating' rows = shafts under alternating (fatigue) stress: larger radius.
"""
from ._core import Src, in_range

SRC_EDGE = Src("Zaoblení a zkosení hran", "ČSN 01 0211", 155)
SRC_UC = Src("Zápichy", "ČSN 01 4960", 156)

EDGE_R1 = [0.1, 0.16, 0.25, 0.4, 0.6, 1.0, 1.6, 2.5, 4.0, 6.0, 10, 16, 25, 40, 63, 100, 160, 250]
EDGE_R2 = [0.12, 0.2, 0.3, 0.5, 0.8, 1.2, 2.0, 3.0, 5.0, 8.0, 12, 20, 32, 50, 80, 125, 200]
EDGE_NOTE = ("Řada 1 přednostní. Neoznačená hrana: bez otřepu, sražení max 0,4x45° nebo R max 0,4. "
             "Zkosení obvykle 45° nebo 30°. Úchylky dle ČSN ISO 2768-1, pod 0,3 mm se nestanoví.")

# form D: (d_lo, d_hi, b2, h, R)
UC_D = [(None, 10, 0.8, 0.1, 1.0), (10, 30, 1.4, 0.2, 1.6), (30, 80, 2.2, 0.3, 2.5), (80, None, 3.4, 0.4, 4.0)]
# form E: (v_lo, v_hi, s knife, a shift, h, b, R, mate_chamfer)
UC_E = [(6, 16, 1.6, 1.0, 0.5, 2.0, 0.8, 0.4), (16, 32, 2.5, 1.6, 0.8, 3.0, 1.25, 0.8),
        (32, 50, 4.0, 2.5, 1.2, 4.8, 2.0, 1.2), (50, None, 6.0, 3.8, 1.6, 7.0, 3.0, 2.0)]
# form F/G: (d_lo, d_hi, b, g, h, h1, R, h2_min, mate_chamfer)
UC_FG = [(None, 1.6, 0.5, 0.8, 0.1, 0.1, 0.1, 1.6, 0.1), (1.6, 3, 1.0, 0.9, 0.1, 0.1, 0.2, 2.0, 0.1),
         (3, 18, 2.0, 1.1, 0.2, 0.1, 0.4, 3.0, 0.3), (18, 80, 2.5, 2.3, 0.3, 0.2, 0.8, 4.0, 0.6),
         (80, None, 4.0, 3.4, 0.4, 0.3, 1.2, 6.0, 1.0)]
UC_FG_ALT = [(18, 50, 2.5, 2.0, 0.2, 0.1, 1.2, 4.0, 1.0), (50, 80, 4.0, 3.1, 0.3, 0.2, 1.6, 6.0, 1.2),
             (80, 125, 5.0, 4.8, 0.4, 0.3, 2.5, 10.0, 2.5), (125, None, 7.0, 6.4, 0.5, 0.3, 4.0, 16.0, 4.0)]
UC_ANGLE = 15  # deg, run-out angle of F/G (not printed in the table; DIN 509 value)
UC_NOTES = ["Rozsahy lze v odůvodněných případech posunout o stupeň.",
            "Hloubka h má úchylku +0,1 mm (nemodeluje se).",
            "Různé průměry na jednom dílu: smí se sjednotit zápichy na jeden nůž."]
FIXES = {"UC_ANGLE": "úhel výběhu α u tvaru F/G není v tabulce vytištěn; 15° převzato z DIN 509 (mimo knihu)"}


def edge_round(x, series=1):
    """Smallest preferred value >= x."""
    seq = EDGE_R1 if series == 1 else sorted(EDGE_R1 + EDGE_R2)
    for v in seq:
        if v >= x - 1e-9:
            return v
    return seq[-1]


def undercut(d, form="F", alternating=False):
    form = form.upper()
    if form == "D":
        lo, hi, b, h, R = in_range(UC_D, d, "Zápich D")
        return dict(form="D", d=d, b=b, h=h, R=R, designation=f"D {b} x {h}".replace(".", ","), src=repr(SRC_UC))
    if form in ("F", "G"):
        rows = UC_FG_ALT if alternating else UC_FG
        if alternating and d <= 18:
            rows = UC_FG
        lo, hi, b, g, h, h1, R, h2, mate = in_range(rows, d, f"Zápich {form}")
        r = dict(form=form, d=d, b=b, g=g, h=h, h1=h1, R=R, h2_min=h2, mate_chamfer=mate, angle=UC_ANGLE,
                 alternating=alternating, src=repr(SRC_UC))
        if form == "G":  # only into the cylinder; book labels its depth h1
            r.update(h=h1, h1=0.0, g=0.0)
        r["designation"] = f"{form} {b} x {r['h']}".replace(".", ",")
        return r
    raise ValueError("form: D, F, G (E: undercut_E(v))")


def undercut_E(v):
    lo, hi, s, a, h, b, R, mate = in_range(UC_E, v, "Zápich E (výška vedení v)")
    return dict(form="E", v=v, s=s, a=a, h=h, b=b, R=R, mate_chamfer=mate, src=repr(SRC_UC))
