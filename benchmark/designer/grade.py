"""Hodnocení jednoho výsledku: python grade.py ZADANI SLOZKA [--followup] [--json]
Měří přímo na geometrii (OCCT), ne podle toho, co o modelu tvrdí jeho autor. Podmínky viz README.md."""
import argparse
import csv
import glob
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VIEWER = os.path.join(os.path.dirname(os.path.dirname(HERE)), "viewer")
sys.path[:0] = [HERE, VIEWER]


class M:
    """Model výsledku s líným měřením."""

    def __init__(self, folder, stem):
        self.folder, self.stem = folder, stem
        self.path = next((p for p in (os.path.join(folder, stem + e) for e in (".cad4ai", ".step", ".stp")) if os.path.exists(p)), None)
        self._i = self._cyl = None

    @property
    def inst(self):
        if self._i is None:
            if not self.path:
                raise LookupError(f"chybí model {self.stem}.cad4ai / .step")
            from cadtools import core
            self._i = core.load(self.path)
        return self._i

    def part(self, name):
        """Tělesa dílu: přesné jméno, jinak jméno s příponou (#1, ~2, _1)."""
        r = [i for i in self.inst if i.owner == name or i.name == name]
        r = r or [i for i in self.inst if re.match(re.escape(name) + r"([#~_].*)?$", i.owner or i.name)]
        if not r:
            raise LookupError(f"chybí díl {name}")
        return r

    def label(self, i):
        inf = i.info or {}
        return f"{i.owner} {inf.get('standard', '')}"

    def std(self, rx):
        """Jména dílů, jejichž označení odpovídá výrazu (oddělovače se neberou v úvahu)."""
        out = set()
        for i in self.inst:
            t = self.label(i)
            flat = re.sub(r"[\s_\-]+", " ", t)
            if re.search(rx, t, re.I) or re.search(rx, flat, re.I) or re.search(rx, flat.replace(" ", ""), re.I):
                out.add(i.owner)
        return sorted(out)

    def cyls(self, name):
        """Válcové plochy dílu spojené podle osy a průměru: {d, inn, o, a, t0, t1}."""
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.BRepTools import BRepTools
        from OCP.GeomAbs import GeomAbs_Cylinder
        from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
        out = []
        for i in self.part(name):
            e = TopExp_Explorer(i.shape, TopAbs_FACE)
            while e.More():
                f = TopoDS.Face_s(e.Current())
                e.Next()
                s = BRepAdaptor_Surface(f)
                if s.GetType() != GeomAbs_Cylinder:
                    continue
                c = s.Cylinder()
                p, d = c.Axis().Location(), c.Axis().Direction()
                a, o = (d.X(), d.Y(), d.Z()), (p.X(), p.Y(), p.Z())
                v0, v1 = s.FirstVParameter(), s.LastVParameter()
                inn = (f.Orientation() == TopAbs_REVERSED) == c.Position().Direct()
                if next((x for x in a if abs(x) > 1e-6), 1) < 0:
                    a, v0, v1 = tuple(-x for x in a), -v1, -v0
                k = sum(o[j] * a[j] for j in range(3))
                foot = tuple(o[j] - k * a[j] for j in range(3))
                ang = abs(s.LastUParameter() - s.FirstUParameter())
                out.append([round(2 * c.Radius(), 3), inn, foot, a, v0 + k, v1 + k, ang])
        merged = []
        for d, inn, o, a, t0, t1, ang in sorted(out, key=lambda x: x[4]):
            for m in merged:
                if abs(m["d"] - d) < 0.01 and m["inn"] == inn and math.dist(m["o"], o) < 0.02 and math.dist(m["a"], a) < 1e-4 \
                        and t0 <= m["t1"] + 0.02:
                    m["t1"], m["ang"] = max(m["t1"], t1), m["ang"] + ang
                    break
            else:
                merged.append(dict(d=d, inn=inn, o=o, a=a, t0=t0, t1=t1, ang=ang))
        return merged

    def ncyl(self, name, kind, lo, hi):
        """Počet různých os (díra přerušená jinou dírou se počítá jednou)."""
        ax = []
        for c in self.cyls(name):
            if lo - 1e-6 <= c["d"] <= hi + 1e-6 and c["inn"] == (kind == "in") \
                    and not any(math.dist(c["o"], x[0]) < 0.02 and math.dist(c["a"], x[1]) < 1e-4 for x in ax):
                ax.append((c["o"], c["a"]))
        return len(ax)

    def main_axis(self, name):
        """Osa dílu: osa s největší plochou soustředných válců."""
        best = {}
        for c in self.cyls(name):
            k = tuple(round(x, 2) + 0.0 for x in c["o"] + c["a"])
            best.setdefault(k, [0, c])[0] += c["d"] * (c["t1"] - c["t0"])
        if not best:
            raise LookupError(f"{name} nemá osu")
        return max(best.values(), key=lambda x: x[0])[1]

    def box(self, insts=None):
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        b = Bnd_Box()
        for i in insts or self.inst:
            BRepBndLib.AddOptimal_s(i.shape, b, False, False)
        x = b.Get()
        g = b.GetGap()
        return [x[3 + k] - x[k] - 2 * g for k in range(3)]

    def volume(self, name):
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        v = 0
        for i in self.part(name):
            g = GProp_GProps()
            BRepGProp.VolumeProperties_s(i.shape, g, 1e-5, False, False)
            v += g.Mass()
        return v


def answers(folder):
    with open(os.path.join(folder, "vysledky.json"), encoding="utf-8-sig") as f:
        return json.load(f)


def _tool(m, cmd):
    """Nástroj CAD4Ai tam, kde vlastní měření není (kolize všech dvojic, držení dílů)."""
    r = subprocess.run([sys.executable, "-B", os.path.join(VIEWER, "cad4ai.py"), cmd, m.path], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    return json.loads(r.stdout.strip().splitlines()[-1])


def one(m, text):
    """-> (splněno, naměřeno)"""
    w = text.split()
    f, a = w[0], w[1:]
    if f == "exists":
        return True, f"{len(m.part(a[0]))} těles"
    if f == "solids":
        n = len(m.part(a[0]))
        return n == int(a[1]), n
    if f == "volume":
        v = m.volume(a[0])
        return abs(v / float(a[1]) - 1) * 100 <= float(a[2]), round(v, 1)
    if f == "box":     # rozměry bez ohledu na natočení po 90°
        b, want = sorted(m.box(m.part(a[0]))), sorted(map(float, a[1:4]))
        return all(abs(x - y) <= float(a[4]) for x, y in zip(b, want)), [round(x, 3) for x in b]
    if f == "maxbox":
        b, lim = sorted(m.box()), sorted(map(float, a))
        return all(x <= y for x, y in zip(b, lim)), [round(x, 1) for x in b]
    if f == "cyl":     # díl in|out průměr [počet]
        n = m.ncyl(a[0], a[1], float(a[2]) - 0.02, float(a[2]) + 0.02)
        return n >= 1 if a[1] == "out" else n == int(a[3]), n
    if f == "cylrange":   # nejméně počet
        n = m.ncyl(a[0], a[1], float(a[2]), float(a[3]))
        return n >= int(a[4]), n
    if f == "nocyl":
        n = m.ncyl(a[0], a[1], float(a[2]) - 0.02, float(a[2]) + 0.02)
        return n == 0, n
    if f == "cyllen":  # válec daného průměru a délky (šířka drážky)
        ls = [round(c["t1"] - c["t0"], 3) for c in m.cyls(a[0]) if c["inn"] == (a[1] == "in") and abs(c["d"] - float(a[2])) < 0.06]
        return any(abs(x - float(a[3])) <= float(a[4]) for x in ls), ls
    if f == "borespan":   # dvě rovnoběžné díry v dílu s danou roztečí
        c = [x for x in m.cyls(a[0]) if x["inn"]]
        ds = {round(math.dist(x["o"], y["o"]), 3) for x in c for y in c if math.dist(x["a"], y["a"]) < 1e-3}
        return any(abs(d - float(a[1])) <= float(a[2]) for d in ds), sorted(ds)[-4:]
    if f == "axisdist":
        x, y = m.main_axis(a[0]), m.main_axis(a[1])
        d = math.dist(x["o"], y["o"])
        return math.dist(x["a"], y["a"]) < 1e-3 and abs(d - float(a[2])) <= float(a[3]), round(d, 3)
    if f in ("std", "nostd"):
        rx, n = (a[0], 0) if f == "nostd" else (" ".join(a[:-1]), int(a[-1]))
        s = m.std(rx)
        return (not s, s[:4]) if f == "nostd" else (len(s) >= n, f"{len(s)}: {', '.join(s[:4])}")
    if f == "coaxial":
        y = m.main_axis(a[1])
        off = [round(math.dist(m.main_axis(n)["o"], y["o"]), 3) for n in m.std(a[0])]
        return bool(off) and max(off) < 0.02, off
    if f == "stddist":  # vzdálenost středů dvou normalizovaných dílů
        s = m.std(a[0])
        if len(s) != 2:
            return False, f"nalezeno {len(s)}"
        c = []
        for n in s:
            from OCP.Bnd import Bnd_Box
            from OCP.BRepBndLib import BRepBndLib
            b = Bnd_Box()
            for i in m.part(n):
                BRepBndLib.AddOptimal_s(i.shape, b, False, False)
            x = b.Get()
            c.append([(x[k] + x[k + 3]) / 2 for k in range(3)])
        d = math.dist(*c)
        return abs(d - float(a[1])) <= float(a[2]), round(d, 3)
    if f == "gap":     # nejmenší vzdálenost dvou dílů v mezích
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        d = min(BRepExtrema_DistShapeShape(x.shape, y.shape).Value() for x in m.part(a[0]) for y in m.part(a[1]))
        return float(a[2]) <= d <= float(a[3]), round(d, 3)
    if f == "collisions":
        c = _tool(m, "collide")
        if c.get("complete") is False:
            return False, "neúplný výpočet"
        c = c["collisions"]
        return len(c) <= int(a[0]), f"{len(c)}: " + "; ".join(f"{x['a']} × {x['b']}" for x in c[:3])
    if f == "floating":
        c = _tool(m, "attach").get("floating") or []
        return len(c) <= int(a[0]), f"{len(c)}: {str(c[:3])[:120]}"
    if f == "parts":
        n = len({i.owner for i in m.inst})
        return n >= int(a[0]), n
    if f == "freeform":   # podíl plochy, která není rovina ani válec
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.BRepGProp import BRepGProp
        from OCP.GeomAbs import GeomAbs_BezierSurface, GeomAbs_BSplineSurface
        from OCP.GProp import GProp_GProps
        from OCP.TopAbs import TopAbs_FACE
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
        tot = ff = 0
        for i in m.part(a[0]):
            e = TopExp_Explorer(i.shape, TopAbs_FACE)
            while e.More():
                s = TopoDS.Face_s(e.Current())
                e.Next()
                g = GProp_GProps()
                BRepGProp.SurfaceProperties_s(s, g)
                tot += g.Mass()
                ff += g.Mass() * (BRepAdaptor_Surface(s).GetType() in (GeomAbs_BSplineSurface, GeomAbs_BezierSurface))
        return ff / tot >= float(a[1]), round(ff / tot, 2)
    if f == "draft":   # svislé rovinné stěny (|úkos| < mez) smí tvořit nejvýš 5 % plochy bočních rovin
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.BRepGProp import BRepGProp
        from OCP.GeomAbs import GeomAbs_Plane
        from OCP.GProp import GProp_GProps
        from OCP.TopAbs import TopAbs_FACE
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
        side = bad = 0
        for i in m.part(a[0]):
            e = TopExp_Explorer(i.shape, TopAbs_FACE)
            while e.More():
                s = TopoDS.Face_s(e.Current())
                e.Next()
                q = BRepAdaptor_Surface(s)
                if q.GetType() != GeomAbs_Plane:
                    continue
                t = math.degrees(math.asin(min(1, abs(q.Plane().Axis().Direction().Z()))))
                if t < 45:
                    g = GProp_GProps()
                    BRepGProp.SurfaceProperties_s(s, g)
                    side += g.Mass()
                    bad += g.Mass() * (t < float(a[1]))
        return side > 0 and bad / side <= 0.05, f"{100 * bad / max(side, 1e-9):.0f} % bočních ploch bez úkosu"
    if f in ("answer", "answerin", "formula"):
        d = answers(m.folder)
        v = float(d[a[0]])
        if f == "answerin":
            return float(a[1]) <= v <= float(a[2]), v
        if f == "answer":
            return abs(v - float(a[1])) <= float(a[2]) + 1e-9, v
        want = eval(a[1], {"__builtins__": {}}, {k: float(x) for k, x in d.items() if isinstance(x, (int, float))})  # výraz ze zadání
        return abs(v / want - 1) * 100 <= float(a[2]), f"{v} (má být {want:.4g})"
    if f == "file":
        hit = [p for p in os.listdir(m.folder) if p.lower().endswith(a[0].lower())]
        return bool(hit), hit[:3]
    if f == "variants":
        n = {os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(m.folder, m.stem + "@*"))
             if p.endswith((".cad4ai", ".step", ".stp"))}
        return len(n) >= int(a[0]), sorted(n)
    raise ValueError(f"neznámá podmínka {f}")


def rebuild(m, text):
    """rebuild A=1,B=2 :: podmínka && podmínka - skript s jinými parametry, v dočasné složce."""
    import shutil
    import tempfile
    sets, conds = text[len("rebuild "):].split(" :: ")
    src = os.path.join(m.folder, m.stem + ".py")
    with open(src, encoding="utf-8-sig") as f:
        s = f.read()
    for kv in sets.split(","):
        k, v = kv.split("=")
        s, n = re.subn(rf"^({k}\s*(?::\s*\w+\s*)?=\s*)[-\d.]+", rf"\g<1>{v}", s, count=1, flags=re.M)
        if not n:
            return False, f"parametr {k} ve skriptu není"
    tmp = tempfile.mkdtemp()
    try:
        s = s.replace(m.folder, tmp).replace(m.folder.replace("\\", "/"), tmp.replace("\\", "/"))
        with open(os.path.join(tmp, m.stem + ".py"), "w", encoding="utf-8") as f:
            f.write(s)
        r = subprocess.run([sys.executable, "-B", m.stem + ".py"], cwd=tmp, capture_output=True, text=True, errors="replace", timeout=300)
        if r.returncode:
            return False, "skript spadl: " + (r.stderr.strip().splitlines() or ["?"])[-1][:120]
        m2, got = M(tmp, m.stem), []
        for c in conds.split(" && "):
            ok, v = one(m2, c)
            got.append(v)
            if not ok:
                return False, f"{c}: {v}"
        return True, got
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check(m, text):
    try:
        ok, v = rebuild(m, text) if text.startswith("rebuild ") else one(m, text)
    except Exception as e:  # noqa: BLE001 - chybějící díl nebo soubor je nesplněná podmínka, ne pád hodnocení
        ok, v = False, f"{type(e).__name__}: {str(e)[:140]}"
    return {"cond": text, "ok": bool(ok), "got": v}


def judged(folder, n):
    """Odpovědi člověka z hodnoceni.csv (otazka;1|0), jinak None."""
    try:
        with open(os.path.join(folder, "hodnoceni.csv"), encoding="utf-8-sig") as f:
            r = {int(x[0]): x[1].strip() for x in csv.reader(f, delimiter=";") if x and x[0].strip().isdigit()}
        return [None if r.get(i + 1, "") == "" else r[i + 1] in ("1", "ano", "a") for i in range(n)]
    except OSError:
        return [None] * n


def score(must, should, judge):
    """0..100: povinné 3 b., dobrá práce 1 b., člověk 2 b.; nesplněná povinná = nejvýš 49. Nezodpovězené se nepočítá."""
    w = [(3, x["ok"]) for x in must] + [(1, x["ok"]) for x in should] + [(2, x) for x in judge if x is not None]
    s = 100 * sum(a for a, ok in w if ok) / max(1, sum(a for a, _ in w))
    return round(min(s, 49) if any(not x["ok"] for x in must) else s)


def grade(tid, folder, followup=False):
    import tasks
    t = next(x for x in tasks.T if x["id"] == tid)
    m = M(os.path.abspath(folder), t["model"])
    src = dict(must=t["followup"]["must"], should=[], judge=[]) if followup else t
    must, should = [check(m, c) for c in src["must"]], [check(m, c) for c in src["should"]]
    j = judged(folder, len(src["judge"]))
    return {"id": tid, "area": t["area"], "must": must, "should": should, "judge": list(zip(src["judge"], j)),
            "passed": all(x["ok"] for x in must), "score": score(must, should, j), "judged": None not in j}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("task")
    ap.add_argument("folder")
    ap.add_argument("--followup", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = grade(a.task, a.folder, a.followup)
    if a.json:
        print(json.dumps(r, ensure_ascii=False))
        return
    for k, title in (("must", "povinné"), ("should", "dobrá práce")):
        for x in r[k]:
            print(f"{'OK  ' if x['ok'] else 'NE  '}{title}: {x['cond']}   -> {x['got']}")
    for q, v in r["judge"]:
        print(f"{'?   ' if v is None else 'OK  ' if v else 'NE  '}člověk: {q}")
    print(f"{r['id']}: {r['score']} bodů" + ("" if r["passed"] else " (nesplněná povinná podmínka)")
          + ("" if r["judged"] else ", bez odpovědí člověka"))


if __name__ == "__main__":
    main()
