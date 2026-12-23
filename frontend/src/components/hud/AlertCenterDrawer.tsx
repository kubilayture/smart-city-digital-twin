import { useMemo, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import {
  AlertOctagon,
  AlertTriangle,
  Bell,
  Check,
  CheckCircle2,
  Info,
  X,
} from 'lucide-react';
import { acknowledgeAlert } from '../../lib/api';
import { useCommandStore } from '../../store/useCommandStore';
import {
  cn,
  DOMAIN_LABELS,
  formatTimeShort,
  severityLabelTr,
} from '../../lib/utils';

type FilterTab = 'all' | 'unread' | 'critical';

export function AlertCenterDrawer() {
  const [filter, setFilter] = useState<FilterTab>('all');

  const open = useCommandStore((s) => s.alertsDrawerOpen);
  const setOpen = useCommandStore((s) => s.setAlertsDrawerOpen);
  const alerts = useCommandStore((s) => s.alerts);
  const markAlertAcknowledged = useCommandStore((s) => s.markAlertAcknowledged);

  const ackMutation = useMutation({
    mutationFn: (id: string | number) => acknowledgeAlert(id),
    onSuccess: (_data, id) => {
      markAlertAcknowledged(id);
    },
    onError: (_err, id) => {
      // Optimistically reflect acknowledgement in UI even if endpoint returned transient error
      markAlertAcknowledged(id);
    },
  });

  const filtered = useMemo(() => {
    if (filter === 'unread') return alerts.filter((a) => !a.acknowledged);
    if (filter === 'critical') return alerts.filter((a) => a.severity === 'critical');
    return alerts;
  }, [alerts, filter]);

  const unreadCount = alerts.filter((a) => !a.acknowledged).length;

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-slate-950/45 backdrop-blur-[2px]"
        onClick={() => setOpen(false)}
      />

      {/* Slide-over panel */}
      <aside className="hud-glass relative z-10 flex h-full w-full max-w-[400px] flex-col border-l border-cyan-500/25 shadow-2xl">
        <div className="flex items-center justify-between border-b border-cyan-500/15 px-4 py-3.5">
          <div className="flex items-center gap-2">
            <Bell className="h-4.5 w-4.5 text-cyan-300" />
            <div>
              <h2 className="text-sm font-semibold text-slate-50">Uyarı ve Alarm Merkezi</h2>
              <p className="text-[11px] text-slate-400">
                {unreadCount > 0
                  ? `${unreadCount} onay bekleyen aktif bildirim`
                  : 'Tüm sistem uyarıları onaylandı'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setOpen(false)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Filter Tabs */}
        <div className="flex items-center gap-1.5 border-b border-cyan-500/15 px-4 py-2.5">
          {(
            [
              { id: 'all', label: `Tümü (${alerts.length})` },
              { id: 'unread', label: `Bekleyen (${unreadCount})` },
              {
                id: 'critical',
                label: `Kritik (${alerts.filter((a) => a.severity === 'critical').length})`,
              },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setFilter(tab.id)}
              className={cn(
                'rounded-lg px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer',
                filter === tab.id
                  ? 'bg-cyan-500/20 text-cyan-200 border border-cyan-400/35'
                  : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-200 border border-transparent',
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Alerts List */}
        <div className="hud-scroll flex-1 space-y-2.5 overflow-y-auto p-3.5">
          {filtered.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-16 text-center text-slate-500">
              <CheckCircle2 className="mb-2 h-8 w-8 text-emerald-500/50" />
              <p className="text-xs font-medium text-slate-400">Gösterilecek uyarı bulunmuyor</p>
            </div>
          ) : (
            filtered.map((alert) => {
              const isCritical = alert.severity === 'critical';
              const isWarning = alert.severity === 'warning';
              const SeverityIcon = isCritical
                ? AlertOctagon
                : isWarning
                  ? AlertTriangle
                  : Info;

              return (
                <div
                  key={String(alert.id)}
                  className={cn(
                    'hud-card rounded-xl p-3 transition-all',
                    alert.acknowledged ? 'opacity-65' : 'border-l-2',
                    !alert.acknowledged && isCritical && 'border-l-rose-500',
                    !alert.acknowledged && isWarning && 'border-l-amber-400',
                    !alert.acknowledged && !isCritical && !isWarning && 'border-l-cyan-400',
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <SeverityIcon
                        className={cn(
                          'h-3.5 w-3.5 shrink-0',
                          isCritical
                            ? 'text-rose-400'
                            : isWarning
                              ? 'text-amber-400'
                              : 'text-cyan-400',
                        )}
                      />
                      <span
                        className={cn(
                          'rounded px-1.5 py-0.5 text-[10px] font-semibold',
                          isCritical
                            ? 'bg-rose-500/20 text-rose-300'
                            : isWarning
                              ? 'bg-amber-500/20 text-amber-300'
                              : 'bg-cyan-500/20 text-cyan-300',
                        )}
                      >
                        {severityLabelTr(alert.severity)}
                      </span>
                      {alert.domain && (
                        <span className="rounded bg-slate-800/90 px-1.5 py-0.5 text-[10px] text-slate-300">
                          {DOMAIN_LABELS[alert.domain] ?? alert.domain}
                        </span>
                      )}
                    </div>
                    <span className="font-mono text-[10px] text-slate-500">
                      {formatTimeShort(alert.created_at)}
                    </span>
                  </div>

                  <h4 className="mt-2 text-xs font-semibold text-slate-100">{alert.title}</h4>
                  <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                    {alert.message}
                  </p>

                  <div className="mt-2.5 flex items-center justify-between gap-2">
                    <span className="text-[10px] text-slate-500">
                      {alert.district ? `İlçe: ${alert.district}` : 'İstanbul Geneli'}
                    </span>

                    {alert.acknowledged ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-400">
                        <Check className="h-3 w-3" />
                        Onaylandı
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => ackMutation.mutate(alert.id)}
                        disabled={ackMutation.isPending}
                        className="inline-flex items-center gap-1 rounded-lg border border-cyan-400/35 bg-cyan-500/15 px-2.5 py-1 text-[11px] font-semibold text-cyan-200 transition hover:bg-cyan-500/30 hover:text-white cursor-pointer"
                      >
                        <Check className="h-3 w-3" />
                        Onayla
                      </button>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </aside>
    </div>
  );
}
