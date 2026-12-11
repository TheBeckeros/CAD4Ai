"""The type library and the rule sets of the part contracts (plan P2, P7): DATA, not code. The checks never know a
trade; a trade's knowledge enters only here (and in a model's parts.json), so it can be corrected without touching a
check. A model refers to a type by parts.json "kind" and to a rule set by top-level "rulesets".

TYPES[kind]: default contract of a part of that kind
    role       load-bearing | cover | path | device | fastener | moving | filler | zone | anchor
    needs      media that must arrive at the part through a path of that "medium" (T7)
    fastened   True: the part must be held by a fastener even in a model that has none elsewhere (T1)
    opens      [deg] a hinged part of this kind must open at least this far (T8)
    stroke     [-] a sliding part must travel at least this share of its length (T8)
    service    free space in front of the part for its user / service: {"side": "-Y", "depth": mm} (T8)
RULESETS[name]: rules of the rule engine (rules.py), each with its source; values are the usual ones, a project
with its own standard overrides them with rules in parts.json.
"""

TYPES = {
    # devices: what must be connected
    "appliance": {"role": "device", "needs": ["power"]},
    "motor": {"role": "device", "needs": ["power"]},
    "pump": {"role": "device", "needs": ["power"], "ports": ["suction", "delivery", "power"]},
    "lamp": {"role": "device", "needs": ["power"]},
    "fan": {"role": "device", "needs": ["power"]},
    "heater": {"role": "device", "needs": ["power"]},
    "sensor": {"role": "device", "needs": ["signal"]},
    "control_panel": {"role": "device", "needs": ["power"], "service": {"side": "-Y", "depth": 600}},
    "sink": {"role": "device", "needs": ["water", "drain"]},
    "washing_machine": {"role": "device", "needs": ["power", "water", "drain"]},
    "dishwasher": {"role": "device", "needs": ["power", "water", "drain"]},
    "boiler": {"role": "device", "needs": ["power", "water", "gas"]},
    "radiator": {"role": "device", "needs": ["water"]},
    "valve": {"role": "device"},
    # load-bearing members
    "post": {"role": "load-bearing", "fastened": True},
    "beam": {"role": "load-bearing", "fastened": True},
    "bracket": {"role": "load-bearing", "fastened": True},
    "baluster": {"role": "load-bearing", "fastened": True},
    "shelf": {"role": "load-bearing"},
    # skins
    "cladding_board": {"role": "cover", "fastened": True},
    "panel": {"role": "cover", "fastened": True},
    "tile": {"role": "cover"},
    # moving parts
    "door": {"role": "moving", "opens": 90},
    "lid": {"role": "moving", "opens": 90},
    "hatch": {"role": "moving", "opens": 90},
    "window_sash": {"role": "moving", "opens": 80},
    "drawer": {"role": "moving", "stroke": 0.67},
    # paths
    "cable": {"role": "path", "medium": "power", "class": "flexible"},
    "hose": {"role": "path", "class": "flexible"},
    "pipe": {"role": "path"},
    "duct": {"role": "path"},
    "channel": {"role": "zone"},
    "cable_tray": {"role": "zone"},
}

RULESETS = {
    "railing": [
        {"rule": "max_gap", "kind": "baluster", "max": 110,
         "source": "railings: no clear gap wider than ~110 mm (child safety; check the national standard, "
                   "e.g. CSN 74 3305 120 mm, UK 100 mm)"},
    ],
    "kitchen": [
        {"rule": "min_dist", "a_kind": "hob", "b_kind": "hood", "min": 650,
         "source": "hood makers: >= 650 mm above a gas hob (>= 550 mm electric)"},
    ],
    "ventilation": [
        {"rule": "min_dist", "a_kind": "air_intake", "b_kind": "exhaust", "min": 500,
         "source": "intake and exhaust apart so exhaust air is not drawn back in (typical minimum)"},
    ],
}
