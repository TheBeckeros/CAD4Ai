"""Attachment audit of an assembly: what holds every part, and does it move with what holds it?

Contact graph from the collision check (touching faces + thread engagements). Each part gets the motion group
from <model>.motion.json (deepest joint listing it, else FIXED). Reports:
  floating   - parts touching nothing (not held at all), except motion "free" parts
  misgroup   - parts whose every contact is in ONE other group (they ride on it but would not move with it)
  cross      - contacts between different groups that are not a known moving interface (rail/block, ...)
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.expanduser(r"~\Documents\CAD4Ai\viewer"))
from cadtools import collide, core  # noqa: E402

def main():
  step = os.path.abspath(sys.argv[1])
  res = collide.check(step, limit=0.5)
  model = core.load(step)
  fp2 = {collide.fingerprint(i): i for i in model}
  with open(collide._pairs_file(step), encoding="utf-8") as f:
      pairs = json.load(f)["pairs"]

  owner = {i.name: i.owner for i in model}
  edges = collections.defaultdict(set)
  for k, r in pairs.items():
      if not r or r.get("dist", 1) > 0.05:
          continue
      fa, fb = k.split("§")
      if fa not in fp2 or fb not in fp2:
          continue
      a, b = fp2[fa].owner, fp2[fb].owner
      if a != b:
          edges[a].add(b)
          edges[b].add(a)

  mj = json.load(open(os.path.splitext(step)[0] + ".motion.json", encoding="utf-8"))
  group, free = {}, set()
  for j in mj["joints"]:                      # later joints are nested deeper (they come after their parent)
      for p in j.get("parts", []):
          group[p.split("#")[0]] = j["name"]
      if j["type"] == "free":
          free |= {p.split("#")[0] for p in j.get("parts", [])}
  parent = {j["name"]: j.get("parent") for j in mj["joints"]}
  owners = sorted(set(owner.values()))
  g = {o: group.get(o, "FIXED") for o in owners}

  MOVING_IF = [(r"RAIL", r"BLK"), (r"SCREW_", r"_NUT\b|_NUT_|BK|BF|6001|7201|SLEEVE|KM1|DIN471"),
               (r"ROTOR|NUT|COLLET|TOOL", r"SPINDLE_BODY|ROTOR|NUT|COLLET"), (r"CPL_|MOTOR_SHAFT", r"MOTOR_FRONT|MOTOR_|CPL_"), (r"SLEEVE|KM1", r"7201|6001")]


  def moving_if(a, b):
      return any((re.search(x, a) and re.search(y, b)) or (re.search(x, b) and re.search(y, a)) for x, y in MOVING_IF)


  floating = [o for o in owners if not edges[o] and o not in free]
  misgroup, cross = [], collections.Counter()
  ex = {}
  for o in owners:
      if o in free or not edges[o]:
          continue
      gs = {g[n] for n in edges[o]}
      if g[o] not in gs and len(gs) == 1 and not all(moving_if(o, n) for n in edges[o]):
          misgroup.append((o, g[o], gs.pop()))
      for n in edges[o]:
          if o < n and g[o] != g[n] and not moving_if(o, n) and n not in free and o not in free:
              k = (g[o], g[n])
              cross[k] += 1
              ex.setdefault(k, []).append(f"{o} | {n}")
  print(json.dumps({"parts": len(owners), "groups": collections.Counter(g.values()),
                    "floating": floating, "misgroup": misgroup,
                    "cross": {f"{a} x {b}": {"n": n, "e": ex[(a, b)][:8]} for (a, b), n in cross.most_common()}},
                   indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
