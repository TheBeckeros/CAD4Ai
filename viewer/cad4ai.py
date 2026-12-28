"""cad4ai - local CAD tools for Claude: heavy work on this PC, a few lines of JSON back.

  cad4ai summary  M.cad4ai [--full]           parts, sizes, masses, hole patterns (text)  | --json for all
  cad4ai diff     M.cad4ai                    what changed since the previous version of this model
  cad4ai collide  M.cad4ai [--limit 0.5] [--parts A B]   all-pairs collisions / clearances (all cores)
  cad4ai holes    M.cad4ai PART               holes, patterns, shafts, planes of one part
  cad4ai dist     M.cad4ai A B                minimum distance between two parts
  cad4ai section  M.cad4ai "Z=20" [--parts ..] section areas + SVG
  cad4ai mass     M.cad4ai                    mass table (parts.json materials)
  cad4ai query    M.cad4ai "bbox P" "dist A B" "overlap A B" "faces P >Z" "at x,y,z" ...   many geometry questions,
                                              one load (instead of a throwaway CadQuery script; see cadtools/query.py)
  cad4ai set      M.cad4ai parts|motion NAME key=value ...   edit <model>.parts.json / .motion.json (validated)
  cad4ai verify   M.cad4ai [--level 2|3] [--limit 0.2] [--process print] [--fem "..."] [--max-parts 12]   B-rep validity + collisions (+ DFM, FEM if asked)
  cad4ai after    M.cad4ai                    short report after a rebuild (diff + validity + new collisions)
  cad4ai doctor   S.py                      run a failing script, find the line, bisect fillet/chamfer
  cad4ai lint     S.py [--info]             static check before running (names, fillets, hole sizes, params)
  cad4ai new      S.py [--title ..]         script skeleton: params, assembly, export, expect(), std, cache
  cad4ai partsjson M.cad4ai                   fill in missing parts.json entries
  cad4ai report   M.cad4ai                    everything the checks know about a model (viewer Checks window)
  cad4ai variants M.cad4ai                    design variants side by side (mass, size, collisions, expect)
  cad4ai lib      candidates | accept ID | dismiss ID | new ID [title] | families   own library families
  cad4ai std      "ISO 4762 M5x16" | hole M5 | key 30 | list [--step]
  cad4ai motion   M.cad4ai [--force]          motion.json from parts.json "motion" keys (press/rotate/hinge/slide)
  cad4ai attach   M.cad4ai                    what holds every part; does it move with its holder (motion groups)
  cad4ai access   M.cad4ai                    can every screw / nut come out along its axis (assembly / service)
  cad4ai retain   M.cad4ai                    shaft parts held both ways, the shaft in its housing, seals the right way round, bearing pairs, set screws
  cad4ai function M.cad4ai                    function + realism: motion paths and stops, size bounds per machine type, adjust = one hand no tool, bricks
  cad4ai stack    M.cad4ai PART               every part on PART's axis: position along it, inner / outer radius
  cad4ai vendor   V.step                    mounting interface of a purchased part
  cad4ai fem      M.cad4ai PART --fix xmin --load "xmax=0,0,-100" [--material al] [--elements 60000]
  cad4ai dfm      M.cad4ai PART [--process print|mill|mould] [--min-wall 1.2] [--up 0,0,1]
  cad4ai optimize S.py --vary W=1..6 --minimize mass [--subject "fem.max_disp_mm<0.2"] [--fem "..."]
  cad4ai views    M.cad4ai [--highlight A B] [--size 900]   one labelled 2x2 PNG
  cad4ai form     continuity|curvature|fairness|draft|metrics|render M.cad4ai [--part P]   surface quality and
                  form numbers (skill cad-form); form silhouette M --ref IMG [--view front]; form sections MESH.stl
  cad4ai export   M.cad4ai [--format step|step-merged|glb|stl|..] [--out P]   STEP etc. from a native model folder
  cad4ai convert  X.step [--out X.cad4ai] [--force]   a STEP as a native model folder
  cad4ai sc       show M.cad4ai               the model in SolidCraft (its exports then keep the open design up to date)
  cad4ai sc       check M.cad4ai              did every part, volume, place and joint arrive there
  cad4ai sc       notes|selection M.cad4ai    what the person noted / selected there;  resolve M ID --reason "..."
  cad4ai index    [folders..]  /  cad4ai find "text"      search your own CadQuery scripts
  cad4ai can      [WORDS..] [--full]          does the plugin already do this? no words: orientation; --full: everything
  cad4ai point    M.cad4ai "PLATE: gets thicker" "B=PIN_*: these?" --say "Which?" --ask    point at places in the viewer, or ask
  cad4ai notes    M.cad4ai                    the user's notes that still wait; note M PIN done|ask|doing "text" answers on the pin
  cad4ai retrace  X.step [PART] [--out F.py]  a foreign part as a script with named sizes, run and compared with the original
  cad4ai where    M.cad4ai "window room b"    which source lines, parameters and parts it is: before a change, instead of searching
  cad4ai change   M.cad4ai NAME=350 | lib.py:89 "old" "new" ...   change values in the source, check them, build: one command
  cad4ai standard M.cad4ai                    custom parts that match a standard one by shape (design rule 21)
  cad4ai setup    [--fix]                     is CAD4Ai set up on this PC? (a new PC: setup/setup.ps1 does everything)
Results are cached (~/.CAD4Ai/cache); a second call on an unchanged file is instant.
"""
import argparse
import json
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ inside the app folder

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from cadtools import core  # noqa: E402


def _text(lines):
    sys.stdout.write("\n".join(lines) + "\n")


def cmd_summary(a):
    from cadtools import digest
    d = digest.digest(a.step)
    digest.remember(a.step, d)
    if a.json:
        core.emit(d)
    else:
        _text(digest.summary_text(d, 400 if a.full else 40))


def cmd_diff(a):
    from cadtools import digest
    d = digest.digest(a.step)
    prev = digest.previous(a.step)
    digest.remember(a.step, d)
    _text(digest.diff(prev, d))


def _expect_result(step):
    """Text of the expect() checks the script ran for this exact file version, and its deferred rules."""
    from cadtools import expect
    try:
        with open(expect.result_file(step), encoding="utf-8") as f:
            r = json.load(f)
        return r if r.get("key") == core.file_key(step) else None
    except (OSError, ValueError, KeyError):
        return None


_INSERT = re.compile(r"CAP|PLUG|Z[AÁ]TK|KRYTK|V[IÍ]?[CČ]K|GRIP|INSERT|BUSH|SLV|SLEEVE|POUZD", re.I)
_SLOTNUT = re.compile(r"T_?NUT|TB_NUT|SLOT_?NUT|DRAZK|M[AÁ]TICE_T", re.I)


def _coll_hints(cols):
    """The usual cause of a recurring kind of overlap, said once (collisions repeat in L/R pairs)."""
    hints = []
    pairs = [(x["a"], x["b"]) for x in cols]
    if any(_SLOTNUT.search(a + " " + b) for a, b in pairs):
        hints.append("a slot nut sits in a channel with no slot: cut the T-slot into the profile "
                     "(cadtools.prim.tslot_tool) or use the library profile, which has it")
    if any(_INSERT.search(a) or _INSERT.search(b) for a, b in pairs):
        hints.append("a cap / plug / sleeve goes into a part modelled solid: make the tube hollow "
                     "(cadtools.prim.tube, a library profile) or seat the cap on the end face instead of inside")
    vols = [x["overlap_mm3"] for x in cols]
    if not hints and len(vols) >= 2 and len(set(vols)) < len(vols):
        hints.append("the same overlap repeats on mirrored parts: one placement rule is off - place the part "
                     "against its mating face (cadtools.prim frame / place(anchor=...)) instead of by numbers")
    return hints


def _coll_line(c):
    extra = []
    if c["expected_fastener_overlaps"]:
        extra.append(f"{c['expected_fastener_overlaps']} thread engagements (expected)")
    if c.get("expected_flexible_contacts"):
        extra.append(f"{c['expected_flexible_contacts']} cable/strap contacts ignored")
    if c.get("self_overlaps"):
        so = c["self_overlaps"]
        extra.append(f"{len(so)} parts made of overlapping solids ({', '.join(list(so)[:3])})")
    if c.get("short_engagement_n"):
        sh = c["short_engagement"]
        extra.append(f"SHORT SCREWS {c['short_engagement_n']}: engaged less than 1 d (" + ", ".join(
            f"{x['screw']} {x['engaged_mm']:g}/{x['need_mm']:g} mm in {x['part']}" for x in sh[:4]) + ")")
    if c.get("unverified_n"):
        extra.append(f"UNVERIFIED {c['unverified_n']} pair(s): " + ", ".join(
            f"{x['a']} x {x['b']} ({x['error']})" for x in c["unverified"][:4]) + " - ask one: query M \"overlap A B\"")
    tail = (f"; {'; '.join(extra)}" if extra else "")
    if c["collisions"]:
        return (f"COLLISIONS ({len(c['collisions'])}): " + "; ".join(
            f"{x['a']} x {x['b']} {x['overlap_mm3']} mm3 @{x['at']}" + (f" ({x['note']})" if x.get("note") else "")
            for x in c["collisions"][:8]) + tail + "".join(f"\n  fix: {h}" for h in _coll_hints(c["collisions"])))
    return (f"collisions: {'none' if c.get('complete', True) else 'none FOUND, NOT VERIFIED'} "
            f"({c['pairs_checked']} pairs, {c.get('pairs_reused', 0)} reused{tail})")


def cmd_after(a):
    """Compact report for hooks / after a rebuild."""
    from cadtools import digest, collide, explain
    d = digest.digest(a.step)
    prev = digest.previous(a.step)
    d["params"] = explain.params_of(a.step)   # kept with the digest: the next check says which parameters changed
    digest.remember(a.step, d)
    L = [f"[CAD4Ai] {os.path.basename(a.step)}: {d['parts_n']} parts, {d['size']} mm, {d['mass_g']} g"]
    diff_lines = digest.diff(prev, d) if prev else []
    L += ["  " + x for x in diff_lines[:15]]
    if d["invalid"]:
        L.append("  INVALID B-rep: " + ", ".join(d["invalid"][:10]))
    ex = _expect_result(a.step)
    deferred = (ex or {}).get("deferred") or []
    if ex:
        L += ["  " + x for x in ex["text"].splitlines()]
    try:
        from cadtools import guard
        L += ["  " + x for x in guard.check(a.step, diff_lines, d["parts_n"])]
    except Exception as e:  # noqa: BLE001
        L.append(f"  (change guard skipped: {type(e).__name__})")
    try:
        from cadtools import scaffold
        added = scaffold.fill_parts_json(a.step)
        if added:
            L.append(f"  parts.json: added {len(added)} parts ({', '.join(added[:6])}{'...' if len(added) > 6 else ''})"
                     " - the file changed on disk: read it again before editing it, or edit it with cad4ai set")
    except Exception:  # noqa: BLE001
        pass
    try:   # design rule 21: custom parts that match a standard one by shape
        from cadtools import cases, standard
        sr = standard.check(a.step)
        L += standard.text(sr)
        # measured over time (self-enhance cases standard): does the number of custom parts that are standard fall?
        cases.measure("standard:" + os.path.basename(core.variant_base(core.side_base(a.step))),
                      f"{len(sr['findings'])} of {sr['checked']} custom parts / features match a standard",
                      {"findings": len(sr["findings"]), "checked": sr["checked"],
                       "kinds": sorted({f["kind"] for f in sr["findings"]})})
    except Exception:  # noqa: BLE001
        pass
    try:   # a stated material the density table lacks is counted as steel: say so (a cardboard box weighed 107 kg)
        unknown = {}
        for name, info in core.parts_info(a.step).items():
            mat = info.get("material") if isinstance(info, dict) else None
            if mat and not core.density_info(mat)[1]:
                unknown.setdefault(mat, []).append(name)
        if len(unknown) > 3:   # a house said it in 45 lines after every export
            first = sorted(unknown, key=lambda k: -len(unknown[k]))
            L.append(f"  mass: {len(unknown)} materials of {sum(map(len, unknown.values()))} parts are not in the density table, counted as "
                     f"steel {core.STEEL_DEFAULT}: {', '.join(first[:8])}{' ...' if len(first) > 8 else ''} (a known name in parts.json, or core.DENSITY)")
            unknown = {}
        for mat, names in unknown.items():
            L.append(f"  mass: material '{mat}' is not in the density table, counted as steel {core.STEEL_DEFAULT}: "
                     f"{', '.join(names[:5])}{' ...' if len(names) > 5 else ''} (a known name in parts.json, or core.DENSITY)")
    except Exception:  # noqa: BLE001
        pass
    if d["parts_n"] > 1 and d["parts_n"] <= a.max_parts:
        c = collide.check(a.step, 0.0)
        L.append("  " + _coll_line(c))
        L += explain.lines(prev, d, a.step, c)
        # expect(...).no_collisions() rules are checked here (parallel, incremental) instead of in the script
        for rule in deferred:
            names = None if rule["names"] == ["*"] else rule["names"]
            cc = c if not names else collide.check(a.step, 0.0, names)
            good, bad = collide.rule_verdict(cc, rule.get("ignore", True))
            tag = (rule.get("label") or ",".join(rule["names"])) + ".no_collisions"
            L.append(f"  [expect] {'OK' if good else 'FAIL'} {tag}" + ("" if good else ": " + "; ".join(bad)))
    elif deferred:
        L.append(f"  [expect] no_collisions not checked: {d['parts_n']} parts > --max-parts {a.max_parts}")
    try:
        from cadtools import motion  # parts.json "motion" keys -> motion.json, follows every rebuild
        r = motion.ensure(a.step)
        if r and r.get("removed"):
            L.append("  motion: no part moves any more, motion.json removed")
        elif r and r.get("ok"):
            L.append(f"  motion: {r['joints']} joints regenerated (motion.json rewritten: read it again before "
                     "editing) -> " + "; ".join(r["notes"][:8]))
        elif r and r.get("error"):
            L.append(f"  motion: not generated ({r['error']})")
        from cadtools.sc import bridge
        if r and r.get("ok") and not r.get("same") and bridge.enabled(a.step):
            bridge.start_sync(a.step)   # the save's own sync ran before these joints were derived
    except Exception as e:  # noqa: BLE001
        L.append(f"  motion: not checked ({type(e).__name__}: {e})")
    from cadtools import report
    L += ["  " + x for x in report.assembly(a.step, d["parts_n"], a.max_parts)]
    try:
        from cadtools.sc import bridge, transfer
        said = transfer.line(a.step) if bridge.enabled(a.step) else None
        if said:
            L.append("  " + said)
    except (OSError, ValueError):
        pass
    try:
        from cadtools import libscan  # parts worth a library family (reported once each)
        L += ["  " + x for x in libscan.text(libscan.scan(a.step))]
    except Exception:  # noqa: BLE001
        pass
    _text(L)


def cmd_check(a):
    """The viewer's after-rebuild check (validity + volumes), from the shared digest cache."""
    from cadtools import digest
    d = digest.digest(a.step)
    core.emit({"ok": True, "parts": d["parts_n"], "invalid": d["invalid"],
               "volume": core.r(sum(p["vol"] for p in d["parts"]), 1),
               "vols": {p["name"]: p["vol"] for p in d["parts"]}, "seconds": d.get("seconds", 0)})


def cmd_lib(a):
    """lib candidates | lib accept ID | lib dismiss ID | lib new ID [title] | lib families"""
    from cadtools import libscan, userlib
    args = a.args or ["candidates"]
    if args[0] == "candidates":
        core.emit({"ok": True, "candidates": libscan.listing(("new", "suggested"))})
    elif args[0] in ("accept", "dismiss", "reset"):
        core.emit(libscan.decide(args[1], args[0]))
    elif args[0] == "new":
        core.emit({"ok": True, "family_file": userlib.new_family(args[1], " ".join(args[2:]) or None)})
    elif args[0] == "families":
        core.emit({"ok": True, "families": [{k: v for k, v in f.items() if not k.startswith("_")} for f in userlib.families(True)],
                   "folder": userlib.DIR})
    else:
        raise ValueError("lib candidates | accept ID | dismiss ID | new ID [title] | families")


def cmd_report(a):
    from cadtools import report
    core.emit(report.build(a.step, full=a.full))


def cmd_variants(a):
    from cadtools import report
    core.emit(report.variants(a.step))


def cmd_lint(a):
    from cadtools import lint
    _text([lint.text(a.script, a.info)])


def cmd_new(a):
    from cadtools import scaffold
    core.emit({"ok": True, "script": scaffold.new_script(a.script, a.title)})


def cmd_partsjson(a):
    from cadtools import scaffold
    core.emit({"ok": True, "added": scaffold.fill_parts_json(a.step, only_with_script=False)})


def cmd_collide(a):
    from cadtools import collide
    core.emit(collide.check(a.step, a.limit, a.parts))


def cmd_holes(a):
    from cadtools import digest
    inst = core.find(core.load(a.step), [a.part])
    core.emit({"ok": True, "parts": [digest.part_digest(i) for i in inst[:10]]})


def cmd_dist(a):
    from cadtools import measure
    core.emit(measure.distance(a.step, a.a, a.b))


def cmd_section(a):
    from cadtools import measure
    core.emit(measure.section(a.step, a.plane, a.parts))


def cmd_set(a):
    from cadtools import setjson
    r = setjson.set_fields(a.step, a.scope, a.name, a.items)
    core.emit(r)
    if not r.get("ok"):
        sys.exit(1)


def cmd_query(a):
    from cadtools import query
    core.emit(query.query(a.step, a.questions))


def cmd_mass(a):
    from cadtools import measure
    core.emit(measure.mass_table(a.step))


def cmd_verify(a):
    """CLAUDE.md levels: 2 = validity + collisions + dimensions; 3 = + wall thickness, mass, FEM if --fem."""
    from cadtools import digest, collide, dfm, fem
    d = digest.digest(a.step)
    out = {"ok": True, "level": a.level, "valid": not d["invalid"], "invalid": d["invalid"], "size": d["size"],
           "mass_g": d["mass_g"], "parts": d["parts_n"]}
    c = collide.check(a.step, a.limit)
    out["collisions"] = c["collisions"][:20]
    out["fastener_overlaps"] = c["expected_fastener_overlaps"]
    out["clearance_below_limit"] = c["clearance_below_limit"][:10]
    out["dimensions"] = {p["name"]: p["size"] for p in d["parts"][:60]}
    if a.level >= 3:
        walls = {}
        for p in d["parts"]:
            if p.get("type") in ("fastener", "bearing", "purchased", "seal", "spring", "electrical"):
                continue
            try:
                r = dfm.analyse(a.step, p["name"], a.process, samples=2500)
                walls[p["name"]] = {"min_wall": r["wall"]["min"], "p5": r["wall"]["p5"], "thin": r["wall"]["thin_spots"][:3]}
            except Exception as e:  # noqa: BLE001
                walls[p["name"]] = f"error {type(e).__name__}"
            if len(walls) >= a.max_parts:
                break
        out["walls"] = walls
        out["mass_table"] = {p["name"]: p["mass_g"] for p in sorted(d["parts"], key=lambda p: -p["mass_g"])[:20]}
        if a.fem:
            from cadtools.optimize import parse_fem
            fs = parse_fem(a.fem)
            out["fem"] = fem.solve(a.step, fs["part"], fs["fix"], fs["load"], material=fs.get("material"),
                                   elements=fs.get("elements", 60000))
    try:
        from cadtools import function
        fr = function.check(a.step)
        out["function"] = {"ok": fr["ok"], "issues": fr["issues"][:12], "checked": fr["checked"]}
        if fr.get("errors"):
            out["function"]["errors"] = fr["errors"]
    except Exception as e:  # noqa: BLE001
        # the function check crashing is not a pass: report it and fail the verify (it was "ok": True)
        out["function"] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    out["ok"] = out["valid"] and not out["collisions"] and out["function"]["ok"]
    core.emit(out)


def cmd_doctor(a):
    from cadtools import doctor
    tb = None
    if a.traceback_file:
        with open(a.traceback_file, encoding="utf-8", errors="replace") as f:
            tb = f.read()
    core.emit(doctor.diagnose(a.script, a.workers, tb))


def cmd_pdf(a):
    """PDF pages to PNG (+ their text) without poppler, which the Read tool needs for PDFs (PyMuPDF instead)."""
    import fitz  # PyMuPDF
    doc = fitz.open(a.path)
    want = []
    for part in a.pages.split(","):
        lo, _, hi = part.partition("-")
        want += list(range(int(lo), int(hi or lo) + 1))
    out_dir = os.path.join(core.CACHE, "pdf", core.model_key(a.path))
    os.makedirs(out_dir, exist_ok=True)
    pages = []
    for n in want:
        if not 1 <= n <= doc.page_count:
            continue
        pg = doc[n - 1]
        png = os.path.join(out_dir, f"page{n}.png")
        pg.get_pixmap(dpi=a.dpi).save(png)
        pages.append({"page": n, "png": png, "text": pg.get_text()[:3000]})
    core.emit({"ok": True, "file": a.path, "page_count": doc.page_count, "pages": pages,
               "next": "Read the png files to see the pages"})


def cmd_std(a):
    from cadtools import std
    args = a.args
    if not args or args[0] == "list":
        core.emit(std.catalogue())
        return
    if args[0] == "hole":
        core.emit(std.hole(args[1], args[2] if len(args) > 2 else "all"))
        return
    if args[0] == "key":
        core.emit(std.key_for(float(args[1])))
        return
    from cadtools import parts
    if args[0] == "find":
        core.emit({"ok": True, "hits": parts.find(" ".join(args[1:]))})
        return
    if args[0] == "info":
        core.emit(parts.info(" ".join(args[1:])))
        return
    if args[0] == "joint":  # std joint M5 12 [tapped [thickness]] [screw=ISO 10642]
        size, grip = args[1], float(args[2])
        tapped = "tapped" in args
        tt = next((float(x) for x in args[args.index("tapped") + 1:args.index("tapped") + 2]), None) if tapped else None
        scr = next((x.split("=", 1)[1].replace("_", " ") for x in args if x.startswith("screw=")), "ISO 4762")
        j = parts.bolt_joint(size, grip, nut=None if tapped else "ISO 4032", screw=scr, thread_thickness=tt)
        core.emit({"ok": True, **j.summary(),
                   "use": "j = bolt_joint(...); body = j.cut(body, 'clearance'|'tap'|'cbore'|'csk'); j.add_to(assy, 'J1')"})
        return
    code = " ".join(args)
    d = {k: v for k, v in std.dims(code).items() if k != "row"}
    out = {"ok": True, "code": code, "dims": d,
           "use": f'import os, sys; sys.path.insert(0, os.path.expanduser("~/.CAD4Ai/lib")); '
                  f'from cadtools.parts import place; s = place("{code}", at=(x, y, z), up=(0, 0, 1))'}
    # the part's box as place(code, at=(0, 0, 0), up=(0, 0, 1)) puts it: no throwaway script to measure it
    try:
        from cadtools.parts import place
        w = place(code, at=(0, 0, 0), up=(0, 0, 1))
        bb = (w.val() if hasattr(w, "val") else w).BoundingBox()
        out["envelope"] = {"min": [round(bb.xmin, 3), round(bb.ymin, 3), round(bb.zmin, 3)],
                           "max": [round(bb.xmax, 3), round(bb.ymax, 3), round(bb.zmax, 3)],
                           "size": [round(bb.xlen, 3), round(bb.ylen, 3), round(bb.zlen, 3)],
                           "frame": "place(code, at=(0,0,0), up=(0,0,1))"}
    except Exception:  # noqa: BLE001  a table-only code (thread, key) has no solid
        pass
    if a.step:
        out["step"] = std.step_file(code)
    core.emit(out)


def cmd_motion(a):
    from cadtools import motion
    core.emit(motion.generate(a.step, force=a.force))


def cmd_attach(a):
    from cadtools import attach
    core.emit(attach.attach(a.step))


def cmd_access(a):
    from cadtools import attach
    core.emit(attach.access(a.step))


def cmd_inspect(a):
    """Insight inspector: faults grouped by cause (docs/senior). Full report in <model>.inspect.md / .json."""
    from cadtools.insight import inspector
    if a.waive:
        core.emit(inspector.waive(a.step, a.waive, a.reason or ""))
        return
    r = inspector.inspect_model(a.step, level=a.level)
    if a.images:   # one picture per open fault, parts red (renderer, VTK)
        from cadtools.insight import render
        render.finding_crops(a.step, r, core.side_base(a.step) + ".insight/crops", top=a.top)
        inspector.report(a.step, r)
    core.emit({"ok": True, "level": r["level"], "counts": r["counts"], "seconds": r["seconds"],
               "intent": r.get("intent"), "report": r["report"],
               "top": [{k: x.get(k) for k in ("id", "kind", "severity", "cause", "parts", "fix", "origin", "image")}
                       | {"parts": x["parts"][:6]} for x in r["findings"][:a.top]]})


def cmd_scan(a):
    """The full visual scan for the visual-critic agent: pictures with a lettered grid + scan.json (cell -> parts)."""
    from cadtools.insight import render
    r = render.scan(a.step, core.side_base(a.step) + ".insight/scan", max_images=a.max_images)
    core.emit({"ok": True, "images": len(r["images"]), "coverage": r["coverage"], "n_unseen": r["n_unseen"],
               "folder": core.side_base(a.step) + ".insight/scan"})


def cmd_understand(a):
    """Understanding core: --prepare writes packets for the design-explainer agent (changed units only),
    --ingest merges its JSON answers, --library stores unit types, default: the description by levels."""
    from cadtools.insight import understand, expectations
    if a.prepare:
        core.emit(understand.prepare(a.step, force=a.force))
    elif a.ingest:
        core.emit(understand.ingest(a.step))
    elif a.library:
        core.emit(expectations.library_save(a.step))
    else:
        txt = understand.describe(a.step)
        core.emit({"ok": True, "file": understand._path(a.step, ".understanding.md"), "lines": txt.count("\n"),
                   "head": txt[:1500]})


def cmd_review(a):
    """One round of the cad-review loop: inspection + verified claims -> continue / done / handover."""
    from cadtools.insight import review
    core.emit(review.reset(a.step) if a.reset else review.round_(a.step, level=a.level, images=not a.no_images))


def cmd_ask(a):
    from cadtools.insight import understand
    core.emit(understand.ask(a.step, " ".join(a.question)))


def cmd_contract(a):
    """Part contracts: every part's role and relations (parts.json + type library + derived) and what geometry
    proved; faults of the contracts (docs/design/2026-12-11-part-contracts.md)."""
    from cadtools.insight import contract
    r = contract.describe(a.step)
    if a.faults:
        r["contracts"] = [x for x in r["contracts"] if x["faults"]]
    core.emit(r)


def cmd_hotspots(a):
    """Risk spots with a narrow yes/no question each (holes, line ends, crossings, thin pieces, unfastened contacts,
    moving parts, parts changed since the last run); --images renders a close-up per spot for the visual-critic."""
    from cadtools.insight import hotspots
    core.emit(hotspots.run(a.step, top=a.top, images=a.images))


def cmd_mutate(a):
    """Mutation test: seed faults of known classes into copies of a clean model and count what the checks catch."""
    from cadtools.insight import mutate
    core.emit(mutate.run(a.step, classes=tuple(a.classes.split(",")), per=a.max))


def cmd_joints(a):
    from cadtools import joints
    r = joints.check(a.step)
    r["text"] = joints.text(r)
    core.emit(r)


def cmd_function(a):
    from cadtools import function
    core.emit(function.check(a.step, 10 ** 6))


def cmd_retain(a):
    from cadtools import retain
    core.emit(retain.retain(a.step))


def cmd_stack(a):
    from cadtools import retain
    core.emit(retain.stack(a.step, a.part))


def cmd_vendor(a):
    from cadtools import vendor
    core.emit(vendor.interface(a.step))


def cmd_fem(a):
    from cadtools import fem
    core.emit(fem.solve(a.step, a.part, a.fix, a.load, material=a.material, elements=a.elements, gravity=a.gravity))


def cmd_dfm(a):
    from cadtools import dfm
    core.emit(dfm.analyse(a.step, a.part, a.process, a.min_wall, tuple(map(float, a.up.split(","))), a.samples))


def cmd_optimize(a):
    from cadtools import optimize
    vary = optimize.parse_vary(a.vary)
    obj, sense = (a.minimize, 1) if a.minimize else (a.maximize, -1)
    fs = optimize.parse_fem(a.fem) if a.fem else None
    res = optimize.optimise(a.script, vary, obj, sense, a.subject or [], fs, a.budget, a.workers, a.apply)
    try:   # the outcome is kept: a later session finds what was tried and the numbers (solution memory)
        from cadtools import cases
        best = res.get("best") or {}
        cases.measure("optimize:" + os.path.basename(a.script),
                      f"{'min' if sense == 1 else 'max'} {obj} over {a.vary}: best {best.get('params')} -> "
                      f"{best.get('metrics')}", {"vary": a.vary, "subject": a.subject, "best": best})
    except Exception:  # noqa: BLE001
        pass
    core.emit(res)


def cmd_views(a):
    from cadtools import views
    core.emit(views.render(a.step, a.size, a.highlight, focus=a.focus, margin=a.margin, clip=a.clip))


def cmd_bom(a):
    """What to buy, cut and make for the model, and what is still open (cadtools/bom.py)."""
    from cadtools import bom
    r = bom.bom(a.step, a.stock, a.kerf, a.set, a.lang)
    files = bom.write(r, a.csv, a.html, a.lang)
    if files:   # the lists are in the files: here only the summary and the questions
        r = {"ok": True, "files": files, "totals": r["totals"], "bars": {c["section"]: c["bars"] for c in r["cut"]}, "open": r["open"]}
    core.emit(r)


def cmd_assembly(a):
    """In what order the model goes together; what cannot be put together as modelled (cadtools/assemble.py)."""
    from cadtools import assemble
    core.emit(assemble.assembly(a.step, a.base, a.write, a.limit))


def cmd_loads(a):
    """What its life brings (<model>.loads.json), followed through every contact, screw and part."""
    from cadtools import loads
    if a.draft:
        d = loads.draft(a.step)
        core.emit({k: v for k, v in d.items() if k != "spec"})
        return
    r = loads.check(a.step)
    if a.out is not None:
        core.emit({"ok": True, "file": loads.page(a.step, a.out or None, a.lang), "text": loads.text(r, 99)})
        return
    core.emit({**r, "text": loads.text(r, 99)} if a.full or r.get("missing") else {"ok": True, "text": loads.text(r, 99), "weakest": r["weakest"]})


def cmd_make(a):
    """How each made part is made: process, set-ups, operations, what stops it; printed fits."""
    from cadtools import make
    r = make.check(a.step, a.parts or None)
    core.emit({**r, "text": make.text(r)} if a.full else {"ok": True, "text": make.text(r), "unsaid": r["unsaid"]})


def cmd_hazard(a):
    """Gaps that a joint closes on a finger, a hand or a body."""
    from cadtools import hazard
    r = hazard.check(a.step)
    core.emit({**r, "text": hazard.text(r, 99) or ["hazard: no closing gap found in the range of the joints" if r["joints"] else "hazard: nothing moves (no motion.json)"]})


def cmd_guide(a):
    """One HTML file to build the design by: buy, cut, make every part, put it together."""
    from cadtools import guide
    core.emit(guide.write(a.step, a.out, a.lang))


def cmd_work(a):
    """The work on one part step by step, a picture of every set-up (HTML)."""
    from cadtools import work
    core.emit(work.write(a.step, a.part, a.out, a.lang))


def cmd_stand(a):
    """Does it stand, and what tips it over (cadtools/stand.py)."""
    from cadtools import stand
    loads = {k: float(v) for k, _, v in (x.rpartition("=") for x in a.load or [])}
    r = stand.check(a.step, loads)
    core.emit({**r, "text": stand.text(r)})


def cmd_gap(a):
    """Does a gap survive the tolerances: the chain of sizes between two faces (cadtools/tolerance.py)."""
    from cadtools import tolerance
    core.emit(tolerance.check(a.step, *a.faces))


def cmd_effort(a):
    """How hard is it to move, what does it do when let go (cadtools/effort.py)."""
    from cadtools import effort, motion
    motion.ensure(a.step)
    r = effort.check(a.step)
    core.emit({**(r if a.full else {"ok": True}), "text": effort.text(r) or ["effort: nothing moves (parts.json \"motion\")"]})


def cmd_reach(a):
    """Can a real tool get at every screw and nut and turn it (cadtools/reach.py)."""
    from cadtools import reach
    r = reach.check(a.step)
    h = reach.hands(a.step)
    core.emit({**r, "hands": h, "text": reach.text(r) + reach.hand_text(h)})


def cmd_unfold(a):
    """The flat blank of a bent sheet part from its shape (cadtools/unfold.py)."""
    from cadtools import unfold
    core.emit(unfold.report(a.step, a.part, a.out))


def cmd_retrace(a):
    """A foreign part or assembly as a parametric script, checked against the original (cadtools/retrace.py)."""
    from cadtools import retrace
    try:
        r = retrace.retrace(a.step, a.part, a.out)
    except retrace.NoTrace as e:
        _text([f"retrace: {e}"])
        sys.exit(1)
    if a.json:
        core.emit(r)
    else:
        _text(retrace.text(r))
    if not r["ok"]:
        sys.exit(1)


def cmd_fits(a):
    """Fits proposed for made parts from the bearings, pins, seals and keys that sit on them (cadtools/fits.py)."""
    from cadtools import fits
    core.emit(fits.report(a.step, a.part))


def cmd_drawing(a):
    """Workshop drawings of made parts, measured on the shape (cadtools/drawing.py)."""
    from cadtools import bom, drawing
    names = a.parts
    if a.assembly or a.exploded:
        from cadtools import asmdraw
        return core.emit(asmdraw.write(a.step, a.out or core.side_base(a.step) + ".assembly.html", a.sheet, a.lang, a.exploded))
    if not names:      # every made part once
        from cadtools import same
        seen, names, tw = set(), [], same.twins(a.step)
        for p in bom._pieces(a.step):
            t = p["info"].get("type") or "custom"
            key = tuple(tw.get(p["name"], [p["shape"], ""])) + (p["info"].get("material"),)      # a mirrored part has its own drawing
            if t == "custom" and key not in seen and not (p["info"].get("standard")):
                seen.add(key)
                names.append(p["name"])
        if not names:
            raise ValueError("no made part in the model (parts.json type custom)")
    out = a.out or core.side_base(a.step) + (f".{names[0]}.svg" if len(names) == 1 else ".drawings.html")
    core.emit(drawing.write(a.step, names, out, a.sheet, a.lang))


def cmd_app(a):
    from cadtools import appwin
    if a.shortcut:
        return core.emit({"ok": True, "shortcut": appwin.shortcut()})
    core.emit({"ok": True, **appwin.show(a.model, window=not a.no_window)})


def cmd_photo(a):
    from cadtools import photo
    core.emit(photo.photo(a.step, a.view, a.look, 640 if a.draft else a.size, a.samples, a.finish or (), a.focus, a.out,
                          noise=0.14 if a.draft else 0.075))


def cmd_form(a):
    """Form review numbers (cadtools/formcheck.py) and mesh sections for a scaffold (cadtools/formscaffold.py)."""
    from cadtools import formcheck as fc
    act = a.action
    if act == "continuity":
        core.emit(fc.continuity(a.step, a.part, g1_tol=a.g1, g2_tol=a.g2 / 100))
    elif act == "curvature":
        core.emit(fc.curvature(a.step, a.part))
    elif act == "fairness":
        core.emit(fc.fairness(a.step, a.part, a.plane))
    elif act == "draft":
        core.emit(fc.draft(a.step, a.part, tuple(map(float, a.pull.split(","))), a.min))
    elif act == "metrics":
        core.emit(fc.metrics(a.step, a.part))
    elif act == "render":
        core.emit(fc.render(a.step, a.part, a.size))
    elif act == "silhouette":
        if not a.ref:
            raise ValueError("form silhouette needs --ref IMAGE")
        core.emit(fc.silhouette(a.step, a.ref, a.view, a.part))
    elif act == "compare":
        if not a.ref:
            raise ValueError("form compare needs --ref IMAGE (a photo / render of the product)")
        core.emit(fc.compare(a.step, a.ref, a.az, a.el, a.part, a.size, a.persp))
    elif act == "sections":
        from cadtools import formscaffold
        core.emit(formscaffold.sections(a.step, a.axis, a.n, a.fit))
    else:
        raise ValueError("form continuity|curvature|fairness|draft|metrics|render|silhouette|compare|sections")


def cmd_export(a):
    import export
    from cadtools import native
    fmt = a.format
    ext = export.FORMATS[fmt][0]
    if not native.is_native(a.model):
        raise ValueError(f"{a.model} is not a native model folder ({native.EXT})")
    folder = native.folder_of(a.model)
    out = os.path.abspath(a.out or os.path.splitext(folder)[0] + ext)
    export.export(folder, fmt, out, a.quality)
    print(f"exported {out}")


def cmd_sc(a):
    """The model in SolidCraft (cadtools.sc)."""
    from cadtools import native
    from cadtools.sc import bridge, client
    try:
        if a.action == "serve":
            from cadtools.sc import serve
            return serve.main()
        if a.action == "dashboard":
            from cadtools.sc import dash
            if a.model and not native.is_native(a.model):
                raise ValueError(f"not a {native.EXT} model folder: {a.model}")
            return core.emit({"ok": True, **dash.show(a.model)})
        if not a.model or not native.is_native(a.model):
            raise ValueError(f"cad4ai sc {a.action} needs a {native.EXT} model folder")
        if a.action == "show":
            res = bridge.show(a.model)
        elif a.action == "sync":
            if a.motion:
                from cadtools import motion
                r = motion.ensure(a.model)
                if not r or not r.get("ok") or r.get("same"):
                    return core.emit({"ok": True, "motion": "the same joints"})
            core.emit({"ok": True, **bridge.sync(a.model)})
            bridge.settle(a.model)
            return
        elif a.action == "check":
            from cadtools.sc import transfer
            res = transfer.full(a.model)
        elif a.action == "notes":
            res = {"notes": bridge.notes(a.model, None if a.all else "open")}
        elif a.action == "resolve":
            if not a.note:
                raise ValueError("cad4ai sc resolve M.cad4ai NOTE_ID --reason \"what was done\"")
            res = bridge.resolve(a.model, a.note, a.reason)
        else:
            res = {"selection": bridge.selection(a.model)}
        core.emit({"ok": True, **res})
    except client.ScError as e:
        core.emit({"ok": False, "error": str(e)})
        sys.exit(1)


def cmd_convert(a):
    import shutil
    from cadtools import fsutil, native
    if not a.step.lower().endswith((".step", ".stp")):
        raise ValueError(f"{a.step} is not a STEP file")
    out = os.path.abspath(a.out or native.folder_of(a.step))
    if not out.lower().endswith(native.EXT):
        raise ValueError(f"the target of a conversion is a {native.EXT} folder: {out}")
    if os.path.exists(out) and not a.force:
        print(f"refused: {out} exists (--force replaces it)")
        sys.exit(1)
    if os.path.exists(out) and not os.path.isdir(out):
        raise ValueError(f"{out} is a file, not a model folder")
    src = native.from_step(a.step)  # cached: converted once per file version
    tmp, old = out + f".{os.getpid()}.tmp", out + f".{os.getpid()}.old"
    shutil.copytree(src, tmp)
    try:
        if os.path.isdir(out):
            fsutil.patient(os.replace, out, old)  # the old folder stays until the new one is in place
        fsutil.patient(os.replace, tmp, out)
    except BaseException:
        if os.path.isdir(old) and not os.path.isdir(out):
            fsutil.patient(os.replace, old, out)
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    shutil.rmtree(old, ignore_errors=True)
    print(f"converted {out}")


def cmd_index(a):
    from cadtools import index
    core.emit(index.build(a.folders or None))


def cmd_find(a):
    from cadtools import index
    core.emit(index.find(" ".join(a.query), a.k))


def cmd_setup(a):
    """Is CAD4Ai set up on this PC (packages, app folder, plugin, private data)? --fix does the safe part."""
    from cadtools import setupcheck
    core.emit(setupcheck.check(fix=a.fix))


def cmd_where(a):
    """Parts, source lines and parameters that fit a few everyday words: the place to change, in one question."""
    from cadtools import where
    r = where.where(a.model, a.words)
    if a.json:
        core.emit(r)
    else:
        _text(where.text(r))


def cmd_point(a):
    """Claude points at places of the model in the viewer, each with a letter and a few words (cadtools/talk.py)."""
    from cadtools import talk
    if a.clear:
        talk.unsay(a.model)
        return _text(["nothing is pointed at any more"])
    try:
        r = talk.say(a.model, a.places, a.say, a.ask, a.variants)
    except ValueError as e:
        _text([f"point: {e}"])
        sys.exit(1)
    _text([f"{m['label']}: {', '.join(m['parts'][:4]) or m['at']}" + (f" and {len(m['parts']) - 4} more" if len(m["parts"]) > 4 else "") for m in r["marks"]]
          + (["the variants are shown side by side; what the user thinks of each comes as one chat message: end your turn"] if a.variants else [])
          + (["the user answers with a click, it comes as a chat message: end your turn"] if a.ask else []))


def cmd_notes(a):
    """The notes people left on a model, from every chat of the folder, with the talk under each."""
    from cadtools import talk
    _text(talk.text(talk.all_notes(a.model), a.all))


def cmd_note(a):
    """Answer on a pin: done, ask (a question), doing, open."""
    from cadtools import talk
    n = talk.find(talk.all_notes(a.model), a.pin)
    if not n:
        _text([f"no note {a.pin} on this model (cad4ai notes M --all)"])
        sys.exit(1)
    if a.state == "ask" and not a.text:
        _text(["ask what? the question comes last"])
        sys.exit(1)
    talk.answer(n, "question" if a.state == "ask" else a.state, " ".join(a.text))
    _text([f"pin {n['number']}: {a.state}"])


def cmd_change(a):
    """Change values in the model's source, check that they are written, build: one command."""
    from cadtools import change
    code, lines = change.change(a.model, a.changes, a.env)
    _text(lines)
    if code:
        sys.exit(code)


def cmd_standard(a):
    """Custom parts that match a standard one by shape (design rule 21)."""
    from cadtools import standard
    core.emit(standard.check(a.step))


def cmd_can(a):
    """Does the plugin already do this? No words: the orientation; --full: the whole live inventory; words: every
    signpost row, command, table function, module, skill and part family that mentions them (cadtools/orient.py)."""
    from cadtools import orient
    if a.full or not a.words:
        print(orient.full_text() if a.full else orient.brief())   # text command: main() passes it to stdout
        return
    r = orient.search(a.words)
    core.emit({"ok": True, **r} if r else
              {"ok": True, "hint": f"nothing in the plugin mentions this: read {orient.PAGE} sections 1-6, then search"})


def cmd_self_enhance(a):
    from cadtools import selfenhance
    if a.action == "add":
        if not a.what or a.cat not in selfenhance.CATS:
            core.emit({"ok": False, "error": "self-enhance add needs --cat " + "|".join(selfenhance.CATS) + " and --what"})
            sys.exit(1)
        core.emit(selfenhance.add(a.cat, a.what, a.cause, a.fix, a.proposal, a.target, a.cost, a.project or None, a.sev,
                               a.theme, a.benefit))
    elif a.action == "list":
        core.emit(selfenhance.listing(a.open, a.last))
    elif a.action == "set":
        core.emit(selfenhance.set_fields(int(a.id), a.sev, a.theme))
    elif a.action == "done":
        core.emit(selfenhance.done(int(a.id), a.note, a.rejected))
    elif a.action == "analyze":
        core.emit(selfenhance.analyze(a.days, scripts=not a.no_scripts, limit=a.limit))
    elif a.action == "ideas":
        core.emit(selfenhance.ideas_list(a.status, a.kind, a.limit))
    elif a.action == "roadmap":
        core.emit(selfenhance.roadmap(a.limit))
    elif a.action == "refine":
        core.emit(selfenhance.refine(a.id or "", a.proposal, a.title, a.effort))
    elif a.action in ("accept", "reject"):
        core.emit(selfenhance.decide(a.id or "", a.action, a.note))
    elif a.action == "review":
        core.emit(selfenhance.review(a.days))
    elif a.action == "learn":
        if not a.what or not a.area:
            core.emit({"ok": False, "error": "self-enhance learn needs --what and --area (and --into, --when)"})
            sys.exit(1)
        core.emit(selfenhance.learn(a.what, a.area, a.into, a.tool, a.evidence, a.when, a.project or None))
    elif a.action == "lessons":
        core.emit(selfenhance.lessons(a.area, a.open))
    elif a.action == "solved":
        from cadtools import cases
        if not a.id or not (a.failed or a.dismiss or a.cause or a.fix):
            core.emit({"ok": False, "error": "self-enhance solved ID --cause .. --fix .. [--tried ..] [--test PATH] "
                                             "(--failed: the fix did not hold; --dismiss: not a real problem)"})
            sys.exit(1)
        core.emit(cases.solve(int(a.id), a.cause, a.fix, a.tried, a.test, a.failed, a.dismiss))
    elif a.action == "recipe":
        from cadtools import cases
        if a.id and (a.worked or a.failed):
            core.emit(cases.recipe_feedback(int(a.id), a.worked, a.evidence))
        elif a.title and a.when and a.step:
            core.emit({"ok": True, "recipe": cases.recipe(a.title, a.when, a.tool, a.step, a.pitfall, a.evidence,
                                                          int(a.id) if a.id else None)})
        else:
            core.emit({"ok": False, "error": "self-enhance recipe --title .. --when .. --tool <family> --step .. "
                                             "[--step ..] [--pitfall ..] [--evidence ..]; or recipe ID --worked|--failed"})
            sys.exit(1)
    elif a.action == "cases":
        from cadtools import cases
        words = ([a.id] if a.id else []) + (a.words or [])
        rows = cases.search(words, limit=a.limit) if words else sorted(
            cases._read(), key=lambda r: -r.get("last", 0))[:15]
        core.emit({"ok": True, "cases": rows, "store": cases.STORE})
    else:
        core.emit({"ok": False, "error": "self-enhance action: add|learn|lessons|solved|cases|recipe|set|list|done|"
                                         "review|analyze|ideas|roadmap|refine|accept|reject"})
        sys.exit(1)


def main(argv=None):
    p = argparse.ArgumentParser(prog="cad4ai", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *args):
        s = sp.add_parser(name)
        for x in args:
            s.add_argument(x)
        s.set_defaults(fn=fn)
        return s
    s = add("summary", cmd_summary, "step")
    s.add_argument("--full", action="store_true")
    s.add_argument("--json", action="store_true")
    add("diff", cmd_diff, "step")
    s = add("after", cmd_after, "step")
    s.add_argument("--max-parts", type=int, default=5000)
    add("check", cmd_check, "step")
    s = add("report", cmd_report, "step")
    s.add_argument("--full", action="store_true", help="also attach, access, inspect, retain and function")
    add("variants", cmd_variants, "step")
    s = add("lib", cmd_lib)
    s.add_argument("args", nargs="*")
    s = add("lint", cmd_lint, "script")
    s.add_argument("--info", action="store_true")
    s = add("new", cmd_new, "script")
    s.add_argument("--title")
    add("partsjson", cmd_partsjson, "step")
    s = add("sc", cmd_sc)
    s.add_argument("action", choices=("show", "dashboard", "sync", "check", "notes", "resolve", "selection", "serve"))
    s.add_argument("model", nargs="?")
    s.add_argument("note", nargs="?")
    s.add_argument("--reason", default="done")
    s.add_argument("--all", action="store_true", help="notes: closed ones too")
    s.add_argument("--motion", action="store_true", help="sync: derive motion.json first, go on only when it changed")
    s = add("pdf", cmd_pdf, "path")
    s.add_argument("--pages", default="1-5", help="e.g. 1-3 or 2,4")
    s.add_argument("--dpi", type=int, default=110)
    s = add("collide", cmd_collide, "step")
    s.add_argument("--limit", type=float, default=0.5)
    s.add_argument("--parts", nargs="*")
    add("holes", cmd_holes, "step", "part")
    add("dist", cmd_dist, "step", "a", "b")
    s = add("section", cmd_section, "step", "plane")
    s.add_argument("--parts", nargs="*")
    add("mass", cmd_mass, "step")
    s = add("set", cmd_set, "step", "scope")
    s.add_argument("name", nargs="?", help="part name / prefix (parts, motion) or the first key=value (model)")
    s.add_argument("items", nargs="*", help="key=value ... (motion: the kind first, then key=value)")
    s = add("query", cmd_query, "step")
    s.add_argument("questions", nargs="+", help='"bbox PART" "dist A B" "faces P >Z" "at x,y,z" ... (see cadtools/query.py)')
    s = add("verify", cmd_verify, "step")
    s.add_argument("--level", type=int, default=2)
    s.add_argument("--limit", type=float, default=0.2)
    s.add_argument("--process", default="print")
    s.add_argument("--fem")
    s.add_argument("--max-parts", type=int, default=12)
    s = add("doctor", cmd_doctor, "script")
    s.add_argument("--workers", type=int)
    s.add_argument("--traceback-file", help="the failure already seen; skips re-running the script to see it")
    s = add("std", cmd_std)
    s.add_argument("args", nargs="*")
    s.add_argument("--step", action="store_true", help="also write a cached STEP")
    s = add("motion", cmd_motion, "step")
    s.add_argument("--force", action="store_true", help="overwrite a hand-written motion.json")
    add("vendor", cmd_vendor, "step")
    add("attach", cmd_attach, "step")
    add("access", cmd_access, "step")
    s = add("inspect", cmd_inspect, "step")
    s.add_argument("--level", type=int, default=1, help="0 contacts only (hook), 1 + gaps up to 20 mm and the "
                   "check families, 2 + expectations and unexplained parts of the understanding")
    s.add_argument("--top", type=int, default=8)
    s.add_argument("--waive", help="accept finding Fn of the last report as intended (needs --reason)")
    s.add_argument("--reason")
    s.add_argument("--images", action="store_true", help="a picture of every open fault (parts red)")
    s = add("review", cmd_review, "step")
    s.add_argument("--level", type=int, default=2)
    s.add_argument("--reset", action="store_true")
    s.add_argument("--no-images", action="store_true")
    s = add("scan", cmd_scan, "step")
    s.add_argument("--max-images", type=int, default=150)
    s = add("understand", cmd_understand, "step")
    for fl in ("--prepare", "--ingest", "--library", "--force"):
        s.add_argument(fl, action="store_true")
    s = add("ask", cmd_ask, "step")
    s.add_argument("question", nargs="+", help='"holds X" | "without X" | "why X" | "where X" | "line X"')
    s = add("contract", cmd_contract, "step")
    s.add_argument("--faults", action="store_true", help="only the parts whose contract geometry does not prove")
    s = add("hotspots", cmd_hotspots, "step")
    s.add_argument("--top", type=int, default=12)
    s.add_argument("--images", action="store_true", help="a close-up per spot (parts red) for the visual-critic")
    s = add("mutate", cmd_mutate, "step")
    s.add_argument("--classes", default="T1,T5,T6,E,T7,T8", help="fault classes to seed (T1,T5,T6,E,T7,T8)")
    s.add_argument("--max", type=int, default=3, help="mutations per class")
    add("retain", cmd_retain, "step")
    add("joints", cmd_joints, "step")
    add("function", cmd_function, "step")
    add("stack", cmd_stack, "step", "part")
    s = add("fem", cmd_fem, "step", "part")
    s.add_argument("--fix", action="append", required=True)
    s.add_argument("--load", action="append", default=[])
    s.add_argument("--material")
    s.add_argument("--elements", type=int, default=60000)
    s.add_argument("--gravity", action="store_true")
    s = add("dfm", cmd_dfm, "step", "part")
    s.add_argument("--process", default="print", choices=["print", "mill", "mould"])
    s.add_argument("--min-wall", type=float)
    s.add_argument("--up", default="0,0,1")
    s.add_argument("--samples", type=int, default=6000)
    s = add("optimize", cmd_optimize, "script")
    s.add_argument("--vary", action="append", required=True)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--minimize")
    g.add_argument("--maximize")
    s.add_argument("--subject", action="append")
    s.add_argument("--fem")
    s.add_argument("--budget", type=int, default=30)
    s.add_argument("--workers", type=int)
    s.add_argument("--apply", action="store_true")
    s = add("views", cmd_views, "step")
    s.add_argument("--highlight", nargs="*")
    s.add_argument("--size", type=int, default=900)
    s.add_argument("--focus", nargs="*", help="frame these parts (detail view; the others grey, cut to the frame)")
    s.add_argument("--margin", type=float, help="--focus: room around the parts [mm] (default max(10, half their size))")
    s.add_argument("--clip", help='cut the model by a plane: "x<=120", "z>=-5" (a cutaway)')
    s = add("bom", cmd_bom, "step")
    s.add_argument("--stock", type=float, default=6000.0, help="length of a bar [mm]")
    s.add_argument("--kerf", type=float, default=3.0, help="one saw cut [mm]")
    s.add_argument("--set", type=int, default=1, help="how many machines are built")
    s.add_argument("--csv")
    s.add_argument("--html", help="a page to print")
    s.add_argument("--lang", choices=("en", "cs"), default="en")
    s = add("assembly", cmd_assembly, "step")
    s.add_argument("--base", help="the part everything is put on (default: the largest)")
    s.add_argument("--write", action="store_true", help="<model>.explode.json for the viewer: play the disassembly, exploded view")
    s.add_argument("--limit", type=int, default=60, help="steps in the answer")
    add("reach", cmd_reach, "step")
    s = add("hazard", cmd_hazard, "step")
    s = add("guide", cmd_guide, "step")
    s.add_argument("--out")
    s.add_argument("--lang", choices=("en", "cs"), default="en")
    s = add("work", cmd_work, "step")
    s.add_argument("part")
    s.add_argument("--out")
    s.add_argument("--lang", choices=("en", "cs"), default="en")
    s = add("make", cmd_make, "step")
    s.add_argument("parts", nargs="*")
    s.add_argument("--full", action="store_true", help="every figure")
    s = add("loads", cmd_loads, "step")
    s.add_argument("--draft", action="store_true", help="write a first list of loads by what the model is, to be corrected")
    s.add_argument("--full", action="store_true", help="every part under every load")
    s.add_argument("--out", nargs="?", const="", help="an HTML page with a picture of the weakest part under each load")
    s.add_argument("--lang", choices=("en", "cs"), default="en")
    s = add("gap", cmd_gap, "step")
    s.add_argument("faces", nargs=2, help='two faces: "COVER zmin" "BEARING zmax", or "PART z=12.5"')
    s = add("effort", cmd_effort, "step")
    s.add_argument("--full", action="store_true")
    s = add("stand", cmd_stand, "step")
    s.add_argument("--load", action="append", metavar="PART=KG", help="a weight on top of a part (a drawer that is full, a person on a seat); repeat")
    s = add("unfold", cmd_unfold, "step", "part")
    s.add_argument("--out", help=".dxf: CUT = outline and holes, BEND = bend lines")
    s = add("fits", cmd_fits, "step")
    s.add_argument("part", nargs="?")
    s = add("drawing", cmd_drawing, "step")
    s.add_argument("parts", nargs="*", help="part names; none = every made part, a page each")
    s.add_argument("--out", help=".svg or .dxf of one part, .html of several to print")
    s.add_argument("--sheet", choices=("A4", "A3", "A2"))
    s.add_argument("--assembly", action="store_true", help="the whole model: a picture in space with item numbers and the parts list")
    s.add_argument("--exploded", action="store_true", help="the same, taken apart")
    s.add_argument("--lang", choices=("en", "cs"), default="en")
    s = add("app", cmd_app)
    s.add_argument("model", nargs="?")
    s.add_argument("--shortcut", action="store_true", help="an icon on the desktop (only when the person asks)")
    s.add_argument("--no-window", action="store_true", help="only the server; prints the address")
    s = add("photo", cmd_photo, "step")
    s.add_argument("--view", default="hero", help="hero|front|back|left|right|top|low or AZIMUTH,ELEVATION [deg]")
    s.add_argument("--look", default="studio", choices=["studio", "dark", "warm"])
    s.add_argument("--finish", nargs="*", help='"PART=gloss #c8442b" "KNOB=rubber" (name prefixes)')
    s.add_argument("--focus", help="only parts whose name begins with this")
    s.add_argument("--size", type=int, default=1000)
    s.add_argument("--draft", action="store_true", help="small and quick, for the rounds of a design")
    s.add_argument("--samples", type=int, default=256, help="at most; it stops earlier when the noise is low")
    s.add_argument("--out")
    s = add("form", cmd_form, "action", "step")
    s.add_argument("--part")
    s.add_argument("--plane", help='fairness of the section in a plane, e.g. "Z=10"')
    s.add_argument("--pull", default="0,0,1", help="draft: mould pull direction")
    s.add_argument("--min", type=float, default=1.0, help="draft: minimum degrees")
    s.add_argument("--g1", type=float, default=1.0, help="continuity: G1 angle tolerance [deg]")
    s.add_argument("--g2", type=float, default=15.0, help="continuity: G2 curvature gap tolerance [%%]")
    s.add_argument("--ref", help="silhouette / compare: reference image")
    s.add_argument("--az", type=float, help="compare: camera azimuth from +X towards +Y [deg] (default: fitted)")
    s.add_argument("--el", type=float, help="compare: camera elevation [deg] (default: fitted)")
    s.add_argument("--persp", type=float, help="compare: camera distance in model sizes, 0 = orthographic (default: fitted)")
    s.add_argument("--view", default="front", choices=["front", "top", "right"])
    s.add_argument("--size", type=int, default=1200)
    s.add_argument("--axis", default="x", choices=["x", "y", "z"], help="sections: slicing axis")
    s.add_argument("--n", type=int, default=9, help="sections: number of stations")
    s.add_argument("--fit", action="store_true", help="sections: fit a superellipse St(...) to each section")
    s = add("export", cmd_export, "model")
    s.add_argument("--format", default="step", choices=sorted(__import__("export").FORMATS))
    s.add_argument("--quality", default="normal", choices=("coarse", "normal", "fine"))
    s.add_argument("--out")
    s = add("convert", cmd_convert, "step")
    s.add_argument("--out")
    s.add_argument("--force", action="store_true", help="replace an existing target folder")
    s = add("index", cmd_index)
    s.add_argument("folders", nargs="*")
    s = add("where", cmd_where, "model")
    s.add_argument("words", nargs="+")
    s.add_argument("--json", action="store_true")
    s = add("point", cmd_point, "model")
    s.add_argument("places", nargs="*", help='PART or PIN_* or x,y,z, with words: "B=PART: this rib gets thicker"')
    s.add_argument("--say", default="", help="one sentence over the places")
    s.add_argument("--ask", action="store_true", help="the person answers by clicking one of them")
    s.add_argument("--variants", action="store_true", help="the variants M@label side by side: which one, what to take from the others")
    s.add_argument("--clear", action="store_true")
    s = add("notes", cmd_notes, "model")
    s.add_argument("--all", action="store_true", help="done and hidden ones too")
    s = add("note", cmd_note, "model")
    s.add_argument("pin", help="the pin's number or the Note ID")
    s.add_argument("state", choices=("done", "ask", "doing", "open"))
    s.add_argument("text", nargs="*", help="what you did, or the question")
    s = add("retrace", cmd_retrace, "step")
    s.add_argument("part", nargs="?", help="one part of an assembly")
    s.add_argument("--out", help="the script (default: <name>_param.py beside the model)")
    s.add_argument("--json", action="store_true")
    s = add("change", cmd_change, "model")
    s.add_argument("changes", nargs="+", help='NAME=VALUE, or FILE.py:LINE "old text" "new text"; as many as belong to one build')
    s.add_argument("--env", action="append", default=[], help="NAME=VALUE for the script (default: as its last build had), or none")
    add("standard", cmd_standard, "step")
    s = add("setup", cmd_setup)
    s.add_argument("--fix", action="store_true", help="install missing packages, create the app folder and its lib copy")
    s = add("can", cmd_can)
    s.add_argument("words", nargs="*")
    s.add_argument("--full", action="store_true", help="the whole live inventory as one page")
    s = add("find", cmd_find)
    s.add_argument("query", nargs="+")
    s.add_argument("-k", type=int, default=6)
    s = add("self-enhance", cmd_self_enhance, "action")
    s.add_argument("id", nargs="?")
    s.add_argument("--cat", default="")
    s.add_argument("--what", default="")
    s.add_argument("--cause", default="")
    s.add_argument("--fix", default="")
    s.add_argument("--proposal", default="")
    s.add_argument("--benefit", default="", help="what gets better once the proposal is built")
    s.add_argument("--target", default="other")
    s.add_argument("--cost", type=int, default=1)
    s.add_argument("--project", default="")
    s.add_argument("--sev", default="")
    s.add_argument("--theme", default="")
    s.add_argument("--open", action="store_true")
    s.add_argument("--last", type=int, default=15)
    s.add_argument("--days", type=int, default=90)
    s.add_argument("--note", default="")
    s.add_argument("--limit", type=int, default=12)
    s.add_argument("--status", default="")
    s.add_argument("--kind", default="")
    s.add_argument("--title", default="")
    s.add_argument("--effort", default="")
    s.add_argument("--no-scripts", action="store_true", help="analyze: skip the script corpus scan")
    s.add_argument("--rejected", action="store_true")
    s.add_argument("--area", default="", help="learn / lessons: the area slug (sc-mechanisms, sheet-metal, ...)")
    s.add_argument("--into", default="", help="learn: the plugin file the lesson is written in")
    s.add_argument("--tool", default="", help="learn: the plugin path of the script or function that measured it")
    s.add_argument("--evidence", default="", help="learn: the numbers and how they were measured")
    s.add_argument("--when", default="", help="learn: the situation in which a session must know it")
    s.add_argument("words", nargs="*", help="cases: search words")
    s.add_argument("--tried", action="append", default=[], help="solved: what was tried and did not help (repeat)")
    s.add_argument("--test", default="", help="solved: the regression test that guards the fix")
    s.add_argument("--failed", action="store_true", help="solved: the recorded fix did not hold, reopen the case; "
                                                         "recipe ID: a step was wrong (say which in --evidence)")
    s.add_argument("--step", action="append", default=[], help="recipe: one step (repeat, in order)")
    s.add_argument("--pitfall", action="append", default=[], help="recipe: what goes wrong (repeat)")
    s.add_argument("--worked", action="store_true", help="recipe ID: it was followed and worked")
    s.add_argument("--dismiss", action="store_true", help="solved: not a real problem (a planned failing test step)")
    a = p.parse_args(argv)
    try:
        from cadtools import install
        install.sync()  # ~/.CAD4Ai/lib follows this plugin version (model scripts import from there)
    except Exception:  # noqa: BLE001
        pass
    if a.cmd != "convert" and isinstance(getattr(a, "step", None), str):
        from cadtools import native  # one spelling of a native model (folder / trailing separator / manifest)
        if native.is_native(a.step):
            a.step = native.folder_of(a.step)
    # stdout carries only what the command answers: a JSON command's stdout stays one JSON document that a pipe
    # can parse (library prints, warnings go to stderr); a text command (summary, lint, after) prints as before
    import io
    real, buf = sys.stdout, io.StringIO()
    core.OUT = real
    sys.stdout = buf
    try:
        a.fn(a)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        core.emit({"ok": False, "error": f"{type(e).__name__}: {e}"})
        sys.exit(1)
    finally:
        sys.stdout = real
        core.OUT = None
        text = buf.getvalue()
        if text:
            (sys.stderr if core.EMITTED else real).write(text)
            (sys.stderr if core.EMITTED else real).flush()


if __name__ == "__main__":
    main()
