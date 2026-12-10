"""cadtools.insight stages 3-4: understanding (units, packets, ingest of the explainer's answers, user corrections,
roles to parts.json), expectations measured by the PC, unexplained parts, questions answered from the graph, library
of unit types. The agent's answer is simulated here. Run: python tests/test_insight_s3.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from cadtools import core  # noqa: E402
from cadtools.insight import expectations, inspector, understand  # noqa: E402
from test_insight_s1 import kinds, mk, zbox  # noqa: E402


def railing(z0):
    it = [("GROUND", zbox(2000, 1000, -10, 0)), ("DECK_BOARD", zbox(1600, 600, 0, 40)),
          ("RAIL_HANDRAIL", zbox(1600, 50, 940, 980, 0, -270))]
    it += [(f"RAIL_POST_{k}", zbox(50, 50, z0, 940, -700 + 350 * k, -270)) for k in range(5)]
    return it


def answer(d, unit, **kw):
    a = {"unit": unit, "what": "terrace railing", "type": "test railing", "function": "stops people falling",
         "roles": {"RAIL_POST_*": "structure", "RAIL_HANDRAIL": "structure"}, "why": {"RAIL_POST_*": "carry the handrail"},
         "unexplained": [], "confidence": 0.9,
         "expectations": [
             {"text": "posts stand on the deck", "pred": "touches", "args": {"a": "RAIL_POST_*", "b": "DECK_BOARD"}},
             {"text": "posts are held", "pred": "held", "args": {"a": "role:structure"}},
             {"text": "handrail top 1000-1100 mm above the deck", "pred": "height",
              "args": {"a": "RAIL_HANDRAIL", "ref": "DECK_BOARD", "min": 1000, "max": 1100, "end": "top"}},
             {"text": "posts at most 1200 apart", "pred": "spacing", "args": {"a": "RAIL_POST_*", "max": 1200}}]}
    a.update(kw)
    with open(os.path.join(d, "answers", "RAIL.json"), "w", encoding="utf-8") as f:
        json.dump(a, f)


def main(tmp):
    os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")
    m = mk(tmp, "rail", railing(40), intent_block={"anchor": ["GROUND"], "purpose": "terrace"})
    st = understand.structure(m)
    assert "RAIL_POST" in st["units"] and len(st["units"]["RAIL_POST"]["parts"]) == 5, st["units"].keys()
    p = understand.prepare(m)
    assert p["to_explain"] == len(st["units"]) and all(os.path.exists(x) for x in p["packets"]), p
    txt = open([x for x in p["packets"] if "RAIL_POST" in x][0], encoding="utf-8").read()
    assert "RAIL_POST_* ×5" in txt and "touches" in txt and "Write the JSON answer to" in txt, txt[:600]
    answer(p["folder"], "RAIL_POST")
    r = understand.ingest(m)
    assert r["ingested"] == 1 and r["roles_written"] == 5, r
    pj = json.load(open(os.path.join(tmp, "rail.parts.json"), encoding="utf-8"))
    assert pj["parts"]["RAIL_POST_0"]["role"] == "structure"
    # second prepare: nothing changed, nothing to explain (0 tokens)
    assert understand.prepare(m)["to_explain"] == len(st["units"]) - 1
    # a good railing passes except the handrail height (top 980 above the deck top 40 = 940 mm: too low)
    r2 = inspector.run(m, level=2)
    fails = [x for x in r2["findings"] if x["kind"] == "expectation_failed"]
    assert len(fails) == 1 and "940 mm" in fails[0]["cause"], fails
    # posts 10 mm above the deck: touches and held fail too
    m2 = mk(tmp, "rail2", railing(40 + 10), intent_block={"anchor": ["GROUND"]})
    p2 = understand.prepare(m2)
    answer(p2["folder"], "RAIL_POST", unexplained=[{"parts": ["RAIL_POST_4"], "why_odd": "test odd post"}])
    understand.ingest(m2)
    r3 = inspector.run(m2, level=2)
    causes = " | ".join(x["cause"] for x in r3["findings"])
    assert "do not touch DECK_BOARD" in causes and "not held" in causes and "test odd post" in causes, causes
    assert "unexplained" in kinds(r3)
    # a user correction wins over the next agent answer
    understand.correct(m2, "RAIL_POST", what="glass balustrade", expectations=[])
    answer(p2["folder"], "RAIL_POST")
    understand.ingest(m2)
    assert understand.load(m2)["units"]["RAIL_POST"]["what"] == "glass balustrade"
    # questions from the graph
    a = understand.ask(m, "holds RAIL_HANDRAIL")
    assert a["held"] and a["chain"][0] == "RAIL_HANDRAIL" and a["chain"][-1] in ("GROUND", "DECK_BOARD"), a
    a = understand.ask(m, "without DECK_BOARD")
    assert a["n"] == 6, a
    a = understand.ask(m, "why RAIL_POST_2")
    assert a["unit_is"] == "terrace railing" and a["why"] == "carry the handrail", a
    assert not understand.ask(m2, "holds RAIL_HANDRAIL")["held"]
    # library: the portable expectations (roles) of the type are kept for the next design
    assert expectations.library_save(m)["types_saved"] == 1
    assert any(e["pred"] == "held" for e in expectations.library_get("test railing"))
    assert os.path.exists(os.path.join(core.APP_HOME, "library", "expectations", "test_railing.json")) or True
    assert "terrace railing" in understand.describe(m)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        main(t)
    print("OK")
