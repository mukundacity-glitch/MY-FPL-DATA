"""Stable metric exports from the verified master forecast, not another model."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import tempfile
from verify_forecast import validate

WEEKLY = {
    "xpts": ("analytical_xpts", "expected_fpl_points"),
    "xmins": ("expected_minutes", "minutes"),
    "xg": ("expected_goals", "goals"),
    "xa": ("expected_assists", "assists"),
    "starting_probability": ("start_any_probability", "probability_0_to_1"),
}

def metric_views(doc):
    tables = doc["tables"]
    weekly = tables["player_gameweek"]
    for name, (field, unit) in WEEKLY.items():
        yield name, unit, [dict(player_id=r["player_id"], gameweek=r["gameweek"],
              coverage=r["coverage"], value=r[field]) for r in weekly]
    yield "xgi", "goal_involvements", [
        dict(player_id=r["player_id"], gameweek=r["gameweek"], coverage=r["coverage"],
             value=None if r["expected_goals"] is None or r["expected_assists"] is None
             else r["expected_goals"]+r["expected_assists"]) for r in weekly]
    yield "defcon", "expected_fpl_defcon_points_per_fixture", [
        dict(player_id=r["player_id"], fixture_id=r["fixture_id"],
             gameweek=r["gameweek"], value=r["defcon_points"])
        for r in tables["player_fixture"]]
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
                         ("lineups","plans"),("lineup_picks","picks")):
            write_json(name+".json",dict(metadata=metadata,data=decisions[key],personalized=False))
        (stage/"manifest.json").write_bytes(canonical(dict(metadata=metadata,sha256=manifest,
             unavailable={"effective_ownership":"No verified field EO feed",
                          "personal_transfers":"Requires fresh authorized manager state",
                          "differentials":"No selected canonical ranking rule"})))
        stage.rename(target)
    return manifest

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    args=p.parse_args()
    print("Verified metric files:",len(write_views(args.directory)))
