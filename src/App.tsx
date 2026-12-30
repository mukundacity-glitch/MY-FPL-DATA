import { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  CalendarDays,
  Image,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react';
import type { EditionInfo } from './types';
import { fmtDate } from './utils/format';
import { PlayersTab } from './components/PlayersTab';
import { FixturesTab } from './components/FixturesTab';
import { ClubsTab } from './components/ClubsTab';
import { InsightsTab } from './components/InsightsTab';
import { AccuracyTab } from './components/AccuracyTab';
import { GraphicsTab } from './components/GraphicsTab';
import { PlayerDetailModal } from './components/PlayerDetailModal';

type TabId = 'players' | 'fixtures' | 'clubs' | 'insights' | 'accuracy' | 'graphics';

export function App() {
  const [tab, setTab] = useState<TabId>('players');
  const [edition, setEdition] = useState<EditionInfo | null>(null);
  const [teams, setTeams] = useState<Array<{ team_id: number; short_name: string; name: string }>>([]);
  const [selectedPlayerId, setSelectedPlayerId] = useState<number | null>(null);

  useEffect(() => {
    fetch('/api/edition')
      .then((r) => r.json())
      .then((res: EditionInfo) => setEdition(res));
    fetch('/api/teams')
      .then((r) => r.json())
      .then((res: { teams: Array<{ team_id: number; short_name: string; name: string }> }) =>
        setTeams(res.teams ?? [])
      );
  }, []);

  const navItems: Array<{ id: TabId; label: string; icon: typeof Users }> = [
    { id: 'players', label: 'Player Projections', icon: Users },
    { id: 'fixtures', label: 'Fixtures & FDR', icon: CalendarDays },
    { id: 'clubs', label: 'Club Splits', icon: ShieldCheck },
    { id: 'insights', label: 'Insights & Scenarios', icon: Sparkles },
    { id: 'accuracy', label: 'Accuracy Ledger', icon: BarChart3 },
    { id: 'graphics', label: 'Graphics', icon: Image },
  ];

  const oddsStatus = String(edition?.market_odds_status?.market_odds_status ?? 'not_used');
  const receipt = edition?.receipt ?? {};

  return (
    <div className="min-h-screen bg-gradient-to-b from-[#070D1F] to-[#0B1B3A] text-[#F1F5F9]">
      {/* Header */}
      <header className="border-b border-white/10 bg-[#070D1F]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <img
              src="/assets/logo.png"
              alt="Vortex FPL Data"
              className="h-10 w-auto rounded-md object-contain"
              onError={(e) => {
                (e.currentTarget as HTMLImageElement).style.display = 'none';
              }}
            />
            <div>
              <h1 className="text-xl font-extrabold tracking-tight text-white">
                VORTEX <span className="text-[#22D3EE]">FPL DATA</span>
              </h1>
              <p className="text-xs text-[#CBD5E1]">
                Independent Fantasy Premier League Mathematical Hub
              </p>
            </div>
          </div>

          {edition && (
            <div className="flex flex-wrap items-center gap-2.5 text-xs">
              <div className="rounded-lg border border-[#F5C542]/40 bg-[#F5C542]/15 px-3 py-1.5 font-bold text-[#F5C542]">
                {edition.season} · GAMEWEEK {edition.start_gameweek}–{edition.through_gameweek}
              </div>
              <div className="rounded-lg border border-white/15 bg-[#101F32] px-3 py-1.5 text-[#CBD5E1]">
                Deadline: <span className="font-semibold text-white">{fmtDate(edition.freshness.target_deadline)}</span>
              </div>
            </div>
          )}
        </div>

        {/* Navigation Tabs */}
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <nav className="flex gap-1 overflow-x-auto pb-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  className={`inline-flex shrink-0 items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors ${
                    active
                      ? 'bg-[#22D3EE] text-[#070D1F]'
                      : 'text-[#CBD5E1] hover:bg-white/10 hover:text-white'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl space-y-5 px-4 py-6 sm:px-6">
        {/* Edition Provenance & Data Note Strip */}
        {edition && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/10 bg-[#101F32]/80 px-4 py-2.5 text-xs text-[#CBD5E1]">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
              <span className="inline-flex items-center gap-1.5 font-medium text-white">
                <Activity className="h-3.5 w-3.5 text-[#22C55E]" />
                Edition Run #{String(receipt.run_id ?? 'N/A')}
              </span>
              <span>
                Calculated: <strong className="text-white">{fmtDate(edition.freshness.calculated_at)}</strong>
              </span>
              <span>
                Market Odds: <strong className="text-[#FACC15]">{oddsStatus}</strong>
              </span>
              <span>
                Calibration: <strong className="text-slate-200">Diagnostic Only (Not Applied)</strong>
              </span>
            </div>
            {edition.freshness.is_stale && (
              <div className="inline-flex items-center gap-1.5 rounded border border-amber-400/30 bg-amber-500/10 px-2.5 py-1 text-[11px] font-medium text-amber-200">
                <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                <span>
                  {edition.freshness.diagnostic_code}: Retained last verified edition ({edition.freshness.age_hours}h old)
                </span>
              </div>
            )}
          </div>
        )}

        {tab === 'players' && (
          <PlayersTab teams={teams} onSelectPlayer={(id) => setSelectedPlayerId(id)} />
        )}
        {tab === 'fixtures' && <FixturesTab />}
        {tab === 'clubs' && <ClubsTab />}
        {tab === 'insights' && (
          <InsightsTab onSelectPlayer={(id) => setSelectedPlayerId(id)} />
        )}
        {tab === 'accuracy' && <AccuracyTab />}
        {tab === 'graphics' && <GraphicsTab />}
      </main>

      {/* Footer */}
      <footer className="mt-8 border-t border-white/10 bg-[#070D1F]/70 py-4 text-center text-xs text-slate-400">
        Vortex FPL Data · Independent mathematical projections (not affiliated with the official Fantasy Premier League service).
      </footer>

      <PlayerDetailModal
        playerId={selectedPlayerId}
        onClose={() => setSelectedPlayerId(null)}
      />
    </div>
  );
}

export default App;
