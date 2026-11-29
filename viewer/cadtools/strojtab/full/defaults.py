"""Výchozí vůle tam, kde tabulka nic neříká.  STAV: NÁVRH - ČEKÁ NA SCHVÁLENÍ UŽIVATELEM.

Not from the book. Values are radial (per side) or axial gaps in mm at the model's 0.1 mm resolution.
Where a table gives the value (circlip groove, key, bearing seat, thread), the table wins - these are only
for joints the tables do not cover. Process still open: 'machined' (soustružení/frézování) or 'print' (FDM 3D tisk).
"""
APPROVED = False

# kind: (machined, print, meaning)
GAPS = {
    "fit_nominal":      (0.0, 0.0,  "uložení s tolerancí (H7/g6, H7/k6 ...): jmenovitý průměr, tolerance jen poznámkou"),
    "slide_radial":     (0.1, 0.2,  "posuvný díl v otvoru / na čepu, vůle na stranu"),
    "slide_guide":      (0.1, 0.25, "posuvný díl v drážce / vedení, vůle na stranu"),
    "rotate_radial":    (0.1, 0.2,  "otočný díl na čepu bez ložiska, vůle na stranu"),
    "cover_to_frame":   (0.5, 0.5,  "kryt vůči rámu / skříni, mezera všude"),
    "moving_clearance": (1.0, 1.0,  "pohyblivý díl vůči pevným dílům v celé dráze pohybu, min. mezera"),
    "axial_play":       (0.2, 0.3,  "axiální vůle otočného dílu mezi osazeními"),
    "screw_head_pocket": (0.5, 0.5, "zahloubení pro hlavu šroubu nad průměr hlavy, na stranu"),
    "press_fit":        (0.0, -0.1, "nalisování: model jmenovitě; u 3D tisku díra o 0,1 menší na stranu"),
}


def gap(kind, process="machined"):
    m, p, _ = GAPS[kind]
    return m if process == "machined" else p
