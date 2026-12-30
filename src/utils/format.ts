export function fmtNum(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return 'N/A';
  return val.toFixed(digits);
}

export function fmtPct(val: number | null | undefined, fromUnit = false, digits = 1): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return 'N/A';
  const pct = fromUnit ? val * 100 : val;
  return `${pct.toFixed(digits)}%`;
}

export function fmtPrice(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return 'N/A';
  return `£${val.toFixed(1)}m`;
}

export function fmtTransfers(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return 'N/A';
  const sign = val > 0 ? '+' : val < 0 ? '-' : '';
  const abs = Math.abs(val);
  if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${sign}${Math.round(abs / 1_000)}K`;
  return `${sign}${abs}`;
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return 'N/A';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'UTC',
    timeZoneName: 'short',
  });
}

export function getFdrBadgeStyle(fdr: number | null | undefined): {
  bg: string;
  fg: string;
  tier: number | null;
} {
  if (fdr === null || fdr === undefined || !Number.isFinite(fdr)) {
    return { bg: '#1E293B', fg: '#CBD5E1', tier: null };
  }
  const tier = Math.min(5, Math.max(1, Math.round(fdr)));
  switch (tier) {
    case 1:
      return { bg: '#257D5A', fg: '#FFFFFF', tier };
    case 2:
      return { bg: '#00FF86', fg: '#000000', tier };
    case 3:
      return { bg: '#EBEBE4', fg: '#000000', tier };
    case 4:
      return { bg: '#FF005A', fg: '#FFFFFF', tier };
    case 5:
    default:
      return { bg: '#861D46', fg: '#FFFFFF', tier };
  }
}

export function positionBadgeClass(pos: string): string {
  switch (pos) {
    case 'GK':
      return 'bg-amber-500/20 text-amber-300 border-amber-400/30';
    case 'DEF':
      return 'bg-emerald-500/20 text-emerald-300 border-emerald-400/30';
    case 'MID':
      return 'bg-cyan-500/20 text-cyan-300 border-cyan-400/30';
    case 'FWD':
      return 'bg-rose-500/20 text-rose-300 border-rose-400/30';
    default:
      return 'bg-slate-500/20 text-slate-300 border-slate-400/30';
  }
}

export function availabilityBadge(status: string, chance: number | null): {
  label: string;
  cls: string;
} {
  if (status === 'a' && (chance === null || chance === 100)) {
    return { label: 'AVAILABLE', cls: 'bg-[#22C55E]/20 text-[#22C55E] border-[#22C55E]/40' };
  }
  if (status === 'd') {
    return {
      label: chance !== null ? `DOUBTFUL ${chance}%` : 'DOUBTFUL',
      cls: 'bg-[#FACC15]/20 text-[#FACC15] border-[#FACC15]/40',
    };
  }
  if (status === 'i' || status === 's' || status === 'u') {
    const label = status === 's' ? 'SUSPENDED' : status === 'i' ? 'INJURED' : 'UNAVAILABLE';
    return { label, cls: 'bg-[#EF4444]/20 text-[#FCA5A5] border-[#EF4444]/40' };
  }
  return { label: 'CHECK', cls: 'bg-slate-600/30 text-slate-300 border-slate-500/40' };
}
