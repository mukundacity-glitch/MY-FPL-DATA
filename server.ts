import express from 'express';
import path from 'node:path';
import { getDataHub } from './server/dataHub.ts';

const app = express();
const PORT = Number(process.env.PORT) || 3000;

app.use(express.json());

// Static media assets & pre-rendered graphics
app.use('/assets', express.static(path.resolve('assets')));
app.use('/graphics', express.static(path.resolve('output/Graphics')));

// Health & provenance
app.get('/api/health', (_req, res) => {
  const hub = getDataHub();
  res.json({
    ok: true,
    product: 'Vortex FPL Data',
    season: hub.edition.season,
    gameweek: hub.edition.start_gameweek,
    status: hub.edition.status,
  });
});

app.get('/api/edition', (_req, res) => {
  const hub = getDataHub();
  res.json(hub.edition);
});

app.get('/api/players', (req, res) => {
  const hub = getDataHub();
  const search = String(req.query.search ?? '').trim().toLowerCase();
  const position = String(req.query.position ?? 'ALL').toUpperCase();
  const team = String(req.query.team ?? 'ALL').toUpperCase();
  const maxPrice = req.query.maxPrice ? Number(req.query.maxPrice) : null;
  const maxOwnership = req.query.maxOwnership ? Number(req.query.maxOwnership) : null;
  const minXmins = req.query.minXmins ? Number(req.query.minXmins) : null;
  const sort = String(req.query.sort ?? 'xpts');
  const limit = Math.min(Math.max(Number(req.query.limit) || 100, 1), 750);
  const offset = Math.max(Number(req.query.offset) || 0, 0);

  let list = hub.players;
  if (search) {
    list = list.filter(
      (p) =>
        p.name.toLowerCase().includes(search) ||
        p.team_short.toLowerCase().includes(search) ||
        p.team_name.toLowerCase().includes(search)
    );
  }
  if (position !== 'ALL') {
    list = list.filter((p) => p.position === position);
  }
  if (team !== 'ALL') {
    list = list.filter((p) => p.team_short === team || String(p.team_id) === team);
  }
  if (maxPrice !== null && Number.isFinite(maxPrice)) {
    list = list.filter((p) => p.price_gbp_m !== null && p.price_gbp_m <= maxPrice);
  }
  if (maxOwnership !== null && Number.isFinite(maxOwnership)) {
    list = list.filter((p) => p.ownership_pct !== null && p.ownership_pct <= maxOwnership);
  }
  if (minXmins !== null && Number.isFinite(minXmins)) {
    list = list.filter((p) => p.expected_minutes !== null && p.expected_minutes >= minXmins);
  }

  const sorted = [...list].sort((a, b) => {
    const val = (p: typeof a): number => {
      switch (sort) {
        case 'xmins':
          return p.expected_minutes ?? -1;
        case 'value':
          return p.xpts_per_gbp_m ?? -1;
        case 'ownership':
          return p.ownership_pct ?? -1;
        case 'transfers':
          return p.net_transfers_event ?? -99999999;
        case 'price':
          return p.price_gbp_m ?? -1;
        case 'haul':
          return p.p_10plus ?? -1;
        case 'xg':
          return (p.expected_goals ?? 0) + (p.expected_assists ?? 0);
        case 'points':
          return Number((p.totals?.total_points as number | undefined) ?? -1);
        case 'xpts':
        default:
          return p.analytical_xpts ?? -1;
      }
    };
    const diff = val(b) - val(a);
    if (diff !== 0) return diff;
    return (b.expected_minutes ?? 0) - (a.expected_minutes ?? 0) || a.player_id - b.player_id;
  });

  res.json({
    total: sorted.length,
    gameweek: hub.edition.start_gameweek,
    players: sorted.slice(offset, offset + limit),
  });
});

app.get('/api/players/:id', (req, res) => {
  const hub = getDataHub();
  const id = Number(req.params.id);
  const player = hub.playerMap.get(id);
  if (!player) {
    res.status(404).json({ error: 'Player not found in current edition' });
    return;
  }

  const horizon = (hub.playerHorizonByPlayer.get(id) ?? [])
    .filter((row) => Number(row.gameweek) >= hub.edition.start_gameweek)
    .sort((a, b) => Number(a.gameweek) - Number(b.gameweek));

  const rawScenarios = Array.isArray(hub.scenarios.scenarios)
    ? (hub.scenarios.scenarios as Array<Record<string, unknown>>)
    : [];
  const playerScenarios = rawScenarios
    .map((sc) => {
      const playersObj = (sc.players as Record<string, unknown> | undefined) ?? {};
      const entry = playersObj[String(id)] as Record<string, unknown> | undefined;
      if (!entry) return null;
      return {
        scenario_id: sc.scenario_id,
        weight: sc.weight,
        ...entry,
      };
    })
    .filter(Boolean);

  res.json({
    player,
    horizon,
    scenarios: playerScenarios,
  });
});

app.get('/api/teams', (_req, res) => {
  const hub = getDataHub();
  res.json({
    season: hub.edition.season,
    teams: hub.teams,
  });
});

app.get('/api/fixtures', (req, res) => {
  const hub = getDataHub();
  const gw = req.query.gw ? Number(req.query.gw) : null;
  const fixtures = gw !== null && Number.isFinite(gw)
    ? hub.fixtures.filter((f) => f.gameweek === gw)
    : hub.fixtures;

  // Build 5-GW ticker per team starting at current start_gameweek
  const startGw = hub.edition.start_gameweek;
  const windowGws = [startGw, startGw + 1, startGw + 2, startGw + 3, startGw + 4];
  const ticker = Array.from(hub.teamMap.values()).map((team) => {
    const cells = windowGws.map((g) => {
      const matches = hub.fixtures.filter(
        (f) => f.gameweek === g && (f.home_team_id === team.team_id || f.away_team_id === team.team_id)
      );
      if (matches.length === 0) {
        return { gameweek: g, blank: true, fixtures: [] };
      }
      return {
        gameweek: g,
        blank: false,
        fixtures: matches.map((m) => {
          const isHome = m.home_team_id === team.team_id;
          return {
            fixture_id: m.fixture_id,
            opponent_short: isHome ? m.away_short : m.home_short,
            venue: isHome ? 'H' : 'A',
            fdr: isHome ? m.overall_fdr_home : m.overall_fdr_away,
            cs_prob: isHome ? m.home_clean_sheet_probability : m.away_clean_sheet_probability,
            lambda_for: isHome ? m.model_lambda_home : m.model_lambda_away,
            lambda_against: isHome ? m.model_lambda_away : m.model_lambda_home,
          };
        }),
      };
    });

    const fdrVals = cells.flatMap((c) =>
      c.fixtures.map((f) => f.fdr).filter((v): v is number => v !== null)
    );
    const avgFdr = fdrVals.length > 0 ? fdrVals.reduce((a, b) => a + b, 0) / fdrVals.length : null;
    return {
      ...team,
      avg_fdr_5gw: avgFdr,
      cells,
    };
  });

  ticker.sort((a, b) => (a.avg_fdr_5gw ?? 99) - (b.avg_fdr_5gw ?? 99));

  res.json({
    start_gameweek: startGw,
    through_gameweek: hub.edition.through_gameweek,
    window_gameweeks: windowGws,
    fixtures,
    ticker,
  });
});

app.get('/api/insights', (_req, res) => {
  const hub = getDataHub();
  const activePlayers = hub.players.filter((p) => (p.analytical_xpts ?? 0) > 0);

  const captaincy = [...activePlayers]
    .sort((a, b) => (b.analytical_xpts ?? 0) - (a.analytical_xpts ?? 0) || (b.expected_minutes ?? 0) - (a.expected_minutes ?? 0))
    .slice(0, 10);

  const differentials = [...activePlayers]
    .filter((p) => p.ownership_pct !== null && p.ownership_pct < 10)
    .sort((a, b) => (b.analytical_xpts ?? 0) - (a.analytical_xpts ?? 0) || (b.expected_minutes ?? 0) - (a.expected_minutes ?? 0))
    .slice(0, 10);

  const valuePicks = [...activePlayers]
    .filter((p) => p.xpts_per_gbp_m !== null && (p.expected_minutes ?? 0) >= 60)
    .sort((a, b) => (b.xpts_per_gbp_m ?? 0) - (a.xpts_per_gbp_m ?? 0))
    .slice(0, 10);

  const teamNews = hub.players
    .filter((p) => p.availability_status !== 'a' || p.news.length > 0 || p.who_benefits.length > 0)
    .sort((a, b) => (b.ownership_pct ?? 0) - (a.ownership_pct ?? 0))
    .slice(0, 20);

  const risers = [...hub.players]
    .filter((p) => p.net_transfers_event !== null)
    .sort((a, b) => (b.net_transfers_event ?? 0) - (a.net_transfers_event ?? 0))
    .slice(0, 8);

  const fallers = [...hub.players]
    .filter((p) => p.net_transfers_event !== null)
    .sort((a, b) => (a.net_transfers_event ?? 0) - (b.net_transfers_event ?? 0))
    .slice(0, 8);

  res.json({
    gameweek: hub.edition.start_gameweek,
    captaincy,
    differentials,
    valuePicks,
    teamNews,
    priceWatch: { risers, fallers },
    scenariosSummary: {
      schema: hub.scenarios.schema,
      method: hub.scenarios.method,
      start_gameweek: hub.scenarios.start_gameweek,
      through_gameweek: hub.scenarios.through_gameweek,
      quality: hub.scenarios.quality,
      scenario_count: Array.isArray(hub.scenarios.scenarios) ? hub.scenarios.scenarios.length : 0,
    },
    workbookPriceWatch: hub.workbookViews['Price Watch'] ?? null,
    workbookTop100: hub.workbookViews['Top 100 Template'] ?? null,
  });
});

app.get('/api/accuracy', (_req, res) => {
  const hub = getDataHub();
  res.json({
    ledger: hub.accuracyLedger,
    calibration: hub.edition.calibration_availability,
  });
});

app.get('/api/graphics', (_req, res) => {
  const hub = getDataHub();
  res.json({ graphics: hub.graphics });
});

async function startServer() {
  // Warm up data hub once
  getDataHub();

  if (process.env.NODE_ENV !== 'production') {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve('dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`Vortex FPL Data listening on http://0.0.0.0:${PORT}`);
  });
}

startServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
