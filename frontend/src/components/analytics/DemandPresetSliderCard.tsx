import { useEffect, useState, type ReactNode } from 'react';
import { RotateCcw } from 'lucide-react';
import { cn } from '../../lib/utils';

type SliderAccent = 'amber' | 'purple';

const SLIDER_STYLES: Record<
  SliderAccent,
  { badge: string; activeBtn: string; hoverBtn: string; range: string; resetHover: string }
> = {
  amber: {
    badge: 'border-amber-400/35 bg-amber-500/15 text-amber-200',
    activeBtn:
      'border-amber-400/65 bg-amber-500/24 text-amber-100 shadow-[0_0_12px_rgba(245,158,11,0.22)]',
    hoverBtn: 'hover:border-amber-500/35 hover:text-slate-100',
    range: 'accent-amber-400',
    resetHover: 'hover:border-amber-400/40',
  },
  purple: {
    badge: 'border-purple-400/35 bg-purple-500/15 text-purple-200',
    activeBtn:
      'border-purple-400/65 bg-purple-500/24 text-purple-100 shadow-[0_0_12px_rgba(168,85,247,0.26)]',
    hoverBtn: 'hover:border-purple-500/35 hover:text-slate-100',
    range: 'accent-purple-400',
    resetHover: 'hover:border-purple-400/40',
  },
};

export interface DemandPresetSliderCardProps {
  accent: SliderAccent;
  icon: ReactNode;
  title: string;
  multiplier: number;
  presets: Array<{ value: number; label: string }>;
  minPct?: number;
  maxPct?: number;
  rangeLabels: [string, string, string];
  disabled?: boolean;
  onApply: (multiplier: number) => void;
  showResetButton?: boolean;
  resetLabel?: string;
  onReset?: () => void;
  children?: ReactNode;
}

export function DemandPresetSliderCard({
  accent,
  icon,
  title,
  multiplier,
  presets,
  minPct = 70,
  maxPct = 160,
  rangeLabels,
  disabled = false,
  onApply,
  showResetButton = false,
  resetLabel = 'Varsayılana Sıfırla',
  onReset,
  children,
}: DemandPresetSliderCardProps) {
  const [sliderPct, setSliderPct] = useState<number>(() => Math.round(multiplier * 100));
  const styles = SLIDER_STYLES[accent];

  useEffect(() => {
    setSliderPct(Math.round(multiplier * 100));
  }, [multiplier]);

  const commit = (mult: number) => {
    const clamped = Math.max(minPct / 100, Math.min(maxPct / 100, Number(mult.toFixed(2))));
    setSliderPct(Math.round(clamped * 100));
    onApply(clamped);
  };

  return (
    <div className="hud-card rounded-xl p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          {icon}
          <h3 className="text-xs font-semibold text-slate-100">{title}</h3>
        </div>
        <span
          className={cn(
            'rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold tabular-nums',
            styles.badge,
          )}
        >
          %{sliderPct}
        </span>
      </div>

      <div className="mt-2 grid grid-cols-2 gap-1.5">
        {presets.map((preset) => {
          const active = Math.abs(multiplier - preset.value) < 0.03;
          return (
            <button
              key={preset.value}
              type="button"
              disabled={disabled}
              onClick={() => commit(preset.value)}
              className={cn(
                'rounded-lg border px-2 py-1.5 text-[10px] font-semibold transition cursor-pointer disabled:opacity-50',
                active
                  ? styles.activeBtn
                  : cn('border-slate-800 bg-slate-950/65 text-slate-400', styles.hoverBtn),
              )}
            >
              {preset.label}
            </button>
          );
        })}
      </div>

      <div className="mt-2.5 space-y-1">
        <input
          type="range"
          min={minPct}
          max={maxPct}
          step={5}
          value={sliderPct}
          disabled={disabled}
          onChange={(e) => setSliderPct(Number(e.target.value))}
          onPointerUp={() => commit(sliderPct / 100)}
          onKeyUp={() => commit(sliderPct / 100)}
          className={cn(
            'h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800',
            styles.range,
          )}
        />
        <div className="flex justify-between font-mono text-[9px] text-slate-500">
          <span>{rangeLabels[0]}</span>
          <span>{rangeLabels[1]}</span>
          <span>{rangeLabels[2]}</span>
        </div>
      </div>

      {children}

      {showResetButton && onReset && (
        <button
          type="button"
          disabled={disabled}
          onClick={onReset}
          className={cn(
            'mt-2 flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/70 py-1 text-[10px] font-medium text-slate-300 transition hover:text-white cursor-pointer',
            styles.resetHover,
          )}
        >
          <RotateCcw className="h-3 w-3" />
          <span>{resetLabel}</span>
        </button>
      )}
    </div>
  );
}
