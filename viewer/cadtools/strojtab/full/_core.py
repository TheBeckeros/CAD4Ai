"""Core of the full ("heavy") library: provenance, range lookup, fail-loud errors.

Rules of the full library (bulletproof):
- every value is typed from the book (Leinveber, Vávra: Strojnické tabulky, Albra 2003) unless the row
  or table says otherwise in SRC / FLAGS;
- nothing is interpolated: a size that is not in a table raises NotInTable with the nearest sizes;
- every known misprint or uncertain reading is in FIXES with the original reading, so validate.py
  can prove the table is consistent and the user can see what was changed.
PDF page = book page + 12.
"""


class NotInTable(LookupError):
    pass


class Src:
    def __init__(self, title, std, page, note=""):
        self.title, self.std, self.page, self.note = title, std, page, note

    def __repr__(self):
        return f"{self.title} ({self.std}, str. {self.page})"


def nearest(keys, x, n=3):
    return sorted(keys, key=lambda k: abs(k - x))[:n]


def exact(table, key, what):
    """Exact lookup in a {size: row} table; no interpolation."""
    try:
        return table[key]
    except KeyError:
        k = float(key)
        for t in table:
            if abs(t - k) < 1e-9:
                return table[t]
        raise NotInTable(f"{what}: {key} není v tabulce; nejbližší {nearest(list(table), k)}") from None


def in_range(rows, d, what, lo_key=0, hi_key=1):
    """Rows (lo, hi, ...): range is lo < d <= hi (ČSN 'přes lo do hi'); lo=None means from 0, hi=None means no limit."""
    for r in rows:
        lo, hi = r[lo_key], r[hi_key]
        if (lo is None or d > lo) and (hi is None or d <= hi):
            return r
    raise NotInTable(f"{what}: {d} mimo rozsah tabulky")


def spans(spec):
    """Expand merged table cells: [(first_size, last_size, value), ...] -> function size -> value."""
    def get(size):
        for a, b, v in spec:
            if a <= size <= b:
                return v
        raise NotInTable(f"hodnota pro {size} není ve sloučených buňkách")
    return get
