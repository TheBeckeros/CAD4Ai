"""Pružiny - rozměry pro model (kniha str. 605-620).

  disc         ČSN 02 6060/6063 talířové pružiny (str. 619-620): D, d, t, H free height, h = H - t (max deflection
               s_max = h), F at s_max [N] (only to pick a size; no calculations here), mass per 1000 pcs.
  helical      ČSN 02 6001 (str. 605-607): geometry D = D1 - d, D2 = D - d; the book gives no solid-length or
               end-coil rules in this edition -> helical() uses ČSN/EN 13906 practice for closed ground ends
               (Lc = (n + 1.5) d, flagged) only to reserve space in the assembly.
"""
from ._core import Src, NotInTable

SRC_DISC = Src("Talířové pružiny", "ČSN 02 6060 / 02 6063", 619)
SRC_HEL = Src("Šroubovité pružiny válcové tlačné a tažné", "ČSN 02 6001", 605)

# disc: (D, d, t): (H, F at s=h [N])
DISC = {(8, 4.2, 0.2): (0.30, 51), (8, 4.2, 0.3): (0.55, 145), (8, 4.2, 0.4): (0.60, 274),
        (10, 3.2, 0.3): (0.65, 110), (10, 4.2, 0.4): (0.70, 236), (10, 5.2, 0.5): (0.75, 426),
        (12, 4.2, 0.6): (1.00, 708), (12.5, 6.2, 0.5): (0.85, 371), (12.5, 6.2, 0.7): (1.00, 872),
        (16, 8.2, 0.6): (1.05, 512), (16, 8.2, 0.9): (1.25, 1345), (20, 10.2, 0.5): (1.20, 294),
        (20, 10.2, 0.8): (1.35, 947), (20, 10.2, 0.9): (1.45, 1349), (20, 10.2, 1.0): (1.55, 1850),
        (20, 10.2, 1.1): (1.55, 2014), (25, 12.2, 0.7): (1.60, 648), (25, 12.2, 0.9): (1.60, 1071),
        (25, 12.2, 1.5): (2.05, 3895), (28, 14.2, 0.8): (1.80, 876), (28, 14.2, 1.0): (1.80, 1368),
        (28, 14.2, 1.25): (2.10, 2660), (28, 14.2, 1.5): (2.15, 3752), (31.5, 16.3, 0.8): (1.90, 771),
        (31.5, 16.3, 1.25): (2.10, 2128), (31.5, 16.3, 1.8): (2.50, 5586), (35.5, 18.3, 0.9): (2.10, 1240),
        (35.5, 18.3, 1.25): (2.20, 1857), (35.5, 18.3, 2.0): (2.80, 6878), (40, 20.4, 1.0): (2.40, 1177),
        (40, 20.4, 1.5): (2.65, 3264), (40, 20.4, 2.0): (3.10, 7399), (40, 20.4, 2.2): (3.10, 8058),
        (40, 20.4, 2.5): (3.45, 12481), (45, 22.4, 1.2): (2.85, 1867), (45, 22.4, 1.8): (3.10, 4965),
        (45, 22.4, 2.5): (3.50, 10232),
        (45, 28, 3.0): (3.50, 10672), (50, 25, 3.0): (4.00, 14358), (50, 25, 3.5): (4.50, 22801),
        (56, 25, 3.5): (4.50, 17205), (63, 31, 3.0): (4.30, 11651), (63, 31, 3.5): (4.90, 19925),
        (70, 35.5, 3.5): (5.10, 15514), (70, 35.5, 4.0): (5.80, 31521), (80, 32, 3.0): (6.00, 15356),
        (80, 41, 4.0): (6.20, 29688), (80, 41, 5.0): (6.70, 44806), (90, 46, 4.0): (6.50, 26611),
        (90, 46, 5.0): (7.00, 37889), (90, 50, 5.0): (7.00, 44137), (90, 50, 6.0): (8.00, 76268),
        (100, 51, 3.5): (6.30, 16151), (100, 51, 4.0): (7.00, 25831), (100, 54, 4.5): (7.00, 31863),
        (100, 54, 5.0): (8.00, 52450), (110, 45, 4.5): (7.50, 27588), (110, 52, 6.0): (8.50, 57594),
        (110, 52, 5.0): (8.00, 39996), (125, 45, 3.5): (8.00, 14634), (125, 45, 4.5): (8.50, 27646),
        (140, 46, 5.0): (8.50, 26102), (140, 72, 8.0): (11.50, 123650), (160, 82, 6.0): (10.50, 51237),
        (160, 82, 10.0): (13.50, 184495), (180, 61, 8.0): (10.70, 50087), (200, 102, 14.0): (18.20, 387620),
        (220, 100, 10.0): (16.00, 157165), (250, 100, 14.0): (20.00, 319620), (280, 122, 14.0): (20.50, 283640),
        (280, 85, 17.0): (22.30, 385532), (315, 163, 16.0): (24.00, 448391), (355, 130, 9.0): (21.40, 85276),
        (400, 230, 10.0): (18.00, 73665), (450, 250, 12.0): (20.00, 97623), (500, 330, 15.0): (30.00, 350796)}
UNCERTAIN = ["talířové pružiny: hustý sken, některé kombinace D/d/t ze sloučených buněk (validate kontroluje d < D, h > 0)"]
FIXES = {"helical Lc": "délka na doraz Lc = (n + 1,5) d a koncové závity n + 2 nejsou v tomto vydání knihy; praxe EN 13906 (mimo knihu)"}


def disc(D, d=None, t=None):
    opts = [k for k in DISC if k[0] == D and (d is None or k[1] == d) and (t is None or k[2] == t)]
    if not opts:
        raise NotInTable(f"talířová pružina D={D}" + (f", d={d}" if d else "") + (f", t={t}" if t else "") +
                         f": vnější průměry {sorted({k[0] for k in DISC})}")
    k = opts[0]
    H, F = DISC[k]
    return dict(D=k[0], d=k[1], t=k[2], H=H, h=round(H - k[2], 3), s_max=round(H - k[2], 3), F_max=F,
                options=[(o[1], o[2]) for o in opts], designation=f"PRUŽINA {k[0]} x {k[1]} x {k[2]} x {H} ČSN 02 6063",
                src=repr(SRC_DISC))


def helical(wire_d, D_out, n_active, L0=None, kind="compression"):
    """Geometry of a cylindrical helical spring for the model (envelope + solid length)."""
    D = D_out - wire_d
    total = n_active + 2 if kind == "compression" else n_active
    Lc = (n_active + 1.5) * wire_d if kind == "compression" else total * wire_d
    if L0 is not None and L0 <= Lc:
        raise NotInTable(f"volná délka {L0} <= délka na doraz {Lc:.1f}")
    return dict(d=wire_d, D_out=D_out, D=D, D_in=D_out - 2 * wire_d, n=n_active, n_total=total, Lc=round(Lc, 2),
                L0=L0, index=round(D / wire_d, 2), src=repr(SRC_HEL))
