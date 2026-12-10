"""The review loop's bookkeeping (skill cad-review, docs/senior/README.md): rounds, verified claims, stop rule.

round_(step)          one round: inspection (level 2, crops) + the verifier's confirmed claims of this round;
                      records it in <model>.insight/rounds.json and says continue / done / handover
                      done     = two rounds in a row without a verified fault (severity >= 2)
                      handover = MAX_ROUNDS reached: the rest goes to the person with its reasons
map_cells(step, claims)  the visual critic's claims (image + grid cell) -> the parts seen in that cell
Claims of agents live in <model>.insight/claims/*.json; the verifier's verdicts ("confirmed" / "refuted" /
"unverifiable") decide which of them count. Refuted ones are dropped, unverifiable ones go to the person.
"""
import glob
import json
import os
import time
from collections import Counter

from .. import core
from . import inspector

MAX_ROUNDS = 6


def _dir(step):
    return core.side_base(step) + ".insight"


def map_cells(step, claims):
    try:
        with open(os.path.join(_dir(step), "scan", "scan.json"), encoding="utf-8") as fh:
            scan = json.load(fh)
    except (OSError, ValueError):
        scan = {"images": []}
    by = {os.path.basename(i["file"]): i for i in scan.get("images", [])}
    for c in claims:
        im = by.get(os.path.basename(str(c.get("image", ""))))
        if im and c.get("cell"):
            c["parts"] = im["cells"].get(c["cell"].upper(), [])
    return claims


def _claims(step):
    out = []
    for p in sorted(glob.glob(os.path.join(_dir(step), "claims", "*.json"))):
        try:
            with open(p, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        for c in data if isinstance(data, list) else data.get("claims", []):
            c["source"] = os.path.basename(p)
            out.append(c)
    return out


def _model_fp(step):
    try:
        return core.file_key(step)
    except Exception:  # noqa: BLE001
        return str(time.time())


def round_(step, level=2, images=True):
    res = inspector.inspect_model(step, level)
    if images:
        try:
            from . import render
            render.finding_crops(step, res, os.path.join(_dir(step), "crops"))
            inspector.report(step, res)
        except Exception as e:  # noqa: BLE001 - no VTK: pictures are optional
            res["images_error"] = f"{type(e).__name__}: {e}"
    claims = _claims(step)
    confirmed = [c for c in claims if c.get("verdict") == "confirmed"]
    unverif = [c for c in claims if c.get("verdict") == "unverifiable"]
    faults = [x for x in res["findings"] if x["severity"] >= 2]
    n_faults = len(faults) + len(confirmed)
    os.makedirs(_dir(step), exist_ok=True)
    rp = os.path.join(_dir(step), "rounds.json")
    try:
        with open(rp, encoding="utf-8") as fh:
            rounds = json.load(fh)
    except (OSError, ValueError):
        rounds = []
    rounds.append({"n": len(rounds) + 1, "time": time.strftime("%Y-%m-%d %H:%M"), "model": _model_fp(step),
                   "faults": n_faults, "kinds": dict(Counter(x["kind"] for x in faults)), "claims_confirmed": len(confirmed),
                   "claims_unverifiable": len(unverif)})
    with open(rp, "w", encoding="utf-8") as fh:
        json.dump(rounds, fh, ensure_ascii=False, indent=1)
    clean = [r["faults"] == 0 for r in rounds]
    if len(clean) >= 2 and clean[-1] and clean[-2]:
        state = "done"
    elif len(rounds) >= MAX_ROUNDS:
        state = "handover"
    else:
        state = "continue"
    return {"ok": True, "round": len(rounds), "state": state, "faults": n_faults, "report": res["report"],
            "top": [{k: x.get(k) for k in ("id", "kind", "cause", "fix", "origin", "image")} for x in faults[:8]],
            "confirmed_claims": [c.get("claim") for c in confirmed][:8],
            "for_the_person": [c.get("claim") for c in unverif][:8]}


def reset(step):
    p = os.path.join(_dir(step), "rounds.json")
    if os.path.exists(p):
        os.remove(p)
    return {"ok": True}
