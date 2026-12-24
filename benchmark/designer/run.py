"""Běhy zkoušky:
  python run.py prepare KOREN --arm plugin-3.24 [--only A1 B1 | --quick] [--runs 3]   složky se zadáním pro zkoušeného Clauda
  python run.py grade KOREN                                                           změří všechny výsledky -> vysledek.json
  python run.py judge KOREN [--seed 1]                                                obrázky pod kódy pro slepé hodnocení -> posudek/
  python run.py collect KOREN                                                         vyplněný posudek zpět k výsledkům
  python run.py report KOREN                                                          tabulka oblast x verze -> report.md
Verze "bez-..." má v každé složce CAD4Ai vypnutý. KOREN leží mimo repozitář. Složka běhu: KOREN/<verze>/<zadání>/<číslo>/."""
import argparse
import csv
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tasks  # noqa: E402

BY = {t["id"]: t for t in tasks.T}
CLI = os.path.join(os.path.dirname(os.path.dirname(HERE)), "viewer", "cad4ai.py")


def runs(root):
    for arm in sorted(os.listdir(root)):
        for t in tasks.T:
            d = os.path.join(root, arm, t["id"])
            for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                if os.path.isfile(os.path.join(d, n, "ZADANI.md")):
                    yield arm, t["id"], n, os.path.join(d, n)


def prepare(a):
    root = os.path.abspath(a.root)
    repo = os.path.dirname(os.path.dirname(HERE))
    if os.path.normcase(root + os.sep).startswith(os.path.normcase(repo + os.sep)):   # CAD4Ai-zkouska není v CAD4Ai
        sys.exit("KOREN musí ležet mimo repozitář pluginu: zkoušený nesmí vidět kritéria")
    sel = [t for t in tasks.T if (not a.only or t["id"] in a.only) and (not a.quick or t["quick"])]
    for t in sel:
        for n in range(1, a.runs + 1):
            d = os.path.join(root, a.arm, t["id"], str(n))
            if os.path.exists(d):
                continue   # hotový běh se nepřepisuje
            os.makedirs(d)
            with open(os.path.join(d, "ZADANI.md"), "w", encoding="utf-8") as f:
                s = t["brief"] + (tasks.TAIL_CHECK if t["id"] == "J2" else tasks.TAIL.format(model=t["model"])) + "\n"
                # bez pluginu ani zmínka o jeho formátu: navedla by k jeho nástrojům na disku
                f.write(s.replace(f"`{t['model']}.cad4ai` nebo ", "") if a.arm.startswith("bez-") else s)
            if a.arm.startswith("bez-"):   # nastavení složky má přednost před nastavením uživatele
                os.makedirs(os.path.join(d, ".claude"))
                with open(os.path.join(d, ".claude", "settings.json"), "w", encoding="utf-8") as f:
                    json.dump({"enabledPlugins": {"CAD4Ai@CAD4Ai": False}}, f)
            for x in t["inputs"]:
                import inputs
                inputs.make(x, d)
    print(f"{len(sel)} zadání x {a.runs} -> {os.path.join(root, a.arm)}. V každé složce nový chat: \"Splň zadání v ZADANI.md\".")


def _grade(r):
    p = subprocess.run([sys.executable, "-B", os.path.join(HERE, "grade.py"), r[1], r[3], "--json"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        g = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return r, None, p.stderr[-300:]
    with open(os.path.join(r[3], "vysledek.json"), "w", encoding="utf-8") as f:
        json.dump(g, f, ensure_ascii=False, indent=1)
    return r, g, ""


def grade(a):
    with ThreadPoolExecutor(3) as ex:
        for r, g, err in ex.map(_grade, list(runs(a.root))):
            print(*r[:3], "CHYBA HODNOCENÍ " + err if g is None else f"{g['score']} b." + ("" if g["passed"] else " - "
                  + "; ".join(x["cond"] for x in g["must"] if not x["ok"])[:160]))


def judge(a):
    """Kód místo názvu verze; klíč zůstane v KOREN/klic.json, hodnotitel ho neotvírá."""
    out = os.path.join(a.root, "posudek")
    if os.path.exists(out):
        sys.exit(f"{out} už existuje: rozdělaný posudek se nepřepisuje")
    os.makedirs(out)
    todo = [r for r in runs(a.root) if BY[r[1]]["judge"]]
    random.Random(a.seed).shuffle(todo)
    key, rows = {}, []
    for k, (arm, tid, n, d) in enumerate(sorted(todo, key=lambda r: tasks.T.index(BY[r[1]])), 1):   # úlohy spolu, verze náhodně
        code = f"{tid}-{k:03d}"
        key[code] = d
        m = next((os.path.join(d, BY[tid]["model"] + e) for e in (".cad4ai", ".step") if os.path.exists(os.path.join(d, BY[tid]["model"] + e))), None)
        if m:
            p = subprocess.run([sys.executable, "-B", CLI, "views", m], capture_output=True, text=True, encoding="utf-8", errors="replace")
            try:
                j = json.loads(p.stdout.strip().splitlines()[-1])
                shutil.copy(j["image"], os.path.join(out, code + ".png"))
            except (ValueError, IndexError, OSError, KeyError):
                pass
        for f in os.listdir(d):
            if f.lower().startswith("nahled") or f == "zavady.md":
                shutil.copy(os.path.join(d, f), os.path.join(out, f"{code}_{f}"))
        rows += [[code, i, q, ""] for i, q in enumerate(BY[tid]["judge"], 1)]
    with open(os.path.join(a.root, "klic.json"), "w", encoding="utf-8") as f:
        json.dump(key, f, indent=1)
    with open(os.path.join(out, "posudek.csv"), "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows([["kód", "č.", "otázka", "1 = ano, 0 = ne"]] + rows)
    print(f"{len(key)} návrhů, {len(rows)} otázek -> {out}")


def collect(a):
    with open(os.path.join(a.root, "klic.json"), encoding="utf-8") as f:
        key = json.load(f)
    by = {}
    with open(os.path.join(a.root, "posudek", "posudek.csv"), encoding="utf-8-sig") as f:
        for r in list(csv.reader(f, delimiter=";"))[1:]:
            by.setdefault(r[0], []).append([r[1], r[3]])
    for code, rows in by.items():
        with open(os.path.join(key[code], "hodnoceni.csv"), "w", encoding="utf-8", newline="") as f:
            csv.writer(f, delimiter=";").writerows(rows)
    print(f"{len(by)} posudků uloženo; teď znovu: python run.py grade")


def report(a):
    res = {}
    for arm, tid, _, d in runs(a.root):
        try:
            with open(os.path.join(d, "vysledek.json"), encoding="utf-8") as f:
                res.setdefault((arm, tid), []).append(json.load(f))
        except OSError:
            pass
    arms = sorted({k[0] for k in res})
    # jen úlohy, které mají výsledek ve všech verzích: jinak by se srovnávaly různé sady
    common = [t for t in tasks.T if arms and all((x, t["id"]) in res for x in arms)]
    mean = lambda arm, ts: statistics.mean(statistics.mean(g["score"] for g in res[arm, t["id"]]) for t in ts)  # noqa: E731
    L = ["# Zkouška konstruktéra", "", f"Společných úloh: {len(common)} z {len(tasks.T)}. Body 0 až 100, v závorce splněné povinné podmínky.", "",
         "| Oblast | " + " | ".join(arms) + " |", "|---" * (len(arms) + 1) + "|"]
    ok = lambda arm, ts: (sum(g["passed"] for t in ts for g in res[arm, t["id"]]), sum(len(res[arm, t["id"]]) for t in ts))  # noqa: E731
    cell = lambda arm, ts: f"{mean(arm, ts):.0f} ({ok(arm, ts)[0]}/{ok(arm, ts)[1]})"  # noqa: E731
    for area in dict.fromkeys(t["area"] for t in common):
        ts = [t for t in common if t["area"] == area]
        L.append(f"| {area} | " + " | ".join(cell(x, ts) for x in arms) + " |")
    if common:
        L.append("| **Celkem** | " + " | ".join(f"**{cell(x, common)}**" for x in arms) + " |")
    L += ["", "| Úloha | " + " | ".join(arms) + " |", "|---" * (len(arms) + 1) + "|"]
    for t in common:
        L.append(f"| {t['id']} {t['title']} | " + " | ".join(", ".join(str(g["score"]) for g in res[x, t["id"]]) for x in arms) + " |")
    if any(not g["judged"] for v in res.values() for g in v):
        L += ["", "Část otázek pro člověka není zodpovězená; body jsou zatím jen z měření."]
    if any(len(v) < 3 for v in res.values()):
        L += ["", "Méně než 3 běhy na úlohu: rozdíl do 10 bodů může být náhoda."]
    p = os.path.join(a.root, "report.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["prepare", "grade", "judge", "collect", "report"])
    ap.add_argument("root")
    ap.add_argument("--arm", default="verze")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    globals()[a.cmd](a)
