"""Compatibility view of the one selected MY-FPL-DATA forecast, not a second model."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"consumer"))
from current import fetch_current
from verify_forecast import stamp

MODEL_REPO="mukundacity-glitch/MY-FPL-DATA"

def compatibility_view(doc,receipt,gameweek,deadline=None):
    if receipt["start_gameweek"]!=gameweek:
        raise ValueError("Master forecast does not target requested gameweek")
    actual_deadline=receipt["target_deadline"]
    if deadline is not None and stamp(deadline)!=stamp(actual_deadline):
        raise ValueError("Master forecast deadline differs from official target")
    roster=doc["roster"]
    ids={r["player_id"] for r in roster}
    if len(ids)!=len(roster):
        raise ValueError("Duplicate forecast player identity")
    weekly=[r for r in doc["tables"]["player_gameweek"] if r["gameweek"]==gameweek]
    if len(weekly)!=len(ids) or {r["player_id"] for r in weekly}!=ids:
        raise ValueError("Incomplete forecast roster")
    rows=[]
    for r in weekly:
        known=r["coverage"]=="complete"
        rows.append(dict(playerId=r["player_id"],gameweeks=[dict(gw=gameweek,
            points=r["analytical_xpts"] if known else None,
            expectedMinutes=r["expected_minutes"] if known else None,minutesEvidence=None)]))
    captured=receipt["calculated_at"]
    season=receipt["season"].replace("-","/")
    model=dict(targetGw=gameweek,deadlineAt=deadline or actual_deadline,computedAt=captured,
        retrievedAt=captured,season=season,modelVersion="MY-FPL-DATA",calibration="unverified",
        snapshot=dict(meta=dict(season=season,nextEventId=gameweek,generatedAt=captured),
            players=[dict(id=r["player_id"],code=r["player_code"],teamId=r["team_id"]) for r in roster]),
        predictions=rows)
    provenance=dict(repository=MODEL_REPO,commit=receipt["engine_commit"],
        path="vortex-forecast-edition/current-predictions.json",
        url=f"https://github.com/{MODEL_REPO}/actions/runs/{receipt['run_id']}",
        sha256=receipt["forecast_sha256"],run_id=receipt["run_id"],run_attempt=receipt["run_attempt"],
        provider_commit=receipt["provider_commit"],scope=receipt["scope"])
    return model,provenance

def fetch_model(gameweek,now,session=None,*,deadline=None):
    token=os.environ.get("FPL_DATA_READ_TOKEN")
    if not token:
        raise ValueError("Missing read-only MY-FPL-DATA Actions credential")
    with tempfile.TemporaryDirectory(prefix="fpl-canonical-") as tmp:
        out=Path(tmp)/"edition"
        receipt=fetch_current(out,token=token,now=datetime.now(timezone.utc))
        doc=json.loads((out/"current-predictions.json").read_bytes())
        return compatibility_view(doc,receipt,gameweek,deadline)
