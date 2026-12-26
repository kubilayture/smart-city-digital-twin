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
import { getDistrictNameTr } from '../../lib/districts';
import { useCommandStore } from '../../store/useCommandStore';
import {
  cn,
  DOMAIN_LABELS,
  formatTimeShort,
  severityLabelTr,
} from '../../lib/utils';
import type { AlertItem } from '../../types';

type FilterTab = 'all' | 'unread' | 'critical';

interface GroupedAlert {
  representative: AlertItem;
  count: number;
  unacknowledgedIds: (string | number)[];
  hasUnacknowledged: boolean;
}

function toTimestampMs(iso?: string | null): number {
  if (!iso) return 0;
  const ms = Date.parse(iso);
  return Number.isFinite(ms) ? ms : 0;
}

export function AlertCenterDrawer() {
  const [filter, setFilter] = useState<FilterTab>('all');

  const open = useCommandStore((s) => s.alertsDrawerOpen);
  const setOpen = useCommandStore((s) => s.setAlertsDrawerOpen);
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const alerts = useCommandStore((s) => s.alerts);
  const markAlertAcknowledged = useCommandStore((s) => s.markAlertAcknowledged);

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];

  const ackGroupMutation = useMutation({
    mutationFn: async (ids: (string | number)[]) => {
      await Promise.allSettled(ids.map((id) => acknowledgeAlert(id)));
      return ids;
    },
    onSuccess: (ids) => {
      for (const id of ids) {
        markAlertAcknowledged(id);
      }
    },
    onError: (_err, ids) => {
      for (const id of ids) {
        markAlertAcknowledged(id);
      }
    },
  });

  // Deduplicate repeated identical alerts by (domain, title), keeping newest timestamp + count badge
  const groupedAlerts = useMemo<GroupedAlert[]>(() => {
    const map = new Map<string, GroupedAlert>();
    for (const alert of alerts) {
      const key = `${(alert.domain || 'genel').trim().toLowerCase()}::${(alert.title || '').trim().toLowerCase()}`;
      const existing = map.get(key);
      if (!existing) {
        map.set(key, {
          representative: alert,
          count: 1,
          unacknowledgedIds: alert.acknowledged ? [] : [alert.id],
          hasUnacknowledged: !alert.acknowledged,
        });
      } else {
        existing.count += 1;
        if (!alert.acknowledged) {
          existing.hasUnacknowledged = true;
          existing.unacknowledgedIds.push(alert.id);
        }
        if (toTimestampMs(alert.created_at) > toTimestampMs(existing.representative.created_at)) {
          existing.representative = alert;
        }
      }
    }
    return Array.from(map.values()).sort(
      (a, b) =>
        toTimestampMs(b.representative.created_at) - toTimestampMs(a.representative.created_at),
    );
  }, [alerts]);

  const filtered = useMemo(() => {
    if (filter === 'unread') return groupedAlerts.filter((g) => g.hasUnacknowledged);
    if (filter === 'critical') {
      return groupedAlerts.filter((g) => g.representative.severity === 'critical');
    }
    return groupedAlerts;
  }, [groupedAlerts, filter]);

  const unreadGroupCount = groupedAlerts.filter((g) => g.hasUnacknowledged).length;
  const criticalGroupCount = groupedAlerts.filter(
    (g) => g.representative.severity === 'critical',
  ).length;

  if (!open) return null;

  return (
    <div className="pointer-events-none fixed inset-x-0 top-[68px] bottom-0 z-40 flex justify-end">
      {/* Backdrop strictly below Top HUD so Top HUD Bell button smoothly toggles drawer closed */}
      <div
        className="pointer-events-auto fixed inset-x-0 top-[68px] bottom-0 bg-slate-950/45 backdrop-blur-[2px]"
        onClick={() => setOpen(false)}
      />

      {/* Slide-over panel */}
      <aside className="hud-glass pointer-events-auto relative z-10 flex h-full w-full max-w-[400px] flex-col rounded-tl-2xl border-l border-cyan-500/25 shadow-2xl">
        <div className="flex shrink-0 items-center justify-between border-b border-cyan-500/15 px-4 py-3.5">
          <div className="flex items-center gap-2">
            <Bell className="h-4.5 w-4.5 text-cyan-300" />
            <div>
              <h2 className="text-sm font-semibold text-slate-50">Uyarı ve Alarm Merkezi</h2>
              <p className="text-[11px] text-slate-400">
                {unreadGroupCount > 0
                  ? `${unreadGroupCount} onay bekleyen aktif bildirim`
                  : 'Tüm sistem uyarıları onaylandı'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setOpen(false)}
            aria-label="Uyarı Merkezini Kapat"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Filter Tabs */}
        <div className="flex shrink-0 items-center gap-1.5 border-b border-cyan-500/15 px-4 py-2.5">
          {(
            [
              { id: 'all', label: `Tümü (${groupedAlerts.length})` },
              { id: 'unread', label: `Bekleyen (${unreadGroupCount})` },
              { id: 'critical', label: `Kritik (${criticalGroupCount})` },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setFilter(tab.id)}
              className={cn(
                'whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer',
                filter === tab.id
                  ? 'border border-cyan-400/35 bg-cyan-500/20 text-cyan-200'
                  : 'border border-transparent text-slate-400 hover:bg-slate-800/70 hover:text-slate-200',
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Alerts List */}
        <div className="hud-scroll min-h-0 flex-1 space-y-2.5 overflow-y-auto p-3.5">
          {filtered.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-16 text-center text-slate-500">
              <CheckCircle2 className="mb-2 h-8 w-8 text-emerald-500/50" />
              <p className="text-xs font-medium text-slate-400">Gösterilecek uyarı bulunmuyor</p>
            </div>
          ) : (
            filtered.map((group) => {
              const alert = group.representative;
              const isAcknowledged = !group.hasUnacknowledged;
              const isCritical = alert.severity === 'critical';
              const isWarning = alert.severity === 'warning';
              const SeverityIcon = isCritical
                ? AlertOctagon
                : isWarning
                  ? AlertTriangle
                  : Info;

              return (
                <div
                  key={`${alert.domain}-${alert.title}-${String(alert.id)}`}
                  className={cn(
                    'hud-card rounded-xl p-3 transition-all',
                    isAcknowledged ? 'opacity-65' : 'border-l-2',
                    !isAcknowledged && isCritical && 'border-l-rose-500',
                    !isAcknowledged && isWarning && 'border-l-amber-400',
                    !isAcknowledged && !isCritical && !isWarning && 'border-l-cyan-400',
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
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
                      {group.count > 1 && (
                        <span
                          title={`Bu bildirim ${group.count} kez tekrarlandı (en güncel kayıt gösteriliyor)`}
                          className="rounded border border-amber-400/35 bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-200 tabular-nums"
                        >
                          ×{group.count}
                        </span>
                      )}
                    </div>
                    <span className="shrink-0 font-mono text-[10px] text-slate-500 tabular-nums">
                      {formatTimeShort(alert.created_at)}
                    </span>
                  </div>

                  <h4 className="mt-2 text-xs font-semibold text-slate-100">{alert.title}</h4>
                  <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                    {alert.message}
                  </p>

                  <div className="mt-2.5 flex items-center justify-between gap-2">
                    <span className="text-[10px] text-slate-500">
                      {alert.district
                        ? `İlçe: ${getDistrictNameTr(alert.district)}`
                        : `${activeCity?.name ?? 'İstanbul'} Geneli`}
                    </span>

                    {isAcknowledged ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-400">
                        <Check className="h-3 w-3" />
                        Onaylandı
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => ackGroupMutation.mutate(group.unacknowledgedIds)}
                        disabled={ackGroupMutation.isPending}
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
