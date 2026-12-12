"""Diagnostic comparison of legacy FDR output to a master edition.

Independent inputs are not mathematical parity even if values happen to agree.
Require actual bytes and original manifest; report overlap and numerical deltas.
"""
import argparse
import hashlib
import json
from math import isfinite, fsum
from pathlib import Path

FIELDS={"attack_fdr":"attack_fdr","defence_fdr":"defence_fdr",
        "overall_fdr":"overall_fdr","projected_goals":"model_lambda",
        "cs_probability":"clean_sheet_probability"}


def compare(canonical,legacy,manifest,raw):
    if hashlib.sha256(raw).hexdigest()!=manifest["sha256"]["forecasts.json"]:
        raise ValueError("Independent FDR file failed original manifest checksum")
    if json.loads(raw)!=legacy or legacy["season"]!=canonical["metadata"]["season"] or manifest["season"]!=legacy["season"]:
        raise ValueError("FDR season or data mismatch")
    master={}
    for f in canonical["tables"]["team_fixture"]:
        for side,other in (("home","away"),("away","home")):
            key=(f["fixture_id"],f[side+"_team_id"])
            if key in master:raise ValueError("Duplicate master fixture-team")
            master[key]=(f,side,other)
    seen=set(); differences={k:[] for k in FIELDS}; missing=0; matched=0
    for r in legacy["rows"]:
        key=(r["fixture_id"],r["team_id"])
        if key in seen:raise ValueError("Duplicate legacy fixture-team")
        seen.add(key)
        if key not in master:
            missing+=1;continue
        f,side,other=master[key]
        if (r["gameweek"],r["opponent_id"])!=(f["gameweek"],f[other+"_team_id"]):
            raise ValueError("Different fixture identity")
        if r["finished"] or r["started"]:continue
        matched+=1
        for k,m in FIELDS.items():
            field=side+"_"+m if m=="clean_sheet_probability" else m+"_"+side
            x,y=r[k],f[field]
            if any(type(v) not in (int,float) or not isfinite(v) for v in (x,y)):
                raise ValueError("Missing or invalid comparable FDR value")
            differences[k].append(x-y)
    if not matched:raise ValueError("No matched future fixture-team rows")
    return dict(scope="independent_model_diagnostic_not_parity",matched=matched,
                legacy_unmatched=missing,master_unmatched=len(set(master)-seen),
                legacy_model=legacy["model_version"],legacy_observed_at=legacy["as_of_utc"],
                canonical_model=canonical["metadata"]["selected_math"],
                canonical_observed_at=canonical["metadata"]["calculated_at"],
                comparisons={k:dict(mae=fsum(map(abs,v))/len(v),max_absolute=max(map(abs,v)),
                                    exact_with_tolerance=sum(abs(x)<=1e-7 for x in v)) for k,v in differences.items()},
                same_forecast_edition_verified=False,parity_verified=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition",type=Path);p.add_argument("fdr_output",type=Path)
    a=p.parse_args()
    raw=(a.fdr_output/"forecasts.json").read_bytes()
    print(json.dumps(compare(json.loads((a.edition/"current-predictions.json").read_bytes()),
          json.loads(raw),json.loads((a.fdr_output/"manifest.json").read_bytes()),raw),indent=2))
if __name__=="__main__":main()
