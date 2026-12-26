"""Did the plugin change how Claude works? Rates per period of versions from the transcripts on this PC (README.md).
Run: python benchmark/effect/measure.py [--projects]"""
import datetime
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "viewer"))
from cadtools import selfmine as M  # noqa: E402

# day a version arrived -> what it brought
CUTS = [("until 3.9", None), ("3.10-3.23 orientation, memory, standard first", "2026-12-13"),
        ("3.24+ short guidance", "2026-12-24")]
LOOKUPS = {"std", "can", "strojtab", "standard"}


def cad_work(f):
    """Model work with CAD4Ai or CadQuery. The miner's own flag also takes a session that only names a .step file."""
    return not f["dev"] and (bool(f["cad_cmds"]) or sum(x["cad"] for x in f["inline"]) >= 3)


MEASURES = [("web searches and pages", lambda f: f["web"]),
            ("throwaway scripts", lambda f: f["n_inline"]),
            ("scripts in a scratch folder", lambda f: len(f["scratch"])),
            ("cad4ai commands", lambda f: sum(f["cad_cmds"].values())),
            ("of them library / table lookups", lambda f: sum(v for k, v in f["cad_cmds"].items() if k in LOOKUPS)),
            ("tool errors", lambda f: sum(f["errors"].values())),
            ("corrections by the person", lambda f: len(f["corrections"]))]


def rate(fs, get):
    return 1000 * sum(map(get, fs)) / max(1, sum(f["tools"] for f in fs))


def spread(fs, get, n=2000):
    """80 % range of the rate when whole sessions are drawn again: one long session must not decide."""
    rnd = random.Random(1)
    xs = sorted(rate(rnd.choices(fs, k=len(fs)), get) for _ in range(n))
    return xs[n // 10], xs[-n // 10]


def main():
    ss = [f for f in M.sessions(400) if cad_work(f) and f["tools"] >= 5]
    ts = [datetime.datetime.fromisoformat(d).timestamp() if d else 0 for _, d in CUTS] + [float("inf")]
    groups = [[f for f in ss if ts[k] <= f["t0"] and f["t1"] < ts[k + 1]] for k in range(len(CUTS))]
    print("sessions left out, running across a boundary:", len(ss) - sum(map(len, groups)))
    print("| per 1000 tool calls (80 % range) | " + " | ".join(n for n, _ in CUTS) + " |")
    print("|---|" + "---|" * len(CUTS))
    print("| sessions / tool calls | " + " | ".join(f"{len(g)} / {sum(f['tools'] for f in g)}" for g in groups) + " |")
    for name, get in MEASURES:
        print(f"| {name} | " + " | ".join("{:.0f} ({:.0f}-{:.0f})".format(rate(g, get), *spread(g, get)) if g else "-"
                                          for g in groups) + " |")
    if "--projects" in sys.argv:
        for (name, _), g in zip(CUTS, groups):
            print("\n" + name)
            for f in sorted(g, key=lambda f: -f["tools"])[:15]:
                print(f"  {f['tools']:5} tools  web {f['web']:3}  scripts {f['n_inline']:3}  cad4ai "
                      f"{sum(f['cad_cmds'].values()):3}  {f['project']}")


if __name__ == "__main__":
    main()
