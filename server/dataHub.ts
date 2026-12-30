import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';

export interface TeamMeta {
  team_id: number;
  name: string;
  short_name: string;
  badge_code: number;
}

export interface MergedPlayer {
  player_id: number;
  player_code: number | null;
  name: string;
  team_id: number;
  team_short: string;
  team_name: string;
  position: string;
  price_gbp_m: number | null;
  ownership_pct: number | null;
  availability_status: string;
  chance_of_playing_next_round_pct: number | null;
  availability_probability: number | null;
  availability_reason: string;
  return_date: string | null;
  news: string;
  analytical_xpts: number | null;
  expected_minutes: number | null;
  expected_goals: number | null;
  expected_assists: number | null;
  xpts_per_minute: number | null;
  xpts_per_gbp_m: number | null;
  points_mean: number | null;
  points_std: number | null;
  p10_points: number | null;
  p25_points: number | null;
  p50_points: number | null;
  p75_points: number | null;
  p90_points: number | null;
  p_10plus: number | null;
  p_15plus: number | null;
  p_min_0: number | null;
  p_min_1_59: number | null;
  p_min_60_89: number | null;
  p_min_90: number | null;
  start_any_probability: number | null;
  sixty_any_probability: number | null;
  appearance_any_probability: number | null;
  congestion_factor: number | null;
  congestion_flags: string[];
  rest_days: number | null;
  net_transfers_event: number | null;
  transfers_in_event: number | null;
  transfers_out_event: number | null;
  price_change_band: string | null;
  price_change_percent: number | null;
  event_price_delta_gbp_m: number | null;
  season_price_delta_gbp_m: number | null;
  set_piece_role: string | null;
  penalty_order: number | null;
  direct_freekick_order: number | null;
  corner_fk_order: number | null;
  who_benefits: unknown[];
  yellow_cards: number | null;
  defcon_hit_pct: number | null;
  form: Record<string, unknown> | null;
  totals: Record<string, unknown> | null;
  per90: Record<string, unknown> | null;
  next_five_gameweeks: unknown[];
  decision_ready: boolean;
  coverage: string;
}

export interface FixtureRow {
  fixture_id: number;
  gameweek: number;
  home_team_id: number;
  away_team_id: number;
  home_short: string;
  away_short: string;
  home_name: string;
  away_name: string;
  kickoff_time: string;
  model_lambda_home: number | null;
  model_lambda_away: number | null;
  home_clean_sheet_probability: number | null;
  away_clean_sheet_probability: number | null;
  overall_fdr_home: number | null;
  overall_fdr_away: number | null;
}

export interface GraphicAsset {
  id: string;
  title: string;
  imageUrl: string;
  caption: string;
  post: string;
  hashtags: string;
}

export interface DataHub {
  edition: {
    receipt: Record<string, unknown>;
    freshness: {
      is_stale: boolean;
      age_hours: number | null;
      max_age_hours: number;
      diagnostic_code: string | null;
      target_deadline: string | null;
      calculated_at: string | null;
      note: string;
    };
    market_odds_status: Record<string, unknown>;
    calibration_availability: Record<string, unknown>;
    season: string;
    start_gameweek: number;
    through_gameweek: number;
    settled_gameweeks: number[];
    status: string;
  };
  teams: Array<Record<string, unknown>>;
  teamMap: Map<number, TeamMeta>;
  players: MergedPlayer[];
  playerMap: Map<number, MergedPlayer>;
  fixtures: FixtureRow[];
  playerHorizonByPlayer: Map<number, Array<Record<string, unknown>>>;
  teamFixtureForecasts: Array<Record<string, unknown>>;
  scenarios: Record<string, unknown>;
  workbookViews: Record<string, unknown>;
  accuracyLedger: Record<string, unknown>;
  graphics: GraphicAsset[];
}

function readJsonFile(relPath: string): Record<string, unknown> {
  const fullPath = path.resolve(relPath);
  if (!fs.existsSync(fullPath)) return {};
  return JSON.parse(fs.readFileSync(fullPath, 'utf8')) as Record<string, unknown>;
}

function readGzipJsonFile(relPath: string): Record<string, unknown> {
  const fullPath = path.resolve(relPath);
  if (!fs.existsSync(fullPath)) return {};
  const buf = fs.readFileSync(fullPath);
  return JSON.parse(zlib.gunzipSync(buf).toString('utf8')) as Record<string, unknown>;
}

function safeNum(val: unknown): number | null {
  return typeof val === 'number' && Number.isFinite(val) ? val : null;
}

function normalizePosition(pos: unknown): string {
  const raw = String(pos ?? '').toUpperCase();
  if (raw === 'GKP' || raw === 'GK') return 'GK';
  if (raw === 'DEF' || raw === 'MID' || raw === 'FWD') return raw;
  return raw || 'N/A';
}

function titleFromSlug(slug: string): string {
  return slug
    .split('_')
    .map((part) => (part === 'xpts' ? 'xPts' : part.charAt(0).toUpperCase() + part.slice(1)))
    .join(' ');
}

function scanGraphics(): GraphicAsset[] {
  const dir = path.resolve('output/Graphics');
  if (!fs.existsSync(dir)) return [];
  const files = fs.readdirSync(dir).filter((f) => f.endsWith('.png')).sort();
  return files.map((file) => {
    const id = file.replace(/\.png$/, '');
    const captionPath = path.join(dir, `${id}_caption.txt`);
    const postPath = path.join(dir, `${id}_post.txt`);
    const hashtagsPath = path.join(dir, `${id}_hashtags.txt`);
    return {
      id,
      title: titleFromSlug(id),
      imageUrl: `/graphics/${file}`,
      caption: fs.existsSync(captionPath) ? fs.readFileSync(captionPath, 'utf8').trim() : '',
      post: fs.existsSync(postPath) ? fs.readFileSync(postPath, 'utf8').trim() : '',
      hashtags: fs.existsSync(hashtagsPath) ? fs.readFileSync(hashtagsPath, 'utf8').trim() : '',
    };
  });
}

let cachedHub: DataHub | null = null;

export function getDataHub(): DataHub {
  if (cachedHub) return cachedHub;

  const planning = readJsonFile('exports/metrics_current/planning.json');
  const receipt = readJsonFile('exports/metrics_current/receipt.json');
  const scenarios = readJsonFile('exports/metrics_current/scenarios.json');
  const teamStats = readJsonFile('exports/team_statistics/latest.json');
  const playerStats = readGzipJsonFile('exports/player_statistics/latest.json.gz');
  const remainingSeason = readGzipJsonFile('exports/remaining_season/latest.json.gz');
  const workbook = readGzipJsonFile('exports/workbook_views/latest.json.gz');
  const accuracyLedger = readJsonFile('reports/accuracy_ledger.json');
  const marketOddsStatus = readJsonFile('reports/market_odds_status.json');
  const calibrationAvailability = readJsonFile('reports/calibration_availability.json');

  const rawTeams = Array.isArray(teamStats.teams) ? (teamStats.teams as Array<Record<string, unknown>>) : [];
  const teamMap = new Map<number, TeamMeta>();
  for (const t of rawTeams) {
    const id = Number(t.team_id);
    if (Number.isFinite(id)) {
      teamMap.set(id, {
        team_id: id,
        name: String(t.name ?? `Team ${id}`),
        short_name: String(t.short_name ?? `T${id}`),
        badge_code: Number(t.badge_code ?? 0),
      });
    }
  }

  const psMap = new Map<number, Record<string, unknown>>();
  const rawPs = Array.isArray(playerStats.players) ? (playerStats.players as Array<Record<string, unknown>>) : [];
  for (const p of rawPs) {
    const id = Number(p.player_id);
    if (Number.isFinite(id)) psMap.set(id, p);
  }

  const wbViews = (workbook.views as Record<string, unknown>) ?? {};
  const wbNameMap = new Map<number, { name: string; price: number | null; ownership: number | null }>();
  const wbPlayerData = (wbViews['Player Data'] as Record<string, unknown> | undefined)?.rows;
  if (Array.isArray(wbPlayerData)) {
    for (const row of wbPlayerData as Array<Record<string, unknown>>) {
      const id = Number(row.player_id);
      if (Number.isFinite(id)) {
        wbNameMap.set(id, {
          name: String(row.player ?? `Player #${id}`),
          price: safeNum(row.price_gbp_m),
          ownership: safeNum(row.official_ownership_pct),
        });
      }
    }
  }

  const rawPlanningPlayers = Array.isArray(planning.players)
    ? (planning.players as Array<Record<string, unknown>>)
    : [];

  const players: MergedPlayer[] = rawPlanningPlayers.map((pp) => {
    const id = Number(pp.player_id);
    const teamId = Number(pp.team_id);
    const ps = psMap.get(id);
    const wb = wbNameMap.get(id);
    const team = teamMap.get(teamId);

    const price = safeNum(ps?.price_gbp_m) ?? wb?.price ?? null;
    const xpts = safeNum(pp.analytical_xpts);
    const ownership = safeNum(ps?.ownership_pct) ?? wb?.ownership ?? null;
    const avail = (pp.availability_breakdown as Record<string, unknown> | undefined) ?? {};
    const priceSig = (pp.price_change_signal as Record<string, unknown> | undefined) ?? {};

    return {
      player_id: id,
      player_code: safeNum(pp.player_code) ?? safeNum(ps?.player_code),
      name: String(ps?.player ?? wb?.name ?? `Player #${id}`),
      team_id: teamId,
      team_short: team?.short_name ?? String(ps?.team ?? `T${teamId}`),
      team_name: team?.name ?? `Team ${teamId}`,
      position: normalizePosition(pp.position ?? ps?.position),
      price_gbp_m: price,
      ownership_pct: ownership,
      availability_status: String(avail.status ?? ps?.availability_status ?? 'u'),
      chance_of_playing_next_round_pct: safeNum(ps?.chance_of_playing_next_round_pct) ?? (safeNum(avail.official_chance) !== null ? Math.round((safeNum(avail.official_chance) ?? 0) * 100) : null),
      availability_probability: safeNum(pp.availability_probability),
      availability_reason: String(avail.reason ?? 'unknown'),
      return_date: typeof avail.return_date === 'string' ? avail.return_date : null,
      news: String(pp.news ?? ''),
      analytical_xpts: xpts,
      expected_minutes: safeNum(pp.expected_minutes),
      expected_goals: safeNum(pp.expected_goals),
      expected_assists: safeNum(pp.expected_assists),
      xpts_per_minute: safeNum(pp.xpts_per_minute),
      xpts_per_gbp_m: xpts !== null && price !== null && price > 0 ? Number((xpts / price).toFixed(3)) : null,
      points_mean: safeNum(pp.points_mean),
      points_std: safeNum(pp.points_std),
      p10_points: safeNum(pp.p10_points),
      p25_points: safeNum(pp.p25_points),
      p50_points: safeNum(pp.p50_points),
      p75_points: safeNum(pp.p75_points),
      p90_points: safeNum(pp.p90_points),
      p_10plus: safeNum(pp.p_10plus),
      p_15plus: safeNum(pp.p_15plus),
      p_min_0: safeNum(pp.p_min_0),
      p_min_1_59: safeNum(pp.p_min_1_59),
      p_min_60_89: safeNum(pp.p_min_60_89),
      p_min_90: safeNum(pp.p_min_90),
      start_any_probability: safeNum(pp.start_any_probability),
      sixty_any_probability: safeNum(pp.sixty_any_probability),
      appearance_any_probability: safeNum(pp.appearance_any_probability),
      congestion_factor: safeNum(pp.congestion_factor),
      congestion_flags: Array.isArray(pp.congestion_flags) ? pp.congestion_flags.map(String) : [],
      rest_days: safeNum(pp.rest_days),
      net_transfers_event: safeNum(pp.net_transfers_event) ?? safeNum(ps?.net_transfers_event),
      transfers_in_event: safeNum(priceSig.transfers_in_event) ?? safeNum(ps?.transfers_in_event),
      transfers_out_event: safeNum(priceSig.transfers_out_event) ?? safeNum(ps?.transfers_out_event),
      price_change_band: typeof pp.price_change_band === 'string' ? pp.price_change_band : null,
      price_change_percent: safeNum(priceSig.price_change_percent),
      event_price_delta_gbp_m: safeNum(ps?.event_price_delta_gbp_m),
      season_price_delta_gbp_m: safeNum(ps?.season_price_delta_gbp_m),
      set_piece_role: typeof pp.set_piece_role === 'string' ? pp.set_piece_role : null,
      penalty_order: safeNum(pp.penalty_order),
      direct_freekick_order: safeNum(pp.direct_freekick_order),
      corner_fk_order: safeNum(pp.corner_fk_order),
      who_benefits: Array.isArray(pp.who_benefits) ? pp.who_benefits : [],
      yellow_cards: safeNum(pp.yellow_cards),
      defcon_hit_pct: safeNum(ps?.defcon_hit_pct),
      form: (ps?.form as Record<string, unknown> | undefined) ?? null,
      totals: (ps?.totals as Record<string, unknown> | undefined) ?? null,
      per90: (ps?.per90 as Record<string, unknown> | undefined) ?? null,
      next_five_gameweeks: Array.isArray(ps?.next_five_gameweeks) ? ps.next_five_gameweeks : [],
      decision_ready: Boolean(pp.decision_ready),
      coverage: String(pp.coverage ?? 'unknown'),
    };
  });

  const playerMap = new Map<number, MergedPlayer>();
  for (const p of players) playerMap.set(p.player_id, p);

  const rawFixtures = Array.isArray(planning.fixtures)
    ? (planning.fixtures as Array<Record<string, unknown>>)
    : [];
  const fixtures: FixtureRow[] = rawFixtures.map((f) => {
    const homeId = Number(f.home_team_id);
    const awayId = Number(f.away_team_id);
    const home = teamMap.get(homeId);
    const away = teamMap.get(awayId);
    return {
      fixture_id: Number(f.fixture_id),
      gameweek: Number(f.gameweek),
      home_team_id: homeId,
      away_team_id: awayId,
      home_short: home?.short_name ?? `T${homeId}`,
      away_short: away?.short_name ?? `T${awayId}`,
      home_name: home?.name ?? `Team ${homeId}`,
      away_name: away?.name ?? `Team ${awayId}`,
      kickoff_time: String(f.kickoff_time ?? ''),
      model_lambda_home: safeNum(f.model_lambda_home),
      model_lambda_away: safeNum(f.model_lambda_away),
      home_clean_sheet_probability: safeNum(f.home_clean_sheet_probability),
      away_clean_sheet_probability: safeNum(f.away_clean_sheet_probability),
      overall_fdr_home: safeNum(f.overall_fdr_home),
      overall_fdr_away: safeNum(f.overall_fdr_away),
    };
  });

  const playerHorizonByPlayer = new Map<number, Array<Record<string, unknown>>>();
  const rawHorizon = Array.isArray(remainingSeason.player_gameweek_forecasts)
    ? (remainingSeason.player_gameweek_forecasts as Array<Record<string, unknown>>)
    : [];
  for (const row of rawHorizon) {
    const pid = Number(row.player_id);
    if (!Number.isFinite(pid)) continue;
    const list = playerHorizonByPlayer.get(pid);
    if (list) list.push(row);
    else playerHorizonByPlayer.set(pid, [row]);
  }

  const teamFixtureForecasts = Array.isArray(remainingSeason.team_fixture_forecasts)
    ? (remainingSeason.team_fixture_forecasts as Array<Record<string, unknown>>)
    : [];

  const calculatedAt = typeof receipt.calculated_at === 'string' ? receipt.calculated_at : null;
  const targetDeadline = typeof receipt.target_deadline === 'string' ? receipt.target_deadline : null;
  const maxAgeHours = 12;
  let ageHours: number | null = null;
  let isStale = false;
  if (calculatedAt) {
    const calcMs = Date.parse(calculatedAt);
    if (Number.isFinite(calcMs)) {
      ageHours = Number(((Date.now() - calcMs) / 3600000).toFixed(2));
      isStale = ageHours > maxAgeHours;
    }
  }

  cachedHub = {
    edition: {
      receipt,
      freshness: {
        is_stale: isStale,
        age_hours: ageHours,
        max_age_hours: maxAgeHours,
        diagnostic_code: isStale ? 'STALE_EDITION' : null,
        target_deadline: targetDeadline,
        calculated_at: calculatedAt,
        note: isStale
          ? 'Edition exceeds 12h freshness window; retained last verified edition per policy.'
          : 'Verified edition within 12h freshness window.',
      },
      market_odds_status: marketOddsStatus,
      calibration_availability: calibrationAvailability,
      season: String(receipt.season ?? '2026-27'),
      start_gameweek: Number(receipt.start_gameweek ?? 18),
      through_gameweek: Number(receipt.through_gameweek ?? 38),
      settled_gameweeks: Array.isArray(planning.settled) ? planning.settled.map(Number) : [],
      status: String(planning.status ?? 'provisional'),
    },
    teams: rawTeams,
    teamMap,
    players,
    playerMap,
    fixtures,
    playerHorizonByPlayer,
    teamFixtureForecasts,
    scenarios,
    workbookViews: wbViews,
    accuracyLedger,
    graphics: scanGraphics(),
  };

  return cachedHub;
}
