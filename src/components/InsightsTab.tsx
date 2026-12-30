import { useEffect, useState } from 'react';
import { Crown, Sparkles, TrendingUp, AlertCircle, DollarSign, Layers } from 'lucide-react';
import type { PlayerRow } from '../types';
import { fmtNum, fmtPct, fmtPrice, fmtTransfers, positionBadgeClass } from '../utils/format';

interface InsightsResponse {
  gameweek: number;
  captaincy: PlayerRow[];
  differentials: PlayerRow[];
  valuePicks: PlayerRow[];
  teamNews: PlayerRow[];
  priceWatch: {
    risers: PlayerRow[];
    fallers: PlayerRow[];
  };
  scenariosSummary: {
    schema?: string;
    method?: string;
    start_gameweek?: number;
    through_gameweek?: number;
    scenario_count?: number;
    quality?: {
      pilot_count?: number;
      reduced_count?: number;
      mean_abs_error?: number;
      variance_abs_error?: number;
      wasserstein_to_pilot?: number;
      left_tail_coverage?: number;
    };
  };
}

interface InsightsTabProps {
  onSelectPlayer: (playerId: number) => void;
}

export function InsightsTab({ onSelectPlayer }: InsightsTabProps) {
  const [data, setData] = useState<InsightsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch('/api/insights')
      .then((r) => r.json())
      .then((res: InsightsResponse) => setData(res))
      .finally(() => setLoading(false));
  }, []);

  if (loading || !data) {
    return <div className="py-12 text-center text-sm text-slate-400">Loading canonical insights & scenarios...</div>;
  }

  return (
    <div className="space-y-6">
      {/* Captaincy & Differentials */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-[#F5C542]/30 bg-[#101F32] p-5">
          <div className="flex items-center gap-2">
            <Crown className="h-5 w-5 text-[#F5C542]" />
            <h2 className="text-lg font-bold text-white">GW{data.gameweek} Captaincy Rankings</h2>
          </div>
          <p className="mt-0.5 text-xs text-[#CBD5E1]">
            Ranked by analytical xPts with expected minutes and 10+ point haul probability.
          </p>
          <div className="mt-4 space-y-2">
            {data.captaincy.slice(0, 6).map((p, i) => (
              <button
                key={p.player_id}
                onClick={() => onSelectPlayer(p.player_id)}
                className="flex w-full items-center justify-between rounded-xl border border-white/10 bg-[#0D182B] px-3.5 py-2.5 text-left transition-colors hover:border-[#F5C542]/50"
              >
                <div className="flex items-center gap-3">
                  <span className="vx-numeric w-5 text-base font-bold text-[#F5C542]">{i + 1}</span>
                  <div>
                    <div className="font-semibold text-white">
                      {p.name}{' '}
                      <span className="text-xs font-normal text-slate-400">
                        ({p.team_short} · {p.position})
                      </span>
                    </div>
                    <div className="vx-numeric text-xs text-slate-400">
                      Own {fmtPct(p.ownership_pct)} · xMins {fmtNum(p.expected_minutes, 0)} · 10+{' '}
                      {fmtPct(p.p_10plus, true, 1)}
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <div className="vx-numeric text-lg font-bold text-[#F5C542]">
                    {fmtNum(p.analytical_xpts, 2)}
                  </div>
                  <div className="text-[10px] uppercase text-slate-400">xPts</div>
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-[#22D3EE]/30 bg-[#101F32] p-5">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-[#22D3EE]" />
            <h2 className="text-lg font-bold text-white">Differentials (&lt;10% Owned)</h2>
          </div>
          <p className="mt-0.5 text-xs text-[#CBD5E1]">
            Players strictly under 10.0% overall official ownership ranked by xPts.
          </p>
          <div className="mt-4 space-y-2">
            {data.differentials.slice(0, 6).map((p, i) => (
              <button
                key={p.player_id}
                onClick={() => onSelectPlayer(p.player_id)}
                className="flex w-full items-center justify-between rounded-xl border border-white/10 bg-[#0D182B] px-3.5 py-2.5 text-left transition-colors hover:border-[#22D3EE]/50"
              >
                <div className="flex items-center gap-3">
                  <span className="vx-numeric w-5 text-base font-bold text-[#22D3EE]">{i + 1}</span>
                  <div>
                    <div className="font-semibold text-white">
                      {p.name}{' '}
                      <span className="text-xs font-normal text-slate-400">
                        ({p.team_short} · {fmtPrice(p.price_gbp_m)})
                      </span>
                    </div>
                    <div className="vx-numeric text-xs text-slate-400">
                      Own {fmtPct(p.ownership_pct)} · xMins {fmtNum(p.expected_minutes, 0)} · P90{' '}
                      {p.p90_points ?? 'N/A'}
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <div className="vx-numeric text-lg font-bold text-[#22D3EE]">
                    {fmtNum(p.analytical_xpts, 2)}
                  </div>
                  <div className="text-[10px] uppercase text-slate-400">xPts</div>
                </div>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Value Picks & Price Watch */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-white/10 bg-[#101F32] p-5">
          <div className="flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-[#22C55E]" />
            <h2 className="text-lg font-bold text-white">Top Value (xPts / £m, 60+ xMins)</h2>
          </div>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-white/10 text-[#CBD5E1]">
                  <th className="py-2">Player</th>
                  <th className="py-2">Pos</th>
                  <th className="py-2 text-right">Price</th>
                  <th className="py-2 text-right">xPts</th>
                  <th className="py-2 text-right text-[#22C55E]">xPts/£m</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {data.valuePicks.slice(0, 8).map((p) => (
                  <tr
                    key={p.player_id}
                    onClick={() => onSelectPlayer(p.player_id)}
                    className="cursor-pointer hover:bg-white/5"
                  >
                    <td className="py-2 font-semibold text-white">
                      {p.name} <span className="text-slate-400">({p.team_short})</span>
                    </td>
                    <td className="py-2">
                      <span className={`rounded border px-1.5 py-0.5 text-[10px] ${positionBadgeClass(p.position)}`}>
                        {p.position}
                      </span>
                    </td>
                    <td className="vx-numeric py-2 text-right text-slate-300">{fmtPrice(p.price_gbp_m)}</td>
                    <td className="vx-numeric py-2 text-right font-semibold text-[#F5C542]">
                      {fmtNum(p.analytical_xpts, 2)}
                    </td>
                    <td className="vx-numeric py-2 text-right font-bold text-[#22C55E]">
                      {fmtNum(p.xpts_per_gbp_m, 2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-2xl border border-white/10 bg-[#101F32] p-5">
          <div className="flex items-center gap-2">
            <DollarSign className="h-5 w-5 text-[#FACC15]" />
            <h2 className="text-lg font-bold text-white">Transfer Momentum & Price Watch</h2>
          </div>
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <div className="mb-2 text-xs font-bold uppercase text-[#22C55E]">Top Net In</div>
              <div className="space-y-1.5">
                {data.priceWatch.risers.slice(0, 6).map((p) => (
                  <button
                    key={p.player_id}
                    onClick={() => onSelectPlayer(p.player_id)}
                    className="flex w-full items-center justify-between rounded-lg bg-[#0D182B] px-3 py-1.5 text-xs hover:bg-white/10"
                  >
                    <span className="font-semibold text-white">
                      {p.name} <span className="text-slate-400">{fmtPrice(p.price_gbp_m)}</span>
                    </span>
                    <span className="vx-numeric font-bold text-[#22C55E]">
                      {fmtTransfers(p.net_transfers_event)}
                    </span>
                  </button>
                ))}
              </div>
            </div>
            <div>
              <div className="mb-2 text-xs font-bold uppercase text-[#FCA5A5]">Top Net Out</div>
              <div className="space-y-1.5">
                {data.priceWatch.fallers.slice(0, 6).map((p) => (
                  <button
                    key={p.player_id}
                    onClick={() => onSelectPlayer(p.player_id)}
                    className="flex w-full items-center justify-between rounded-lg bg-[#0D182B] px-3 py-1.5 text-xs hover:bg-white/10"
                  >
                    <span className="font-semibold text-white">
                      {p.name} <span className="text-slate-400">{fmtPrice(p.price_gbp_m)}</span>
                    </span>
                    <span className="vx-numeric font-bold text-[#FCA5A5]">
                      {fmtTransfers(p.net_transfers_event)}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Availability & Correlated Scenarios Diagnostics */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-white/10 bg-[#101F32] p-5">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-5 w-5 text-[#EF4444]" />
            <h2 className="text-lg font-bold text-white">Team News & Availability Flags</h2>
          </div>
          <div className="mt-3 max-h-72 space-y-2 overflow-y-auto pr-1">
            {data.teamNews.slice(0, 12).map((p) => (
              <button
                key={p.player_id}
                onClick={() => onSelectPlayer(p.player_id)}
                className="flex w-full items-start justify-between gap-3 rounded-xl border border-white/10 bg-[#0D182B] p-3 text-left hover:border-white/25"
              >
                <div>
                  <div className="text-sm font-semibold text-white">
                    {p.name} <span className="text-xs text-slate-400">({p.team_short} · {fmtPct(p.ownership_pct)})</span>
                  </div>
                  <div className="mt-0.5 text-xs text-amber-200">{p.news || p.availability_reason}</div>
                </div>
                <span className="vx-numeric shrink-0 rounded bg-white/10 px-2 py-0.5 text-xs font-bold text-[#22D3EE]">
                  Avail {fmtPct(p.availability_probability, true, 0)}
                </span>
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-white/10 bg-[#101F32] p-5">
          <div className="flex items-center gap-2">
            <Layers className="h-5 w-5 text-[#22D3EE]" />
            <h2 className="text-lg font-bold text-white">Correlated Scenario Engine</h2>
          </div>
          <p className="mt-1 text-xs text-[#CBD5E1]">
            Method: <span className="font-mono text-white">{data.scenariosSummary.method}</span> · Horizon GW
            {data.scenariosSummary.start_gameweek}–{data.scenariosSummary.through_gameweek}
          </p>
          <div className="mt-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
            <div className="rounded-xl bg-[#0D182B] p-3">
              <div className="text-slate-400">Pilot / Medoids</div>
              <div className="vx-numeric mt-1 text-lg font-bold text-white">
                {data.scenariosSummary.quality?.pilot_count ?? 'N/A'} → {data.scenariosSummary.scenario_count ?? 'N/A'}
              </div>
            </div>
            <div className="rounded-xl bg-[#0D182B] p-3">
              <div className="text-slate-400">Mean Abs Error</div>
              <div className="vx-numeric mt-1 text-lg font-bold text-[#22D3EE]">
                {fmtNum(data.scenariosSummary.quality?.mean_abs_error, 4)}
              </div>
            </div>
            <div className="rounded-xl bg-[#0D182B] p-3">
              <div className="text-slate-400">Wasserstein Dist</div>
              <div className="vx-numeric mt-1 text-lg font-bold text-[#F5C542]">
                {fmtNum(data.scenariosSummary.quality?.wasserstein_to_pilot, 4)}
              </div>
            </div>
            <div className="rounded-xl bg-[#0D182B] p-3">
              <div className="text-slate-400">Left Tail Coverage</div>
              <div className="vx-numeric mt-1 text-lg font-bold text-[#22C55E]">
                {fmtPct(data.scenariosSummary.quality?.left_tail_coverage, true, 1)}
              </div>
            </div>
            <div className="rounded-xl bg-[#0D182B] p-3">
              <div className="text-slate-400">Variance Error</div>
              <div className="vx-numeric mt-1 text-lg font-bold text-white">
                {fmtNum(data.scenariosSummary.quality?.variance_abs_error, 4)}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
