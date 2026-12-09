"""Read-only Google workbook parity views sourced from the current private V3 context."""
from collections import defaultdict
from math import isfinite

NAMES=("Start Here","Player Data","Insights","Transfer Picks","Top 100 Template","Top 100 Transfers",
       "Team Form - Last 5","Fixture Difficulty","Price Watch","Player xPts","Expected Minutes",
       "Haul Potential","xPts Value")


def view(status, rows, note):
    return {"status":status,"rows":rows,"note":note}


def build(context):
    m=context["metadata"]
    if m["production_release_enabled"] is not False or m["schema_version"]!="fpl-v3-player-context-v1":
        raise ValueError("Workbook view requires a private verified V3 context")
    schedule=context["research_schedule"]
    table=context["club_statistics"]
    nw=m["next_gameweek"]
    names={t["team_id"]:t["name"] for t in table["teams"]}
    observations=[]; estimates=[]; movements=[]
    for p in context["players"]:
        s=p["official_observations"]
        profile=dict(player_id=p["player_id"],player_code=s["player_code"],player=s["player"],
                     club=names[p["team_id"]],position=p["position"],price_gbp_m=s["price_gbp_m"])
        if not isfinite(profile["price_gbp_m"]) or profile["price_gbp_m"]<=0:
            raise ValueError("Invalid FPL price denominator")
        observations.append(dict(**profile,official_ownership_pct=s["ownership_pct"],
                actual_fpl_points=s["totals"]["total_points"],actual_minutes=s["totals"]["minutes"],
                actual_points_per_appearance=p["actual_points_per_appearance"],
                effective_ownership_pct=None,selected_v3_forecast="Not ready"))
        change=s.get("event_price_delta_gbp_m")
        if change:
            movements.append(dict(**profile,move="RISE" if change>0 else "FALL",event_delta_gbp_m=change,
                   season_delta_gbp_m=s["season_price_delta_gbp_m"],net_transfers_event=s["net_transfers_event"],
                   transfers_in_event=s["transfers_in_event"],transfers_out_event=s["transfers_out_event"]))
        rows=[q for q in p["research_forecast_by_gameweek"] if q["gameweek"]==nw]
        if len(rows)!=1:
            raise ValueError("Missing or duplicate next-gameweek research row")
        q=rows[0]
        if q["coverage"] not in ("complete", "blank"):
            continue
        estimates.append(dict(**profile,xpts=q["xpts"],xmins=q["expected_minutes"],
                     fixtures=q["fixture_count"],xpts_per_gbp_m=round(q["xpts"]/s["price_gbp_m"],6),
                     forecast_status="research_only",p10=None,p50=None,p90=None,
                     haul_10_plus_pct=None,haul_15_plus_pct=None,confidence_pct=None))
    def ranked(metric):
        return [dict(rank=i+1,**q) for i,q in enumerate(sorted(estimates,
                     key=lambda q:(-q[metric],q["player_id"]))[:20])]
    xp,mins,value=(ranked(k) for k in ("xpts","xmins","xpts_per_gbp_m"))
    form=[dict(club=c["name"],team_id=c["team_id"],recent=c["views"]["all"]["last_five"],
               **c["views"]["all"]["last_five_summary"]) for c in table["teams"]]
    form.sort(key=lambda r:(-r["points"],r["goals_against"]-r["goals_for"],-r["goals_for"],r["club"]))
    planning=[]; official=[]
    by_id={s["id"]:s for s in schedule["fixtures"]}
    for c in table["teams"]:
        known=[r for week in c["next_five_gameweeks"] for r in week["fixtures"]]
        pending=any(w["pending"] for w in c["next_five_gameweeks"])
        planning.append(dict(team_id=c["team_id"],club=c["name"],
            next_five_gameweeks=c["next_five_gameweeks"],known_fixtures=len(known),pending=pending,
            avg_attack_fdr=sum(v["attack_fdr"] for v in known)/len(known) if known and not pending else None))
        for f in known:
            if f["gameweek"]!=nw:
                continue
            src=by_id[f["fixture_id"]]
            rating=src["team_h_difficulty" if f["venue"]=="H" else "team_a_difficulty"]
            official.append(dict(team_id=c["team_id"],club=c["name"],opponent=names[f["opponent_id"]],
                venue=f["venue"],fixture_id=f["fixture_id"],official_fpl_fdr=rating))
    planning.sort(key=lambda r:(r["avg_attack_fdr"] is None,r["avg_attack_fdr"] or 0,r["club"]))
    official.sort(key=lambda r:(r["official_fpl_fdr"],r["club"]))
    groups=defaultdict(list)
    for row in sorted(estimates,key=lambda r:(-r["xpts"],r["player_id"])):
        if row["xmins"]>=60:
            groups[row["position"]].append(row)
    short=[dict(position_rank=i+1,**q) for position in ("GK","DEF","MID","FWD")
           for i,q in enumerate(groups[position][:3])]
    viewnote="Current fixture-based research estimates; not a selected V3 forecast or automatic publication approval."
    blocks={
        "Player Data":view("observed_current",observations,"Observed player rows. Forecast pages are separate; live EO remains unavailable."),
        "Insights":view("research_only",[dict(insight=k,**v[0]) for k,v in
                    (("Top xPts",xp),("Top value",value),("Highest xMin",mins)) if v],viewnote+" Highest haul chance unavailable."),
        "Transfer Picks":view("research_only",short,viewnote+" At least 60 xMin, up to three per position. Not advice based on a manager's squad."),
        "Top 100 Template":view("blocked",[],"No verified Top 100 manager cohort; do not post."),
        "Top 100 Transfers":view("blocked",[],"No verified Top 100 before/after transfer sample; do not post."),
        "Team Form - Last 5":view("observed_current",[dict(rank=i+1,**r) for i,r in enumerate(form)],"Official settled league results only."),
        "Fixture Difficulty":{**view("research_plus_official",planning,"Five-gameweek model attack FDR is distinct from official FPL ratings."),
                              "official_next_gameweek":official},
        "Price Watch":view("observed_current",sorted(movements,key=lambda q:(-abs(q["event_delta_gbp_m"]),
                     -abs(q["net_transfers_event"]),q["player_id"])),"Observed official event price changes, not predictions."),
        "Player xPts":view("research_only",xp,viewnote),
        "Expected Minutes":view("research_only",mins,viewnote),
        "Haul Potential":view("blocked",[],"No validated current V3 distribution. Do not infer 10+/15+ probabilities from mean xPts."),
        "xPts Value":view("research_only",value,viewnote),
    }
    sections=[dict(tab=k,status=blocks[k]["status"],note=blocks[k]["note"]) for k in NAMES if k!="Start Here"]
    blocks["Start Here"]=view("status_index",sections,"End-to-end selected V3 forecast remains blocked; no workbook writes.")
    if set(blocks)!=set(NAMES):
        raise ValueError("Workbook view checklist incomplete")
    return {"metadata":{"schema_version":"fpl-player-analytics-content-v1","season":m["season"],
             "next_gameweek":nw,"settled_gameweeks":m["settled_gameweeks"],"generated_at":m["generated_at"],
             "forecast_model":m["research_player_model"],"selected_v3_status":m["selected_v3"]["status"],
             "production_release_enabled":False,"google_sheet_written":False},
            "views":blocks}
