# Parts that move: the details

Reference of the skill `cad-tools`; one word per part (`press`, `rotate`, `hinge`, `slide`, `free`, `crank`) covers most models.
Hand-written joints, linkages and animations: skill `cad-motion`.

- Moving parts: put one word in parts.json while modelling, nothing else:
  `"BTN_": {"motion": "press"}`, `"KNOB": {"motion": "rotate"}`, `"LID": {"motion": "hinge"}`,
  `"DRAWER": {"motion": "slide"}`, `"BALL": {"motion": "free"}` for a loose part held by nothing (keys are name
  prefixes, so one line covers all buttons). Only parts that move against the rest of the product in use:
  never screws, nuts, rivets, pins, welded or fixed parts; a door's screws go in its `"with"` list.
  Any other closed loop in one plane (toggle clamp, scissor lift, four or six bars, a lid on two arms): `"HANDLE": {"motion": {"type": "linkage",
  "links": ["ARM_", ["LINK_", "KNOB"], {"part": "SLED", "slide": [1, 0, 0]}]}}` on the body a hand moves. Name every moving body once (a list is one body of
  several parts); the pivots come from the holes they share, pins and rings on them go along, the ends of travel are where something collides
  (`"range": [lo, hi]` of the driver shortens it). It says so when the thing has two ways to move or none: then a link is missing or a pivot too many.
  Draw a toggle a little past its dead centre against its stop. `loads` judges its pins; what bends a pin is the distance between the plates.
  Crank - rod - slider (engine, pump, press): `"CRANK": {"motion": {"type": "crank", "rod": "ROD", "slider": "PISTON"}}`;
  give each of the three its own `subassembly` so pins, rings, bolts, flywheel move along. Parts are linked for dragging;
  never write an animation with a model ("make it work" means links, not an animation).
  In the viewer the user drags a part along its joint (left button) and turns a free part (right button).
  The PC derives axis, pivot, stroke and limits from the geometry and writes `<model>.motion.json` after every
  rebuild (also when the user changes a parameter in the viewer): no motion file to write, no tokens.
  Optional overrides in a dict: `axis` ("X"/"-Z"/[x,y,z]), `origin`, `range` [min,max], `travel`, `max`, `on`
  (carrier part), `drive` {"part", "ratio"}, `group`. The hook prints the derived joints in one line; check it.
  Doors and lids: `"with": ["DOOR_"]` carries the leaf, lock, screws, seal (or give them the door's own
  `subassembly`); `"home": 80` when the model is saved open; `"pin": "HINGE_PIN"` only if the axis comes out
  wrong (it is found from the knuckle bore on the fixed pin). Buttons: put `press` on the cap, not the switch.
  All solids of one part (`KNOB#1`, `KNOB#2`) move as one joint.
  Stacked axes (portal: gantry X carries carriage Y carries slide Z): every axis its own `slide` key with
  `"on": "<carrier part>"` and a `with` that does NOT reach a part that has its own joint (the hook warns:
  such a joint is dropped). Energy chains: `parts.json` top level `"chains": [spec]` from `cadtools.echain`
  (`lay_chain` returns the spec); the viewer re-lays the links and bends the cables when the axis moves.
