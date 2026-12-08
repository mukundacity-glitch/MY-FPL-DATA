import argparse
import gzip
import hashlib
import json
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests
MODEL_REPO = 'mukudahal/FPLVORTEX'

def fresh(value, now, hours=24):
    captured = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if not timedelta(0) <= now - captured <= timedelta(hours=hours):
        raise ValueError('Source is stale or future-dated')

def fetch_model(gameweek, now, session):
    api = f'https://api.github.com/repos/{MODEL_REPO}'
    response = session.get(f'{api}/commits/main', timeout=(10, 45))
    response.raise_for_status()
    commit = response.json()['sha']
    response = session.get(f'{api}/git/trees/{commit}', params={'recursive': '1'}, timeout=(10, 45))
    response.raise_for_status()
    tree = response.json()
    if tree.get('truncated'):
        raise ValueError('Incomplete model source inventory')
    candidates = [p['path'] for p in tree['tree'] if p['path'].startswith('data/forecast-archive/') and f'/gw{gameweek}/' in p['path'] and p['path'].endswith('.json.gz') and (not p['path'].endswith('.outcome.json.gz'))]
    if not candidates:
        raise ValueError(f'No Vortex forecast published for next Gameweek {gameweek}')
    for path in sorted(candidates, reverse=True):
        url = f'https://raw.githubusercontent.com/{MODEL_REPO}/{commit}/{path}'
        response = session.get(url, timeout=(10, 45))
        response.raise_for_status()
        model = json.loads(gzip.decompress(response.content))
        if model['targetGw'] != gameweek:
            continue
        fresh(model['computedAt'], now)
        fresh(model['retrievedAt'], now)
        return (model, {'repository': MODEL_REPO, 'commit': commit, 'path': path, 'url': url, 'sha256': hashlib.sha256(response.content).hexdigest()})
    raise ValueError('No matching fresh Vortex forecast')
