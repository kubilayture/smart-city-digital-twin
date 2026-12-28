import { Bus } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { RUSH_HOUR_META, safeFixed } from './utils';
import type { RushHourMode } from './types';

const RUSH_MODES: RushHourMode[] = ['normal', 'morning_dropoff', 'afternoon_pickup'];

interface EducationRushHourCardProps {
  rushHourMode: RushHourMode;
  showCoverageRings: boolean;
  showShuttleZones: boolean;
  activeShuttles: number;
  schoolZoneCongestion: number;
  isMutating: boolean;
  onToggleCoverageRings: () => void;
  onToggleShuttleZones: () => void;
  onSelectMode: (mode: RushHourMode) => void;
}

export function EducationRushHourCard({
  rushHourMode,
  showCoverageRings,
  showShuttleZones,
  activeShuttles,
  schoolZoneCongestion,
  isMutating,
  onToggleCoverageRings,
  onToggleShuttleZones,
  onSelectMode,
}: EducationRushHourCardProps) {
  return (
    <div className="hud-card rounded-xl p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <Bus className="h-3.5 w-3.5 shrink-0 text-amber-400" />
          <h3 className="truncate text-xs font-semibold text-slate-100">
            Okul Servis Trafiği Modu
          </h3>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            onClick={onToggleCoverageRings}
            className={cn(
              'shrink-0 whitespace-nowrap rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
              showCoverageRings
                ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                : 'border-slate-700 bg-slate-900 text-slate-500',
            )}
          >
            Kapsama
          </button>
          <button
            type="button"
            onClick={onToggleShuttleZones}
            className={cn(
              'shrink-0 whitespace-nowrap rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
              showShuttleZones
                ? 'border-amber-400/55 bg-amber-500/20 text-amber-200'
                : 'border-slate-700 bg-slate-900 text-slate-500',
            )}
          >
            Servis Zonu
          </button>
        </div>
      </div>

      <div className="mt-2.5 grid grid-cols-3 gap-1">
        {RUSH_MODES.map((mode) => {
          const meta = RUSH_HOUR_META[mode];
          const active = rushHourMode === mode;
          return (
            <button
              key={mode}
              type="button"
              disabled={isMutating}
              title={meta.label}
              onClick={() => onSelectMode(mode)}
              className={cn(
                'whitespace-nowrap rounded-lg border px-1.5 py-1.5 text-center text-[10px] font-semibold transition disabled:opacity-50 cursor-pointer',
                active
                  ? mode === 'normal'
                    ? 'border-indigo-400/65 bg-indigo-500/25 text-indigo-100 shadow-[0_0_12px_rgba(99,102,241,0.28)]'
                    : 'border-amber-400/70 bg-amber-500/25 text-amber-100 shadow-[0_0_12px_rgba(245,158,11,0.32)]'
                  : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:border-amber-500/35 hover:text-slate-200',
              )}
            >
              {meta.shortLabel}
            </button>
          );
        })}
      </div>

      <div className="mt-2.5 grid grid-cols-2 gap-1.5">
        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Aktif Servis Aracı</div>
          <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
            {formatNumber(activeShuttles)}{' '}
            <span className="text-[9px] font-normal text-slate-400">servis</span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
          <div className="text-[9px] text-slate-400">Okul Çevresi Trafik Etkisi</div>
          <div
            className={cn(
              'font-mono text-xs font-bold tabular-nums',
              schoolZoneCongestion > 0 ? 'text-orange-300' : 'text-emerald-300',
            )}
          >
            +{safeFixed(schoolZoneCongestion, 1)}%{' '}
            <span className="text-[9px] font-normal text-slate-400">yoğunluk</span>
          </div>
        </div>
      </div>
    </div>
  );
}
