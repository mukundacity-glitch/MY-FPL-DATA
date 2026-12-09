"""Shared observed-player context and explicitly separate forecast references for V3."""
import argparse
from collections import defaultdict
import gzip
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isclose, isfinite
from pathlib import Path

from ..benchmark.fdr_cycle import canonical
from ..ingestion.official_team_feed import ROUTES, coherent_pair, fetch
from ..ingestion.point_in_time import instant
from . import player_statistics, remaining_season, team_statistics, workbook_views

SCHEMA = "fpl-v3-player-context-v1"


def eo_cohort(aggregate, *, season, settled):
    """Validate aggregate-only EO; do not collect picks or infer global/live EO."""
    if aggregate is None:
        return None, {}
    n, gw = aggregate["sample_size"], aggregate["gameweek"]
    if (aggregate["schema_version"] != "fpl_observed_cohort_eo_v1"
            or aggregate["scope"] != "settled_cohort_only"
            or aggregate["production_release_enabled"] is not False
            or aggregate["season"] != season or type(gw) is not int or gw not in settled
            or type(n) is not int or not 1 <= n <= 200_000
            or not isinstance(aggregate["cohort"], str) or not aggregate["cohort"].strip()
            or instant(aggregate["observed_at"]) > datetime.now(timezone.utc)):
        raise ValueError("EO needs a verified settled cohort from this season")
    result = {}
    for p in aggregate["players"]:
        pid, picks, selected, scoring = (p[k] for k in ("player_id", "scoring_multiplier_sum",
                                                       "selected_count", "scoring_count"))
        if (type(pid) is not int or pid < 1 or pid in result or any(type(x) is not int for x in (picks, selected, scoring))
                or not 0 <= scoring <= selected <= n or not scoring <= picks <= 3*scoring):
            raise ValueError("Invalid EO cohort counts")
        for value, total in ((p["ownership_percent"], selected), (p["scoring_lineup_percent"], scoring),
                             (p["effective_ownership_percent"], picks)):
            if type(value) not in (float,int) or not isfinite(value) or not isclose(value, 100*total/n, abs_tol=1e-9, rel_tol=0):
                raise ValueError("EO cohort percentages do not reconcile")
        result[pid] = p["effective_ownership_percent"]
    if sum(p["selected_count"] for p in aggregate["players"]) != 15*n:
        raise ValueError("EO aggregate does not describe complete picks")
    return {"kind": "historical_observed_sample", "sample_size": n, "gameweek": gw,
            "observed_at": aggregate["observed_at"], "cohort": aggregate["cohort"],
            "global_or_projected": False}, result


def compose(stats, research, *, cohort=None, selected_admission=None):
    """Same official capture or fail; model output never inherits table/EO authority."""
    a, b = stats["metadata"], research["metadata"]
    if (a["season"] != b["season"] or a["next_gameweek"] != b["start_gameweek"]
            or instant(a["next_deadline_utc"]) != instant(b["target_deadline"])
            or a["settled_gameweeks"] != b["settled_gameweeks"]
            or a["sources"]["bootstrap-static/"]["sha256"] != b["official_bootstrap_sha256"]
            or a["sources"]["fixtures/"]["sha256"] != b["official_fixtures_sha256"]
            or b["scope"] != "private_research" or b["production_release_enabled"] is not False):
        raise ValueError("Player stats and forecast references must share the same official capture")
    observed_players = {p["player_id"]:p for p in stats["players"]}
    if len(observed_players) != len(stats["players"]) or len(observed_players) != a["player_count"]:
        raise ValueError("Duplicate or missing observed player")
    fixture_models = defaultdict(list)
    seen=set()
    for p in research["player_gameweek_forecasts"]:
        pid, gw = p["player_id"],p["gameweek"]
        if ((pid, gw) in seen or pid not in observed_players or p["team_id"] != observed_players[pid]["team_id"]
                or type(gw) is not int or not a["next_gameweek"] <= gw <= b["last_gameweek"]):
            raise ValueError("Invalid player/club or gameweek on forecast reference")
        seen.add((pid,gw))
        fixture_models[pid].append(p)
    if (len(fixture_models) != len(observed_players) or
            len(seen) != len(observed_players)*(b["last_gameweek"]-a["next_gameweek"]+1)):
        raise ValueError("Forecast reference misses a player or gameweek")
    eo_meta, observed_eo = eo_cohort(cohort, season=a["season"], settled=a["settled_gameweeks"])
    if eo_meta is not None and instant(eo_meta["observed_at"]) > instant(a["generated_at"]):
        raise ValueError("EO evidence was not observed by the context cutoff")
    v3 = {"status": "not_generated_here", "model_math_changed": False, "research_is_not_a_fallback": True}
    if selected_admission is not None:
        if (selected_admission["season"] != a["season"] or selected_admission["gameweek"] != a["next_gameweek"]
                or selected_admission["sources"]["bootstrap-static"]["sha256"] != b["official_bootstrap_sha256"]
                or selected_admission["sources"]["fixtures"]["sha256"] != b["official_fixtures_sha256"]):
            raise ValueError("Selected V3 admission checked a different official capture")
        v3["admission_status"] = selected_admission["status"]
        v3["admission_reason_codes"] = selected_admission["reason_codes"]
    output=[]
    for pid, p in sorted(observed_players.items()):
        totals=p["totals"]
        output.append({"player_id":pid,"team_id":p["team_id"],"position":p["position"],
                       "official_observations":p, "actual_points_per_appearance":
                           round(totals["total_points"]/totals["appearances"],6) if totals["appearances"] else None,
                       "official_ownership_pct":p["ownership_pct"],
                       "effective_ownership_pct":None,
                       "settled_sample_eo_pct":observed_eo.get(pid,0.0) if eo_meta else None,
                       "selected_v3_forecast":None,
                       "research_forecast_by_gameweek":sorted(fixture_models[pid],key=lambda r:r["gameweek"])})
    return {"metadata":{"schema_version":SCHEMA,"season":a["season"],"next_gameweek":a["next_gameweek"],
                        "through_gameweek":b["last_gameweek"],"settled_gameweeks":a["settled_gameweeks"],
                        "player_count":len(output),"official_bootstrap_sha256":b["official_bootstrap_sha256"],
                        "official_fixtures_sha256":b["official_fixtures_sha256"],"schedule_sha256":b["schedule_sha256"],
                        "observation_scope":"official_settled_stats_and_current_market",
                        "research_player_model":b["player_model"],"research_team_model":b["team_model"],
                        "team_probability_interpretation":"conditional_point_estimates_not_parameter_uncertainty",
                        "team_fdr_interpretation":"ordinal_display_bands_not_calibrated_forecast_metrics",
                        "market_odds_status":"not_used",
                        "eo_status":"no_live_or_representative_cohort", "eo_sample":eo_meta,
                        "selected_v3":v3,"generated_at":datetime.now(timezone.utc).isoformat(),
                        "production_release_enabled":False,"model_promotion_allowed":False,
                        "unavailable_fields":a["unavailable_fields"]},
            "players":output,"research_team_fixture_forecasts":research["team_fixture_forecasts"],
            "research_schedule":research["schedule"]}


def build(root, *, load=fetch, history_load=None, cohort=None, selected_admission=None):
    pair = dict(zip(ROUTES, coherent_pair(load), strict=True))
    research = remaining_season.build(root, load=pair.__getitem__)
    events = {}
    stats = player_statistics.capture(live_load=pair.__getitem__, history_load=history_load, settled_sink=events)
    # Decimals are normalized with the same writer the verified player table uses.
    context = compose(json.loads(player_statistics.canonical(stats)), research, cohort=cohort,
                      selected_admission=selected_admission)
    history = history_load or (lambda route: fetch(route, max_source_age=int(team_statistics.HISTORY_AGE.total_seconds())))
    club_tables = team_statistics.build(root, json.loads(pair["bootstrap-static/"][0]),
                json.loads(pair["fixtures/"][0]), events, stats, research, history_load=history)
    context["club_statistics"] = club_tables
    context["metadata"]["club_statistics"] = club_tables["metadata"]
    return context


def export(data, output):
    output=Path(output)
    output.mkdir(parents=True, exist_ok=True)
    raw=canonical(data)
    compressed=gzip.compress(raw,mtime=0)
    receipt=dict(data["metadata"], bundle_sha256=sha256(raw).hexdigest(),
                 gzip_sha256=sha256(compressed).hexdigest())
    player_statistics._atomic(output/"v3_player_context.json.gz",compressed)
    if "club_statistics" in data:
        clubs=canonical(data["club_statistics"])
        csv=team_statistics.content_csv(data["club_statistics"])
        receipt["club_statistics_json_sha256"]=sha256(clubs).hexdigest()
        receipt["club_statistics_csv_sha256"]=sha256(csv).hexdigest()
        player_statistics._atomic(output/"club_statistics.json",clubs)
        player_statistics._atomic(output/"club_statistics.csv",csv)
        if ((output/"club_statistics.json").read_bytes()!=clubs
                or (output/"club_statistics.csv").read_bytes()!=csv):
            raise ValueError("Club content table did not round trip")
    if "club_statistics" in data:
        workbook=canonical(workbook_views.build(data))
        workbook_gzip=gzip.compress(workbook,mtime=0)
        player_statistics._atomic(output/"workbook_views.json.gz",workbook_gzip)
        if gzip.decompress((output/"workbook_views.json.gz").read_bytes())!=workbook:
            raise ValueError("Workbook views did not round trip")
        receipt["workbook_views_gzip_sha256"]=sha256(workbook_gzip).hexdigest()
    player_statistics._atomic(output/"receipt.json",canonical(receipt))
    result=(output/"v3_player_context.json.gz").read_bytes()
    if sha256(result).hexdigest()!=receipt["gzip_sha256"] or gzip.decompress(result)!=raw:
        raise ValueError("V3 context did not round trip")
    return receipt


def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--root",type=Path,default=Path("."))
    arg.add_argument("--output",type=Path,required=True)
    args=arg.parse_args()
    print(json.dumps(export(build(args.root),args.output),indent=2))


if __name__=="__main__":
    main()
