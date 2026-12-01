"""Built-in bounds of cadtools.function: plausible sizes per machine type, to catch unit slips and toy proportions
(not standards). Extend without editing the plugin: ~/.CAD4Ai/function_limits.json or <model>.limits.json, same shape,
{"machines": {"<type>": {"aliases": [...], "rules": [...]}}}; rules are appended.

Rule: label, measure, [part (regex on part names)], [min], [max], [unit], [why], [level warn|fail], [each].
measure: top_z | bottom_z (above the lowest point of the model), size_x|size_y|size_z (box of the matched parts),
grip_dia (smallest extent = round grip cross-section), spread (outermost matched parts, horizontal),
travel (joint range, mm or deg), mass_kg (the whole model, or the matched parts). each: judge every matched part."""
GRIP = "grip(?!cap)|madl|dr[zž]adl"

TABLE = {"machines": {
    "leg_press": {"aliases": ["legpress", "leg press", "legpress45", "noznilis", "nožní lis"], "rules": [
        {"label": "grip diameter", "part": GRIP, "each": True, "measure": "grip_dia", "min": 22, "max": 45,
         "why": "a hand closes round 25-38 mm"},
        {"label": "handle height", "part": GRIP, "measure": "top_z", "min": 250, "max": 1300,
         "why": "within reach of the seat or the standing user"},
        {"label": "machine height", "part": ".", "measure": "size_z", "min": 700, "max": 2100,
         "why": "a room-height product, not a toy or a tower"},
        {"label": "machine mass", "measure": "mass_kg", "min": 60, "max": 1200, "unit": "kg",
         "why": "frame 100-300 kg, with loaded plates up to ~1000 kg"}]},
    "bench": {"aliases": ["lavice", "lavička", "weightbench"], "rules": [
        {"label": "seat height", "part": "seat|sedak|sedák|pad", "measure": "top_z", "min": 330, "max": 560,
         "why": "feet reach the floor: 400-500 mm"},
        {"label": "machine mass", "measure": "mass_kg", "min": 5, "max": 120, "unit": "kg",
         "why": "a bench weighs 10-60 kg"}]},
    "chair": {"aliases": ["židle", "zidle", "stolička", "stool"], "rules": [
        {"label": "seat height", "part": "seat|sedak|sedák", "measure": "top_z", "min": 300, "max": 800,
         "why": "EN 1335: 420-510 mm for an office chair, stools higher"},
        {"label": "machine mass", "measure": "mass_kg", "min": 1.5, "max": 25, "unit": "kg",
         "why": "a chair weighs 3-15 kg"}]},
    "handrail": {"aliases": ["zábradlí", "zabradli", "railing"], "rules": [
        {"label": "rail height", "part": "rail|madlo|handrail", "measure": "top_z", "min": 850, "max": 1250,
         "why": "building codes: 900-1100 mm"},
        {"label": "grip diameter", "part": "rail|madlo|handrail", "each": True, "measure": "grip_dia", "min": 30, "max": 50,
         "why": "graspable: 30-50 mm"}]},
}}
