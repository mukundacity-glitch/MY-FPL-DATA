"""Day 2 Scene 5 venue-adjusted fixture quality: five calendar GWs, not five fixtures.

Distinct from a named FSE incumbent: the archived notebook does not identify
this as a stand-alone FSE model. Inputs must be from one admitted FPL snapshot.
A neutral opponent term (50) is an explicit incumbent fallback, not measured
opponent strength. A blank is returned as zero with an empty score vector,
matching the source; it is not a zero-difficulty fixture.
"""
import math

def fixture_quality(teams, fixtures, *, team_id, position, start_gameweek):
    if position not in ("GKP","DEF","MID","FWD") or type(start_gameweek) is not int or not 1<=start_gameweek<=38:
        raise ValueError("Invalid position or target GW")
    by_id={}
    for team in teams:
        i = team["id"]
        if type(i) is not int or i<=0 or i in by_id:
            raise ValueError("Duplicate or invalid club id")
        by_id[i]=team
    if type(team_id) is not int or team_id not in by_id:
        raise ValueError("Unknown club id")
    metric="attack" if position in ("GKP","DEF") else "defence"
    def value(team, side):
        raw=team.get(f"strength_{metric}_{side}")
        try:
            v=float(raw)
        except (TypeError,ValueError):
            return None
        return v if math.isfinite(v) else None
    pool=[v for t in by_id.values() for side in ("home","away") if (v:=value(t,side)) is not None]
    selected=[]
    seen=set()
    for fx in fixtures:
        gw=fx["event"]
        if gw is None or gw not in range(start_gameweek,min(38,start_gameweek+4)+1):
            continue
        if type(gw) is not int or type(fx["id"]) is not int or fx["id"] in seen:
            raise ValueError("Duplicate or invalid fixture id")
        seen.add(fx["id"])
        h,a=fx["team_h"],fx["team_a"]
        if h not in by_id or a not in by_id or h==a:
            raise ValueError("Fixture and club roster mismatch")
        if team_id not in (h,a):
            continue
        home=team_id==h
        opponent=by_id[a if home else h]
        fdr=fx.get("team_h_difficulty" if home else "team_a_difficulty") or 3
        if type(fdr) is not int or not 1<=fdr<=5:
            raise ValueError("Invalid official difficulty")
        strength=value(opponent,"away" if home else "home")
        weakness=50. if strength is None or not pool or math.isclose(min(pool),max(pool)) else 100.*(1.-(strength-min(pool))/(max(pool)-min(pool)))
        score=.6*((6.-fdr)/5.*100.)+.4*weakness
        side="H" if home else "A"
        selected.append((gw,side,score,f"GW{gw} {opponent.get('short_name') or opponent.get('name') or 'TBD'} {side}"))
    selected.sort(key=lambda x:(x[0],x[1]))
    scores=[r[2] for r in selected]
    return (sum(scores)/len(scores) if scores else 0., scores, [r[3] for r in selected])
