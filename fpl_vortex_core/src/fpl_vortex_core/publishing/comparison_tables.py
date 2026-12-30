"""JSON/Parquet read-back for explicitly non-production live comparison data."""
from collections import Counter
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path

from ..benchmark.fdr_cycle import _write_once, canonical


def export_tables(folder, *, expected_sha256):
    import pyarrow as pa
    import pyarrow.parquet as pq

    folder = Path(folder)
    source = (folder / "research.json").read_bytes()
    if sha256(source).hexdigest() != expected_sha256:
        raise ValueError("Comparison research JSON failed its digest")
    doc = json.loads(source)
    if (doc["profile"] != "official_fpl_current_cross_check_v1"
            or doc["guarantee"] != "never_substitute_for_selected_vortex"
            or doc["production_release_enabled"] is not False or doc["model_promotion_allowed"] is not False):
        raise ValueError("Invalid comparison-only scope")

    def schema(ints, floats, strings, bools=()):
        fields = [(key, kind) for keys, kind in ((ints, pa.int64()), (floats, pa.float64()),
                                               (strings, pa.string()), (bools, pa.bool_())) for key in keys]
        return pa.schema(fields, metadata={b"scope": b"comparison_only",
                                           b"research_json_sha256": expected_sha256.encode()})

    team, player = doc["team_fixture_predictions"], doc["player_means"]
    ids = {p["player_id"]: p for p in player}
    if not team or not player or len(ids) != len(player):
        raise ValueError("Missing or duplicate comparison forecasts")
    draft = doc["generic_free_hit_draft"]
    squad = {p["id"]: p for p in draft["squad"]}
    xi = {p["id"] for p in draft["starting_xi"]}
    cap, vice = (draft[name]["id"] for name in ("captain", "vice_captain"))
    roles = Counter(squad[i]["position"] for i in xi & squad.keys())
    if (len(squad) != 15 or len(draft["squad"]) != 15 or len(xi) != 11 or len(draft["starting_xi"]) != 11
            or not xi <= squad.keys() <= ids.keys() or cap == vice or not {cap, vice} <= xi
            or Counter(x["position"] for x in squad.values()) != dict(GK=2, DEF=5, MID=5, FWD=3)
            or roles["GK"] != 1 or not 3 <= roles["DEF"] <= 5
            or not 2 <= roles["MID"] <= 5 or not 1 <= roles["FWD"] <= 3
            or max(Counter(x["team_id"] for x in squad.values()).values()) > 3
            or sum(x["cost_units"] for x in squad.values()) > round(10*draft["budget"])
            or any(ids[i]["xpts"] is None for i in xi)
            or not isclose(fsum(ids[i]["xpts"] for i in xi) + ids[cap]["xpts"],
                           draft["captain_adjusted_xpts"], abs_tol=1e-9)):
        raise ValueError("Comparison draft does not reconcile its budget, legality or forecast")
    draft_table = [dict(gameweek=doc["gameweek"], player_id=i, team_id=p["team_id"], position=p["position"],
                        cost_tenths=p["cost_units"], xpts=ids[i]["xpts"], starts=i in xi,
                        captain=i == cap, vice_captain=i == vice) for i,p in sorted(squad.items())]
    if len({(row["fixture_id"], row["venue"]) for row in team}) != len(team):
        raise ValueError("Duplicate comparison fixture side")

    packs = {
        "team_fixture": (team, schema(("fixture_id", "gameweek", "team_id", "opponent_id", "attack_fdr", "defence_fdr"),
            ("cs_probability", "draw_probability", "expected_league_points", "loss_probability", "overall_fdr",
             "projected_goals", "projected_goals_against", "win_probability"), ("kickoff_utc", "status", "venue"))),
        "player_gameweek": (player, schema(("player_id", "gameweek", "fixture_count"),
                                           ("expected_minutes", "official_ep_next", "xpts"), ("position",))),
        "generic_free_hit": (draft_table, schema(("gameweek", "player_id", "team_id", "cost_tenths"), ("xpts",),
                                                ("position",), ("starts", "captain", "vice_captain"))),
    }
    result = {}
    for name, (rows, spec) in packs.items():
        if any(set(row) != set(spec.names) for row in rows):
            raise ValueError(f"Comparison columns changed: {name}")
        table = pa.Table.from_pylist(rows, schema=spec)
        sink = pa.BufferOutputStream()
        pq.write_table(table, sink, compression="zstd")
        raw = sink.getvalue().to_pybytes()
        path = folder / (name + ".parquet")
        _write_once(path, raw)
        with pq.ParquetFile(path) as reader:
            roundtrip = reader.read(use_threads=False)
        if not roundtrip.schema.equals(spec, check_metadata=True) or roundtrip.to_pylist() != rows:
            raise ValueError(f"Comparison Parquet round-trip failed: {name}")
        result[name] = dict(rows=len(rows), sha256=sha256(raw).hexdigest())
    receipt = dict(source_sha256=expected_sha256, tables=result, production_release_enabled=False)
    _write_once(folder / "table_receipt.json", canonical(receipt))
    return receipt
