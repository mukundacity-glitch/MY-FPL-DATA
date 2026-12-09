"""Chronological, outcome-archive research controls; not authentic live replays.

Fit/tune in 2025/26, freeze choices, evaluate in 2026/27. No retrospective
ownership, odds, lineups, or current match stats enter the forecast.
"""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import datetime, timedelta
import hashlib
import json
from math import exp, isfinite, lgamma, log
from pathlib import Path
from statistics import mean

from ..player_math.minutes_distribution import estimate, bucket
from .metrics import block_ci

TRAIN = "2025-2026"
TEST = "2026-2027"
GRID = ((.65,.2),(.65,.5),(.65,1.),(.75,.2),(.75,.5),(.75,1.),(.85,.2),(.85,1.),(.94,.5))
BASE = (.85,.5)
MIN_HISTORY = 3
COLUMNS = ["fpl_player_id","gameweek","observed_minutes","observed_starts","observed_fpl_points",
           "selected_by_percent","official_ep_next_as_published","observed_expected_goals","observed_expected_assists"]


def clock(value):
    ts = datetime.fromisoformat(value.replace("Z","+00:00"))
    if ts.utcoffset() is None:
        raise ValueError("Missing calendar timezone")
    return ts


def matches(path):
    source = json.loads(path.read_bytes())
    if source["tree"] != "268c38a3bf71f12c6fd8bc617e6a5f32ed0f91d2":
        raise ValueError("Unexpected fixture source tree")
    rounds = {TRAIN:defaultdict(list),TEST:defaultdict(list)}
    seen = set()
    for season, gw, mid, ko, h, hg, hx, hs, a, ag, ax, ash in source["rows"]:
        integers = (gw,mid,h,hg,hs,a,ag,ash)
        if ((season,mid) in seen or not all(type(x) is int and x>=0 for x in integers)
                or not all(x>0 for x in (mid,h,a)) or not 1<=gw<=38 or h==a
                or not all(type(x) in (int,float) and isfinite(x) and x>=0 for x in (hx,ax))):
            raise ValueError("Invalid/duplicate calendar row")
        seen.add((season,mid))
        rounds[season][gw].append((clock(ko), h, (hg,hx,hs), a, (ag,ax,ash)))
    if set(rounds[TRAIN])!=set(range(1,39)) or set(rounds[TEST])!=set(range(1,15)):
        raise ValueError("Calendar coverage differs")
    return rounds


def observations(folder):
    manifest = json.loads((folder/"manifest.json").read_bytes())
    if manifest["upstream_tree_sha"] != "268c38a3bf71f12c6fd8bc617e6a5f32ed0f91d2":
        raise ValueError("Unexpected player archive")
    pins = {(r["season"],r["gameweek"]):(r["source_git_blob_sha"],r["rows"]) for r in manifest["source_weeks"]}
    out = {TRAIN:{},TEST:{}}
    for file in sorted(folder.glob("*-GW*.json")):
        data = json.loads(file.read_bytes())
        season = data["season"]
        if data["schema"]!="fpl-core-observed-player-gw-v1" or data["columns"]!=COLUMNS:
            raise ValueError("Invalid player archive columns")
        for w in data["weeks"]:
            gw = w["gameweek"]
            if gw in out[season] or pins[(season,gw)]!=(w["source_git_blob_sha"],len(w["rows"])):
                raise ValueError("Player archive source/coverage differs")
            player = {}
            for pid, rgw, mins, *_ in w["rows"]:
                if type(pid) is not int or pid<1 or rgw!=gw or pid in player or type(mins) is not int or not 0<=mins<=270:
                    raise ValueError("Invalid or duplicate player-gameweek row")
                player[pid] = mins
            out[season][gw] = player
    if set((s,g) for s,weeks in out.items() for g in weeks)!=set(pins):
        raise ValueError("Incomplete player archive")
    return out


def single_round(rows):
    clubs = [club for _,h,_,a,_ in rows for club in (h,a)]
    return len(rows)==10 and len(set(clubs))==20


def known_rounds(rounds, gw):
    # Conservative estimated cutoff and settlement buffer. This enforceable
    # retrospective rule is NOT evidence of actual archive publication time.
    cutoff = min(r[0] for r in rounds[gw]) - timedelta(hours=2)
    return [old for old in sorted(rounds) if old<gw and single_round(rounds[old]) and
            max(r[0] for r in rounds[old])+timedelta(hours=6)<cutoff]


def replay_min_inputs(rounds, players):
    eligible, coverage = {}, []
    for gw in sorted(rounds):
        if not single_round(rounds[gw]):
            coverage.append(dict(gameweek=gw, status="skipped_blank_or_double_round"))
            continue
        past = known_rounds(rounds,gw)
        if len(past) < MIN_HISTORY:
            coverage.append(dict(gameweek=gw, status="insufficient_history"))
            continue
        # Candidate universe is known from prior records, never from target
        # values. Restrict to a contiguous recent run; do not fill absent rows.
        rows, missing, unseen = [], 0, 0
        prior_roster = players[past[-1]]
        unseen = len(set(players[gw])-set(prior_roster))
        counts = [1.,1.,1.]
        sums = [0.,24.,82.]
        for old in past:
            for mins in players[old].values():
                i = bucket(mins); counts[i] += 1; sums[i] += mins
        prior = tuple(n/sum(counts) for n in counts)
        centers = tuple(s/n for s,n in zip(sums,counts))
        for pid in prior_roster:
            hist = []
            for old in reversed(past[-6:]):
                if pid not in players[old]:
                    break
                hist.append(players[old][pid])
            if len(hist) < MIN_HISTORY:
                continue
            if pid not in players[gw]:
                missing += 1; continue
            actual = players[gw][pid]
            bucket(actual)
            rows.append((tuple(reversed(hist)), actual))
        if rows:
            eligible[gw] = (rows,prior,centers)
        coverage.append(dict(gameweek=gw,status="scored" if rows else "no_paired_rows",
                             players_scored=len(rows),missing_targets=missing,target_rows_not_known_in_prior_roster=unseen,
                             supported_history_rounds=past))
    return eligible,coverage


def minutes_score(eligible, knobs, *, raw_baseline_minutes=False):
    results, games, paired = defaultdict(list), {}, {}
    for gw,(rows,prior,centers) in eligible.items():
        paired[gw] = []
        for hist, actual in rows:
            fit = estimate(hist,prior_probabilities=prior,centers=centers,decay=knobs[0],prior_weight=knobs[1])
            old = estimate(hist,prior_probabilities=prior,centers=centers,decay=BASE[0],prior_weight=BASE[1])
            baseline_means = sum(m*.85**i for i,m in enumerate(reversed(hist)))/sum(.85**i for i in range(len(hist)))
            category = bucket(actual)
            last = bucket(hist[-1])
            losses = (-log(fit.probabilities[category]), (fit.p_at_least_60-(category==2))**2,
                      abs((baseline_means if raw_baseline_minutes else fit.x_minutes)-actual),
                      ((baseline_means if raw_baseline_minutes else fit.x_minutes)-actual)**2)
            results["all"].append(losses)
            results[("previous_dnp","previous_cameo","previous_60_plus")[last]].append(losses)
            paired[gw].append((-log(old.probabilities[category]) - losses[0], (old.p_at_least_60-(category==2))**2 - losses[1],
                               abs(baseline_means-actual)-losses[2]))
        games[gw] = len(rows)
    def metrics(r):
        return dict(rows=len(r),state_log_loss=mean(x[0] for x in r),p60_brier=mean(x[1] for x in r),xmins_mae=mean(x[2] for x in r),xmins_rmse=mean(x[3] for x in r)**.5)
    return {k:metrics(v) for k,v in results.items()},games,paired


def minutes_replay(rounds, players):
    train,c_train = replay_min_inputs(rounds[TRAIN],players[TRAIN])
    test,c_test = replay_min_inputs(rounds[TEST],players[TEST])
    scores = [(minutes_score(train,k)[0]["all"]["state_log_loss"],k) for k in (BASE,*GRID)]
    best = min(scores)[1]
    base,_,_ = minutes_score(test,BASE,raw_baseline_minutes=True)
    fitted,games,paired = minutes_score(test,best)
    ci = {k:block_ci([[r[i] for r in b] for b in paired.values()],replicates=400) for i,k in enumerate(("state_log_loss","p60_brier","xmins_mae"))}
    return dict(selection={"scheme":"lowest 2025/26 three-state log loss","chosen_decay_prior":best,
                           "validation":scores,"incumbent_style_decay_prior":BASE},
                held_out_gameweeks=games,held_out_baseline=base,held_out_candidate=fitted,
                ci95_baseline_minus_candidate=ci,training_coverage=c_train,held_out_coverage=c_test,
                model_promotion_allowed=False)


def shot_design(rounds):
    rows = []
    for gw in sorted(rounds):
        if not single_round(rounds[gw]):
            continue
        previous = known_rounds(rounds,gw)
        if len(previous) < 4:
            continue
        past = defaultdict(list)
        for old in previous:
            for _,h,hf,a,af in rounds[old]:
                past[h].append((hf,af))
                past[a].append((af,hf))
        # Season-local club IDs and team histories, up to six completed matches
        # per club. No cross-season identity or current round feature leakage.
        for _,h,hf,a,af in rounds[gw]:
            for home,team,score,opponent in ((1,h,hf[0],a),(0,a,af[0],h)):
                own,opp = past[team][-6:],past[opponent][-6:]
                if len(own)<4 or len(opp)<4: continue
                x = [home] + [v for i in range(3) for v in (
                    mean(o[0][i] for o in own),mean(o[1][i] for o in opp))]
                rows.append((gw,x,score))
    return rows


def shots_replay(rounds):
    import numpy as np
    from scipy.optimize import minimize
    train,test = shot_design(rounds[TRAIN]),shot_design(rounds[TEST])
    fits=[]
    losses=[]
    for count in (5,7):
        x = np.asarray([r[1][:count] for r in train],float)
        y = np.asarray([r[2] for r in train],float)
        mu,std=x.mean(axis=0),x.std(axis=0)
        if np.any(std<=0): raise ValueError("Constant shot-model input")
        z=np.column_stack((np.ones(len(x)),(x-mu)/std))
        # Fixed, equal penalization, not selected using the held-out data.
        def obj(b):
            eta=z@b; rate=np.exp(eta); e=rate-y
            return float(np.sum(rate-y*eta)+4*np.dot(b[1:],b[1:])), z.T@e + np.r_[0.,8*b[1:]]
        fit=minimize(obj,np.zeros(len(z[0])),jac=True,method="L-BFGS-B",bounds=[(-3,3)]*len(z[0]))
        if not fit.success: raise ValueError("Poisson regression did not converge")
        grouped=defaultdict(list); sq=[]
        for gw,features,goal in test:
            eta=float(fit.x[0]+fit.x[1:]@((np.asarray(features[:count])-mu)/std))
            rate=exp(eta)
            grouped[gw].append(rate-goal*eta+lgamma(goal+1))
            sq.append((rate-goal)**2)
        fits.append(dict(poisson_log_loss=mean(v for vs in grouped.values() for v in vs),goals_rmse=mean(sq)**.5))
        losses.append(grouped)
    return dict(features_base=["venue","rolling_goals_for_against","rolling_xg_for_against"],
                additional_feature="rolling_total_shots_for_against",training_team_sides=len(train),held_out_team_sides=len(test),
                held_out_gameweeks=sorted(losses[0]),base=fits[0],with_shots=fits[1],
                poisson_log_loss_ci95_base_minus_shots=block_ci(
                    [[a-b for a,b in zip(losses[0][g],losses[1][g])] for g in sorted(losses[0])],replicates=400),
                model_promotion_allowed=False)


def run(archive, calendar):
    rounds=matches(calendar)
    players=observations(archive)
    return dict(scope="retrospective_research_not_actual_pre_deadline_editions",
        training_season=TRAIN,held_out_season=TEST,
        archive_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(archive.glob("*.json"))},
        calendar_sha256=hashlib.sha256(calendar.read_bytes()).hexdigest(),
        minutes=minutes_replay(rounds,players),shot_volume=shots_replay(rounds),
        selected_v3_changed=False,production_release_enabled=False)


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--archive",type=Path,required=True)
    cli.add_argument("--calendar",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    result=run(args.archive,args.calendar)
    with args.output.open("x") as target:
        json.dump(result,target,indent=2,allow_nan=False)
        target.write("\n")
