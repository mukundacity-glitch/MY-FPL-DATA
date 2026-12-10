"""Regenerate CSS/TS exports from canonical JSON."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def generate():
    t = json.loads((ROOT / "design_tokens.json").read_text())
    v = [f"  --vx-{k.replace('_', '-')}: {x};" for k, x in t["colors"].items()]
    for h in t["heatmap"]:
        v += [f"  --vx-tier-{h['tier']}-bg: {h['bg']};", f"  --vx-tier-{h['tier']}-fg: {h['fg']};"]
    v += [f"  --vx-font-{k}: {t['typography'][k]};" for k in ("display", "body", "numeric")]
    (ROOT / "theme.css").write_text(":root {\n" + "\n".join(v) + "\n}\n.vx-numeric { font-variant-numeric: tabular-nums; }\n")
    colors = dict(t["colors"])
    colors.update({f"fdr{h['tier']}": {"DEFAULT": h["bg"], "ink": h["fg"]} for h in t["heatmap"]})
    theme = {"colors": colors, "fontFamily": {k: t["typography"][k].split(", ") for k in ("display", "body", "numeric")}}
    (ROOT / "tailwind.tokens.ts").write_text("// Generated from design_tokens.json; use via theme.extend.\nexport const vortexTheme = " + json.dumps(theme, indent=2, ensure_ascii=False) + " as const;\n")

if __name__ == "__main__":
    generate()
