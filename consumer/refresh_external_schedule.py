"""Refresh verified club kickoffs from ESPN scoreboards. Leave manual rows intact."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import gzip
import json

ROOT = Path(__file__).resolve().parents[1]
SCHEDULE = ROOT / 'configs/external_schedule.json'
SPORTS = {'eng.fa': 'FA_CUP', 'eng.league_cup': 'EFL_CUP', 'uefa.champions': 'UCL',
          'uefa.europa': 'UEL', 'uefa.europa.conf': 'UECL'}
# Stable ESPN club identity -> FPL short name. Resolve season-specific FPL IDs from the edition.
CLUBS = dict(zip('359 362 349 337 331 363 388 384 368 370 306 373 357 364 382 360 361 393 367 366'.split(),
                 'ARS AVL BOU BRE BHA CHE COV CRY EVE FUL HUL IPS LEE LIV MCI MUN NEW NFO TOT SUN'.split()))
SOURCE = 'espn-scoreboard'


def load_month(slug, month):
    url = f'https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={month}&limit=500'
    with urlopen(Request(url, headers={'User-Agent': 'VortexFPLData/1.0'}), timeout=20) as response:
        data = response.read(12_000_001)
    if len(data) > 12_000_000:
        raise ValueError('Scoreboard exceeds size limit')
    if data.startswith(b'\x1f\x8b'):
        from io import BytesIO
        with gzip.GzipFile(fileobj=BytesIO(data)) as stream:
            data = stream.read(12_000_001)
        if len(data) > 12_000_000:
            raise ValueError('Decoded scoreboard exceeds size limit')
    events = json.loads(data)['events']
    if not isinstance(events, list) or len(events) >= 500:
        raise ValueError('Invalid or truncated scoreboard')
    return events


def parse_events(events, competition, ids, start, end):
    rows = {}
    for event in events:
        if event['status']['type']['name'] not in ('STATUS_SCHEDULED', 'STATUS_FINAL',
                                                   'STATUS_FULL_TIME', 'STATUS_IN_PROGRESS',
                                                   'STATUS_FINAL_PEN', 'STATUS_FINAL_AET'):
            continue
        game = event['competitions'][0]
        if game.get('timeValid') is not True:
            continue
        kickoff = datetime.fromisoformat(event['date'].replace('Z', '+00:00'))
        if not start <= kickoff < end:
            continue
        pair = {c['homeAway']: c['team'] for c in game['competitors']}
        if set(pair) != {'home', 'away'}:
            continue
        for venue, other in [('home', 'away'), ('away', 'home')]:
            tid = ids.get(CLUBS.get(str(pair[venue]['id'])))
            if tid is None or not pair[other].get('displayName'):
                continue
            key = (competition, str(event['id']), tid)
            row = dict(source=SOURCE, event_id=key[1], team_id=tid, competition=competition,
                       kickoff_time=kickoff.astimezone(timezone.utc).isoformat(),
                       venue=venue, opponent=pair[other]['displayName'])
            if key in rows and rows[key] != row:
                raise ValueError('Conflicting event')
            rows[key] = row
    return list(rows.values())


def refresh(old, ids, now, fetch=load_month):
    if set(ids) != set(CLUBS.values()) or len(set(ids.values())) != 20:
        raise ValueError('Review team mapping for this season')
    start, end = now - timedelta(days=14), now + timedelta(days=85)
    months = sorted({(start + timedelta(days=i)).strftime('%Y%m') for i in range(100)})
    manual = [r for r in old['matches'] if r.get('source') != SOURCE]
    managed = []
    for slug, code in SPORTS.items():
        events = [e for month in months for e in fetch(slug, month)]
        managed.extend(parse_events(events, code, ids, start, end))
    if not managed:
        raise ValueError('No verified matches. Retain last published file')
    def key(row):
        return row['team_id'], row['competition'], datetime.fromisoformat(row['kickoff_time'].replace('Z','+00:00'))
    overrides = set(map(key, manual))
    matches = manual + [row for row in managed if key(row) not in overrides]
    return dict(old, status='verified_schedule', matches=sorted(matches, key=key),
                note='ESPN scoreboards, confirmed kickoff times only. Manual entries and international breaks are retained.')


if __name__ == '__main__':
    with gzip.open(ROOT / 'exports/metrics_current/current-predictions.json.gz') as stream:
        teams = json.load(stream)['teams']
    result = refresh(json.loads(SCHEDULE.read_text()), {t['short_name']: t['id'] for t in teams},
                     datetime.now(timezone.utc))
    temp = SCHEDULE.with_suffix('.tmp')
    temp.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    temp.replace(SCHEDULE)
    print('Verified team fixtures', len(result['matches']))
