"""One immutable edition per calculation. No model selectors or publishing."""
from collections import defaultdict
from datetime import datetime, UTC, timedelta
from hashlib import sha256
import gzip
import json
from math import fsum, isclose, isfinite
from pathlib import Path
from types import MappingProxyType as frozen

from vortex_math._core.day3_team_goal_components import project as projected_goals
from vortex_math._core.day3_team_odds import project as odds
from vortex_math._core.fpl_scoring import FixtureEvents, score_fixture, score_manager_picks, transfer_hit_points
from ._core.model import calculate_predictions as _compute
from vortex_math._core.point_in_time import instant

_SEAL = {
    'player_forecast': 'VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON',
    'team_goals': 'VORTEX-V2-PHASE3-COMPONENT-TOTAL-GOAL-LAMBDA',
    'team_probabilities': 'VORTEX-V1-PHASE4-BASELINE-POISSON',
    'team_fdr': 'VORTEX-V1-PHASE4-POISSON-CS-FDR',
    'scoring': 'official_2026_27_attributed_fixture_and_manager_scoring',
}
_PARTS = ('appearance_points goal_points assist_points clean_sheet_points '
          'goals_conceded_deduction save_points penalty_save_points defcon_points '
          'bonus_points negative_event_deductions').split()


def calculate(**observations):
    """Calculate metric tables from normalized data. No strategy or recommendations."""
    gw = observations['target_gameweek']
    if not 1 <= gw <= 38 or any(not 1 <= w < gw for w in observations['settled_gameweeks']):
        raise ValueError('Target leakage')
    return _compute(**observations)


def _check(actual, expected):
    if isinstance(expected, str):
        ok = actual == expected
    else:
        ok = isfinite(actual) and isclose(actual, expected, abs_tol=1e-9, rel_tol=1e-10)
    if not ok:
        raise ValueError(f'Inconsistent metric {actual!r} vs {expected!r}')


def _freeze(value):
    if isinstance(value, dict):
        return frozen({k: _freeze(v) for k,v in value.items()})
    if isinstance(value, list):
        return tuple(map(_freeze, value))
    return value


class Bank:
    """Use open_bank with an independently pinned SHA-256."""
    def __init__(self, doc, digest):
        self.sha256 = digest
        self.metadata = _freeze(doc['metadata'])
        tables = doc['tables']
        self._players = {}
        self._teams = defaultdict(list)
        self._fixtures = defaultdict(list)
        self._horizon = {}
        self._ids = {t['id'] for t in doc['teams']}
        teams = {}
        seen = set()
        first = self.metadata['start_gameweek']
        last = self.metadata['through_gameweek']
        for r in tables['team_fixture']:
            fid, gw = r['fixture_id'], r['gameweek']
            if fid in teams or not first <= gw <= last:
                raise ValueError('Invalid team fixture')
            teams[fid] = r
            if {r['home_team_id'],r['away_team_id']} - self._ids or r['home_team_id']==r['away_team_id']:
                raise ValueError('Unknown or identical team')
            goals = projected_goals(r, fixture_uncertainty=r['home_lambda_uncertainty'])
            for side in ('home', 'away'):
                key = 'model_lambda_'+side
                _check(r[key], goals[key])
                _check(r['overall_fdr_'+side], (r['attack_fdr_'+side]+r['defence_fdr_'+side])/2)
                tid = r[side+'_team_id']
                self._teams[tid,gw].append(frozen(dict(
                    fixture_id=fid, team_id=tid, gameweek=gw,
                    projected_goals=r[key], clean_sheet_probability=r[side+'_clean_sheet_probability'],
                    attack_fdr=r['attack_fdr_'+side], defence_fdr=r['defence_fdr_'+side],
                    overall_fdr=r['overall_fdr_'+side], detail=_freeze(r))))
            for key,value in odds(goals['model_lambda_home'], goals['model_lambda_away']).items():
                _check(r[key], value)
        for r in tables['player_fixture']:
            pid, fid = r['player_id'], r['fixture_id']
            t = teams[fid]
            if ((pid,fid) in seen or r['gameweek'] != t['gameweek']
                    or r['team_id'] not in (t['home_team_id'],t['away_team_id'])):
                raise ValueError('Invalid player fixture')
            seen.add((pid,fid))
            _check(r['fixture_expected_points'], fsum(r[k] for k in _PARTS))
            _check(r['analytical_xpts'], r['fixture_expected_points'])
            if not 0 <= r['expected_minutes'] <= 90:
                raise ValueError('Impossible expected minutes')
            self._fixtures[pid,r['gameweek']].append(_freeze(r))
        for r in tables['player_gameweek']:
            key = r['player_id'], r['gameweek']
            fx = self._fixtures.get(key, ())
            if key in self._players or len(fx) != r['fixture_count'] or not first <= key[1] <= last:
                raise ValueError('Invalid player week')
            xp, mins = r['gameweek_expected_points'], r['expected_minutes']
            if r['coverage'] == 'pending':
                if xp is not None or mins is not None:
                    raise ValueError('Pending total')
            else:
                if r['coverage'] != ('complete' if fx else 'blank'):
                    raise ValueError('Coverage mismatch')
                _check(xp, fsum(f['fixture_expected_points'] for f in fx))
                for k in ('expected_minutes','expected_goals','expected_assists'):
                    _check(r[k], fsum(f[k] for f in fx))
            self._players[key] = frozen(dict(r, xpts=xp, xmins=mins,
                xpts_per_minute=xp/mins if mins else None,
                xpts_per90=90*xp/mins if mins else None,
                xgi=r['expected_goals']+r['expected_assists'] if xp is not None else None,
                fixtures=tuple(fx)))
        ids = {p['player_id'] for p in doc['roster']}
        if self._players.keys() != {(pid,w) for pid in ids for w in range(first,last+1)} or self._fixtures.keys()-self._players.keys():
            raise ValueError('Missing or extra player weeks')
        for r in tables['player_horizon']:
            pid = r['player_id']
            if pid in self._horizon:
                raise ValueError('Duplicate player horizon')
            for n in (1,3,5,6,8,10):
                k = 'final_gameweek_xpts' if n == 1 else f'next_{n}_xpts'
                values = [self.player(pid,w)['xpts'] for w in range(first,min(first+n,last+1))]
                if None not in values and r[k+'_coverage']=='complete':
                    _check(r[k],fsum(values))
            self._horizon[pid] = _freeze(r)
        if self._horizon.keys() != ids:
            raise ValueError('Incomplete horizons')

    def player(self, player_id, gameweek):
        return self._players[player_id,gameweek]

    def team(self, team_id, gameweek):
        if team_id not in self._ids or not self.metadata['start_gameweek'] <= gameweek <= self.metadata['through_gameweek']:
            raise KeyError(gameweek)
        return tuple(self._teams.get((team_id,gameweek), ()))

    def horizon(self, player_id):
        return self._horizon[player_id]


def open_bank(path, *, expected_sha256, season, gameweek, now=None):
    """Read a pinned bridge export. Explicit time is for offline replay."""
    data = gzip.decompress(Path(path).read_bytes())
    digest = sha256(data).hexdigest()
    if digest != expected_sha256:
        raise ValueError('Untrusted edition')
    doc = json.loads(data)
    m = doc['metadata']
    stamp = instant(m['calculated_at'])
    if not stamp <= (now or datetime.now(UTC)) < min(stamp+timedelta(hours=12), instant(m['target_deadline'])):
        raise ValueError('Stale or future edition')
    if season != m['season'] or season != '2026-27' or m['start_gameweek'] != gameweek or not 1 <= gameweek <= 38:
        raise ValueError('Wrong edition')
    if any(m['selected_math'].get(k) != v for k,v in _SEAL.items()):
        raise ValueError('Unexpected formula')
    weeks = set(m['settled_history_gameweeks'])
    if weeks != set(range(1,gameweek)) or any(r['gameweek'] not in weeks for r in doc['player_history']):
        raise ValueError('History outside cutoff or incomplete')
    if doc.get('decisions'):
        raise ValueError('Unexpected strategy payload')
    return Bank(doc, digest)
