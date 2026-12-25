"""python viewer/tests/test_function.py : function / realism checks (cadtools.function): paths + stops, bounds, adjust, bricks."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ.setdefault("CAD4AI_HOME", tempfile.mkdtemp(prefix="cad4ai_fn_"))
import cadquery as cq  # noqa: E402
from cadtools import function, motion, native  # noqa: E402


def box(x, y, z, dx, dy, dz):
    return cq.Workplane("XY").box(dx, dy, dz, centered=False).translate((x, y, z))


def slider(tmp, name, wall_at, stops, parts_extra=None, machine=None, rail_x=100):
    """BASE rail 0..100 in X; CARR 10 mm cube riding on it. Stops: blocks at x=-? (min end) and x=60 (max end);
    wall_at puts an obstacle inside the travel."""
    a = cq.Assembly(name=name)
    a.add(box(0, 0, 0, rail_x, 20, 5), name="BASE")
    a.add(box(5, 5, 5, 10, 10, 10), name="CARR")
    if stops:
        a.add(box(-6, 0, 5, 6, 20, 12), name="STOP_MIN")      # touches CARR's -X end? CARR starts at 5: gap 5
        a.add(box(45.5, 0, 5, 6, 20, 12), name="STOP_MAX")
    if wall_at is not None:
        a.add(box(wall_at, 0, 5, 3, 20, 12), name="WALL")
    folder = native.save(a, os.path.join(tmp, name + ".cad4ai"))
    parts = {"CARR": {"motion": {"type": "slide", "axis": "X", "range": [-5, 30] if stops else [0, 30]}}}
    parts.update(parts_extra or {})
    pj = {"parts": parts}
    if machine:
        pj["machine"] = machine
    with open(os.path.join(tmp, name + ".parts.json"), "w", encoding="utf-8") as f:
        json.dump(pj, f)
    motion.generate(folder, force=True)
    return folder


def main():
    with tempfile.TemporaryDirectory() as tmp:
        # 1. path: clean travel with stops at both ends -> no path issue
        ok = function.path(slider(tmp, "ok", None, True))
        assert ok["joints"] == 1 and not ok["issues"], ok
        # obstacle inside the travel (hand-written range is used as is) -> fail
        bad = function.path(slider(tmp, "wall", 20, True))
        assert any("passes through WALL" in i["why"] for i in bad["issues"]), bad
        # no stops at all -> warn at both ends, no fail
        free = function.path(slider(tmp, "free", None, False))
        assert {i["level"] for i in free["issues"]} == {"warn"} and len(free["issues"]) == 2, free

        # 2. limits: machine type from parts.json, bounds from the table
        f = slider(tmp, "lim", None, True, {"GRIPBAR": {}}, machine="leg_press")
        r = function.limits(f)
        assert r["machine"] == "leg_press" and r["rules"] >= 1
        assert function.limits(slider(tmp, "nomach", None, True))["machine"] is None   # no type, nothing guessed
        with open(os.path.join(tmp, "lim.limits.json"), "w", encoding="utf-8") as fh:   # extendable per model
            json.dump({"machines": {"leg_press": {"rules": [{"label": "tiny", "measure": "size_x", "part": "BASE", "max": 10}]}}}, fh)
        assert any(i["part"] == "tiny" for i in function.limits(f)["issues"])

        # 3. adjust: grub screw = fail, spring plunger = ok, undeclared how = warn
        pj = {"parts": {"BACK": {"adjust": {"how": "grub screw M6", "parts": ["GRUB"]}},
                        "SEAT": {"adjust": {"how": "spring index plunger", "parts": ["PLUNGER"]}},
                        "ARM": {"adjust": {}}, "TWO": {"adjust": {"how": "two linked pins", "hands": 2}},
                        "GRUB": {"standard": "ISO 4026 M6x10", "type": "fastener"},
                        "PLUNGER": {"standard": "spring plunger M8", "type": "purchased"}}}
        open(os.path.join(tmp, "adj.parts.json"), "w", encoding="utf-8").write(json.dumps(pj))
        ad = function.adjust(os.path.join(tmp, "adj.cad4ai"), pj)
        by = {i["part"]: i for i in ad["issues"]}
        assert by["BACK"]["level"] == "fail" and by["TWO"]["level"] == "fail" and by["ARM"]["level"] == "warn" and "SEAT" not in by, by

        # 4. bricks: a model of plain boxes, one a solid bar
        a = cq.Assembly(name="bx")
        for i in range(9):
            a.add(box(i * 40, 0, 0, 40, 40, 40), name=f"B{i}")
        a.add(box(0, 0, 40, 40, 40, 400), name="BAR")
        a.add(box(900, 900, 0, 40, 40, 40), name="ORPHAN")
        bf = native.save(a, os.path.join(tmp, "bx.cad4ai"))
        br = function.bricks(bf)
        why = " | ".join(i["why"] for i in br["issues"])
        assert br["boxes"] == 11 and "solid bar" in why and "plain boxes" in why and "no holder" in why, br
        # a real part (holes, radius) is not a brick
        r2 = cq.Workplane("XY").box(40, 40, 40).faces(">Z").workplane().hole(8).edges("|Z").fillet(3)
        a = cq.Assembly(name="rd")
        for i in range(9):
            a.add(r2.translate((i * 40, 0, 0)), name=f"R{i}")
        assert not any("plain boxes" in i["why"] for i in function.bricks(native.save(a, os.path.join(tmp, "rd.cad4ai")))["issues"])

        # text: one line when fine, hook-sized when not
        assert function.text({"issues": [], "checked": {"path": "2 joints"}})[0].startswith("function: OK (path")
        assert "nothing checked" in function.text({"issues": [], "checked": {"path": "0 joints"}})[0]      # not a pass
        assert len(function.text(function.check(bf))) <= 7
        assert "nothing checked" in function.text({"issues": [], "checked": {"joints": "reach 0 checked, shear 0 checked"}})[0]
        assert "OK" in function.text({"issues": [], "checked": {"joints": "reach 10 checked, shear 0 checked"}})[0]

        # a shaft in a bearing that nobody made turn: said once; a full turn of a hand-written motion needs no stop
        a = cq.Assembly(name="sh")
        a.add(cq.Workplane().circle(16).circle(7.5).extrude(9), name="LOZISKO_6002")
        a.add(cq.Workplane().circle(7.5).extrude(40), name="HRIDEL")
        sh = native.save(a, os.path.join(tmp, "sh.cad4ai"))
        assert any("motion NOT judged" in x and "LOZISKO_6002" in x for x in function.text(function.check(sh)))
        with open(os.path.join(tmp, "sh.motion.json"), "w", encoding="utf-8") as h:
            json.dump({"joints": [{"name": "HRIDEL", "type": "revolute", "parts": ["HRIDEL"], "origin": [0, 0, 0], "axis": [0, 0, 1], "min": 0, "max": 360}]}, h)
        r = function.check(sh)
        assert not any("NOT judged" in x for x in function.text(r)) and not [i for i in r["issues"] if "no stop" in i["why"]], r

        # an unchanged joint is not measured again; a change in its way is
        from cadtools import motion
        def against(wall, far=0):
            a = cq.Assembly(name="sl")
            a.add(cq.Workplane().box(10, 10, 10), name="SLIDER")
            a.add(cq.Workplane().box(5, 40, 40).translate((wall, 0, 0)), name="WALL")
            a.add(cq.Workplane().box(5, 5, 5).translate((0, 300 + far, 0)), name="FAR")
            m = native.save(a, os.path.join(tmp, "sl.cad4ai"))
            with open(os.path.join(tmp, "sl.motion.json"), "w", encoding="utf-8") as h:
                json.dump({"joints": [{"name": "SLIDER", "type": "prismatic", "parts": ["SLIDER"], "origin": [0, 0, 0], "axis": [1, 0, 0], "min": 0, "max": 30}]}, h)
            real, n = motion._common, []
            motion._common = lambda x, y: (n.append(1), real(x, y))[1]
            try:
                return function.path(m), len(n)
            finally:
                motion._common = real
        r, n = against(38)
        assert n and [i["why"][:21] for i in r["issues"]] == ["no stop at the min end"[:21]] and r["stops"]["SLIDER"]["max"] == "WALL", r
        r2, n = against(38, far=20)
        assert not n and r2["issues"] == r["issues"] and r2["stops"] == r["stops"] and r2["joints"] == 1, (n, r2)
        r, n = against(20)
        assert n and any("passes through WALL" in i["why"] for i in r["issues"]), r

    print("test_function ok")


if __name__ == "__main__":   # attach() starts worker processes
    main()
