"""Market-only next-deadline board: no team strength prior or fallback."""
from datetime import datetime
from math import isfinite
import html
import numpy as np
from scipy.optimize import minimize
from .probabilities import score_matrix, summary
from .schedule import instant

SLUG = "05-market-intelligence"
MARKET_CANVAS = (2160, 3840)
MARKET_HASHTAGS = "#FPL #FantasyPremierLeague #FPLVortex"
TITLE = "Market edge: goals & clean sheets"


def infer(quote, probability, market):
    """Fit independent Poisson rates to de-vigged 1X2 + O/U probabilities only."""
    target = np.asarray(quote["probabilities"], dtype=float)
    if (target.shape not in ((3,), (4,)) or not np.isfinite(target).all()
            or np.any(target <= 0) or np.any(target >= 1)
            or abs(target[:3].sum()-1)>1e-6):
        return None
    line = quote.get("total_line",market["total_line"])
    if len(target)==4 and (line is None or not 0.5<=line<=8.5 or line%1!=.5):
        return None
    lo, hi = np.log([market["min_rate"], market["max_rate"]])
    def objective(log_rates):
        m = score_matrix(*np.exp(log_rates), 0., probability)
        s = summary(m)
        x, y = np.indices(m.shape)
        p = [s["home_win"],s["draw"],s["away_win"]]
        if len(target)==4:
            p.append(m[x+y>line].sum())
        return float(np.sum((np.asarray(p)-target)**2))
    starts = ((1.3,1.3), (2.2,.7), (.7,2.2))
    fits = [minimize(objective,np.clip(np.log(start),lo,hi),method="L-BFGS-B",
                     bounds=[(lo,hi)]*2) for start in starts]
    valid = [f for f in fits if f.success and isfinite(f.fun)]
    if not valid:
        return None
    fit = min(valid,key=lambda f:f.fun)
    if fit.fun > market["max_fit_loss"]:
        return None
    matrix = score_matrix(*np.exp(fit.x),0.,probability)
    s = summary(matrix)
    h,a = map(int,np.unravel_index(np.argmax(matrix),matrix.shape))
    return dict(home_goals=s["home_xg"],away_goals=s["away_xg"],
                home_cs=s["home_cs"],away_cs=s["away_cs"],
                score=[h,a],score_probability=float(matrix[h,a]),fit_loss=float(fit.fun),
                method="1X2 + O/U" if len(target)==4 else "1X2 ONLY",
                total_line=line if len(target)==4 else None)


def build(teams, events, fixtures, quotes, now, config):
    """Official data supplies schedule/identities only. Missing quotes stay null."""
    pending = [e["id"] for e in events if not e.get("finished") and e.get("deadline_time")
               and instant(e["deadline_time"]) > now]
    gw = min(pending,default=None)
    clubs = {t["id"]:t for t in teams}
    games, by_team = [], {tid:[] for tid in clubs}
    for f in sorted(fixtures,key=lambda r:(r.get("kickoff_time") or "~",r["id"])):
        if gw is None or f.get("event") != gw or f.get("started") or f.get("finished"):
            continue
        h,a = f["team_h"],f["team_a"]
        if h not in clubs or a not in clubs:
            raise ValueError("Unknown market fixture team")
        q = quotes.get(f["id"])
        result = None
        if q and f.get("kickoff_time") and instant(f["kickoff_time"]) > now:
            age = (now-instant(q["as_of_utc"])).total_seconds()
            if 0 <= age <= config["market"]["max_age_seconds"]:
                result = infer(q,config["probability"],config["market"])
                if result is None and len(q["probabilities"])==4:
                    # Only market inputs, never the incumbent model. Disclose rejected totals.
                    result = infer({**q,"probabilities":q["probabilities"][:3],"total_line":None},config["probability"],config["market"])
        game = dict(fixture_id=f["id"],home=h,away=a,
                    estimate=result,quote_as_of=q["as_of_utc"] if result else None,
                    books=q.get("books") if result else None,
                    total_books=q.get("total_books") if result else None,
                    status="accepted" if result else "missing or rejected fresh quote")
        games.append(game)
        for tid,side in ((h,"home"),(a,"away")):
            by_team[tid].append((game,side))
    rows = []
    for tid,t in clubs.items():
        matches = by_team[tid]
        complete = bool(matches) and all(g["estimate"] is not None for g,_ in matches)
        rows.append(dict(team_id=tid,code=t["short_name"].upper(),
                         fixtures=len(matches),covered=sum(g["estimate"] is not None for g,_ in matches),
                         goals=sum(g["estimate"][side+"_goals"] for g,side in matches) if complete else None,
                         cs=sum(g["estimate"][side+"_cs"] for g,side in matches)/len(matches) if complete else None))
    rows.sort(key=lambda r:(r["goals"] is None,-(r["goals"] or 0),r["code"]))
    return dict(gameweek=gw,rows=rows,matches=games,covered=sum(g["estimate"] is not None for g in games),
                as_of_utc=now.isoformat(),quote_as_of=min((g["quote_as_of"] for g in games if g["quote_as_of"]),default=None),
                method="POWER DE-VIG 1X2 + AVAILABLE HALF-GOAL TOTALS; 1X2-ONLY WHERE NEEDED; MARKET-ONLY POISSON FIT; MODAL SCORE",
                one_x_two_only=sum(g["estimate"] is not None and g["estimate"]["method"]=="1X2 ONLY" for g in games))


