import type { ReactNode } from 'react';
import { Crosshair, Loader2, X } from 'lucide-react';
import { cn } from '../../lib/utils';

type AccentTone = 'cyan' | 'amber' | 'purple' | 'emerald' | 'indigo';

const ACCENT_STYLES: Record<
  AccentTone,
  { border: string; barTrack: string; barGlow: string; spinner: string; flyHover: string }
> = {
  cyan: {
    border: 'border-cyan-400/35',
    barTrack: 'bg-cyan-950',
    barGlow: 'via-cyan-400',
    spinner: 'text-cyan-300',
    flyHover: 'hover:text-cyan-300',
  },
  amber: {
    border: 'border-amber-400/35',
    barTrack: 'bg-amber-950',
    barGlow: 'via-amber-400',
    spinner: 'text-amber-300',
    flyHover: 'hover:text-amber-300',
  },
  purple: {
    border: 'border-purple-400/35',
    barTrack: 'bg-purple-950',
    barGlow: 'via-purple-400',
    spinner: 'text-purple-300',
    flyHover: 'hover:text-purple-300',
  },
  emerald: {
    border: 'border-emerald-400/35',
    barTrack: 'bg-emerald-950',
    barGlow: 'via-emerald-400',
    spinner: 'text-emerald-300',
    flyHover: 'hover:text-emerald-300',
  },
  indigo: {
    border: 'border-indigo-400/35',
    barTrack: 'bg-indigo-950',
    barGlow: 'via-indigo-400',
    spinner: 'text-indigo-300',
    flyHover: 'hover:text-indigo-300',
  },
};

export interface FloatingControlPopoverProps {
  accent: AccentTone;
  widthClass?: string;
  borderOverrideClass?: string;
  isMutating?: boolean;
  statusColorHex: string;
  title: string;
  statusBadge?: ReactNode;
  subtitle?: ReactNode;
  flyToTitle?: string;
  onFlyTo?: () => void;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}

export function FloatingControlPopover({
  accent,
  widthClass = 'w-[430px]',
  borderOverrideClass,
  isMutating = false,
  statusColorHex,
  title,
  statusBadge,
  subtitle,
  flyToTitle = 'Kamerayı Odakla',
  onFlyTo,
  onClose,
  children,
  footer,
}: FloatingControlPopoverProps) {
  const styles = ACCENT_STYLES[accent];

  return (
    <div
      className={cn(
        'pointer-events-none fixed bottom-[76px] left-1/2 z-30 max-w-[calc(100vw-24px)] -translate-x-1/2',
        widthClass,
      )}
    >
      <div
        className={cn(
          'hud-glass pointer-events-auto relative overflow-hidden rounded-2xl border p-3.5 shadow-[0_16px_48px_rgba(0,0,0,0.72)]',
          borderOverrideClass ?? styles.border,
        )}
      >
        {isMutating && (
          <div className={cn('absolute inset-x-0 top-0 h-0.5 overflow-hidden', styles.barTrack)}>
            <div
              className={cn(
                'h-full w-1/2 animate-pulse bg-gradient-to-r from-transparent to-transparent',
                styles.barGlow,
              )}
            />
          </div>
        )}

        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{
                  backgroundColor: statusColorHex,
                  boxShadow: `0 0 10px ${statusColorHex}`,
                }}
              />
              <h3 className="truncate text-sm font-semibold text-slate-50">{title}</h3>
              {statusBadge}
            </div>
            {subtitle && (
              <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
                {subtitle}
              </div>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {isMutating && <Loader2 className={cn('h-4 w-4 animate-spin', styles.spinner)} />}
            {onFlyTo && (
              <button
                type="button"
                onClick={onFlyTo}
                title={flyToTitle}
                className={cn(
                  'rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 cursor-pointer',
                  styles.flyHover,
                )}
              >
                <Crosshair className="h-3.5 w-3.5" />
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              title="Kapat"
              className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 hover:text-white cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {children}
        {footer}
      </div>
    </div>
  );
}
