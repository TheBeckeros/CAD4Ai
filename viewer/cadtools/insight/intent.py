"""<model>.intent.md: what the design is for, written by the user or proposed by Claude and confirmed.

Free text for people plus one fenced block the tools read:

    ```json intent
    {"up": [0, 0, 1], "anchor": ["FRAME*"], "purpose": "...", "users": ["..."], "scenarios": ["..."],
     "must_not": ["..."], "variants_differ_in": ["INSUL*"]}
    ```

up: gravity direction reversed (null = no gravity, e.g. a hand-held product); anchor: name patterns (fnmatch) of the
parts that hold the design in use. A variant <name>@<label> falls back to <name>.intent.md.
"""
import json
import os
import re

from .. import core

_BLOCK = re.compile(r"```json\s+intent\s*\n(.*?)```", re.S)
DEFAULT = {"up": [0, 0, 1], "anchor": [], "purpose": "", "users": [], "scenarios": [], "must_not": [],
           "variants_differ_in": []}


def path_of(step):
    return core.side_base(step) + ".intent.md"


def read(step):
    base = core.side_base(step)
    for cand in dict.fromkeys((base, core.variant_base(base))):
        p = cand + ".intent.md"
        try:
            with open(p, encoding="utf-8") as fh:
                txt = fh.read()
        except OSError:
            continue
        d = json.loads(json.dumps(DEFAULT))
        d["path"] = p
        m = _BLOCK.search(txt)
        if m:
            try:
                d.update(json.loads(m.group(1)))
            except ValueError as e:
                d["error"] = f"the json intent block is not valid JSON: {e}"
        d["text"] = _BLOCK.sub("", txt).strip()[:4000]
        return d
    d = json.loads(json.dumps(DEFAULT))
    d["missing"] = True
    return d


def write(step, data, text=""):
    """Write an intent file (used when Claude proposes one and the user confirms it)."""
    p = path_of(step)
    keep = {k: data[k] for k in DEFAULT if k in data}
    body = (text.strip() + "\n\n" if text else "") + "```json intent\n" + json.dumps(keep, ensure_ascii=False, indent=1) + "\n```\n"
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(body)
    return os.path.abspath(p)
