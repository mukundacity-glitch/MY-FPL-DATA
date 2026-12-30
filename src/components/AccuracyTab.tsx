import { useEffect, useState } from 'react';
import { CheckCircle2, Info } from 'lucide-react';
import { fmtNum } from '../utils/format';

interface AccuracyWeek {
  players: number;
  points_mae: number;
  baseline_points_mae: number;
  minutes_mae: number;
  top20_actual: number;
  baseline_top20_actual: number;
  position_bias: Record<string, number>;
  team_markets?: {
    clean_sheet_log_loss?: number;
    goal_log_loss?: number;
    fixtures?: number;
  };
  crps?: {
    status: string;
    crps: number | null;
    reason?: string;
  };
  minutes_bins?: {
    status: string;
    brier: number | null;
    log_loss: number | null;
    reason?: string;
  };
}

interface AccuracyResponse {
  ledger: Record<string, unknown>;
  calibration: Record<string, unknown>;
}

export function AccuracyTab() {
  const [data, setData] = useState<AccuracyResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch('/api/accuracy')
      .then((r) => r.json())
      .then((res: AccuracyResponse) => setData(res))
      .finally(() => setLoading(false));
  }, []);

  if (loading || !data) {
    return <div className="py-12 text-center text-sm text-slate-400">Loading accuracy ledger...</div>;
  }

  const weeks = Object.entries(data.ledger).filter(([k]) => k !== 'calibration') as Array<
    [string, AccuracyWeek]
  >;
  const cal = data.ledger.calibration as {
    scored_count?: number;
    minimum_required?: number;
    ready?: boolean;
    reason?: string;
  } | undefined;

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-[#22D3EE]/30 bg-[#101F32] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-bold text-white">Forecast Accuracy Ledger</h2>
            <p className="mt-1 text-xs text-[#CBD5E1]">
              Walk-forward settlement evaluation comparing Vortex FPL Data pre-deadline forecasts against official outcomes.
            </p>
          </div>
          <div className="flex items-center gap-2 rounded-lg border border-amber-400/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            <Info className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              Calibration: <strong>{cal?.ready ? 'Active' : 'Diagnostic Only'}</strong> ({cal?.scored_count ?? 0}/
              {cal?.minimum_required ?? 6} weeks)
            </span>
          </div>
        </div>
        {cal?.reason && <p className="mt-2 text-xs text-slate-400">{cal.reason}</p>}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {weeks.map(([weekLabel, w]) => {
          const maeDelta = w.baseline_points_mae - w.points_mae;
          return (
            <div key={weekLabel} className="rounded-2xl border border-white/10 bg-[#101F32] p-5">
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <h3 className="text-base font-bold text-white">{weekLabel}</h3>
                <span className="vx-numeric rounded bg-white/10 px-2 py-0.5 text-xs text-[#CBD5E1]">
                  {w.players} players
                </span>
              </div>

              <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-xl bg-[#0D182B] p-3">
                  <div className="text-slate-400">Points MAE</div>
                  <div className="vx-numeric mt-1 text-xl font-bold text-[#22C55E]">
                    {fmtNum(w.points_mae, 4)}
                  </div>
                  <div className="vx-numeric text-[11px] text-slate-400">
                    vs Baseline {fmtNum(w.baseline_points_mae, 4)} ({maeDelta >= 0 ? '-' : '+'}
                    {fmtNum(Math.abs(maeDelta), 4)})
                  </div>
                </div>
                <div className="rounded-xl bg-[#0D182B] p-3">
                  <div className="text-slate-400">Minutes MAE</div>
                  <div className="vx-numeric mt-1 text-xl font-bold text-[#22D3EE]">
                    {fmtNum(w.minutes_mae, 2)}
                  </div>
                  <div className="vx-numeric text-[11px] text-slate-400">
                    Top-20 Avg: {fmtNum(w.top20_actual, 2)} (Base {fmtNum(w.baseline_top20_actual, 2)})
                  </div>
                </div>
              </div>

              <div className="mt-4">
                <div className="text-xs font-semibold text-slate-300">Position Bias (Pred − Actual)</div>
                <div className="mt-1.5 grid grid-cols-4 gap-1.5 text-center text-xs">
                  {Object.entries(w.position_bias ?? {}).map(([pos, bias]) => (
                    <div key={pos} className="rounded bg-[#0D182B] p-1.5">
                      <div className="text-[10px] text-slate-400">{pos}</div>
                      <div className="vx-numeric font-semibold text-white">
                        {bias >= 0 ? '+' : ''}
                        {fmtNum(bias, 2)}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="mt-4 space-y-1.5 border-t border-white/10 pt-3 text-xs text-slate-300">
                <div className="flex justify-between">
                  <span>CS Log-Loss ({w.team_markets?.fixtures ?? 10} fixtures)</span>
                  <span className="vx-numeric font-semibold text-white">
                    {fmtNum(w.team_markets?.clean_sheet_log_loss, 4)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>CRPS</span>
                  <span className="vx-numeric font-semibold text-white">
                    {w.crps?.status === 'scored' ? (
                      <span className="inline-flex items-center gap-1 text-[#22C55E]">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {fmtNum(w.crps.crps, 4)}
                      </span>
                    ) : (
                      <span className="text-slate-400">Unavailable</span>
                    )}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>4-Bin Minutes Brier</span>
                  <span className="vx-numeric font-semibold text-white">
                    {w.minutes_bins?.status === 'scored' ? (
                      fmtNum(w.minutes_bins.brier, 4)
                    ) : (
                      <span className="text-slate-400">Unavailable</span>
                    )}
                  </span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
