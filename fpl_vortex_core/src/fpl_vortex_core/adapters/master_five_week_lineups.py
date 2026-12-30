"""Generic captain/lineup research on the selected Master profile, without trades/chips."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
from math import fsum, isclose
from pathlib import Path

from .original_wcfh_plan import evaluate_static_squad
from ..benchmark.fdr_cycle import _write_once, canonical
from ..master import read


def _lineup_oracle(squad, points):
    """Independent enumeration of every possible legal XI, best captain included."""
    best = None
    for xi in combinations(squad,11):
        roles = Counter(p["position"] for p in xi)
        if roles["GK"] != 1 or roles["DEF"] < 3 or roles["MID"] < 2 or roles["FWD"] < 1:
            continue
        marks = [points[p["player_id"]] for p in xi]
        value = fsum(marks) + max(marks)
        best = value if best is None or value > best else best
    if best is None:
        raise ValueError("No legal lineup in independent oracle")
    return best


def evaluate(root, bundle, *, expected_sha256, roster, horizon=5, budget_tenths=1000):
    """Same admitted xPts for five whole gameweeks; no future purchases or chip assumptions."""
    import gzip,json

    doc = read(bundle,expected_sha256=expected_sha256)
    raw = Path(roster).read_bytes()
    if sha256(raw).hexdigest()!=doc["metadata"]["source_sha256"]["official_schedule"]:
        raise ValueError("Roster does not match the Master fixture edition")
    official = json.loads(gzip.decompress(raw))
    index = {p["id"]:p for p in official["bootstrap"]["elements"]}
    roles = {1:"GK",2:"DEF",3:"MID",4:"FWD"}
    squad = [dict(player_id=r["id"],team_id=index[r["id"]]["team"],price_tenths=index[r["id"]]["now_cost"],
                  position=roles[index[r["id"]]["element_type"]])
             for r in doc["decisions"]["generic_free_hit_draft"]["squad"]]
    start = doc["metadata"]["gameweek"]
    if type(horizon) is not int or not 1 <= horizon <= 5 or start+horizon-1>38:
        raise ValueError("Only one to five supported same-edition gameweeks")
    weeks = list(range(start,start+horizon))
    pids = {p["player_id"] for p in squad}
    fixtures = {}
    for row in doc["tables"]["team_fixture"]:
        if row["gameweek"] in weeks:
            fixtures.setdefault((row["team_id"],row["gameweek"]),set()).add(row["fixture_id"])
    inputs = {}
    for row in doc["tables"]["player_fixture"]:
        if row["player_id"] not in pids or row["gameweek"] not in weeks:
            continue
        key = (row["player_id"],row["gameweek"])
        part = inputs.setdefault(key,{})
        if row["fixture_id"] in part:
            raise ValueError("Duplicate player fixture in weekly plan")
        part[row["fixture_id"]] = row["analytical_xpts"]
    sums = {}
    projections = []
    for p in squad:
        for g in weeks:
            pid = p["player_id"]
            match_ids = fixtures.get((p["team_id"],g),set())
            source = inputs.get((pid,g),{})
            if not match_ids or source.keys()!=match_ids:
                raise ValueError("Unverified blank or incomplete gameweek; no xPts imputed")
            value = fsum(source.values())
            sums[g,pid]=value
            projections.append(dict(player_id=pid,gameweek=g,gameweek_expected_points=value))
    output = evaluate_static_squad(root,squad,weeks,projections,budget_tenths=budget_tenths)
    for r in output:
        gw = r["gameweek"]
        xp = {pid:sums[gw,pid] for pid in pids}
        best = _lineup_oracle(squad,xp)
        actual = fsum(xp[p] for p in r["xi"])+xp[r["captain"]]
        if not (isclose(actual,best,abs_tol=1e-9) and isclose(actual,r["xi_plus_captain_xpts"],abs_tol=1e-9)):
            raise ValueError("Selected archive lineup did not match independent legal XI optimization")
    return dict(scope="fixed_generic_template_squad_no_transfers_or_chips",source_edition_sha256=expected_sha256,
                season=doc["metadata"]["season"],gameweek=start,horizon=horizon,
                production_release_enabled=False,model_promotion_allowed=False,
                expected_total=fsum(r["xi_plus_captain_xpts"] for r in output),
                weeks=output)


if __name__ == "__main__":
    import argparse,json
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=Path("."))
    cli.add_argument("--bundle",type=Path,required=True)
    cli.add_argument("--sha256",required=True)
    cli.add_argument("--roster",type=Path,required=True)
    cli.add_argument("--out",type=Path)
    args=cli.parse_args()
    result=evaluate(args.root,args.bundle,expected_sha256=args.sha256,roster=args.roster)
    if args.out:
        _write_once(args.out,canonical(result)+b"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="weeks"},indent=2,allow_nan=False))
