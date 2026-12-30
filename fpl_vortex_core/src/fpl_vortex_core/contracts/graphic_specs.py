"""Resolve reusable 4K template geometry against the canonical design tokens."""
import json
from pathlib import Path


def resolve_template(design_dir, name):
    root = Path(design_dir)
    specs = json.loads((root / "graphic_specs.json").read_text())
    tokens = json.loads((root / "design_tokens.json").read_text())
    template = specs["templates"][name]
    width, height = specs["canvas_px"]
    typography = tokens["typography"]
    safe = typography["safe_zone_4k_px"]
    mx, my = safe["horizontal"], safe["vertical"]
    occupied, slots = set(), {}
    for item in template["slots"]:
        x, y, w, h = item["grid"]
        if not all(type(i) is int for i in (x,y,w,h)) or not (
                0 <= x < x+w <= 12 and 0 <= y < y+h <= 12):
            raise ValueError("Invalid 12-column template geometry")
        cells = {(col,row) for col in range(x,x+w) for row in range(y,y+h)}
        binding = item["binding"]
        if cells & occupied or binding in slots:
            raise ValueError("Overlapping or duplicate template binding")
        occupied.update(cells)
        slots[binding] = {
            "bounds": (mx+(width-2*mx)*x//12, my+(height-2*my)*y//12,
                       mx+(width-2*mx)*(x+w)//12, my+(height-2*my)*(y+h)//12),
            "font_px": typography["video_4k_px"][item["type"]],
        }
    return {"slots": slots, "rule": template["presentation_rule"],
            "typography": typography, "palette": tokens["colors"], "fdr": tokens["heatmap"]}
