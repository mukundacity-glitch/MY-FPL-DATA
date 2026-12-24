"""VORTEX 6.0.0. Pure metric functions and a single, immutable snapshot reader."""
from collections import defaultdict
from datetime import datetime, UTC, timedelta
import gzip
from hashlib import sha256
import json
from math import fsum, isclose, isfinite
from pathlib import Path
from types import MappingProxyType as frozen

from ._core.day3_team_goal_components import project as projected_goals
from ._core.day3_team_forecast import calculate_team_forecasts as team_metrics
from ._core.day3_team_odds import project as odds
from ._core.fpl_scoring import FixtureEvents, score_fixture, score_manager_picks, transfer_hit_points
from ._core.point_in_time import instant
from ._core.player import xmins_estimate as _minutes, fixture_projection as _fixture
from ._core.haul_tail import candidate_haul15  # experimental; not wired into bank outputs
from ._core.haul_ladder import candidate_haul_probabilities  # experimental; opt-in only
from ._core.points_risk import candidate_points_distributions, candidate_points_covariance
from ._core.joint_minutes import candidate_joint_minutes_distributions
from ._core.fixture_bonus import allocate_fixture_bonus, candidate_fixture_bonus
from ._core.start_probability import candidate_start_probability as _candidate_start

VERSION = '6.0.0'
_FIELDS = ('starts minutes goals_scored assists expected_goals expected_assists '
           'bonus saves').split()


def _rates(row):
    x, m = row['xpts'], row['xmins']
    return frozen(dict(row, xpts_per_minute=x/m if m else None,
                       xpts_per90=90*x/m if m else None,
                       xgi=row['expected_goals']+row['expected_assists'] if x is not None else None))


def _manual_minutes(value):
    if value is None:
        return None
    if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 90:
        raise ValueError("Manual expected minutes must be finite and between 0 and 90 per fixture")
    return int(round(value))


def calculate(*, player, history, team_fixture, gameweek, minutes_override=None):
    """One player-fixture. Explicit manual minutes are a labelled scenario, never the default forecast."""
    minutes_override = _manual_minutes(minutes_override)
    if not history:
        raise ValueError('Missing history')
    weeks=[r['gameweek'] for r in history]
    if weeks != list(range(weeks[0],weeks[0]+len(weeks))) or not 1<=weeks[0]<=weeks[-1]<gameweek<=38:
        raise ValueError('Out-of-order, duplicate, incomplete or future history')
    if player['element_type'] not in (1,2,3,4) or player['team']!=team_fixture['team_id'] or gameweek!=team_fixture['gameweek']:
        raise ValueError('Wrong fixture or position')
    if any(r['player_id']!=player['id'] or any(not isfinite(float(r[k])) or float(r[k])<0 for k in _FIELDS) for r in history):
        raise ValueError('Invalid observation')
    data={k:fsum(float(r[k]) for r in history) for k in _FIELDS}
    for key in ('yellow_cards','red_cards','defensive_contribution_hits','appearances'):
        if any(key not in r for r in history):
            raise ValueError('Missing attributed event counts')
        data[key]=sum(r[key] for r in history)
    data.update(element_type=player['element_type'],status=player['status'],
                chance_of_playing_next_round=player['chance_of_playing_next_round'])
    chance=data['chance_of_playing_next_round']
    if chance is not None and not 0<=chance<=100:
        raise ValueError('Invalid chance')
    mins,confidence,_=_minutes(data,{'history':history})
    if minutes_override is not None:
        mins,confidence=minutes_override,"manual"
    fdr,cs=team_fixture['attack_fdr'],team_fixture['clean_sheet_probability']
    if not 1<=fdr<=5 or not 0<=cs<=1:
        raise ValueError('Invalid fixture context')
    row=_fixture(data,mins,team_fixture['home'],fdr,cs)
    return _rates(dict(row, player_id=player['id'],gameweek=gameweek,team_id=player['team'],
                       fixture_id=team_fixture['fixture_id'],minutes_confidence=confidence,
                       **({"scenario":"manual_minutes","scenario_minutes_per_fixture":minutes_override} if minutes_override is not None else {})))


def candidate_start_probability(history, *, target_gameweek, prior_probability):
    """Experimental single-fixture XI start probability from verified history.

    Give ordered (GW, bool) observations and an earlier-cohort start rate.
    Unknown history and unallocated double-gameweek outcomes must be omitted.
    This capability requires independent forward validation before activation.
    """
    return _candidate_start(
        history, target_gameweek=target_gameweek, prior_probability=prior_probability,
        prior_weight=0.5, half_life=1.5,
    )


def fdr_fixture(home_projected_goals, away_projected_goals):
    """Canonical model-only FDR for a matched fixture's positive goal rates.

    Continuous 1–5 ratings (lower is easier), not standalone legacy
    integer threshold bands. No market blending or availability adjustment.
    Consumers own input freshness, fixture identity and scenario selection.
    """
    result = odds(home_projected_goals, away_projected_goals)
    for side, rate in (("home", home_projected_goals), ("away", away_projected_goals)):
        result["model_lambda_" + side] = rate
        result["overall_fdr_" + side] = (
            result["attack_fdr_" + side] + result["defence_fdr_" + side]
        ) / 2
    return frozen(result)


def _read(path,digest,compressed):
    raw=Path(path).read_bytes()
    if not compressed:
        raw=gzip.decompress(raw)
    if sha256(raw).hexdigest()!=digest:
        raise ValueError('Wrong edition hash')
    return json.loads(gzip.decompress(raw) if compressed else raw)


def _team(r,side):
    goals=projected_goals(r,fixture_uncertainty=r['home_lambda_uncertainty'])
    result=odds(goals['model_lambda_home'],goals['model_lambda_away'])
    for k,v in result.items():
        if not (r[k]==v if isinstance(v,str) else isclose(r[k],v,abs_tol=1e-10)):
            raise ValueError('Inconsistent team probabilities')
    xg=goals['model_lambda_'+side]
    attack,defence=result['attack_fdr_'+side],result['defence_fdr_'+side]
    if not isclose(xg,r['model_lambda_'+side]) or not isclose((attack+defence)/2,r['overall_fdr_'+side]):
        raise ValueError('Inconsistent team goals or FDR')
    return frozen(dict(team_id=r[side+'_team_id'],home=side=='home',gameweek=r['gameweek'],
        fixture_id=r['fixture_id'],projected_goals=xg,attack_fdr=attack,defence_fdr=defence,
        overall_fdr=(attack+defence)/2,clean_sheet_probability=result[side+'_clean_sheet_probability'],
        odds=frozen(result)))


def observation(p,w):
    lines=p['explain']
    events=[s for line in lines for s in line['stats']]
    return dict(p['stats'],gameweek=w,player_id=p['id'],
        appearances=sum(s['identifier']=='minutes' and s['value']>0 for s in events),
        defensive_contribution_hits=sum(s['identifier']=='defensive_contribution' and s['points']>0 for s in events),
        **{k:sum(s['value'] for s in events if s['identifier']==k) for k in ('yellow_cards','red_cards')})


class _Bank:
    def __init__(self, archive, source, metadata):
        self.metadata=frozen(metadata)
        self._teams=defaultdict(list)
        self._players={}
        self._history=defaultdict(list)
        self._ids={t['id'] for t in archive['bootstrap']['teams']}
        self._pending=set()
        start=metadata['gameweek']
        fixtures={f['id']:f for f in archive['fixtures'] if f['event'] is None or f['event']>=start}
        for fid,f in fixtures.items():
            if not f['event'] or not f['kickoff_time']:
                self._pending.update((f[side],w) for side in ('team_h','team_a')
                                     for w in ([f['event']] if f['event'] else range(start,39)))
        seen=set()
        for r in source['tables']['team_fixture']:
            if r['gameweek']<start:
                continue
            fid=r['fixture_id']
            f=fixtures[fid]
            if (fid in seen or f['finished'] or f['event']!=r['gameweek'] or
                (f['team_h'],f['team_a'])!=(r['home_team_id'],r['away_team_id']) or
                instant(f['kickoff_time'])!=instant(r['kickoff_time'])):
                raise ValueError('Fixture identity mismatch')
            seen.add(fid)
            for side in ('home','away'):
                row=_team(r,side)
                self._teams[row['team_id'],row['gameweek']].append(row)
        if seen!={i for i,f in fixtures.items() if f['event'] and f['kickoff_time']}:
            raise ValueError('Missing scheduled fixture')
        for p in archive['bootstrap']['elements']:
            if p['id'] in self._players or p['team'] not in self._ids:
                raise ValueError('Invalid player')
            self._players[p['id']]=p
        for w in metadata['settled_history_gameweeks']:
            for p in archive['live'][str(w)]['elements']:
                self._history[p['id']].append(observation(p,w))
        self.player_ids=tuple(sorted(self._players))

    def team(self,team_id,gameweek):
        if team_id not in self._ids or not self.metadata['gameweek']<=gameweek<=38:
            raise KeyError((team_id,gameweek))
        return tuple(self._teams.get((team_id,gameweek),()))

    def player(self,player_id,gameweek,*,minutes_override=None):
        minutes_override = _manual_minutes(minutes_override)
        p=self._players[player_id]
        team=p['team']
        games=self.team(team,gameweek)
        history=self._history.get(player_id,[])
        if ((team,gameweek) in self._pending or
                (games and (not history or history[-1]['gameweek']!=self.metadata['history_through_gameweek']))):
            return _rates(dict(player_id=player_id,team_id=team,gameweek=gameweek,coverage='pending',
                               xpts=None,xmins=None,expected_goals=None,expected_assists=None,fixtures=(),
                               **({"scenario":"manual_minutes","scenario_minutes_per_fixture":minutes_override} if minutes_override is not None else {})))
        rows=tuple(calculate(player=p,history=history,team_fixture=f,gameweek=gameweek,minutes_override=minutes_override) for f in games)
        return _rates(dict(player_id=player_id,team_id=team,gameweek=gameweek,fixtures=rows,
                           coverage='complete' if games else 'blank',
                           **({"scenario":"manual_minutes","scenario_minutes_per_fixture":minutes_override} if minutes_override is not None else {}),
                           **{k:fsum(r[k] for r in rows) for k in ('xpts','xmins','expected_goals','expected_assists')}))

    def horizon(self,player_id,weeks,*,minutes_override=None):
        minutes_override = _manual_minutes(minutes_override)
        first=self.metadata['gameweek']
        if type(weeks)!=int or not 1<=weeks<=39-first:
            raise ValueError('Invalid horizon')
        rows=[self.player(player_id,w,minutes_override=minutes_override) for w in range(first,first+weeks)]
        pending=any(r['coverage']=='pending' for r in rows)
        return frozen(dict(weeks=weeks,coverage='pending' if pending else 'complete',
                           **({"scenario":"manual_minutes","scenario_minutes_per_fixture":minutes_override} if minutes_override is not None else {}),
                           **{k:None if pending else fsum(r[k] for r in rows)
                              for k in ('xpts','xmins','expected_goals','expected_assists')}))


def _open_bank(archive, source, *, forecast_sha256, season, gameweek, deadline, now, archive_sha256=None):
    m=source['metadata']
    weeks=m['settled_history_gameweeks']
    if (season!=m['season'] or not 1<=gameweek<=38 or
        not weeks or weeks!=list(range(1,weeks[-1]+1)) or weeks[-1]>=gameweek or
        archive['next_gameweek']!=m['start_gameweek'] or not {str(w) for w in weeks}<=set(archive['live'])):
        raise ValueError('Wrong cutoff or season')
    cutoff=weeks[-1]
    events={e['id']:e for e in archive['bootstrap']['events']}
    if any(events[w].get('data_checked') is not True for w in weeks):
        raise ValueError('Replay history is not score locked')
    for f in archive['fixtures']:
        if f['event'] in weeks and (
                not (f['finished'] or f.get('started') and f.get('finished_provisional'))
                or any(type(f[k]) is not int or f[k]<0 for k in ('team_h_score','team_a_score'))
                or instant(f['kickoff_time'])>=instant(archive['source_snapshot_at'])):
            raise ValueError('Unverified historical fixture')
    clock=now or datetime.now(UTC)
    for stamp in (m['calculated_at'],archive['source_snapshot_at']):
        if not instant(stamp)<=clock<min(instant(stamp)+timedelta(hours=12),deadline):
            raise ValueError('Stale, future or closed edition')
    return _Bank(archive,source,dict(version=VERSION,season=season,gameweek=gameweek,
        archive_sha256=archive_sha256,forecast_sha256=forecast_sha256,provisional=True,
        settled_history_gameweeks=tuple(weeks),history_through_gameweek=cutoff))


def open_bank(archive_path,team_path,*,archive_sha256,forecast_sha256,season,gameweek,now=None):
    """Replay the settled portion of a matching archive and forecast edition."""
    archive=_read(archive_path,archive_sha256,True)
    source=_read(team_path,forecast_sha256,False)
    cutoff=archive['through_gameweek']
    if source['metadata']['start_gameweek']!=gameweek or cutoff!=gameweek-1 or set(archive['live'])!={str(w) for w in range(1,cutoff+1)}:
        raise ValueError('Wrong archive coverage')
    return _open_bank(archive,source,forecast_sha256=forecast_sha256,season=season,
                      gameweek=gameweek,deadline=instant(source['metadata']['target_deadline']),
                      now=now,archive_sha256=archive_sha256)


def open_planning_bank(path, *, forecast_sha256, season, gameweek, now=None):
    """Replay official settled history captured alongside the next-week forecast."""
    source=_read(path,forecast_sha256,False)
    replay=source['planning_history']
    meta=source['metadata']
    weeks=meta['settled_history_gameweeks']
    issued_for=meta['start_gameweek']
    clock=now or datetime.now(UTC)
    events={e['id']:e for e in replay['bootstrap']['events']}
    start_deadline=instant(meta['target_deadline'])
    deadline=instant(events[gameweek]['deadline_time'])
    if (replay['schema_version']!=1 or replay['source_snapshot_at']!=meta['calculated_at']
            or set(replay['live'])!={str(w) for w in weeks}
            or instant(events[issued_for]['deadline_time'])!=start_deadline
            or instant(meta['calculated_at'])>=start_deadline
            or (gameweek!=issued_for and not (gameweek==issued_for+1 and start_deadline<=clock<deadline))):
        raise ValueError('Planning history belongs to a different capture')
    return _open_bank(replay,source,forecast_sha256=forecast_sha256,season=season,
                      gameweek=gameweek,deadline=deadline,now=clock)
