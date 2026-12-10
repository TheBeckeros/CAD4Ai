"""cadtools.insight stage 7: the review loop's bookkeeping - rounds, verified claims count, stop rule (two clean rounds
in a row = done, MAX_ROUNDS = handover), critic cells mapped to parts. Run: python tests/test_insight_s7.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from cadtools.insight import review  # noqa: E402
from test_insight_s1 import mk, zbox  # noqa: E402


def main(tmp):
    os.environ["CAD4AI_HOME"] = os.path.join(tmp, "home")
    G = [("GROUND", zbox(400, 400, -10, 0))]
    m = mk(tmp, "loop", G + [("BOX", zbox(50, 50, 5, 55))])          # floats 5 mm above the ground
    r = review.round_(m, level=1, images=False)
    assert r["state"] == "continue" and r["faults"] >= 1, r
    m = mk(tmp, "loop", G + [("BOX", zbox(50, 50, 0, 50))])          # the author fixed it
    r = review.round_(m, level=1, images=False)
    assert r["state"] == "continue" and r["faults"] == 0, r          # one clean round is not enough
    # a confirmed claim of an agent counts as a fault, a refuted one does not
    cd = os.path.join(tmp, "loop.insight", "claims")
    os.makedirs(cd, exist_ok=True)
    with open(os.path.join(cd, "devil_1.json"), "w", encoding="utf-8") as f:
        json.dump([{"claim": "the box tips over", "verdict": "refuted"},
                   {"claim": "the box has no handle", "verdict": "unverifiable"}], f)
    r = review.round_(m, level=1, images=False)
    assert r["state"] == "done" and r["for_the_person"] == ["the box has no handle"], r
    with open(os.path.join(cd, "critic_1.json"), "w", encoding="utf-8") as f:
        json.dump([{"claim": "box floats", "verdict": "confirmed"}], f)
    r = review.round_(m, level=1, images=False)
    assert r["state"] == "continue" and r["faults"] == 1, r
    for _ in range(3):
        r = review.round_(m, level=1, images=False)
    assert r["state"] == "handover", r
    assert review.reset(m)["ok"] and review.round_(m, level=1, images=False)["round"] == 1
    # critic cells -> parts
    sd = os.path.join(tmp, "loop.insight", "scan")
    os.makedirs(sd, exist_ok=True)
    with open(os.path.join(sd, "scan.json"), "w", encoding="utf-8") as f:
        json.dump({"images": [{"file": os.path.join(sd, "000_gestalt.png"), "cells": {"C4": ["BOX", "GROUND"]}}]}, f)
    c = review.map_cells(m, [{"image": "000_gestalt.png", "cell": "c4", "claim": "x"}])
    assert c[0]["parts"] == ["BOX", "GROUND"], c


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        main(t)
    print("OK")
