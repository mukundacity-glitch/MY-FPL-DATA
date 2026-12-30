export interface PlayerRow {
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
  who_benefits: Array<Record<string, unknown>>;
  yellow_cards: number | null;
  defcon_hit_pct: number | null;
  form: Record<string, unknown> | null;
  totals: Record<string, unknown> | null;
  per90: Record<string, unknown> | null;
  next_five_gameweeks: Array<Record<string, unknown>>;
  decision_ready: boolean;
  coverage: string;
}

export interface EditionInfo {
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

export interface TickerTeam {
  team_id: number;
  name: string;
  short_name: string;
  badge_code: number;
  avg_fdr_5gw: number | null;
  cells: Array<{
    gameweek: number;
    blank: boolean;
    fixtures: Array<{
      fixture_id: number;
      opponent_short: string;
      venue: string;
      fdr: number | null;
      cs_prob: number | null;
      lambda_for: number | null;
      lambda_against: number | null;
    }>;
  }>;
}

export interface GraphicAsset {
  id: string;
  title: string;
  imageUrl: string;
  caption: string;
  post: string;
  hashtags: string;
}
