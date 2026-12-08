"""Cross-row arithmetic and temporal gates, in addition to JSON Schema."""
import math
from collections import defaultdict
from . import __doc__ as _unused
from ..ingestion.point_in_time import instant

def close(a, b, label):
    if not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-8):
        raise ValueError(label)

def validate(snapshot, schema):
    from jsonschema import Draft202012Validator, FormatChecker
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(snapshot)
    cutoff = instant(snapshot["data_cutoff_timestamp"])
    if cutoff > instant(snapshot["generated_at"]):
        raise ValueError("Future data cutoff")
    for source in snapshot["sources"]:
        if max(instant(source["observed_at"]), instant(source["effective_at"])) > cutoff:
            raise ValueError("Future source")
    totals = defaultdict(float)
    seen = set()
    for row in snapshot["team_fixture_forecasts"]:
        key = ("team", row["fixture_id"], row["team_id"])
        if key in seen:
            raise ValueError("Duplicate forecast identity")
        seen.add(key)
        if row["win_probability"] is not None:
            close(sum(row[k] for k in ("win_probability", "draw_probability", "loss_probability")), 1, "WDL mass")
        if row["overall_fdr"] is not None:
            close(row["overall_fdr"], (row["attack_fdr"] + row["defence_fdr"]) / 2, "FDR mismatch")
    fixtures = defaultdict(set)
    unavailable = set()
    for row in snapshot["player_fixture_forecasts"]:
        key = ("player", row["fixture_id"], row["player_id"])
        if key in seen:
            raise ValueError("Duplicate forecast identity")
        seen.add(key)
        if row["p_appearance"] is not None:
            if row["p_60_plus"] is None or row["p_start"] is None or max(row["p_60_plus"], row["p_start"]) > row["p_appearance"] + 1e-8:
                raise ValueError("Minutes probability ordering")
        group = (row["player_id"], row["gameweek"])
        fixtures[group].add(row["fixture_id"])
        if row["points"] is None or row["points"]["mean"] is None:
            unavailable.add(group)
        else:
            totals[group] += row["points"]["mean"]
    for row in snapshot["player_gameweek_forecasts"]:
        group = (row["player_id"], row["gameweek"])
        if set(row["fixture_ids"]) != fixtures[group]:
            raise ValueError("Gameweek fixture identity mismatch")
        if row["points"] is not None and row["points"]["mean"] is not None:
            if group in unavailable:
                raise ValueError("Cannot aggregate missing fixture")
            close(row["points"]["mean"], totals[group], "Gameweek expected points mismatch")
    return snapshot
