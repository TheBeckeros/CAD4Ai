# Trial designs

One thing designed from a sentence with the plugin's own tools, then **every line the checks say about it read as the workshop and the user would**. Found
more faults of the tools in one night (2026-12-28) than the tests did: a test asks what its author thought of, a design runs into the rest.

```
python benchmark/trials/run.py [name ..]        # builds, runs all checks, says what is missing and how long it took
TRIAL_SAY=1 python benchmark/trials/run.py lamp  # every line they say: read it, a wrong line is a bug
```

| Trial | What it found |
|---|---|
| toggle_clamp | pins judged by shear only; left and right parts "2x like this"; washers put on before their pin; pivots "no moving interface" |
| conveyor | the assembly started from the belt; weldments unknown; hollow sections "milled"; keyways "impossible"; no welds, belts, bearings, keys judged; no tolerance chain; 71 s of `loads` |
| cabinet | no wood: strength, screws, dowels, sawing plan; screws took the shelf's material |
| lamp | no way to balance an arm; a coiled spring made a check hang for minutes; wood looked like one block |
| gear_train | `gear_pair` tooth on tooth for an odd second gear; forces of the mesh taken from random contact points |
| gearbox | a keyseat judged by the diameter of another step; no strength for cast iron; `cut(.., "tapped")` unknown. By hand: 2 x 15 Nm / 40 mm = 750 N on the tooth, `loads` says 744 |
| enclosure | sheet metal had only strips, no folded boxes; no strength for DC01, AlMg3, 6060; a hexagon spacer taken for a nut |
| sensor_case | the hook of its lid hits the USB socket: left in, `collide` has to say it |
| plunger_and_lever | springs were posts that carry load |

A new trial: a trade not here yet, one script `<name>.py` that writes `<name>.cad4ai` and its `.parts.json` into `TRIAL_OUT`, optional `<name>.loads.json` beside
it, and its line in `EXPECT` (run.py). Leave a real fault in when a check has to find it, and say so in the script's first lines.
