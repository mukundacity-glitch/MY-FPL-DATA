"""Fresh shadow plates. Never reuse previous generated boards."""

from math import isfinite
from pathlib import Path
import json

SIZE = (3840, 2160)


def render_fixture_board(root, report, teams, destination, *, regular_font, bold_font):
    """Render the raw FDR research report, preserving missing values and branding."""
    from PIL import Image, ImageDraw, ImageFont

    root, destination = Path(root), Path(destination)
    if report.get("purpose") != "shadow_inference_not_a_backtest":
        raise ValueError("Expected a labelled FDR shadow report")
    rows = report["predictions"]
    if len(rows) % 2 or not 0 < len(rows) <= 20:
        raise ValueError("Expected one to ten complete fixture pairs")
    ids, games = set(), {r["gameweek"] for r in rows}
    if len(games) != 1 or type(next(iter(games))) is not int or not 1 <= next(iter(games)) <= 38:
        raise ValueError("Expected one gameweek")
    tokens = json.loads((root / "design_system/design_tokens.json").read_text())
    colors = tokens["colors"]
    sizes = tokens["typography"]["video_4k_px"]
    zones = tokens["typography"]["safe_zone_4k_px"]
    left, top = zones["horizontal"], zones["vertical"]
    right, bottom = SIZE[0] - left, SIZE[1] - top
    canvas = Image.new("RGB", SIZE, colors["canvas"])
    draw = ImageDraw.Draw(canvas)
    bounds = []

    def label(text, left_edge, center, right_edge, px, *, bold=False, color="text"):
        if not isinstance(text, str) or not text or any(ord(c) < 32 for c in text):
            raise ValueError("Invalid graphic text")
        font = ImageFont.truetype(str(bold_font if bold else regular_font), size=px)
        box = draw.textbbox((left_edge, center), text, font=font, anchor="lm")
        if not (left <= box[0] and top <= box[1] and right_edge >= box[2] and bottom >= box[3]):
            raise ValueError(f"Graphic text does not fit: {text}")
        if any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in bounds):
            raise ValueError(f"Graphic text overlaps: {text}")
        bounds.append(box)
        draw.text((left_edge, center), text, fill=colors[color], font=font, anchor="lm")

    def metric(row, key, *, probability=False):
        value = row[key]
        if value is None:
            return "Not available"
        if type(value) not in (int, float) or not isfinite(value) or value < 0 or probability and value > 1:
            raise ValueError(f"Invalid {key}")
        return f"{value:.0%}" if probability else f"{value:.2f}"

    with Image.open(root / "assets/logo.png") as logo:
        canvas.paste(logo.convert("RGB"), (left, top))
    label("MODEL RESEARCH   /   NOT FOR PUBLICATION", 670, 129, right, sizes["caption"], bold=True, color="brand_gold")
    label(f"GW{next(iter(games))} Fixture Outlook", left, 280, right, sizes["title"], bold=True)
    label("Raw VORTEX FDR challenger · before the deadline", left, 386, right, sizes["table_cell"], color="muted")
    draw.line((left, 496, right, 496), fill=colors["brand_cyan"], width=3)
    columns = (left + 25, 1890, 2320, 2750, 3170, right - 20)
    headings = ("FIXTURE", "HOME GOALS", "AWAY GOALS", "HOME CS", "AWAY CS")
    for a, b, heading in zip(columns, columns[1:], headings):
        label(heading, a, 575, b - 15, sizes["caption"], bold=True, color="brand_cyan")
    for index, (home, away) in enumerate(zip(rows[::2], rows[1::2], strict=True)):
        fid = home["fixture_id"]
        if (fid in ids or fid != away["fixture_id"] or home["venue"] != "H" or away["venue"] != "A"
                or home["team_id"] != away["opponent_id"] or away["team_id"] != home["opponent_id"]
                or home["status"] != "research_only" or away["status"] != "research_only"):
            raise ValueError("Invalid fixture pair")
        ids.add(fid)
        center = 693 + index * 117
        draw.rounded_rectangle((left, center - 52, right, center + 52), radius=15, fill=colors["surface"])
        cells = (f"{teams[home['team_id']]}  vs  {teams[away['team_id']]}",
                 metric(home, "projected_goals"), metric(away, "projected_goals"),
                 metric(home, "cs_probability", probability=True), metric(away, "cs_probability", probability=True))
        for j, (a, b, value) in enumerate(zip(columns, columns[1:], cells)):
            label(value, a, center, b - 15, sizes["table_cell"], bold=j == 0)
    label("CS = clean-sheet probability. Projections are not results or a proven benchmark.", left, 1991, right,
          sizes["caption"], color="muted")
    with destination.open("xb") as stream:
        canvas.save(stream, format="PNG")
    return bounds
