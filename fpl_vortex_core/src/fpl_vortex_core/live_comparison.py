"""Fresh FPL research cross-check; deliberately not a fallback for the Vortex Master."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .adapters.fdr_planner import plan
from .adapters.original_freehit_acquisition import run_freehit
from .benchmark.fdr_cycle import _write_once, canonical
from .contracts.shared_bundle import shared_manifest
from .ingestion.official_team_feed import capture, coherent_pair, fetch, ROUTES, MAX_SOURCE_AGE
from .ingestion.point_in_time import instant
from .publishing.player_estimates_shadow import build_player_estimates


def verify_origins(team, player, snapshot, *, capture_sha256):
    """Bind both fresh generators to the exact same FPL data and deadline."""
    g = snapshot["next_gameweek"]
    season = snapshot["period"]["season"]
    boot, fixtures = snapshot["sources"]["bootstrap"], snapshot["sources"]["fixtures"]
    matches = [e for e in snapshot["bootstrap"]["events"] if e["id"]==g and e["is_next"] is True]
    if len(matches)!=1:
        raise ValueError("Missing unique official deadline origin")
    original_deadline = instant(matches[0]["deadline_time"])
    if (team["start_gameweek"] != g or player["gameweek"] != g or team["season"] != season
            or player["season"] != season or team["shared_contract_sha256"] != player["shared_contract_sha256"]
            or team["archive_sha256"] != capture_sha256
            or player["provider_bootstrap_sha256"] != boot["sha256"]
            or player["provider_fixtures_sha256"] != fixtures["sha256"]
            or instant(team["target_deadline"]) != original_deadline or instant(player["target_deadline"]) != original_deadline
            or player["production_release_enabled"] is not False or team["production_release_enabled"] is not False):
        raise ValueError("Team and player research outputs did not use the same admitted FPL snapshot")


def run(root, output, *, load=fetch, budget_tenths=1000):
    """Recompute from one public FPL capture and run the original draft solver on the same snapshot."""
    b,f = coherent_pair(load)
    replies = dict(zip(ROUTES,(b,f),strict=True))
    pair = replies.__getitem__
    body, snapshot = capture(load=pair)
    boot, fixtures = json.loads(b[0]),json.loads(f[0])
    if snapshot["next_gameweek"] is None:
        raise ValueError("No upcoming deadline")
    with TemporaryDirectory() as temp:
        work = Path(temp)
        schedule = work/"official-capture.json.gz"
        schedule.write_bytes(body)
        team = plan(root,schedule,expected_sha256=sha256(body).hexdigest())
        player = build_player_estimates(root,work/"player",load=pair)
        encoded = (work/"player"/player["json_sha256"]/"player_estimates.json").read_bytes()
        if sha256(encoded).hexdigest() != player["json_sha256"]:
            raise ValueError("Research player forecasts changed after generation")
        player_rows = json.loads(encoded)["players"]
    verify_origins(team,player,snapshot,capture_sha256=sha256(body).hexdigest())
    scored = {row["player_id"]:row["xpts"] for row in player_rows}
    weekly = [dict(player_id=p["player_id"],gameweek=player["gameweek"],expected_minutes=p["expected_minutes"],
                gameweek_expected_points=p["xpts"],p_start=None) for p in player_rows if p["xpts"] is not None]
    now = datetime.now(timezone.utc)
    if not instant(snapshot["source_snapshot_at"]) <= now < instant(player["target_deadline"]) or (
            now-instant(snapshot["source_snapshot_at"]) > MAX_SOURCE_AGE):
        raise ValueError("Official FPL capture expired before optimizer evaluation")
    draft = run_freehit(root,boot["elements"],boot["teams"],fixtures,events=boot["events"],
                gameweek=player["gameweek"],budget_tenths=budget_tenths,weekly_models=weekly,
                news={},effective_at=snapshot["source_snapshot_at"],evaluated_at=now.isoformat(),
                completed_gameweeks=snapshot["through_gameweek"])
    from math import fsum,isclose
    selected = {p["id"] for p in draft["starting_xi"]}|{draft["captain"]["id"]}
    if any(pid not in scored or scored[pid] is None for pid in selected):
        raise ValueError("Research draft cannot use players with missing forecast values")
    calc = fsum(scored[p["id"]] for p in draft["starting_xi"]) + scored[draft["captain"]["id"]]
    if not isclose(calc,draft["captain_adjusted_xpts"],rel_tol=1e-9,abs_tol=1e-9):
        raise ValueError("Research draft did not use the admitted player means")
    shared = shared_manifest(root)["contract_sha256"]
    if shared != player["shared_contract_sha256"]:
        raise ValueError("Research contract changed during run")
    finished = datetime.now(timezone.utc)
    if (finished >= instant(player["target_deadline"])
            or finished-instant(snapshot["source_snapshot_at"]) > MAX_SOURCE_AGE):
        raise ValueError("Research draft finished after source freshness or the verified deadline")
    data = dict(profile="official_fpl_current_cross_check_v1",season=player["season"],gameweek=player["gameweek"],
        generated_at=finished.isoformat(),official_capture_sha256=sha256(body).hexdigest(), sources=snapshot["sources"],
        shared_contract_sha256=shared,target_deadline=player["target_deadline"],
        team_model=team["model_id"],player_model=player["model"],guarantee="never_substitute_for_selected_vortex",
        production_release_enabled=False, model_promotion_allowed=False,
        team_fixture_predictions=team["predictions"],player_means=player_rows,generic_free_hit_draft=draft)
    payload = canonical(json.loads(canonical(data)))
    edition_sha = sha256(payload).hexdigest()
    dest = Path(output)/edition_sha
    _write_once(dest/"research.json",payload)
    if sha256((dest/"research.json").read_bytes()).hexdigest()!=edition_sha:
        raise ValueError("Persisted live comparison edition changed")
    receipt = dict(profile=data["profile"],season=data["season"],gameweek=data["gameweek"],
        target_deadline=data["target_deadline"], edition_sha256=edition_sha,shared_contract_sha256=shared,
        generated_at=data["generated_at"],official_capture_sha256=data["official_capture_sha256"],sources=data["sources"],
        team_model=data["team_model"],player_model=data["player_model"],
        team_fixture_side_rows=len(team["predictions"]),player_mean_rows=len(player_rows),
        draft_captain_adjusted_xpts=calc,draft_cost=draft["total_cost"],draft_formation=draft["formation"],
        production_release_enabled=False, model_promotion_allowed=False)
    _write_once(dest/"receipt.json",canonical(receipt)+b"\n")
    return receipt


if __name__ == "__main__":
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=Path("."))
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    print(json.dumps(run(args.root,args.output),indent=2,allow_nan=False))
