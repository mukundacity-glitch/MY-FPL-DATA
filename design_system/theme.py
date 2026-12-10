"""Load canonical design tokens; no renderer dependency."""
import json
from pathlib import Path

TOKENS = json.loads(Path(__file__).with_name("design_tokens.json").read_text(encoding="utf-8"))
COLORS = TOKENS["colors"]
FDR = {row["tier"]: (row["bg"], row["fg"]) for row in TOKENS["heatmap"]}
TYPOGRAPHY = TOKENS["typography"]
