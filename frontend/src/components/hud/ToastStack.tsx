import { useEffect } from 'react';
import { AlertOctagon, AlertTriangle, Info, X } from 'lucide-react';
import { useCommandStore } from '../../store/useCommandStore';
import { cn, DOMAIN_LABELS, severityLabelTr } from '../../lib/utils';

const TOAST_TTL_MS = 6500;

export function ToastStack() {
  const toasts = useCommandStore((s) => s.toasts);
  const dismissToast = useCommandStore((s) => s.dismissToast);

  useEffect(() => {
    if (toasts.length === 0) return;
    const timers = toasts.map((t) => {
      const remaining = Math.max(800, TOAST_TTL_MS - (Date.now() - t.createdAt));
      return window.setTimeout(() => dismissToast(t.id), remaining);
    });
    return () => {
      timers.forEach((id) => window.clearTimeout(id));
    };
  }, [toasts, dismissToast]);

  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed left-1/2 top-[76px] z-[9980] flex w-[340px] max-w-[calc(100vw-2rem)] -translate-x-1/2 flex-col gap-2"
    >
      {toasts.map((t) => {
        const isCritical = t.severity === 'critical';
        const isWarning = t.severity === 'warning';
        const Icon = isCritical ? AlertOctagon : isWarning ? AlertTriangle : Info;

        return (
          <div
            key={t.id}
            className={cn(
              'hud-glass pointer-events-auto flex items-start gap-2.5 rounded-xl border-l-2 p-3 shadow-2xl',
              isCritical
                ? 'border-l-rose-500'
                : isWarning
                  ? 'border-l-amber-400'
                  : 'border-l-cyan-400',
            )}
          >
            <Icon
              className={cn(
                'mt-0.5 h-4 w-4 shrink-0',
                isCritical ? 'text-rose-400' : isWarning ? 'text-amber-400' : 'text-cyan-400',
              )}
            />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-300">
                  {severityLabelTr(t.severity)}
                </span>
                {t.domain && (
                  <span className="text-[10px] text-cyan-300/80">
                    • {DOMAIN_LABELS[t.domain] ?? t.domain}
                  </span>
                )}
              </div>
              <div className="mt-0.5 text-xs font-semibold text-slate-100">{t.title}</div>
              {t.message && (
                <p className="mt-0.5 line-clamp-2 text-[11px] text-slate-400">{t.message}</p>
              )}
            </div>
            <button
              type="button"
              onClick={() => dismissToast(t.id)}
              className="rounded p-0.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
