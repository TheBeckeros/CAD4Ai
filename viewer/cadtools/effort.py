"""How hard a mechanism is to move, and what it does when it is let go: `cad4ai effort M`.

Every joint that is moved from outside goes over its range with all that follows it (linkages, cranks, gears, belts, riders). The energy in the raised
weights and in the springs (cadtools.spring) at each place says the force: what has to be pushed, where it falls by itself, where it stays, what the
hand feels at the handle, what a motor needs. With a <model>.loads.json also what each load on a moving part asks for: the gain of a clamp or a jack.
Without friction (a plain hinge or slide adds 5 to 30 %) and without speed: a fast motion needs more."""
import json
import math
import re

import numpy as np

from . import core

G = 9.81
HANDLE = re.compile(r"handle|grip|knob|lever|madlo|rukoje|klik[ay]|p[aá]k[ay]|dr[zž]adlo|pedal|button|tla[cč][ií]t", re.I)
HAND = 100.0            # [N] what most people pull with one arm without thinking about it


def _springs(info):
    return {n: d["spring"] for n, d in info.items() if isinstance((d or {}).get("spring"), dict) and len(d["spring"].get("ends") or []) == 2}


def _energy(s, A, B, turn):
    """[Nmm] in a spring whose ends have moved by the 4x4 A and B; turn = the last angle (a torsion spring may go on past half a turn)."""
    a, b = np.array([*s["at"], 1.0]), np.array([*s["to"], 1.0])
    if s["kind"] == "torsion":
        z = (b - a)[:3] / np.linalg.norm((b - a)[:3])
        x = np.array(s["x"], float)
        q = (np.linalg.inv(A) @ B)[:3, :3] @ x
        t = math.degrees(math.atan2(q @ np.cross(z, x), q @ x))
        t += 360 * round((turn - t) / 360)
        w = s["M1"] / s["R"] + t                               # [deg] it is wound
        return .5 * s["R"] * w * w * math.pi / 180 if w > 0 else 0.0, t
    L = float(np.linalg.norm((B @ b - A @ a)[:3]))
    if s["kind"] in ("compression", "gas"):
        x = max(0.0, s["L0"] - L)
        return s.get("F0", 0.0) * x + .5 * s["R"] * x * x, turn
    x = max(0.0, L - s["L0"])
    return s["F0"] * x + .5 * s["R"] * x * x, turn


def _places(joints, driver, v, home):
    """{joint: 4x4} of all that moves when the driver stands at v, a crank's rod and slider too."""
    from . import hazard
    from .linkage import poses
    T = poses(joints, driver, v)
    for j in joints:
        d = j.get("drive") or {}
        if d.get("crank") and d.get("joint") == driver:
            r = hazard._crank(d["crank"], v - home)
            if r is not None:
                T[j["name"]] = r[0 if d.get("out") == "slider" else 1]
    return T


def check(step, steps=73):
    """{"joints": [{joint, type, unit, rows: [[value, force]], push: the most it takes, alone: [[from, to, "min"|"max"|"stays"]], hand, loads}]}"""
    from . import loads, motion

    def go():
        try:
            with open(motion.motion_file(step), encoding="utf-8") as f:
                joints = json.load(f).get("joints") or []
        except (OSError, ValueError):
            return {"ok": True, "joints": []}
        info, of = core.parts_info(step), {}
        for j in joints:
            for p in j.get("parts") or []:
                of[str(p).split("#")[0]] = j["name"]
        mass, where, unknown = {}, {}, set()
        for i in core.load(step):
            vol, _, com = core.props(i.shape)
            rho, known = core.density_info({**(i.info or {}), **core._info_for(info, i.owner)}.get("material"))
            if not known:
                unknown.add(i.owner)
            kg = vol * rho / 1e6
            m0, c0 = mass.get(i.owner, 0.0), where.get(i.owner, np.zeros(3))
            mass[i.owner] = m0 + kg
            where[i.owner] = (c0 * m0 + np.array(com) * kg) / max(m0 + kg, 1e-12)
        springs, out = _springs(info), []
        names = sorted(mass)
        ends = {n: [e if e in mass else next((o for o in names if o.startswith(e)), None) for e in s["ends"]] for n, s in springs.items()}
        try:
            spec = loads.read(step) or {"loads": []}
        except ValueError:
            spec = {"loads": []}
        for j in joints:
            if j.get("drive") or j.get("type") not in ("prismatic", "revolute") or j.get("min") is None or j.get("max") is None or j["max"] - j["min"] < 1e-6:
                continue
            home, rad = float(j.get("home") or 0), math.pi / 180 if j["type"] == "revolute" else 1.0
            grid = np.linspace(float(j["min"]), float(j["max"]), steps)
            order = sorted(range(steps), key=lambda k: abs(grid[k] - home))       # out from home, so that a torsion spring's turns are followed
            E, turn, at = np.zeros(steps), {}, {}
            moved = {n for n in names if of.get(n)}
            first = _places(joints, j["name"], home, home)
            moved = {n for n in moved if of[n] in first}
            if not moved:
                continue
            P = np.zeros((steps, len(moved), 3))
            ms = sorted(moved)
            for k in order:
                T = _places(joints, j["name"], float(grid[k]), home)
                side = grid[k] >= home
                for q, n in enumerate(ms):
                    M = T.get(of[n], np.eye(4))
                    P[k, q] = M[:3, :3] @ where[n] + M[:3, 3]
                    E[k] += mass[n] * G * P[k, q, 2]
                for n, s in springs.items():
                    if None in ends[n]:
                        continue
                    A, B = (T.get(of.get(e), np.eye(4)) for e in ends[n])
                    e, turn[(n, side)] = _energy(s, A, B, turn.get((n, side), 0.0))
                    E[k] += e
                at[k] = T
            f = np.gradient(E, grid * rad)                      # N, or Nmm per radian = Nmm
            kg = sum(mass[n] for n in ms)
            used = [n for n in springs if None not in ends[n] and {of.get(e) for e in ends[n]} & set(first)]
            most = float(np.abs(f).max())
            small = max(.03 * most, .02 * G * kg * (1 if rad == 1 else max(1.0, float(np.ptp(P.reshape(-1, 3), axis=0).max()))) * .05)
            alone = []
            for k in range(steps):
                w = "stays" if abs(f[k]) <= small else "min" if f[k] > 0 else "max"
                if alone and alone[-1][2] == w:
                    alone[-1][1] = float(grid[k])
                else:
                    alone.append([float(grid[k]), float(grid[k]), w])
            up, down = int(f.argmax()), int(f.argmin())
            row = {"joint": j["name"], "type": j["type"], "unit": "Nm" if rad != 1 else "N", "kg": round(kg, 3), "springs": used,
                   "plus": [round(float(f[up]) / (1000 if rad != 1 else 1), 3), round(float(grid[up]), 1)], "minus": [round(-float(f[down]) / (1000 if rad != 1 else 1), 3), round(float(grid[down]), 1)],
                   "rows": [[round(float(v), 2), round(float(x) / (1000 if rad != 1 else 1), 4)] for v, x in zip(grid[::4], f[::4])],
                   "alone": [[round(a, 1), round(b, 1), w] for a, b, w in alone], "assumed": sorted(unknown & set(ms))[:6]}
            hold = next((n for n in ms if HANDLE.search(n) and of[n] == j["name"]), None) or next((n for n in ms if HANDLE.search(n)), None)
            if hold:                                            # the same at the hand: the way the handle goes for each step of the joint
                q = ms.index(hold)
                go_ = np.linalg.norm(np.gradient(P[:, q], grid * rad, axis=0), axis=1)
                F = np.abs(f) / np.maximum(go_, 1e-6)
                k = int(np.where(go_ > .05 * go_.max(), F, 0).argmax())
                row["hand"] = {"part": hold, "N": round(float(F[k]), 1), "at": round(float(grid[k]), 1)}
                far = np.where(go_ > .05 * go_.max(), go_, np.inf)
            row["loads"] = []
            for x in spec["loads"]:                             # what one listed load on a moving part asks of the drive
                import fnmatch
                hit = [n for n in fnmatch.filter(ms, x["on"])]
                N = np.array(x.get("N") or [0, 0, -G * float(x.get("kg") or 0)], float)
                if not hit or not N.any() or "drop_m" in x:
                    continue
                p = np.array(x["at"], float) if isinstance(x.get("at"), (list, tuple)) else where[hit[0]]
                way = np.gradient(np.array([at[k][of[hit[0]]][:3, :3] @ p + at[k][of[hit[0]]][:3, 3] for k in range(steps)]), grid * rad, axis=0)
                w = -(way @ N)
                k = int(np.abs(w).argmax())
                if abs(w[k]) < (1 if rad == 1 else 100) * .02 * float(np.linalg.norm(N)):      # it only turns under the load, or slides across it
                    continue
                row["loads"].append({"name": x["name"], "needs": round(float(w[k]) / (1000 if rad != 1 else 1), 3), "at": round(float(grid[k]), 1),
                                     "home": round(float(np.interp(home, grid, w)) / (1000 if rad != 1 else 1), 3),
                                     **({"hand_N": round(float((np.abs(w) / far).max()), 1), "hand_home_N": round(float(np.interp(home, grid, np.abs(w) / far)), 1)} if hold else {})})
            out.append(row)
        return {"ok": True, "joints": out}
    stamp = "|".join(str(core.side_stamp(step, e)) for e in (".motion.json", ".parts.json", ".loads.json"))
    return core.cached(step, "effort", f"{steps}|{stamp}", go)


def after(step):
    """After an export: only what springs move, they are there for exactly this."""
    r = check(step)
    return [x for x in text({"joints": [j for j in r["joints"] if j["springs"]]}) if "without friction" not in x][:3]


def _say(a, j):
    lo, hi, w = a
    u = " deg" if j["type"] == "revolute" else " mm"
    where = f"at {lo:g}{u}" if lo == hi else f"from {lo:g} to {hi:g}{u}"
    return f"{where} it stays" if w == "stays" else f"{where} it goes to its {w}"


def text(r):
    L = []
    for j in r["joints"]:
        u, x = j["unit"], "deg" if j["type"] == "revolute" else "mm"
        most = max((j["plus"], "+"), (j["minus"], "-"), key=lambda q: q[0][0])
        s = f"effort: {j['joint']} ({j['kg']:g} kg moves{', with ' + ', '.join(j['springs']) if j['springs'] else ''}): "
        if most[0][0] < 1e-3 and not any(abs(q["needs"]) > 1e-3 for q in j["loads"]):
            continue                                            # nothing to lift, only friction
        s += f"at most {most[0][0]:.3g} {u} at {most[0][1]:g} {x} towards {'max' if most[1] == '+' else 'min'}"
        other = j["minus"] if most[1] == "+" else j["plus"]
        if other[0] > .05 * most[0][0]:
            s += f", {other[0]:.3g} {u} the other way at {other[1]:g}"
        if j.get("hand"):
            s += f"; {j['hand']['N']:.3g} N at {j['hand']['part']}" + (f" (more than a comfortable {HAND:g})" if j["hand"]["N"] > HAND else "")
        s += ". Let go, " + ", ".join(_say(a, j) for a in j["alone"][:4])
        L.append(s + (f" (as steel, no density: {', '.join(j['assumed'])})" if j["assumed"] else ""))
        for x_ in j["loads"]:
            if abs(x_["needs"]) > 1e-3:
                L.append(f"effort: {j['joint']} under \"{x_['name']}\": {abs(x_['needs']):.3g} {u} more towards {'max' if x_['needs'] > 0 else 'min'} at {x_['at']:g} {x}"
                         + (f" ({x_['hand_N']:.3g} N at {j['hand']['part']})" if "hand_N" in x_ else "")
                         + (f", {abs(x_['home']):.3g} {u} where it is drawn" + (f" ({x_['hand_home_N']:.3g} N)" if "hand_N" in x_ else "") if abs(x_["home"]) < .8 * abs(x_["needs"]) else ""))
    if L:
        L.append("effort: without friction and speed; a plain hinge or slide adds 5 to 30 %")
    return L
