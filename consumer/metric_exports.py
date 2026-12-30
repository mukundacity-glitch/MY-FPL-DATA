"""Stable metric exports from the verified master forecast, not another model."""
import argparse
import csv
from collections import defaultdict
from math import isfinite
import hashlib
import json
from pathlib import Path
import tempfile
try:
    from .verify_forecast import validate
except ImportError:
    from verify_forecast import validate

WEEKLY = {
    "xpts": ("analytical_xpts", "expected_fpl_points"),
    "xmins": ("expected_minutes", "minutes"),
    "xg": ("expected_goals", "goals"),
    "xa": ("expected_assists", "assists"),
    "starting_probability": ("start_any_probability", "probability_0_to_1"),
    "appearance_any_probability": ("appearance_any_probability", "probability_0_to_1"),
    "sixty_any_probability": ("sixty_any_probability", "probability_0_to_1"),
    "points_std": ("points_std", "expected_fpl_points_std"),
    "p10": ("p10_points", "expected_fpl_points_quantile"),
    "p50": ("p50_points", "expected_fpl_points_quantile"),
    "p90": ("p90_points", "expected_fpl_points_quantile"),
    "p_10plus": ("p_10plus", "probability_0_to_1"),
    "p_15plus": ("p_15plus", "probability_0_to_1"),
    "p_min_0": ("p_min_0", "probability_0_to_1"),
    "p_min_1_59": ("p_min_1_59", "probability_0_to_1"),
    "p_min_60_89": ("p_min_60_89", "probability_0_to_1"),
    "p_min_90": ("p_min_90", "probability_0_to_1"),
    "congestion_factor": ("congestion_factor", "factor_0_to_1"),
    "rest_days": ("rest_days", "days"),
}

def ranked_points(weekly, roster, *, differential=False):
    """Rank the same xPts by GW; no separate predictive formula or ownership proxy."""
    ownership = {r["player_id"]:r["ownership_percent"] for r in roster}
    if len(ownership)!=len(roster) or any(type(v) not in (int,float) or
            not isfinite(v) or not 0 <= v <= 100 for v in ownership.values()):
        raise ValueError("Invalid official overall ownership")
    groups = defaultdict(list)
    for r in weekly:
        own=ownership[r["player_id"]]
        if differential and own>=10:
            continue
        groups[r["gameweek"]].append(dict(player_id=r["player_id"],gameweek=r["gameweek"],
            coverage=r["coverage"],overall_ownership_percent=own,
            expected_points=r["analytical_xpts"],expected_minutes=r["expected_minutes"],rank=None))
    rows=[]
    for gw, group in sorted(groups.items()):
        valid=[r for r in group if r["coverage"]=="complete" and
               r["expected_points"] is not None and r["expected_minutes"] is not None]
        for i,r in enumerate(sorted(valid,key=lambda r:(-r["expected_points"],-r["expected_minutes"],r["player_id"])),1):
            r["rank"]=i
        rows.extend(sorted(group,key=lambda r:(r["rank"] is None,r["rank"] or 0,r["player_id"])))
    return rows

FIXTURE = {
    "defcon": ("defcon_points", "expected_fpl_defcon_points_per_fixture"),
    "defcon_probability": ("defcon_probability", "probability_0_to_1"),
    "defcon_contributions": ("defcon_expected_contributions", "expected_defensive_contributions"),
    "appearance_probability": ("appearance_probability", "probability_0_to_1"),
    "sixty_minute_probability": ("sixty_minute_probability", "probability_0_to_1"),
    "availability_probability": ("availability_probability", "probability_0_to_1"),
    "player_clean_sheets": ("clean_sheet_earning_probability", "probability_0_to_1"),
    "bonus_points": ("bonus_points", "expected_fpl_bonus_points_per_fixture"),
    "p_min_0_fixture": ("p_min_0", "probability_0_to_1"),
    "p_min_90_fixture": ("p_min_90", "probability_0_to_1"),
}

def metric_views(doc):
    tables = doc["tables"]
    weekly = tables["player_gameweek"]
    for name, (field, unit) in WEEKLY.items():
        yield name, unit, [dict(player_id=r["player_id"], gameweek=r["gameweek"],
              coverage=r["coverage"], value=r.get(field)) for r in weekly]
    yield "xgi", "goal_involvements", [
        dict(player_id=r["player_id"], gameweek=r["gameweek"], coverage=r["coverage"],
             value=None if r["expected_goals"] is None or r["expected_assists"] is None
             else r["expected_goals"]+r["expected_assists"]) for r in weekly]
    for name,(field,unit) in FIXTURE.items():
        yield name,unit,[
            dict(player_id=r["player_id"],fixture_id=r["fixture_id"],
                 gameweek=r["gameweek"],value=r.get(field))
            for r in tables["player_fixture"]]
    yield "ownership", "official_overall_ownership_percent", [
        dict(player_id=r["player_id"],value=r["ownership_percent"]) for r in doc["roster"]]
    yield "captaincy", "rank_by_expected_points_not_captaincy_prediction", ranked_points(weekly,doc["roster"])
    yield "differentials", "rank_by_expected_points_ownership_below_10_percent", ranked_points(weekly,doc["roster"],differential=True)
    team = tables["team_fixture"]
    for name, unit, fields in (
        ("fdr", "difficulty_1_to_5", ("attack_fdr", "defence_fdr", "overall_fdr")),
        ("clean_sheets", "probability_0_to_1", ("clean_sheet_probability",)),
        ("team_goals", "expected_goals", ("model_lambda",)),
    ):
        rows = []
        for r in team:
            for side, other in (("home", "away"), ("away", "home")):
                vals = {}
                for field in fields:
                    key = side+"_"+field if field=="clean_sheet_probability" else field+"_"+side
                    vals[field] = r[key]
                rows.append(dict(fixture_id=r["fixture_id"], gameweek=r["gameweek"],
                    team_id=r[side+"_team_id"], opponent_id=r[other+"_team_id"],
                    venue=side, **vals))
        yield name, unit, rows
    yield "match_probabilities", "probability_0_to_1", [
        {k:r[k] for k in ("fixture_id","gameweek","home_team_id","away_team_id",
                         "home_win_probability","draw_probability","away_win_probability")}
        for r in team]
    yield "player_horizon", "expected_fpl_points", tables["player_horizon"]

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",",":"), allow_nan=False).encode()

def write_views(directory, *, now=None):
    root = Path(directory)
    receipt = validate(root, now=now)
    doc = json.loads((root/"current-predictions.json").read_bytes())
    metadata = {k:receipt[k] for k in ("season","start_gameweek","through_gameweek",
                "calculated_at","target_deadline","forecast_sha256","engine_commit","run_id","run_attempt")}
    metadata["freshness_policy"] = doc.get("metadata", {}).get("freshness_policy")
    target = root/"metrics"
    if target.exists():
        raise ValueError("Metric edition already exists")
    import pyarrow as pa
    import pyarrow.parquet as pq
    with tempfile.TemporaryDirectory(prefix=".metrics-",dir=root) as tmp:
        stage = Path(tmp)/"metrics"
        stage.mkdir()
        manifest = {}
        def write_json(name, obj):
            path = stage/name
            path.write_bytes(canonical(obj))
            manifest[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        for name, unit, rows in metric_views(doc):
            if not rows:
                raise ValueError("Empty metric: "+name)
            write_json(name+".json",dict(metadata=metadata,unit=unit,rows=rows))
            keys = list(rows[0])
            if any(set(r)!=set(keys) for r in rows):
                raise ValueError("Inconsistent metric fields: "+name)
            csv_path = stage/(name+".csv")
            with csv_path.open("w",newline="",encoding="utf-8") as stream:
                writer=csv.DictWriter(stream,fieldnames=keys)
                writer.writeheader()
                writer.writerows(rows)
            parquet_path = stage/(name+".parquet")
            table=pa.Table.from_pylist(rows)
            table=table.replace_schema_metadata({b"forecast_sha256":metadata["forecast_sha256"].encode(),
                                                b"unit":unit.encode()})
            pq.write_table(table,parquet_path)
            if pq.read_table(parquet_path).to_pylist()!=rows:
                raise ValueError("Parquet readback mismatch: "+name)
            for path in (csv_path,parquet_path):
                manifest[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
        decisions=doc["decisions"]
        for name,key in (("wildcard","generic_wildcard_draft"),("free_hit","generic_free_hit_draft"),
                         ("lineups","plans"),("lineup_picks","picks"),
                         ("chip_timing","chip_timing"),
                         ("projected_effective_ownership","projected_effective_ownership"),
                         ("rank_aware_captaincy","rank_aware_captaincy"),
                         ("personal_transfers","personal_transfers")):
            if key not in decisions:
                raise ValueError("Missing hub decision export: "+key)
            write_json(name+".json",dict(metadata=metadata,data=decisions[key],
                                         personalized=key=="personal_transfers"))
        (stage/"manifest.json").write_bytes(canonical(dict(metadata=metadata,sha256=manifest,
             unavailable={"observed_field_effective_ownership":"No verified field EO feed",
                          "personal_transfers":"Requires fresh authorized manager state"},
             freshness=metadata.get("freshness_policy") or {
                 "fresh_max_age_hours": 12,
                 "retain_last_verified_until_deadline": True,
                 "stale_code": "STALE_EDITION"})))
        stage.rename(target)
    return manifest

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    args=p.parse_args()
    print("Verified metric files:",len(write_views(args.directory)))
