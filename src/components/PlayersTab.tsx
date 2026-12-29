import { useEffect, useState } from 'react';
import { Search, SlidersHorizontal, ArrowUpDown } from 'lucide-react';
import type { PlayerRow } from '../types';
import {
  availabilityBadge,
  fmtNum,
  fmtPct,
  fmtPrice,
  fmtTransfers,
  positionBadgeClass,
} from '../utils/format';

interface PlayersTabProps {
  teams: Array<{ team_id: number; short_name: string; name: string }>;
  onSelectPlayer: (playerId: number) => void;
}

export function PlayersTab({ teams, onSelectPlayer }: PlayersTabProps) {
  const [players, setPlayers] = useState<PlayerRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState('');
  const [position, setPosition] = useState('ALL');
  const [team, setTeam] = useState('ALL');
  const [maxPrice, setMaxPrice] = useState('');
  const [maxOwnership, setMaxOwnership] = useState('');
  const [minXmins, setMinXmins] = useState('');
  const [sort, setSort] = useState('xpts');

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams({ sort, limit: '100' });
    if (search.trim()) params.set('search', search.trim());
    if (position !== 'ALL') params.set('position', position);
    if (team !== 'ALL') params.set('team', team);
    if (maxPrice) params.set('maxPrice', maxPrice);
    if (maxOwnership) params.set('maxOwnership', maxOwnership);
    if (minXmins) params.set('minXmins', minXmins);

    setLoading(true);
    fetch(`/api/players?${params.toString()}`)
      .then((r) => r.json())
      .then((res: { total: number; players: PlayerRow[] }) => {
        if (active) {
          setPlayers(res.players ?? []);
          setTotal(res.total ?? 0);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [search, position, team, maxPrice, maxOwnership, minXmins, sort]);

  return (
    <div className="space-y-4">
      {/* Filter Controls */}
      <div className="rounded-2xl border border-white/10 bg-[#101F32] p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-7">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search player or club..."
              className="w-full rounded-lg border border-white/15 bg-[#070D1F] py-2 pl-9 pr-3 text-sm text-white placeholder-slate-400 focus:border-[#22D3EE] focus:outline-none"
            />
          </div>

          <select
            value={position}
            onChange={(e) => setPosition(e.target.value)}
            className="rounded-lg border border-white/15 bg-[#070D1F] px-3 py-2 text-sm text-white focus:border-[#22D3EE] focus:outline-none"
          >
            <option value="ALL">All Positions</option>
            <option value="GK">GK</option>
            <option value="DEF">DEF</option>
            <option value="MID">MID</option>
            <option value="FWD">FWD</option>
          </select>

          <select
            value={team}
            onChange={(e) => setTeam(e.target.value)}
            className="rounded-lg border border-white/15 bg-[#070D1F] px-3 py-2 text-sm text-white focus:border-[#22D3EE] focus:outline-none"
          >
            <option value="ALL">All Clubs (20)</option>
            {teams.map((t) => (
              <option key={t.team_id} value={t.short_name}>
                {t.short_name} — {t.name}
              </option>
            ))}
          </select>

          <input
            type="number"
            step="0.5"
            min="3.5"
            max="16"
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
            placeholder="Max £m"
            className="rounded-lg border border-white/15 bg-[#070D1F] px-3 py-2 text-sm text-white placeholder-slate-400 focus:border-[#22D3EE] focus:outline-none"
          />

          <input
            type="number"
            step="1"
            min="0"
            max="100"
            value={maxOwnership}
            onChange={(e) => setMaxOwnership(e.target.value)}
            placeholder="Max Own %"
            className="rounded-lg border border-white/15 bg-[#070D1F] px-3 py-2 text-sm text-white placeholder-slate-400 focus:border-[#22D3EE] focus:outline-none"
          />

          <div className="relative">
            <ArrowUpDown className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#F5C542]" />
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="w-full rounded-lg border border-white/15 bg-[#070D1F] py-2 pl-9 pr-3 text-sm font-medium text-[#F5C542] focus:border-[#F5C542] focus:outline-none"
            >
              <option value="xpts">Sort: xPts</option>
              <option value="xmins">Sort: xMins</option>
              <option value="value">Sort: xPts / £m</option>
              <option value="haul">Sort: Haul 10+ %</option>
              <option value="xg">Sort: xG + xA</option>
              <option value="ownership">Sort: Ownership %</option>
              <option value="transfers">Sort: Net Transfers</option>
              <option value="price">Sort: Price</option>
              <option value="points">Sort: Season Pts</option>
            </select>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[#CBD5E1]">
          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1.5">
              <SlidersHorizontal className="h-3.5 w-3.5 text-[#22D3EE]" />
              Showing <strong className="vx-numeric text-white">{players.length}</strong> of{' '}
              <strong className="vx-numeric text-white">{total}</strong> players
            </span>
            <label className="inline-flex items-center gap-1.5">
              <span>Min xMins:</span>
              <input
                type="number"
                min="0"
                max="90"
                step="10"
                value={minXmins}
                onChange={(e) => setMinXmins(e.target.value)}
                placeholder="0"
                className="w-16 rounded border border-white/15 bg-[#070D1F] px-2 py-0.5 text-xs text-white"
              />
            </label>
          </div>
          <span className="text-slate-400">Click any player row for 4-bin minutes, quantiles & horizon</span>
        </div>
      </div>

      {/* Table */}
      <div className="overflow-x-auto rounded-2xl border border-white/10 bg-[#101F32]">
        <table className="w-full min-w-[960px] border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-white/10 bg-[#0D182B] text-xs font-semibold uppercase tracking-wider text-[#CBD5E1]">
              <th className="px-4 py-3">#</th>
              <th className="px-4 py-3">Player</th>
              <th className="px-3 py-3">Club</th>
              <th className="px-3 py-3">Pos</th>
              <th className="px-3 py-3 text-right">Price</th>
              <th className="px-3 py-3 text-right">Own %</th>
              <th className="px-3 py-3 text-right text-[#F5C542]">xPts</th>
              <th className="px-3 py-3 text-right text-[#22D3EE]">xMins</th>
              <th className="px-3 py-3 text-right">xG / xA</th>
              <th className="px-3 py-3 text-right">P10–P90</th>
              <th className="px-3 py-3 text-right">10+ Haul</th>
              <th className="px-3 py-3 text-right">Net Xfers</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {loading ? (
              <tr>
                <td colSpan={13} className="px-4 py-12 text-center text-slate-400">
                  Loading canonical player projections...
                </td>
              </tr>
            ) : players.length === 0 ? (
              <tr>
                <td colSpan={13} className="px-4 py-12 text-center text-slate-400">
                  No players match your current filters.
                </td>
              </tr>
            ) : (
              players.map((p, idx) => {
                const avail = availabilityBadge(
                  p.availability_status,
                  p.chance_of_playing_next_round_pct
                );
                return (
                  <tr
                    key={p.player_id}
                    onClick={() => onSelectPlayer(p.player_id)}
                    className="cursor-pointer transition-colors odd:bg-white/[0.02] hover:bg-white/[0.07]"
                  >
                    <td className="vx-numeric px-4 py-2.5 text-xs font-semibold text-[#F5C542]">
                      {idx + 1}
                    </td>
                    <td className="px-4 py-2.5 font-semibold text-white">
                      <div>{p.name}</div>
                      {p.set_piece_role && p.set_piece_role !== 'NONE' && (
                        <div className="text-[11px] font-normal text-[#22D3EE]">
                          {p.set_piece_role}
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-2.5 text-xs font-semibold text-slate-300">
                      {p.team_short}
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[11px] font-semibold ${positionBadgeClass(
                          p.position
                        )}`}
                      >
                        {p.position}
                      </span>
                    </td>
                    <td className="vx-numeric px-3 py-2.5 text-right text-slate-200">
                      {fmtPrice(p.price_gbp_m)}
                    </td>
                    <td className="vx-numeric px-3 py-2.5 text-right text-slate-300">
                      {fmtPct(p.ownership_pct)}
                    </td>
                    <td className="vx-numeric px-3 py-2.5 text-right font-bold text-[#F5C542]">
                      {fmtNum(p.analytical_xpts, 2)}
                    </td>
                    <td className="vx-numeric px-3 py-2.5 text-right font-semibold text-[#22D3EE]">
                      {fmtNum(p.expected_minutes, 1)}
                    </td>
                    <td className="vx-numeric px-3 py-2.5 text-right text-xs text-slate-300">
                      {fmtNum(p.expected_goals, 2)} / {fmtNum(p.expected_assists, 2)}
                    </td>
                    <td className="vx-numeric px-3 py-2.5 text-right text-xs text-slate-300">
                      {p.p10_points ?? 'N/A'}–{p.p90_points ?? 'N/A'}
                    </td>
                    <td className="vx-numeric px-3 py-2.5 text-right text-xs text-[#22C55E]">
                      {fmtPct(p.p_10plus, true, 1)}
                    </td>
                    <td
                      className={`vx-numeric px-3 py-2.5 text-right text-xs font-medium ${
                        (p.net_transfers_event ?? 0) > 0
                          ? 'text-[#22C55E]'
                          : (p.net_transfers_event ?? 0) < 0
                          ? 'text-[#FCA5A5]'
                          : 'text-slate-400'
                      }`}
                    >
                      {fmtTransfers(p.net_transfers_event)}
                    </td>
                    <td className="px-4 py-2.5">
                      <span
                        className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-bold ${avail.cls}`}
                      >
                        {avail.label}
                      </span>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
