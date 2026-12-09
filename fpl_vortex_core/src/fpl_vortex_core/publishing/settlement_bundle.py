"""Normalize an authenticated, settled official FPL archive, never a forecast feature feed."""
from hashlib import sha256
import gzip
import json
from math import isfinite
from pathlib import Path

from ..benchmark.fdr_cycle import _write_once, canonical
from ..contracts.fpl_scoring import SEASON
from ..ingestion.official_team_feed import coherent_schedule
from ..ingestion.point_in_time import instant

GW_STATS = ("minutes", "starts", "goals_scored", "assists", "defensive_contribution")
EXPECTED_STATS = ("expected_goals", "expected_assists")
TABLES = {
    "team_dimensions": ("season", "team_id", "name", "short_name"),
    "player_dimensions": ("season", "player_id", "team_id", "name", "position"),
    "settled_fixtures": ("season", "fixture_id", "gameweek", "home_team_id", "away_team_id",
                         "kickoff_utc", "home_goals", "away_goals"),
    "player_gameweek_outcomes": ("season", "gameweek", "player_id", "points", *GW_STATS, *EXPECTED_STATS),
    "player_fixture_outcomes": ("season", "gameweek", "fixture_id", "player_id", "points", "minutes"),
}
STRINGS = {"season", "name", "short_name", "kickoff_utc", "position"}


def _natural(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid official settled count")
    return value


def _unique(items, key):
    result = {}
    for item in items:
        ident = _natural(item[key])
        if ident == 0 or ident in result:
            raise ValueError(f"Invalid or duplicate {key}")
        result[ident] = item
    return result


def normalize(source, *, expected_sha256):
    """Require the caller's independently pinned input identity; preserve unreported values."""
    raw = Path(source).read_bytes()
    if sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Settlement source checksum mismatch")
    doc = json.loads(gzip.decompress(raw))
    observed = instant(doc["source_snapshot_at"])
    generated = instant(doc["generated_at"])
    if doc["schema_version"] != 1 or generated < observed or doc["period"]["season"].replace("–", "-") != SEASON:
        raise ValueError("Unsupported or chronologically invalid settlement archive")
    boot, fixtures = doc["bootstrap"], doc["fixtures"]
    events, _ = coherent_schedule(boot, fixtures, observed=observed)
    if instant(events[1]["deadline_time"]).year != int(SEASON[:4]):
        raise ValueError("Settlement schedule belongs to another season")
    through = _natural(doc["through_gameweek"])
    if not 1 <= through <= 38 or set(doc["live"]) != set(map(str, range(1, through + 1))):
        raise ValueError("Missing or mixed official settlement gameweeks")
    teams = _unique(boot["teams"], "id")
    players = _unique(boot["elements"], "id")
    for p in players.values():
        if type(p["team"]) is not int or p["team"] not in teams or _natural(p["element_type"]) not in (1, 2, 3, 4):
            raise ValueError("Invalid player dimension")
    by_fixture = _unique([r for r in fixtures if r["event"] is not None and r["event"] <= through], "id")
    normalized_fixtures = []
    for fid, fx in sorted(by_fixture.items()):
        kickoff = instant(fx["kickoff_time"])
        if not instant(events[fx["event"]]["deadline_time"]) <= kickoff < observed or fx["finished"] is not True:
            raise ValueError("Unfinished or chronologically invalid settled fixture")
        normalized_fixtures.append(dict(season=SEASON, fixture_id=fid, gameweek=fx["event"],
                                         home_team_id=fx["team_h"], away_team_id=fx["team_a"],
                                         kickoff_utc=kickoff.isoformat(), home_goals=_natural(fx["team_h_score"]),
                                         away_goals=_natural(fx["team_a_score"])))
    fixture_rows, gameweek_rows = [], []
    coverage = {}
    for gw in range(1, through + 1):
        e = events[gw]
        if not (e["data_checked"] is True and e["finished"] is True and instant(e["deadline_time"]) < observed):
            raise ValueError("Official gameweek is not finalized")
        observed_players = _unique(doc["live"][str(gw)]["elements"], "id")
        if not observed_players:
            raise ValueError("Official player outcome roster is missing")
        coverage[str(gw)] = dict(archived_player_rows=len(observed_players),
                                 absent_from_archive_vs_current_dimensions=len(players.keys()-observed_players.keys()),
                                 not_in_current_player_dimensions=len(observed_players.keys()-players.keys()))
        for pid, player in sorted(observed_players.items()):
            stats = player["stats"]
            total, minutes = 0, 0
            for fid, item in sorted(_unique(player["explain"], "fixture").items()):
                if fid not in by_fixture or by_fixture[fid]["event"] != gw:
                    raise ValueError("Player breakdown refers to a different gameweek")
                identifiers = [r["identifier"] for r in item["stats"]]
                if len(set(identifiers)) != len(identifiers) or any(type(r["points"]) is not int for r in item["stats"]):
                    raise ValueError("Malformed official scoring breakdown")
                points = sum(r["points"] for r in item["stats"])
                played = next((_natural(r["value"]) for r in item["stats"] if r["identifier"] == "minutes"), 0)
                if played > 90:
                    raise ValueError("Invalid official fixture minutes")
                total += points
                minutes += played
                fixture_rows.append(dict(season=SEASON, gameweek=gw, fixture_id=fid, player_id=pid,
                                         points=points, minutes=played))
            if type(stats["total_points"]) is not int or total != stats["total_points"] or minutes != stats["minutes"]:
                raise ValueError("Player gameweek totals do not reconcile to fixture breakdown")
            row = dict(season=SEASON, gameweek=gw, player_id=pid, points=total,
                       **{k: _natural(stats[k]) if stats.get(k) is not None else None for k in GW_STATS})
            for k in EXPECTED_STATS:
                value = stats.get(k)
                row[k] = None if value in (None, "") else float(value)
                if row[k] is not None and (not isfinite(row[k]) or row[k] < 0):
                    raise ValueError("Invalid official expected statistic")
            gameweek_rows.append(row)
    return dict(
        provenance=dict(schema_version="settlement-v1", season=SEASON, through_gameweek=through,
                        source_sha256=expected_sha256, source_cutoff=observed.isoformat(),
                        archive_generated_at=generated.isoformat(),
                        recorded_source_repository=doc["source_repository"], recorded_source_revision=doc["source_commit"],
                        usage="retrospective_outcomes_only", player_dimensions_as_of=observed.isoformat(),
                        historical_roster_completeness="not_verified_by_current_roster",
                        archived_gameweek_player_coverage=coverage),
        tables={
            "team_dimensions": [dict(season=SEASON, team_id=i, name=x["name"], short_name=x["short_name"])
                                for i, x in sorted(teams.items())],
            "player_dimensions": [dict(season=SEASON, player_id=i, team_id=x["team"], name=x["web_name"],
                                       position=("GK", "DEF", "MID", "FWD")[x["element_type"] - 1])
                                  for i, x in sorted(players.items())],
            "settled_fixtures": normalized_fixtures, "player_gameweek_outcomes": gameweek_rows,
            "player_fixture_outcomes": fixture_rows,
        },
    )


def export_settlement(source, output, *, expected_sha256):
    import pyarrow as pa
    import pyarrow.parquet as pq
    data = normalize(source, expected_sha256=expected_sha256)
    folder = Path(output) / sha256(canonical(data)).hexdigest()
    files = {}
    for name, rows in data["tables"].items():
        schema = _schema(pa, name)
        table = pa.Table.from_pylist(rows, schema=schema)
        sink = pa.BufferOutputStream()
        pq.write_table(table, sink, compression="zstd")
        parquet = sink.getvalue().to_pybytes()
        reader = pq.ParquetFile(pa.BufferReader(parquet))
        try:
            if reader.read(use_threads=False).to_pylist() != rows:
                raise RuntimeError(f"Settlement Parquet mismatch: {name}")
        finally:
            reader.close()
        encoded = canonical(rows)
        if json.loads(encoded) != rows:
            raise RuntimeError(f"Settlement JSON mismatch: {name}")
        for suffix, content in (("json", encoded), ("parquet", parquet)):
            path = folder / f"{name}.{suffix}"
            _write_once(path, content)
            files[path.name] = dict(rows=len(rows), sha256=sha256(content).hexdigest())
    _write_once(folder / "manifest.json", canonical(dict(**data["provenance"], files=files)))
    if verify_settlement(folder, expected_source_sha256=expected_sha256) != data:
        raise RuntimeError("Persisted settlement did not round-trip")
    return folder


def _schema(pa, name):
    return pa.schema([(key, pa.string() if key in STRINGS else pa.float64()
                       if key in EXPECTED_STATS else pa.int64()) for key in TABLES[name]])


def verify_settlement(folder, *, expected_source_sha256):
    import pyarrow as pa
    import pyarrow.parquet as pq

    def read(name):
        path = folder / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Incomplete or unsafe settlement bundle")
        return path.read_bytes()

    folder = Path(folder)
    if folder.is_symlink():
        raise ValueError("Unsafe settlement bundle")
    manifest = json.loads(read("manifest.json"))
    files = manifest.pop("files")
    if (manifest.get("source_sha256") != expected_source_sha256
            or set(files) != {f"{table}.{form}" for table in TABLES for form in ("json", "parquet")}):
        raise ValueError("Wrong settlement source or table manifest")
    result = {}
    for name in TABLES:
        payloads = {}
        for form in ("json", "parquet"):
            path = f"{name}.{form}"
            data = read(path)
            if sha256(data).hexdigest() != files[path]["sha256"]:
                raise ValueError(f"Settlement artifact checksum mismatch: {path}")
            payloads[form] = data
        rows = json.loads(payloads["json"])
        if any(set(row) != set(TABLES[name]) for row in rows):
            raise ValueError(f"Invalid settlement table columns: {name}")
        reader = pq.ParquetFile(pa.BufferReader(payloads["parquet"]))
        try:
            decoded = reader.read(use_threads=False)
            if (decoded.schema != _schema(pa, name) or decoded.to_pylist() != rows
                    or any(type(files[f"{name}.{f}"]["rows"]) is not int or files[f"{name}.{f}"]["rows"] != len(rows)
                           for f in ("json", "parquet"))):
                raise ValueError(f"Settlement table data mismatch: {name}")
        finally:
            reader.close()
        result[name] = rows
    value = dict(provenance=manifest, tables=result)
    if sha256(canonical(value)).hexdigest() != folder.name:
        raise ValueError("Wrong settlement bundle content identity")
    return value


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", required=True)
    cli.add_argument("--source-sha256", required=True)
    cli.add_argument("--output", required=True)
    args = cli.parse_args()
    print(export_settlement(args.source, args.output, expected_sha256=args.source_sha256))
