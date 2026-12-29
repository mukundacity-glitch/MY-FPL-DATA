import { useEffect, useState } from 'react';

interface TeamViewStat {
  display?: string;
  value?: number;
}

interface TeamView {
  last_five?: string;
  matches_played?: number;
  per_match?: Record<string, TeamViewStat>;
  totals?: Record<string, TeamViewStat>;
}

interface ClubRow {
  team_id: number;
  name: string;
  short_name: string;
  views: {
    all: TeamView;
    home: TeamView;
    away: TeamView;
  };
}

export function ClubsTab() {
  const [teams, setTeams] = useState<ClubRow[]>([]);
  const [split, setSplit] = useState<'all' | 'home' | 'away'>('all');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch('/api/teams')
      .then((r) => r.json())
      .then((res: { teams: ClubRow[] }) => setTeams(res.teams ?? []))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="py-12 text-center text-sm text-slate-400">Loading observed club statistics...</div>;
  }

  const sorted = [...teams].sort((a, b) => {
    const ptsA = a.views[split]?.totals?.league_points?.value ?? 0;
    const ptsB = b.views[split]?.totals?.league_points?.value ?? 0;
    return ptsB - ptsA;
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-[#101F32] p-4">
        <div>
          <h2 className="text-lg font-bold text-white">Club Statistics & Observed xG Splits</h2>
          <p className="text-xs text-[#CBD5E1]">
            Settled match observations across All, Home, and Away splits (GW1–14 snapshot).
          </p>
        </div>
        <div className="flex rounded-lg border border-white/15 bg-[#070D1F] p-1 text-xs font-semibold">
          {(['all', 'home', 'away'] as const).map((s) => (
            <button
              key={s}
              onClick={() => setSplit(s)}
              className={`rounded-md px-3 py-1.5 uppercase transition-colors ${
                split === s ? 'bg-[#22D3EE] text-[#070D1F]' : 'text-slate-300 hover:text-white'
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-x-auto rounded-2xl border border-white/10 bg-[#101F32]">
        <table className="w-full min-w-[880px] border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-white/10 bg-[#0D182B] text-xs font-semibold uppercase tracking-wider text-[#CBD5E1]">
              <th className="px-4 py-3">Club</th>
              <th className="px-3 py-3 text-right">MP</th>
              <th className="px-3 py-3 text-right text-[#F5C542]">Pts</th>
              <th className="px-3 py-3 text-right">GF / GA</th>
              <th className="px-3 py-3 text-right text-[#22D3EE]">xG / Match</th>
              <th className="px-3 py-3 text-right">xGC / Match</th>
              <th className="px-3 py-3 text-right">xGD / Match</th>
              <th className="px-3 py-3 text-right">CS %</th>
              <th className="px-3 py-3 text-right">FPL Pts / M</th>
              <th className="px-4 py-3">Last 5</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {sorted.map((t) => {
              const v = t.views[split];
              const pm = v?.per_match ?? {};
              const tot = v?.totals ?? {};
              const xgd = pm.observed_xgd?.value ?? 0;
              return (
                <tr key={t.team_id} className="odd:bg-white/[0.02] hover:bg-white/[0.06]">
                  <td className="px-4 py-2.5 font-semibold text-white">
                    <span className="mr-2 text-xs font-bold text-[#22D3EE]">{t.short_name}</span>
                    {t.name}
                  </td>
                  <td className="vx-numeric px-3 py-2.5 text-right text-slate-300">
                    {v?.matches_played ?? 'N/A'}
                  </td>
                  <td className="vx-numeric px-3 py-2.5 text-right font-bold text-[#F5C542]">
                    {tot.league_points?.display ?? 'N/A'}
                  </td>
                  <td className="vx-numeric px-3 py-2.5 text-right text-slate-200">
                    {tot.goals?.display ?? 'N/A'} / {tot.goals_conceded?.display ?? 'N/A'}
                  </td>
                  <td className="vx-numeric px-3 py-2.5 text-right font-semibold text-[#22D3EE]">
                    {pm.observed_xg?.display ?? 'N/A'}
                  </td>
                  <td className="vx-numeric px-3 py-2.5 text-right text-slate-300">
                    {pm.observed_xgc?.display ?? 'N/A'}
                  </td>
                  <td
                    className={`vx-numeric px-3 py-2.5 text-right font-semibold ${
                      xgd > 0 ? 'text-[#22C55E]' : xgd < 0 ? 'text-[#FCA5A5]' : 'text-slate-300'
                    }`}
                  >
                    {pm.observed_xgd?.display ?? 'N/A'}
                  </td>
                  <td className="vx-numeric px-3 py-2.5 text-right text-slate-200">
                    {pm.clean_sheets?.display ?? 'N/A'}
                  </td>
                  <td className="vx-numeric px-3 py-2.5 text-right text-slate-200">
                    {pm.fpl_points?.display ?? 'N/A'}
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex gap-1">
                      {(v?.last_five ?? '').split(' ').filter(Boolean).map((res, i) => (
                        <span
                          key={i}
                          className={`inline-flex h-5 w-5 items-center justify-center rounded text-[10px] font-bold ${
                            res === 'W'
                              ? 'bg-[#22C55E]/25 text-[#22C55E]'
                              : res === 'D'
                              ? 'bg-slate-600/40 text-slate-200'
                              : 'bg-[#EF4444]/25 text-[#FCA5A5]'
                          }`}
                        >
                          {res}
                        </span>
                      ))}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
