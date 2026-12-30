import { useEffect, useState } from 'react';
import { Calendar } from 'lucide-react';
import type { FixtureRow, TickerTeam } from '../types';
import { fmtDate, fmtNum, fmtPct, getFdrBadgeStyle } from '../utils/format';

interface FixturesResponse {
  start_gameweek: number;
  through_gameweek: number;
  window_gameweeks: number[];
  fixtures: FixtureRow[];
  ticker: TickerTeam[];
}

export function FixturesTab() {
  const [data, setData] = useState<FixturesResponse | null>(null);
  const [selectedGw, setSelectedGw] = useState<number>(18);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch('/api/fixtures')
      .then((r) => r.json())
      .then((res: FixturesResponse) => {
        setData(res);
        setSelectedGw(res.start_gameweek || 18);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading || !data) {
    return <div className="py-12 text-center text-sm text-slate-400">Loading fixture difficulty & match probabilities...</div>;
  }

  const gwFixtures = data.fixtures.filter((f) => f.gameweek === selectedGw);
  const gws = Array.from(new Set(data.fixtures.map((f) => f.gameweek))).sort((a, b) => a - b);

  return (
    <div className="space-y-6">
      {/* 5-GW FDR Ticker */}
      <div className="rounded-2xl border border-white/10 bg-[#101F32] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-white">
              5-Gameweek Fixture Difficulty Ticker (GW{data.window_gameweeks[0]}–GW{data.window_gameweeks[data.window_gameweeks.length - 1]})
            </h2>
            <p className="text-xs text-[#CBD5E1]">
              Sorted best to worst average FDR across the next five gameweeks. Blank weeks marked explicitly.
            </p>
          </div>
          <div className="flex items-center gap-1.5 text-xs font-bold">
            {[1, 2, 3, 4, 5].map((tier) => {
              const st = getFdrBadgeStyle(tier);
              return (
                <span
                  key={tier}
                  style={{ backgroundColor: st.bg, color: st.fg }}
                  className="rounded px-2 py-0.5"
                >
                  FDR {tier}
                </span>
              );
            })}
          </div>
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[760px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-white/10 text-xs font-semibold uppercase text-[#CBD5E1]">
                <th className="py-2 pr-4 text-left">Club</th>
                <th className="px-2 py-2 text-right">Avg FDR</th>
                {data.window_gameweeks.map((g) => (
                  <th key={g} className="px-2 py-2 text-center">
                    GW{g}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {data.ticker.map((team) => (
                <tr key={team.team_id} className="hover:bg-white/[0.04]">
                  <td className="py-2 pr-4 font-semibold text-white">
                    <span className="mr-2 inline-block w-10 text-xs font-bold text-[#22D3EE]">
                      {team.short_name}
                    </span>
                    {team.name}
                  </td>
                  <td className="vx-numeric px-2 py-2 text-right font-bold text-slate-200">
                    {fmtNum(team.avg_fdr_5gw, 2)}
                  </td>
                  {team.cells.map((cell) => (
                    <td key={cell.gameweek} className="px-1.5 py-1.5 text-center">
                      {cell.blank ? (
                        <div className="rounded border border-white/20 bg-transparent px-2 py-1.5 text-xs font-semibold text-slate-400">
                          BLANK
                        </div>
                      ) : (
                        <div className="flex flex-col gap-1">
                          {cell.fixtures.map((fx) => {
                            const st = getFdrBadgeStyle(fx.fdr);
                            return (
                              <div
                                key={fx.fixture_id}
                                style={{ backgroundColor: st.bg, color: st.fg }}
                                className="rounded px-2 py-1 text-xs font-bold leading-tight"
                                title={`CS ${fmtPct(fx.cs_prob, true, 0)} · λ ${fmtNum(fx.lambda_for, 2)}`}
                              >
                                {fx.opponent_short} ({fx.venue}){' '}
                                <span className="vx-numeric opacity-85">
                                  {fx.fdr !== null ? fx.fdr.toFixed(1) : ''}
                                </span>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Single Gameweek Match Lambdas & CS Probabilities */}
      <div className="rounded-2xl border border-white/10 bg-[#101F32] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Calendar className="h-5 w-5 text-[#F5C542]" />
            <h2 className="text-lg font-bold text-white">
              Gameweek {selectedGw} Match Probabilities & Expected Goals
            </h2>
          </div>
          <select
            value={selectedGw}
            onChange={(e) => setSelectedGw(Number(e.target.value))}
            className="rounded-lg border border-white/15 bg-[#070D1F] px-3 py-1.5 text-sm font-semibold text-[#F5C542] focus:border-[#F5C542] focus:outline-none"
          >
            {gws.map((g) => (
              <option key={g} value={g}>
                Gameweek {g}
              </option>
            ))}
          </select>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          {gwFixtures.map((f) => {
            const homeSt = getFdrBadgeStyle(f.overall_fdr_home);
            const awaySt = getFdrBadgeStyle(f.overall_fdr_away);
            return (
              <div
                key={f.fixture_id}
                className="rounded-xl border border-white/10 bg-[#0D182B] p-4"
              >
                <div className="flex items-center justify-between text-xs text-slate-400">
                  <span>{fmtDate(f.kickoff_time)}</span>
                  <span>Fixture #{f.fixture_id}</span>
                </div>
                <div className="mt-2.5 flex items-center justify-between gap-3">
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-base font-bold text-white">{f.home_name}</span>
                      <span
                        style={{ backgroundColor: homeSt.bg, color: homeSt.fg }}
                        className="vx-numeric rounded px-1.5 py-0.5 text-[11px] font-bold"
                      >
                        FDR {fmtNum(f.overall_fdr_home, 1)}
                      </span>
                    </div>
                    <div className="vx-numeric mt-1 text-xs text-[#CBD5E1]">
                      λ {fmtNum(f.model_lambda_home, 2)} · CS{' '}
                      <span className="text-[#22C55E]">
                        {fmtPct(f.home_clean_sheet_probability, true, 1)}
                      </span>
                    </div>
                  </div>
                  <div className="text-xs font-bold text-slate-500">vs</div>
                  <div className="flex-1 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <span
                        style={{ backgroundColor: awaySt.bg, color: awaySt.fg }}
                        className="vx-numeric rounded px-1.5 py-0.5 text-[11px] font-bold"
                      >
                        FDR {fmtNum(f.overall_fdr_away, 1)}
                      </span>
                      <span className="text-base font-bold text-white">{f.away_name}</span>
                    </div>
                    <div className="vx-numeric mt-1 text-xs text-[#CBD5E1]">
                      λ {fmtNum(f.model_lambda_away, 2)} · CS{' '}
                      <span className="text-[#22C55E]">
                        {fmtPct(f.away_clean_sheet_probability, true, 1)}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
