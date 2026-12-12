"""Compare normalized consumer rows against one canonical forecast edition."""
import argparse
import hashlib
import json
import math
from pathlib import Path

KEYS = {"player_fixture":("player_id","fixture_id"),
        "player_gameweek":("player_id","gameweek"),
        "player_horizon":("player_id",),
        "team_fixture":("fixture_id",)}


def compare(raw, receipt, projection):
    digest = hashlib.sha256(raw).hexdigest()
    if digest != receipt["forecast_sha256"] or digest != projection["forecast_sha256"]:
        raise ValueError("Forecast edition mismatch")
    canonical = json.loads(raw)
    meta = canonical["metadata"]
    for field in ("season","start_gameweek","target_deadline","selected_math"):
        if projection[field] != meta[field] or receipt[field] != meta[field]:
            raise ValueError("Consumer identity mismatch: "+field)
    compared = {}
    for table, request in projection["tables"].items():
        keys = KEYS[table]
        fields = request["fields"]
        if not fields or len(fields)!=len(set(fields)) or set(fields)&set(keys):
            raise ValueError("Invalid comparison fields")
        rows = canonical["tables"][table]
        index = {tuple(r[k] for k in keys):r for r in rows}
        if len(index)!=len(rows):
            raise ValueError("Duplicate canonical row")
        seen = set()
        for r in request["rows"]:
            key = tuple(r[k] for k in keys)
            if key in seen or key not in index:
                raise ValueError("Duplicate or unknown consumer row")
            seen.add(key)
            for f in fields:
                a,b = index[key][f],r[f]
                if type(a) in (int,float) and type(b) in (int,float):
                    equal = math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-7)
                else:
                    equal = type(a) is type(b) and a == b
                if not equal:
                    raise ValueError(f"Numerical mismatch: {table} {key} {f}")
        if not seen or request.get("require_full_table",False) and seen!=index.keys():
            raise ValueError("Incomplete requested parity scope")
        compared[table] = dict(rows=len(seen),fields=fields,complete_table=seen==index.keys())
    if not compared:
        raise ValueError("No consumer rows compared")
    return dict(forecast_sha256=digest,comparisons=compared,
                scope="declared_rows_and_fields_only",full_cross_consumer_parity=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition",type=Path)
    p.add_argument("consumer_rows",type=Path)
    a=p.parse_args()
    print(json.dumps(compare((a.edition/"current-predictions.json").read_bytes(),
        json.loads((a.edition/"receipt.json").read_text()),
        json.loads(a.consumer_rows.read_text())),indent=2))


if __name__=="__main__":
    main()
