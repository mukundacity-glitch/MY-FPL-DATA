"""Copied user-owned Colab calculations and strict fixture checks; provider access only at ingestion."""
import argparse
import datetime as dt
import difflib
import io
import json
import random
import re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np
import pandas as pd
import requests
import matplotlib.pyplot as plt
from matplotlib.offsetbox import AnnotationBbox, OffsetImage
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle, FancyBboxPatch, Polygon
from PIL import Image
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; fpl-vortex-xg/3.0)'}
CATS_POSITION = [('forwards', 'Forwards', '#27AE60'), ('midfielders', 'Midfielders', '#3B82F6'), ('defenders', 'Defenders', '#F28C38'), ('goalkeepers', 'Goalkeepers', '#8E68D6')]

def get_json(url, extra_headers=None):
    h = dict(HEADERS)
    if extra_headers:
        h.update(extra_headers)
    r = requests.get(url, headers=h, timeout=30)
    r.raise_for_status()
    return r.json()

def fixture_has_ended(fixture: dict) -> bool:
    if not (fixture.get('finished') or fixture.get('finished_provisional')):
        return False
    if fixture.get('team_h_score') is None or fixture.get('team_a_score') is None:
        return False
    kickoff = fixture.get('kickoff_time')
    if not kickoff:
        return False
    kickoff_time = dt.datetime.fromisoformat(kickoff.replace('Z', '+00:00'))
    return kickoff_time <= dt.datetime.now(dt.timezone.utc)

def reporting_period(boot: dict, fixtures: list[dict]) -> dict:
    event_lookup = {int(event['id']): event for event in boot['events']}
    included = []
    latest = 0
    for event_id in sorted(event_lookup):
        games = [fixture for fixture in fixtures if fixture.get('event') == event_id]
        event = event_lookup[event_id]
        if not games:
            if event.get('finished') and event.get('data_checked'):
                latest = event_id
                continue
            break
        if not all((fixture_has_ended(fixture) for fixture in games)):
            break
        included.extend(games)
        latest = event_id
    provisional = any((not event_lookup[int(fixture['event'])].get('data_checked') or not fixture.get('finished') for fixture in included))
    year = season_start_year(boot)
    return {'gameweek': latest, 'range': f'GW1–GW{latest}' if latest else 'No completed gameweek', 'season': f'{year}–{str(year + 1)[2:]}', 'fixtures': included, 'fixture_count': len(included), 'provisional': provisional, 'status': 'Provisional FPL data' if provisional else 'FPL data checked', 'cutoff_utc': max((fixture['kickoff_time'] for fixture in included), default=None), 'retrieved_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'unassigned_fixtures': sum((fixture.get('event') is None for fixture in fixtures))}

def period_metadata(period: dict) -> dict:
    return {key: value for key, value in period.items() if key != 'fixtures'}

def _validate_event_statistics(payload: dict, games: list[dict], fields: tuple[str, ...]) -> dict[int, dict]:
    records = payload.get('elements')
    if not isinstance(records, list) or not records:
        raise ValueError('FPL gameweek statistics are missing')
    records_by_id = {int(record['id']): record for record in records}
    if len(records_by_id) != len(records):
        raise ValueError('Duplicate FPL player statistics')
    appearances = set()
    fixture_ids = {int(fixture['id']) for fixture in games}
    for record in records:
        stats = record.get('stats', {})
        for field in fields:
            value = stats.get(field)
            if value is None or not np.isfinite(float(value)) or float(value) < 0:
                raise ValueError(f"Missing/invalid {field} for player {record['id']}")
        for explanation in record.get('explain', []):
            if int(explanation['fixture']) not in fixture_ids:
                raise ValueError('FPL live data includes a fixture outside its gameweek')
            if any((item.get('identifier') == 'minutes' and float(item.get('value', 0)) > 0 for item in explanation.get('stats', []))):
                appearances.add(int(explanation['fixture']))
    if appearances != fixture_ids:
        raise ValueError('Player statistics have not arrived for every completed fixture')
    for field in ('goals_scored', 'defensive_contribution'):
        if field not in fields:
            continue
        expected = {}
        for fixture in games:
            fixture_stats = fixture.get('stats', [])
            matching = [item for item in fixture_stats if item.get('identifier') == field]
            if not matching:
                if field == 'goals_scored' and sum((fixture['team_h_score'], fixture['team_a_score'])) == 0:
                    continue
                raise ValueError(f"Fixture {fixture['id']} has no {field} validation data")
            for item in matching:
                for entry in item.get('h', []) + item.get('a', []):
                    player_id = int(entry['element'])
                    expected[player_id] = expected.get(player_id, 0) + float(entry['value'])
        for player_id in set(records_by_id) | set(expected):
            record = records_by_id.get(player_id)
            actual = float(record['stats'][field]) if record else 0.0
            if actual != expected.get(player_id, 0.0):
                raise ValueError(f'Fixture/live {field} mismatch for player {player_id}')
    if 'goals_scored' in fields:
        goals = sum((float(record['stats']['goals_scored']) for record in records))
        own_goals = sum((float(record['stats'].get('own_goals', 0)) for record in records))
        official_goals = sum((fixture['team_h_score'] + fixture['team_a_score'] for fixture in games))
        if goals + own_goals != official_goals:
            raise ValueError('FPL live goal totals have not caught up with final scores')
    if 'expected_goals' in fields and sum((float(record['stats']['expected_goals']) for record in records)) <= 0:
        raise ValueError('Completed fixtures have no published xG data')
    return records_by_id

def cumulative_player_bootstrap(boot: dict, period: dict, fields: tuple[str, ...], cache_dir: Path) -> dict:
    if not period['gameweek']:
        raise ValueError('No complete gameweek available')
    event_ids = sorted({int(fixture['event']) for fixture in period['fixtures']})
    cache_dir.mkdir(parents=True, exist_ok=True)

    def fetch_event(event_id: int) -> tuple[int, dict]:
        url = f'https://fantasy.premierleague.com/api/event/{event_id}/live/'
        payload = get_json(url)
        games = [fixture for fixture in period['fixtures'] if fixture['event'] == event_id]
        # Future review fixtures may have zero-value explain placeholders, but never include live statistics.
        pending = set(period.get('pending_fixture_ids', ())) if event_id == period['gameweek'] else set()
        if pending:
            for record in payload['elements']:
                for explanation in record.get('explain', []):
                    if explanation['fixture'] in pending and any(float(item.get('value', 0)) != 0 or float(item.get('points', 0)) != 0 for item in explanation.get('stats', [])):
                        raise ValueError('Pending review fixture has live player statistics')
                record['explain'] = [e for e in record.get('explain', []) if e['fixture'] not in pending]
        _validate_event_statistics(payload, games, fields)
        return (event_id, payload)
    totals = {int(player['id']): {field: 0.0 for field in fields} for player in boot['elements']}
    with ThreadPoolExecutor(max_workers=4) as executor:
        for event_id, payload in executor.map(fetch_event, event_ids):
            for record in payload['elements']:
                player_totals = totals.get(int(record['id']))
                if player_totals is None:
                    if any((float(record['stats'][field]) > 0 for field in fields)):
                        raise ValueError(f"Historical player {record['id']} missing from bootstrap")
                    continue
                for field in fields:
                    player_totals[field] += float(record['stats'][field])
            (cache_dir / f'{season_start_year(boot)}_GW{event_id}.json').write_text(json.dumps(payload), encoding='utf-8')
    limited_boot = dict(boot)
    limited_boot['elements'] = [dict(player, **totals[int(player['id'])]) for player in boot['elements']]
    limited_boot['report_period'] = period_metadata(period)
    return limited_boot

def season_start_year(boot):
    return int(boot['events'][0]['deadline_time'][:4])

def teams_table(boot):
    return pd.DataFrame(boot['teams'])[['id', 'code', 'name', 'short_name']]

def mix_fpl_position(boot):
    """Team xG by position, plus xG total, goals and top contributor."""
    el = pd.DataFrame(boot['elements'])
    el['xg'] = pd.to_numeric(el['expected_goals'], errors='coerce').fillna(0.0)
    el['goals'] = pd.to_numeric(el['goals_scored'], errors='coerce').fillna(0.0)
    piv = el.pivot_table(index='team', columns='element_type', values='xg', aggfunc='sum', fill_value=0.0)
    for t in (1, 2, 3, 4):
        if t not in piv.columns:
            piv[t] = 0.0
    piv = piv.rename(columns={1: 'goalkeepers', 2: 'defenders', 3: 'midfielders', 4: 'forwards'})
    agg = el.groupby('team').agg(xg_total=('xg', 'sum'), goals=('goals', 'sum'))
    top = el.sort_values('xg', ascending=False).groupby('team').head(1).set_index('team')
    piv = piv.join(agg)
    piv['top_player'] = top['web_name']
    piv['top_share'] = (top['xg'] / piv['xg_total'].replace(0, np.nan) * 100).fillna(0)
    teams = teams_table(boot).set_index('id')
    piv.insert(0, 'team', teams.loc[piv.index, 'name'].values)
    return (piv.reset_index(drop=True), CATS_POSITION)
import base64
import math
import shutil
import subprocess
import sys
from html import escape as html_escape
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from PIL.PngImagePlugin import PngInfo

def defcon_team_data(boot):
    players = pd.DataFrame(boot['elements']).copy()
    if 'element_type' not in players or 'minutes' not in players:
        raise ValueError('Required FPL player fields are missing')
    outfield = players[players['element_type'].isin((2, 3, 4))].copy()
    explicit = pd.to_numeric(outfield.get('defensive_contribution', pd.Series(dtype=float)), errors='coerce')
    if len(explicit) == len(outfield) and explicit.notna().any():
        outfield['defcon_actions'] = explicit.fillna(0)
        provenance = 'FPL defensive_contribution season actions'
    else:
        needed = {'clearances_blocks_interceptions', 'tackles', 'recoveries'}
        if not needed.issubset(outfield.columns):
            raise ValueError('No FPL DEFCON action data in bootstrap. Check API fields before publishing.')
        cbi = pd.to_numeric(outfield['clearances_blocks_interceptions'], errors='coerce').fillna(0)
        tackles = pd.to_numeric(outfield['tackles'], errors='coerce').fillna(0)
        recoveries = pd.to_numeric(outfield['recoveries'], errors='coerce').fillna(0)
        outfield['defcon_actions'] = cbi + tackles + np.where(outfield['element_type'].isin([3, 4]), recoveries, 0)
        provenance = 'FPL CBI + tackles (+ recoveries for MID/FWD)'
    outfield['mins'] = pd.to_numeric(outfield['minutes'], errors='coerce').fillna(0)
    position_names = {2: 'defenders', 3: 'midfielders', 4: 'forwards'}
    outfield['category'] = outfield['element_type'].map(position_names)
    totals = outfield.pivot_table(index='team', columns='category', values='defcon_actions', aggfunc='sum', fill_value=0)
    for position in position_names.values():
        if position not in totals:
            totals[position] = 0.0
    totals = totals[list(position_names.values())].copy()
    totals['actions'] = totals.sum(axis=1)
    totals['minutes'] = outfield.groupby('team')['mins'].sum()
    totals['actions90'] = (totals['actions'] * 90 / totals['minutes'].replace(0, np.nan)).fillna(0)
    names = teams_table(boot).set_index('id')['name']
    totals.insert(0, 'team', names.reindex(totals.index).values)
    team_players = {}
    sorted_players = outfield.sort_values(['defcon_actions', 'id'], ascending=[False, True])
    for team_id, group in sorted_players.groupby('team', sort=False):
        team_players[names.loc[team_id]] = [{'name': str(rec.web_name), 'value': float(rec.defcon_actions), 'code': str(getattr(rec, 'code', '')), 'photo': str(getattr(rec, 'photo', '')), 'role': position_names[int(rec.element_type)]} for rec in group.head(3).itertuples(index=False)]
    columns = [('defenders', 'DEF', '#27AE60'), ('midfielders', 'MID', '#3B82F6'), ('forwards', 'FWD', '#F28C38')]
    return (totals.reset_index(drop=True), columns, team_players, provenance)
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any
FOTMOB_API = 'https://www.fotmob.com/api/data'
FOTMOB_LEAGUE_ID = 47

def _fotmob_team_normalize(value: str) -> str:
    return re.sub('[^a-z0-9]', '', str(value).lower())

def _fotmob_team_name(raw: Any, mapping: dict[str, str]) -> str:
    if isinstance(raw, dict):
        raw = raw.get('name') or raw.get('longName') or raw.get('shortName')
    name = mapping.get(_fotmob_team_normalize(str(raw)))
    if not name:
        raise ValueError(f'Unknown FotMob team {raw!r}; revise FOTMOB_TEAM_ALIASES')
    return name

def _fotmob_fetch(path: str, params: dict[str, str]) -> dict:
    response = requests.get(FOTMOB_API + path, params=params, headers=HEADERS, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError(f'Invalid FotMob JSON for {path}')
    return payload

def _fotmob_utc(value: str) -> dt.datetime:
    if not value:
        raise ValueError('Missing UTC kickoff')
    parsed = dt.datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Kickoff must contain a timezone')
    return parsed.astimezone(dt.timezone.utc)

def _fotmob_day_matches(date: dt.date, day_cache: dict[str, list[dict]]) -> list[dict]:
    key = date.strftime('%Y%m%d')
    if key not in day_cache:
        payload = _fotmob_fetch('/matches', {'date': key})
        result = []
        for league in payload.get('leagues', []):
            if not isinstance(league, dict):
                continue
            if str(league.get('id', league.get('primaryId', ''))) != str(FOTMOB_LEAGUE_ID):
                continue
            result.extend((item for item in league.get('matches', []) if isinstance(item, dict)))
        day_cache[key] = result
    return day_cache[key]

def _fotmob_find_match(fixture: dict, home: str, away: str, expected: tuple[int, int], names: dict[str, str], day_cache: dict[str, list[dict]]) -> str:
    kickoff = _fotmob_utc(fixture['kickoff_time'])
    possible: dict[str, dict] = {}
    for shift in (-1, 0, 1):
        for match in _fotmob_day_matches((kickoff + dt.timedelta(days=shift)).date(), day_cache):
            if not match.get('id'):
                continue
            try:
                if (_fotmob_team_name(match.get('home', {}), names), _fotmob_team_name(match.get('away', {}), names)) != (home, away):
                    continue
                if (int(match['home']['score']), int(match['away']['score'])) != expected:
                    continue
                if not match.get('status', {}).get('finished'):
                    continue
                possible[str(match['id'])] = match
            except (ValueError, TypeError, KeyError):
                continue
    if len(possible) != 1:
        raise ValueError(f'FotMob fixture lookup matched {len(possible)} entries for {home} vs {away}')
    return next(iter(possible))

def _fotmob_goal_minute(event: dict) -> float:
    raw = event.get('timeStr', event.get('time'))
    if raw is None:
        raw = event.get('time')
    if isinstance(raw, str):
        stripped = raw.strip().replace('’', "'").replace('′', "'").rstrip("'")
        found = re.fullmatch('(\\d+)(?:\\s*\\+\\s*(\\d+))?', stripped)
        if not found:
            raise ValueError(f'Unknown FotMob goal time format: {raw!r}')
        minute = float(int(found.group(1)))
    elif isinstance(raw, (int, float)):
        minute = float(raw)
    else:
        raise ValueError(f'Unknown FotMob goal minute: {raw!r}')
    if not np.isfinite(minute) or minute < 0:
        raise ValueError('Negative or invalid goal minute')
    return min(90.0, minute)

def _fotmob_parse_verified_goals(details: dict, expected: tuple[int, int]) -> list[dict]:
    events_container = details.get('content', {}).get('matchFacts', {}).get('events', {})
    events = events_container.get('events', []) if isinstance(events_container, dict) else []
    if not isinstance(events, list):
        raise ValueError('FotMob goals are not an event list')
    goals = [event for event in events if isinstance(event, dict) and str(event.get('type', '')).lower() in ('goal', 'owngoal', 'own goal') and (event.get('isPenaltyShootoutEvent') is not True)]
    if len(goals) != sum(expected):
        raise ValueError(f'FotMob has {len(goals)} events, but FPL score needs {sum(expected)} goals')
    if any((event.get('homeScore') is None or event.get('awayScore') is None for event in goals)):
        raise ValueError('FotMob does not provide pre-goal scores for all goals')
    goals = sorted(goals, key=lambda event: int(event['homeScore']) + int(event['awayScore']))
    verified = []
    current = (0, 0)
    for index, goal in enumerate(goals):
        previous = (int(goal['homeScore']), int(goal['awayScore']))
        if previous != current:
            raise ValueError(f'FotMob inconsistent goal score sequence at event {index}: {previous} vs {current}')
        following = (int(goals[index + 1]['homeScore']), int(goals[index + 1]['awayScore'])) if index + 1 < len(goals) else expected
        delta = (following[0] - current[0], following[1] - current[1])
        if delta not in ((1, 0), (0, 1)):
            raise ValueError(f'Invalid FotMob score transition: {current} -> {following}')
        side = 'h' if delta == (1, 0) else 'a'
        verified.append({'minute': _fotmob_goal_minute(goal), 'side': side, 'own_goal': bool(goal.get('ownGoal')), 'event_id': str(goal.get('eventId', '')), 'source_time': str(goal.get('timeStr', goal.get('time', '')))})
        current = following
    if current != expected:
        raise ValueError('FotMob goals do not reconcile to official FPL score')
    if any((verified[i]['minute'] > verified[i + 1]['minute'] for i in range(len(verified) - 1))):
        raise ValueError('FotMob chronological goal minutes contradict score progression')
    return verified

def _timeline_from_verified_goals(goals: list[dict], expected: tuple[int, int]) -> dict[str, float]:
    if (sum((goal['side'] == 'h' for goal in goals)), sum((goal['side'] == 'a' for goal in goals))) != expected:
        raise ValueError('Archived goal totals do not match FPL score')
    totals = {'winning': 0.0, 'drawing': 0.0, 'losing': 0.0}
    home_score = away_score = 0
    previous = 0.0
    for goal in goals:
        minute = float(goal['minute'])
        if not np.isfinite(minute) or not previous <= minute <= 90:
            raise ValueError('Archived goals are not chronological within regulation')
        state = 'winning' if home_score > away_score else 'losing' if home_score < away_score else 'drawing'
        totals[state] += minute - previous
        if goal['side'] == 'h':
            home_score += 1
        elif goal['side'] == 'a':
            away_score += 1
        else:
            raise ValueError('Invalid archived scoring side')
        previous = minute
    state = 'winning' if home_score > away_score else 'losing' if home_score < away_score else 'drawing'
    totals[state] += 90.0 - previous
    if abs(sum(totals.values()) - 90.0) > 1e-07:
        raise ValueError('Goal states did not total 90 minutes')
    return totals

def _verified_fotmob_fixture(fixture: dict, home: str, away: str, expected: tuple[int, int], names: dict[str, str], day_cache: dict[str, list[dict]], archive: Path) -> dict[str, float]:
    archive.mkdir(parents=True, exist_ok=True)
    fixture_id = str(fixture['id'])
    cache_path = archive / f'fpl_{fixture_id}.json'

    def matches_current(item: dict) -> bool:
        return item.get('fixture_id') == fixture_id and item.get('home') == home and (item.get('away') == away) and (tuple(item.get('score', [])) == expected) and (item.get('kickoff') == fixture.get('kickoff_time')) and (item.get('provider') == 'FotMob')
    cached = {}
    if cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding='utf-8'))
        except (ValueError, OSError):
            cached = {}
        if matches_current(cached) and cached.get('schema_version') == 2:
            return _timeline_from_verified_goals(cached['goals'], expected)
    match_id = str(cached['fotmob_match_id']) if matches_current(cached) and cached.get('fotmob_match_id') else _fotmob_find_match(fixture, home, away, expected, names, day_cache)
    details = _fotmob_fetch('/matchDetails', {'matchId': str(match_id)})
    general = details.get('general', {})
    header = details.get('header', {})
    if str(general.get('matchId')) != str(match_id) or int(general.get('leagueId', 0)) != FOTMOB_LEAGUE_ID:
        raise ValueError('FotMob match identity/league mismatch')
    if not general.get('finished') or not header.get('status', {}).get('finished'):
        raise ValueError('FotMob match is not confirmed finished')
    if (_fotmob_team_name(general.get('homeTeam', {}), names), _fotmob_team_name(general.get('awayTeam', {}), names)) != (home, away):
        raise ValueError('FotMob teams differ from FPL fixture')
    if abs((_fotmob_utc(general['matchTimeUTCDate']) - _fotmob_utc(fixture['kickoff_time'])).total_seconds()) > 18 * 3600:
        raise ValueError('FotMob kickoff timestamp mismatch')
    header_teams = header.get('teams', [])
    if len(header_teams) != 2 or tuple((int(x['score']) for x in header_teams)) != expected:
        raise ValueError('FotMob final score differs from FPL')
    goals = _fotmob_parse_verified_goals(details, expected)
    minutes = _timeline_from_verified_goals(goals, expected)
    stored = {'schema_version': 2, 'time_basis': 'regulation_90', 'provider': 'FotMob', 'fotmob_match_id': str(match_id), 'fixture_id': fixture_id, 'kickoff': fixture.get('kickoff_time'), 'home': home, 'away': away, 'score': list(expected), 'goals': goals}
    temp = cache_path.with_suffix('.tmp')
    temp.write_text(json.dumps(stored, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(cache_path)
    return minutes
ESPN_SCOREBOARD_URL = 'https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard'
_ESPN_FPL_NAMES = {'AFC Bournemouth': 'Bournemouth', 'Brighton & Hove Albion': 'Brighton', 'Manchester City': 'Man City', 'Manchester United': 'Man Utd', 'Newcastle United': 'Newcastle', 'Tottenham Hotspur': 'Spurs', 'Nottingham Forest': "Nott'm Forest", 'Leeds United': 'Leeds'}

def _verified_espn_fixture(fixture, home, away, expected, day_cache, archive):
    day = fixture['kickoff_time'][:10].replace('-', '')
    key = 'espn:' + day
    if key not in day_cache:
        response = requests.get(ESPN_SCOREBOARD_URL, params={'dates': day}, headers=HEADERS, timeout=(10, 40))
        response.raise_for_status()
        day_cache[key] = response.json()
    matches = []
    for event in day_cache[key].get('events', []):
        for match in event.get('competitions', []):
            sides = {side['homeAway']: side for side in match['competitors']}
            team_name = lambda side: _ESPN_FPL_NAMES.get(side['team']['displayName'], side['team']['displayName'])
            if team_name(sides['home']) == home and team_name(sides['away']) == away:
                matches.append((event, match, sides))
    if len(matches) != 1:
        raise ValueError('ESPN fixture identity missing or ambiguous')
    event, match, sides = matches[0]
    if not match['status']['type'].get('completed'):
        raise ValueError('ESPN match is not finished')
    if tuple((int(sides[side]['score']) for side in ('home', 'away'))) != expected:
        raise ValueError('ESPN final score differs from official FPL')
    if abs((_fotmob_utc(event['date']) - _fotmob_utc(fixture['kickoff_time'])).total_seconds()) > 3600:
        raise ValueError('ESPN kickoff differs from official FPL')
    goals = []
    for detail in match.get('details', []):
        if not detail.get('scoringPlay') or detail.get('shootout'):
            continue
        if detail.get('scoreValue') != 1:
            raise ValueError('Unsupported ESPN scoring event')
        clock = detail['clock']['displayValue']
        parsed = re.fullmatch("(\\d+)'(?:\\+(\\d+)')?", clock)
        if not parsed:
            raise ValueError('ESPN goal clock is missing or ambiguous')
        minute = int(parsed.group(1))
        if not 0 <= minute <= 90 or (parsed.group(2) and minute not in (45, 90)):
            raise ValueError('Unsupported regulation/stoppage clock')
        team = str(detail['team']['id'])
        home_id, away_id = (str(sides['home']['id']), str(sides['away']['id']))
        if team not in (home_id, away_id):
            raise ValueError('Unresolved ESPN scoring side')
        goals.append({'minute': minute, 'side': 'h' if team == home_id else 'a', 'own_goal': bool(detail.get('ownGoal')), 'source_time': clock})
    minutes = _timeline_from_verified_goals(goals, expected)
    archive.mkdir(parents=True, exist_ok=True)
    stored = {'schema_version': 2, 'provider': 'ESPN', 'event_id': str(event['id']), 'fixture_id': str(fixture['id']), 'home': home, 'away': away, 'kickoff': fixture['kickoff_time'], 'score': list(expected), 'goals': goals, 'time_basis': 'regulation_90', 'source_url': ESPN_SCOREBOARD_URL + '?dates=' + day, 'verified_at': dt.datetime.now(dt.timezone.utc).isoformat()}
    path = archive / ('fpl_' + str(fixture['id']) + '_espn.json')
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(stored, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)
    return minutes

def _fotmob_name_map(boot: dict) -> dict[str, str]:
    official = teams_table(boot)['name'].tolist()
    name_map = {_fotmob_team_normalize(name): name for name in official}
    for alias, canonical in FOTMOB_TEAM_ALIASES.items():
        if canonical in official:
            name_map[_fotmob_team_normalize(alias)] = canonical
    return name_map

FOTMOB_TEAM_ALIASES = {'Manchester City': 'Man City', 'Manchester United': 'Man Utd', 'Newcastle United': 'Newcastle', 'Wolverhampton Wanderers': 'Wolves', 'Tottenham Hotspur': 'Spurs', 'Tottenham': 'Spurs', 'Nottingham Forest': "Nott'm Forest", 'Brighton and Hove Albion': 'Brighton', 'Brighton & Hove Albion': 'Brighton', 'West Ham United': 'West Ham', 'AFC Bournemouth': 'Bournemouth', 'Leeds United': 'Leeds', 'Sunderland AFC': 'Sunderland', 'Leicester City': 'Leicester', 'Crystal Palace FC': 'Crystal Palace', 'Fulham FC': 'Fulham', 'Coventry City': 'Coventry', 'Ipswich Town': 'Ipswich'}
