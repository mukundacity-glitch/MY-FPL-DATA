import { useEffect, useState } from 'react';
import { X, AlertTriangle, Clock, Target, TrendingUp } from 'lucide-react';
import type { PlayerRow } from '../types';
import {
  availabilityBadge,
  fmtNum,
  fmtPct,
  fmtPrice,
  fmtTransfers,
  positionBadgeClass,
} from '../utils/format';

interface PlayerDetailModalProps {
  playerId: number | null;
  onClose: () => void;
}

interface DetailResponse {
  player: PlayerRow;
  horizon: Array<{
    gameweek: number;
    expected_minutes: number | null;
    xpts: number | null;
    xg: number | null;
    xa: number | null;
    fixture_count: number;
  }>;
  scenarios: Array<{
    scenario_id: number;
    weight: number;
    minutes: number;
    points: number;
    goals: number;
    assists: number;
    bps: number;
    bin: string;
  }>;
}

export function PlayerDetailModal({ playerId, onClose }: PlayerDetailModalProps) {
  const [data, setData] = useState<DetailResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (playerId === null) {
      setData(null);
      return;
    }
    let active = true;
    setLoading(true);
    fetch(`/api/players/${playerId}`)
      .then((r) => r.json())
      .then((res: DetailResponse) => {
        if (active) setData(res);
      })
      .catch(() => {
        if (active) setData(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [playerId]);

  if (playerId === null) return null;

  const p = data?.player;
  const avail = p ? availabilityBadge(p.availability_status, p.chance_of_playing_next_round_pct) : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-white/15 bg-[#0D182B] p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-white/10 pb-4">
          {p ? (
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-2xl font-bold tracking-tight text-white">{p.name}</h2>
                <span className={`rounded border px-2 py-0.5 text-xs font-semibold ${positionBadgeClass(p.position)}`}>
                  {p.position}
                </span>
                <span className="rounded bg-white/10 px-2 py-0.5 text-xs font-semibold text-[#22D3EE]">
                  {p.team_name} ({p.team_short})
                </span>
                {avail && (
                  <span className={`rounded border px-2 py-0.5 text-xs font-semibold ${avail.cls}`}>
                    {avail.label}
                  </span>
                )}
              </div>
              <p className="mt-1.5 text-sm text-[#CBD5E1]">
                Price: <span className="vx-numeric font-semibold text-white">{fmtPrice(p.price_gbp_m)}</span>
                {' · '}Ownership: <span className="vx-numeric font-semibold text-white">{fmtPct(p.ownership_pct)}</span>
                {' · '}Net Event Transfers:{' '}
                <span className="vx-numeric font-semibold text-white">{fmtTransfers(p.net_transfers_event)}</span>
                {p.set_piece_role && p.set_piece_role !== 'NONE' && (
                  <>
                    {' · '}Set Pieces: <span className="font-semibold text-[#F5C542]">{p.set_piece_role}</span>
                  </>
                )}
              </p>
              {p.news && (
                <div className="mt-2 flex items-center gap-2 rounded-lg border border-amber-400/30 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-200">
                  <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
                  <span>{p.news}</span>
                </div>
              )}
            </div>
          ) : (
            <div className="text-lg font-semibold text-white">Loading player profile...</div>
          )}
          <button
            onClick={onClose}
            className="rounded-lg border border-white/10 bg-white/5 p-1.5 text-slate-300 hover:bg-white/10 hover:text-white"
            aria-label="Close player detail"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {loading || !p ? (
          <div className="py-12 text-center text-sm text-slate-400">Loading canonical metrics...</div>
        ) : (
          <div className="mt-5 space-y-6">
            {/* Core Forecast KPIs */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-white/10 bg-[#101F32] p-3.5">
                <div className="text-xs font-medium text-[#CBD5E1]">Analytical xPts</div>
                <div className="vx-numeric mt-1 text-2xl font-bold text-[#F5C542]">
                  {fmtNum(p.analytical_xpts, 2)}
                </div>
                <div className="vx-numeric mt-0.5 text-xs text-slate-400">
                  {fmtNum(p.xpts_per_gbp_m, 2)} xPts/£m
                </div>
              </div>
              <div className="rounded-xl border border-white/10 bg-[#101F32] p-3.5">
                <div className="text-xs font-medium text-[#CBD5E1]">Expected Minutes</div>
                <div className="vx-numeric mt-1 text-2xl font-bold text-[#22D3EE]">
                  {fmtNum(p.expected_minutes, 1)}
                </div>
                <div className="vx-numeric mt-0.5 text-xs text-slate-400">
                  Start {fmtPct(p.start_any_probability, true, 0)} · 60+ {fmtPct(p.sixty_any_probability, true, 0)}
                </div>
              </div>
              <div className="rounded-xl border border-white/10 bg-[#101F32] p-3.5">
                <div className="text-xs font-medium text-[#CBD5E1]">Attack Threat (xG / xA)</div>
                <div className="vx-numeric mt-1 text-2xl font-bold text-white">
                  {fmtNum(p.expected_goals, 2)} <span className="text-sm font-normal text-slate-400">/</span>{' '}
                  {fmtNum(p.expected_assists, 2)}
                </div>
                <div className="vx-numeric mt-0.5 text-xs text-slate-400">
                  xPts/min {fmtNum(p.xpts_per_minute, 3)}
                </div>
              </div>
              <div className="rounded-xl border border-white/10 bg-[#101F32] p-3.5">
                <div className="text-xs font-medium text-[#CBD5E1]">Haul Upside</div>
                <div className="vx-numeric mt-1 text-2xl font-bold text-[#22C55E]">
                  {fmtPct(p.p_10plus, true, 1)}
                </div>
                <div className="vx-numeric mt-0.5 text-xs text-slate-400">
                  10+ pts · 15+ {fmtPct(p.p_15plus, true, 1)}
                </div>
              </div>
            </div>

            {/* 4-Bin Minutes Distribution & Outcome Quantiles */}
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="rounded-xl border border-white/10 bg-[#101F32] p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <Clock className="h-4 w-4 text-[#22D3EE]" />
                  <span>4-Bin Minutes Distribution</span>
                </div>
                <div className="mt-3 flex h-4 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    style={{ width: `${(p.p_min_0 ?? 0) * 100}%` }}
                    className="bg-[#EF4444]"
                    title={`0 min: ${fmtPct(p.p_min_0, true)}`}
                  />
                  <div
                    style={{ width: `${(p.p_min_1_59 ?? 0) * 100}%` }}
                    className="bg-[#FACC15]"
                    title={`1-59 min: ${fmtPct(p.p_min_1_59, true)}`}
                  />
                  <div
                    style={{ width: `${(p.p_min_60_89 ?? 0) * 100}%` }}
                    className="bg-[#22D3EE]"
                    title={`60-89 min: ${fmtPct(p.p_min_60_89, true)}`}
                  />
                  <div
                    style={{ width: `${(p.p_min_90 ?? 0) * 100}%` }}
                    className="bg-[#22C55E]"
                    title={`90 min: ${fmtPct(p.p_min_90, true)}`}
                  />
                </div>
                <div className="mt-3 grid grid-cols-4 gap-2 text-center text-xs">
                  <div className="rounded bg-white/5 p-2">
                    <div className="text-slate-400">0 min</div>
                    <div className="vx-numeric font-bold text-[#FCA5A5]">{fmtPct(p.p_min_0, true)}</div>
                  </div>
                  <div className="rounded bg-white/5 p-2">
                    <div className="text-slate-400">1–59</div>
                    <div className="vx-numeric font-bold text-[#FACC15]">{fmtPct(p.p_min_1_59, true)}</div>
                  </div>
                  <div className="rounded bg-white/5 p-2">
                    <div className="text-slate-400">60–89</div>
                    <div className="vx-numeric font-bold text-[#22D3EE]">{fmtPct(p.p_min_60_89, true)}</div>
                  </div>
                  <div className="rounded bg-white/5 p-2">
                    <div className="text-slate-400">90 min</div>
                    <div className="vx-numeric font-bold text-[#22C55E]">{fmtPct(p.p_min_90, true)}</div>
                  </div>
                </div>
                <div className="mt-2.5 text-xs text-slate-400">
                  Rest days: <span className="vx-numeric text-white">{fmtNum(p.rest_days, 1)}</span>
                  {' · '}Congestion factor:{' '}
                  <span className="vx-numeric text-white">{fmtNum(p.congestion_factor, 2)}</span>
                  {p.congestion_flags.length > 0 && ` (${p.congestion_flags.join(', ')})`}
                </div>
              </div>

              <div className="rounded-xl border border-white/10 bg-[#101F32] p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <Target className="h-4 w-4 text-[#F5C542]" />
                  <span>Outcome Distribution Quantiles</span>
                </div>
                <div className="mt-3 grid grid-cols-5 gap-2 text-center text-xs">
                  {[
                    ['P10', p.p10_points],
                    ['P25', p.p25_points],
                    ['P50', p.p50_points],
                    ['P75', p.p75_points],
                    ['P90', p.p90_points],
                  ].map(([label, val]) => (
                    <div key={String(label)} className="rounded bg-white/5 p-2.5">
                      <div className="text-slate-400">{label}</div>
                      <div className="vx-numeric mt-0.5 text-base font-bold text-white">
                        {val !== null ? val : 'N/A'}
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
                  <span>
                    Sim Mean ± Std:{' '}
                    <span className="vx-numeric text-white">
                      {fmtNum(p.points_mean, 2)} ± {fmtNum(p.points_std, 2)}
                    </span>
                  </span>
                  <span>
                    Penalty Order:{' '}
                    <span className="vx-numeric text-white">
                      {p.penalty_order !== null ? `#${p.penalty_order}` : 'None'}
                    </span>
                  </span>
                  <span>
                    Yellow Cards: <span className="vx-numeric text-white">{p.yellow_cards ?? 0}</span>
                  </span>
                </div>
              </div>
            </div>

            {/* Season Observed Totals */}
            {p.totals && (
              <div className="rounded-xl border border-white/10 bg-[#101F32] p-4">
                <div className="text-sm font-semibold text-white">Settled Season Totals (GW1–14 Snapshot)</div>
                <div className="mt-2.5 grid grid-cols-3 gap-2 text-xs sm:grid-cols-6">
                  {(
                    [
                      ['Points', typeof p.totals.total_points === 'number' ? p.totals.total_points : null],
                      ['Minutes', typeof p.totals.minutes === 'number' ? p.totals.minutes : null],
                      ['Goals', typeof p.totals.goals_scored === 'number' ? p.totals.goals_scored : null],
                      ['Assists', typeof p.totals.assists === 'number' ? p.totals.assists : null],
                      ['xG', typeof p.totals.expected_goals === 'number' ? p.totals.expected_goals.toFixed(2) : null],
                      ['xA', typeof p.totals.expected_assists === 'number' ? p.totals.expected_assists.toFixed(2) : null],
                    ] as Array<[string, string | number | null]>
                  ).map(([lbl, val]) => (
                    <div key={lbl} className="rounded bg-white/5 px-3 py-2">
                      <div className="text-slate-400">{lbl}</div>
                      <div className="vx-numeric font-bold text-white">{val ?? 'N/A'}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Multi-GW Horizon */}
            {data.horizon.length > 0 && (
              <div className="rounded-xl border border-white/10 bg-[#101F32] p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <TrendingUp className="h-4 w-4 text-[#22C55E]" />
                  <span>Research Horizon Forecast (GW{data.horizon[0]?.gameweek}–GW{data.horizon[data.horizon.length - 1]?.gameweek})</span>
                </div>
                <div className="mt-3 flex gap-2 overflow-x-auto pb-2">
                  {data.horizon.slice(0, 10).map((h) => (
                    <div
                      key={h.gameweek}
                      className="min-w-[82px] rounded-lg border border-white/10 bg-[#0D182B] p-2.5 text-center"
                    >
                      <div className="text-[11px] font-semibold text-slate-400">GW{h.gameweek}</div>
                      <div className="vx-numeric mt-0.5 text-base font-bold text-[#F5C542]">
                        {fmtNum(h.xpts, 2)}
                      </div>
                      <div className="vx-numeric text-[11px] text-[#22D3EE]">
                        {fmtNum(h.expected_minutes, 0)}m
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Correlated Scenarios Sample */}
            {data.scenarios.length > 0 && (
              <div className="rounded-xl border border-white/10 bg-[#101F32] p-4">
                <div className="text-sm font-semibold text-white">
                  Correlated Scenario Realizations ({data.scenarios.length} K-Medoids)
                </div>
                <div className="mt-2.5 grid grid-cols-2 gap-2 sm:grid-cols-5">
                  {data.scenarios.slice(0, 10).map((sc) => (
                    <div key={sc.scenario_id} className="rounded border border-white/10 bg-[#0D182B] p-2 text-xs">
                      <div className="flex justify-between text-slate-400">
                        <span>Sc #{sc.scenario_id}</span>
                        <span className="vx-numeric">{fmtPct(sc.weight, true, 1)}</span>
                      </div>
                      <div className="vx-numeric mt-1 font-bold text-white">
                        {sc.points} pts · {sc.minutes}m
                      </div>
                      <div className="vx-numeric text-[11px] text-slate-400">
                        {sc.goals}G {sc.assists}A · BPS {sc.bps}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
