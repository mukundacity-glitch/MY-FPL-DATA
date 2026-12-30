"""Frozen 2026/27 FDR replay: GW4-8 weight fit, GW9 embargo, GW10-14 evaluation.

A retrospective workbench demonstration on a previously inspected archive.
Not untouched prospective evidence. Does not write forecast/publishing state.
"""
import argparse
import gzip
from hashlib import sha256
import json
from math import exp
from pathlib import Path
from statistics import mean

from . import core_replay as core
from .ensemble import benchmark
from ..adapters.fdr import FdrResearchCandidate
from ..ingestion.point_in_time import instant


def run(root, source_dir, official):
    manifest = json.loads((root/"historical_evidence/core_replay/source_manifest.json").read_bytes())
    raw = official.read_bytes()
    if sha256(raw).hexdigest() != core.ARCHIVE_SHA256:
        raise ValueError("Unexpected pinned official archive")
    archive = json.loads(gzip.decompress(raw))
    _, data = core.load_csv(source_dir, "season-teams", manifest)
    clubs = {core.integer(t["code"]):core.integer(t["id"]) for t in data}
    official_fx={(f["event"],f["team_h"],f["team_a"]):f for f in archive["fixtures"] if f["finished"] is True}
    official_deadlines = {r["id"]:instant(r["deadline_time"]) for r in archive["bootstrap"]["events"]}
    season = manifest["season"]
    if season != "2026-27": raise ValueError("Wrong season")
    rows=[]
    class Observe(FdrResearchCandidate):
        def predict(self, evidence):
            forecasts=super().predict(evidence)
            p=evidence["payload"]
            gw=p["fdr_target_gameweek"]
            if gw==9: return forecasts
            loc={(r["fixture_id"], r["team_id"]):r for r in forecasts}
            vals={s:mean(v[s+"_goals"] for v in p["fdr_history"]) for s in ("home","away")}
            if gw<9:
                settled, data = core.load_csv(source_dir,f"settle-{gw}",manifest)
                finals={r["id"]:r for r in core.snapshot_rows(data,gameweek=gw,observed=settled,codes=clubs,history=True)}
            else:
                settled=instant(archive["source_snapshot_at"])
            for fixture in p["fdr_fixtures"]:
                h,a=fixture["home"],fixture["away"]
                if gw<9:
                    f=finals.get(fixture["id"])
                    if not f or (h,a,fixture["kickoff"]) != (f["home"],f["away"],f["kickoff"]):continue
                    hg,ag=f["home_goals"],f["away_goals"]
                else:
                    f=official_fx.get((gw,h,a))
                    if not f or instant(fixture["kickoff"])!=instant(f["kickoff_time"]) or instant(fixture["deadline"])!=official_deadlines[gw]:continue
                    hg,ag=f["team_h_score"],f["team_a_score"]
                for tid,against,actual in ((h,"away",ag),(a,"home",hg)):
                    forecast=loc[(fixture["id"],tid)]
                    rows.append(dict(fold=f"GW{gw:02}",target_id=f"{season}:{fixture['id']}:{tid}:CS",
                                     forecast_as_of=evidence["observed_at"],deadline=fixture["deadline"],
                                     kickoff=fixture["kickoff"],outcome_as_of=settled.isoformat(),
                                     actual=int(actual==0),p_a=forecast["cs_probability"],p_b=exp(-vals[against])))
            return forecasts
    audit=core.replay(root,source_dir,official,manifest,candidate=Observe(root))
    result=benchmark(rows,validation_folds=[f"GW{x:02}" for x in range(4,9)],
                     test_folds=[f"GW{x:02}" for x in range(10,15)])
    return dict(**result,component_a="original_raw_fdr",component_b="expanding_venue_mean_poisson",
                target="one_gameweek_team_fixture_clean_sheet",season=season,embargo="GW09",
                original_replay_fixtures=audit["scored_fixtures"],settlement_sha256=core.ARCHIVE_SHA256,
                evidence="retrospective_replay_on_previously_inspected_archive_not_promotion_evidence")

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=Path("."))
    cli.add_argument("--source-dir",type=Path,required=True)
    cli.add_argument("--official",type=Path,required=True)
    a=cli.parse_args()
    print(json.dumps(run(a.root,a.source_dir,a.official),allow_nan=False,indent=2))
