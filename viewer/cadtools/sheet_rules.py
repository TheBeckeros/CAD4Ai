"""Sheet metal bending rules (press brake, air bending) with their sources. Used by cadtools.sheet.

Sources (looked up 2026-12-01):
  DIN   DIN 6935:2011 "Kaltbiegen von Flacherzeugnissen aus Stahl", table 1 (min. inner radius) and the k formula of
        section 7, as reproduced at modulusmetal.com/din-6935-cold-bending-of-flat-rolled-steel/ (the norm text itself
        was not read; the 15 radii per row match the 15 thickness classes; the k formula reproduces the page's worked
        example k = 0.74 for r/s = 1.5).
  SZ    SZ Lasertechnik "Konstruktionsrichtlinien Biegen" (2021-01): typical air-bend inner radius at 90 deg, minimum
        flange length b with die width w, holes near bends, cut on the bend line 0.8 x t, 0.5 mm gap to a flat part.
  DFM   general sheet metal DFM guides (Protolabs, SendCutSend, Xometry, The Fabricator): bend relief width >= t,
        depth >= r + t (+0.5), hole edge >= 2 t from the bend tangent (= 2 t + r from the inner face), 2.5 t for
        slots; sources disagree on the factors, so these are warnings, not errors.
  AMADA V-die width: 6 t (0.5-2.5 mm), 8 t (3-8 mm), 10 t (9-10 mm), 12 t (>= 12 mm); inner radius ~0.15 V (mild
        cold-rolled steel), ~0.12 V hot-rolled.
UNCERTAIN: aluminium / stainless minimum radii (no norm read): taken from SZ typical radii and alloy rules of thumb.
"""
import bisect
import math

# ------------------------------------------------------------------ DIN 6935 table 1: minimum inner radius [mm]
DIN_T = [1, 1.5, 2.5, 3, 4, 5, 6, 7, 8, 10, 12, 14, 16, 18, 20]   # upper bound of each thickness class (">prev..t")
DIN_R = {  # (transverse to rolling, parallel to rolling), bend angle <= 120 deg; > 120 deg: next higher value
    "S235": ([1, 1.6, 2.5, 3, 5, 6, 8, 10, 12, 16, 20, 25, 28, 36, 40],
             [1, 1.6, 2.5, 3, 6, 8, 10, 12, 16, 20, 25, 28, 32, 40, 45]),
    "S275": ([1.2, 2, 3, 4, 5, 8, 10, 12, 16, 20, 25, 28, 32, 40, 45],
             [1.2, 2, 3, 4, 6, 10, 12, 16, 20, 25, 32, 36, 40, 45, 50]),
    "S355": ([1.6, 2.5, 4, 5, 6, 8, 10, 12, 16, 20, 25, 32, 36, 45, 50],
             [1.6, 2.5, 4, 5, 8, 10, 12, 16, 20, 25, 32, 36, 40, 50, 63]),
}

# ------------------------------------------------------------------ SZ: typical inner radius at 90 deg (radius tool)
SZ_T = [0.8, 1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8]
SZ_R = {"steel": [1.39, 1.40, 1.42, 1.65, 1.88, 2.41, 2.75, 3.02, 3.62, 4.62, 6.97],
        "stainless": [1.56, 1.58, 1.57, 1.9, 2.22, 2.94, 3.75, 4.48, 7.82, 11.91, None],
        "aluminium": [None, 1.27, None, 1.47, 1.67, 2.11, 2.50, 3.3, 4.07, 5.34, 6.33]}
# minimum flange length b [mm] (outer leg length the die needs) and die width w, 90 deg "rechtwinklig"
SZ_B = {"steel": ([0.8, 1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8],
                  [5.7, 5.9, 6.1, 7.5, 9.1, 12, 12.4, 17.7, 22.6, 29.6, 42.6],
                  [8, 8, 8, 10, 12, 16, 16, 24, 30, 40, 60]),
        "stainless": ([1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6],
                      [5.9, 6.1, 7.6, 9.2, 12.1, 15, 17.9, 29.2, 41.8],
                      [8, 8, 10, 12, 16, 20, 24, 40, 60]),
        "high_strength": ([1.5, 2, 3, 4, 5, 6],
                          [8.7, 9.2, 16.8, 21.7, 28.7, 29.35],
                          [12, 16, 24, 30, 40, 40])}
SZ_B["aluminium"] = SZ_B["steel"]          # the source gives one table for steel and aluminium
RELIEF_CUT_W = 0.8          # SZ: cut on the bend line next to a hole: width 0.8 x t
FLAT_GAP = 0.5              # SZ: min. gap between a bend and a part of the sheet that stays flat [mm]
HOLE_SUM_FRAC = 0.10        # SZ: holes inside the min. flange zone: sum of diameters <= 10 % of the bend length
HOLE_BIG = 5.0              # SZ: holes larger than this must stay out of the min. flange zone

# ------------------------------------------------------------------ materials
MATERIALS = {   # name -> family, DIN row (steel), min r / t rule of thumb when no table (UNCERTAIN), density
    "S235": ("steel", "S235", None, 7.85), "DC01": ("steel", "S235", None, 7.85),
    "S275": ("steel", "S275", None, 7.85), "S355": ("high_strength", "S355", None, 7.85),
    "1.4301": ("stainless", None, 0.5, 7.9), "1.4404": ("stainless", None, 0.5, 8.0),
    "AL5754": ("aluminium", None, 1.0, 2.66), "AL5083": ("aluminium", None, 1.0, 2.66),
    "AL1050": ("aluminium", None, 0.5, 2.71),
    "AL6082-T6": ("aluminium", None, 2.5, 2.70), "AL6061-T6": ("aluminium", None, 2.5, 2.70),  # T6 cracks: big r
}


ALIAS = {"almg3": "AL5754", "enaw5754": "AL5754", "almg4.5mn": "AL5083", "enaw5083": "AL5083", "al99.5": "AL1050", "almgsi1": "AL6082-T6", "enaw6082": "AL6082-T6", "nerez": "1.4301",
         "aisi304": "1.4301", "aisi316l": "1.4404", "ocel": "S235", "steel": "S235", "dx51d": "DC01", "dc04": "DC01"}


def family(material):
    m = MATERIALS.get(material.upper().replace(" ", "").replace("ALMG", "AL"), None) if material else None
    if m is None:
        name = ALIAS.get(str(material).lower().replace(" ", "").replace("-", ""))
        if name:
            return family(name)
        raise KeyError(f"sheet material {material!r} unknown; known: {', '.join(MATERIALS)}")
    return m


def _interp(xs, ys, x):
    """Linear inside the table, None outside or on a gap."""
    pts = [(a, b) for a, b in zip(xs, ys) if b is not None]
    if not pts or x < pts[0][0] - 1e-9 or x > pts[-1][0] + 1e-9:
        return None
    for (a, b), (c, d) in zip(pts, pts[1:]):
        if a <= x <= c:
            return b + (d - b) * (x - a) / (c - a)
    return pts[-1][1] if abs(x - pts[-1][0]) < 1e-9 else pts[0][1]


def din_min_radius(material, t, angle=90.0, parallel=False):
    """DIN 6935 minimum inner radius, or None (not a DIN steel / thickness over 20 mm)."""
    fam, row, _, _ = family(material)
    if row is None or t > DIN_T[-1]:
        return None
    i = bisect.bisect_left(DIN_T, t - 1e-9)
    radii = DIN_R[row][1 if parallel else 0]
    if abs(angle) > 120 and i + 1 < len(radii):
        i += 1
    return radii[i]


def typical_radius(material, t):
    """Radius a press brake shop gets at 90 deg (SZ table); outside it ~0.15 x die width (AMADA)."""
    fam = family(material)[0]
    r = _interp(SZ_T, SZ_R["steel" if fam == "high_strength" else fam], t)
    return r if r is not None else 0.15 * die_width(t)


def min_radius(material, t, angle=90.0, parallel=False):
    """(radius, source): the smallest inner radius that is safe to draw."""
    fam, row, rule, _ = family(material)
    d = din_min_radius(material, t, angle, parallel)
    if d is not None:
        return d, "DIN 6935 tab. 1"
    return max(0.5 * t, (rule or 0.5) * t), f"rule of thumb {rule or 0.5} x t ({fam}, UNCERTAIN)"


def default_radius(material, t, angle=90.0):
    """Inner radius used when none is given: steel = DIN minimum, else the shop's typical radius, never below the
    minimum; rounded up to 0.5 mm."""
    fam = family(material)[0]
    rmin = min_radius(material, t, angle)[0]
    r = rmin if fam in ("steel", "high_strength") else max(rmin, typical_radius(material, t))
    return math.ceil(r * 2 - 1e-9) / 2


def die_width(t):
    f = 6 if t <= 2.5 else 8 if t <= 8 else 10 if t <= 10 else 12
    return f * t


def min_flange(material, t):
    """(b, die width, source): shortest outer flange length the die can bend (90 deg)."""
    fam = family(material)[0]
    ts, bs, ws = SZ_B[fam]
    b = _interp(ts, bs, t)
    if b is not None:
        return b, _interp(ts, ws, t), "SZ table"
    w = die_width(t)
    return 0.72 * w, w, "0.72 x die width (AMADA die rule, SZ ratio)"


def k_factor(r, t):
    """Position of the neutral fibre as a fraction of t (0.25..0.5), DIN 6935: k = 0.65 + 0.5 lg(r/s), K = k/2;
    r/s > 5: K = 0.5."""
    q = r / t
    if q > 5:
        return 0.5
    return min(0.5, max(0.25, (0.65 + 0.5 * math.log10(max(q, 1e-6))) / 2))


def bend_allowance(angle_deg, r, t):
    """Neutral fibre length of the bend zone (developed length of the arc)."""
    return math.radians(abs(angle_deg)) * (r + k_factor(r, t) * t)
