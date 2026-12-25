# Organic shapes from a cage (`cadtools.subd`)

For everything that branches, returns into itself or swells freely: handles, spouts, grips, figures, transitions between bodies. The
result is an exact B-spline solid: drill it, seat parts in it, export STEP. One axis with changing sections (remote, mouse, bottle) is
quicker with `form.Loft`.

## How it works
A cage is a rough body of a few dozen points. Smoothing pulls the surface inside it, so the cage is bigger than the part:
`c.size()` gives the real box, `solid(through=True)` makes the surface pass through the points instead. Few points = calm surface;
add points only where the shape needs them (`loop`, `inset`). Build the cage from the big form to the small one, look at it, move points.

```python
from cadtools import subd as S
c = S.revolve([(45, 0), (72, 0), (75, 45), (70, 100), (50, 160), (47, 200), (48, 224)], n=12)   # turned; a flat end = two rings
c = S.box((80, 60, 120), div=(3, 2, 4), at=(0, 0, 60))
c = S.tube([((0, 0, 0), 20), ((0, 0, 60), (16, 12)), ((40, 0, 90), 10)], n=8)                   # along a spine, (across, along)
c = S.blocks({(0, 0, 0), (1, 0, 0), (1, 1, 0)}, X, Y, Z)                                        # any branched body from blocks

c.warp(lambda x, y, z: (x * (1 - z / 500), y, z))               # shape all points by a function (taper, bend, bulge, twist)
c.move(lambda x, y, z: z > 100, (0, 0, 10))                     # points by a condition; soft=40 lets the others follow
f = c.face((40, 0, 90), "+x")                                   # the face nearest to a point that looks that way
c.extrude(f, 30, scale=.7, rotate=("y", 20))                    # pull a branch; again for the next piece
c.handle(fa, fb, [(75, 0, 95), (75, 0, 40)], size=(16, 20), inset=.7)     # a tube from face to face, melted into the body
c.loop((40, 30, 50), "+z", .5)                                  # one more ring of points
c.crease(c.ring(0), 2)                                          # rim at z = 0: 1..4 = ever tighter, S.SHARP = a real edge
c.mirror("x")                                                   # build one half (faces on x = 0 disappear)

c.tune("BODY")           # the person can pull the points in the viewer; keep this line before solid() / shell() / layer()
b = c.solid()            # b.solid, b.valid, b.kink [deg]: 0 on regular nets, 1..2 where a branch starts, more = look there
cup = c.shell(2.5, core=before_handle, open_z=195)              # even wall, handles stay solid; cup.wall = measured (min, median)
ribs = c.solid(levels=5, texture=lambda p, n: .6 * math.cos(24 * math.atan2(p[1], p[0])))   # height over the surface [mm]
zone = c.faces(lambda x, y, z: 20 < x < 100)              # a soft grip, coloured panel, display window: two bodies that fit without
body, skin = c.layer(zone, 2.2, texture=fn, levels=5)      # a gap and without a boolean (body with a pocket, the layer in it)

c = S.skin({"foot": (0, 0, 0), "k": (0, 0, 30), "a": (-20, 0, 60), "b": (22, 0, 58)},            # nodes and struts become one body with
           [("foot", "k"), ("k", "a"), ("k", "b")], {"foot": 8, "k": 6, "a": 3, "b": 3}, "flat")   # melted joints: bracket, tree, frame
c = S.lattice((0, 0, 0), (30, 30, 30), 10, .9, "bcc", inside=lambda x, y, z: ...)                 # cubic | bcc | diamond, for printing
```
`skin` keeps the radius (a straight strut: 0.1 %) and names a strut that is too short for its joints. `lattice(...).solid(levels=2)`: 27 cells 8 s,
32 with a frame 23 s; joined to a plate by an ordinary union (6 s for 27 cells). The struts of bcc and diamond stand 35 deg over the bed: short thin ones usually print without supports (not tried here). Bigger fillings
belong to the slicer. A lattice in a housing: struts that end a little inside the wall, then union.

Seat other parts exactly: build them a little into the body and cut with it, `handle.cut(body)`. Worked example with five parts:
`examples/konvice/konvice.py`; a grip with finger grooves and a ribbed rubber layer: `examples/rukojet/rukojet.py`.

## Let the person pull it
`c.tune("BODY", loc=...)` (name of the part, its `cq.Location` when it is not at the origin) opens the Shape tab of the viewer: drag a cage
point, neighbours and the mirrored side can follow, the surface follows at once, "Build the model" runs the script. No tokens. The pulls are kept in
`<script>.cage.json` beside the script and applied by `tune` in every build, also after you change the script: do not delete the file
and do not copy its numbers into the script. When a person describes a shape in many small corrections, point them to this tab.

## From a picture, a mesh or a Blender file
- `S.from_views("front.png", "side.png", height=180)`: silhouettes (dark on plain light, or a transparent background) become a body;
  handles and spouts get a round section by their own width. With the front alone it is blown up like a balloon (`depth=60`): a bird,
  a toy, a logo. A start to shape further, hollows and faces are not in an outline.
- `S.from_mesh("scan.stl", cells=12)`: any closed mesh (sculpted, scanned, generated) becomes a cage and a solid by itself. Read
  **both** numbers: `c.fit_error` (surface to mesh) and `c.fit_missed` (mesh to surface). Lost ears and thorns show only in the
  second; more `cells` bring them back (a head: 12 blocks missed 2.0 mm, 26 blocks 0.27 mm, 45 s).
- `cage.fit(mesh)`: your own cage pulled onto a mesh; cleaner faces than the automatic one.
- `S.from_blend("x.blend")`: the objects' cages before their Subdivision modifier, with creases, as CAD (metres become mm; this one needs
  Blender on the PC, nothing else here does).
  `cage.save("x.obj")` goes the other way.

## Look at it
`cad4ai photo M [--view=-58,14] [--look studio|dark|warm] [--finish "BODY=gloss #e8e6e0" "GRIP=rubber"]` is a studio photograph (our own
path tracer: `--draft` about 8 s, full size 25 s; the first one after an update compiles for a minute). Judge proportions, highlights and joints there, `views` is for measures. The first
version is never the last: the kettle needed two rounds (a base like a tyre, a handle that only leaned on the body).

## Limits
- `shell(open_z=95)`: let the cage run on well above the rim (to 125, say); a rounded top just over it folds inwards and is refused.
- A wall thicker than the shape allows is refused with the place ("folds the surface near ..."): keep that branch solid with `core=`.
- Blocks or faces that touch only along an edge are refused. The hole of a handle needs a few cage faces around it.
- Fine lettering, sharp technical details: normal CAD on top of the finished solid.
