import {
  AlertOctagon,
  AlertTriangle,
  Ban,
  CheckCircle2,
  Construction,
  Crosshair,
  GitFork,
  Loader2,
  X,
} from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { useTrafficStore } from './useTrafficStore';
import { useTrafficSimMutations } from './useTrafficData';
import {
  getTrafficEdgeMidpoint,
  ROAD_CLASS_LABELS_TR,
  TRAFFIC_DISTRICT_LABELS_TR,
  TRAFFIC_STATUS_META,
} from './utils';
import type { TrafficIncidentAction, TrafficNetworkResponse } from './types';

interface RoadIncidentPopoverProps {
  network?: TrafficNetworkResponse;
}

export function RoadIncidentPopover({ network }: RoadIncidentPopoverProps) {
  const activeModule = useCommandStore((s) => s.activeModule);
  const scenariosDrawerOpen = useCommandStore((s) => s.scenariosDrawerOpen);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const selectedEdgeId = useTrafficStore((s) => s.selectedEdgeId);
  const clearSelection = useTrafficStore((s) => s.clearSelection);
  const isMutating = useTrafficStore((s) => s.isMutating);

  const { incidentMutation } = useTrafficSimMutations();

  const selectedEdge =
    selectedEdgeId && network
      ? network.edges.find((e) => e.id === selectedEdgeId) ?? null
      : null;

  if (activeModule !== 'traffic' || scenariosDrawerOpen || !selectedEdge) {
    return null;
  }

  const summary = network?.summary;
  const statusMeta = TRAFFIC_STATUS_META[selectedEdge.status] ?? TRAFFIC_STATUS_META.free;
  const vcPct = Math.round(selectedEdge.vc_ratio * 100);
  const hasIncident = selectedEdge.incident_type !== null;
  const hasNetworkImpact =
    Boolean(summary) &&
    ((summary?.active_incidents_count ?? 0) > 0 ||
      (summary?.gridlocked_roads_count ?? 0) > 0);

  const triggerIncident = (incidentType: TrafficIncidentAction) => {
    incidentMutation.mutate({
      edge_id: selectedEdge.id,
      incident_type: incidentType,
      district: 'all',
    });
  };

  const handleFlyToRoad = () => {
    const mid = getTrafficEdgeMidpoint(selectedEdge);
    if (!mid) return;
    flyToTarget({
      lng: mid[0],
      lat: mid[1],
      zoom: 15.6,
      pitch: 58,
      bearing: 16,
      duration: 1000,
      presetId: 'custom',
    });
  };

  return (
    <div className="pointer-events-none fixed bottom-[76px] left-1/2 z-30 w-[440px] max-w-[calc(100vw-24px)] -translate-x-1/2">
      <div className="hud-glass pointer-events-auto relative overflow-hidden rounded-2xl border border-amber-400/35 p-3.5 shadow-[0_16px_48px_rgba(0,0,0,0.7)]">
        {/* Loading top progress bar */}
        {isMutating && (
          <div className="absolute inset-x-0 top-0 h-0.5 overflow-hidden bg-amber-950">
            <div className="h-full w-1/2 animate-pulse bg-gradient-to-r from-transparent via-amber-400 to-transparent" />
          </div>
        )}

        {/* Header */}
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{
                  backgroundColor: statusMeta.hex,
                  boxShadow: `0 0 10px ${statusMeta.hex}`,
                }}
              />
              <h3 className="truncate text-sm font-semibold text-slate-50">
                {selectedEdge.road_name || selectedEdge.name}
              </h3>
              <span
                className={cn(
                  'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                  statusMeta.badgeClass,
                )}
              >
                {statusMeta.label}
              </span>
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
              <span className="rounded border border-amber-400/25 bg-amber-500/12 px-1.5 py-0.5 text-[10px] font-medium text-amber-200">
                {ROAD_CLASS_LABELS_TR[selectedEdge.road_class] ?? selectedEdge.road_class} •{' '}
                {selectedEdge.lanes} Şerit
              </span>
              <span>
                {TRAFFIC_DISTRICT_LABELS_TR[selectedEdge.district_slug] ??
                  selectedEdge.district_slug}
              </span>
              {selectedEdge.neighborhood && (
                <>
                  <span className="text-slate-600">•</span>
                  <span className="text-slate-300">{selectedEdge.neighborhood}</span>
                </>
              )}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {isMutating && <Loader2 className="h-4 w-4 animate-spin text-amber-300" />}
            <button
              type="button"
              onClick={handleFlyToRoad}
              title="Kamerayı Yola Odakla"
              className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 hover:text-amber-300 cursor-pointer"
            >
              <Crosshair className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={clearSelection}
              title="Kapat"
              className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 hover:text-white cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* 4-cell Live Road Telemetry */}
        <div className="mt-2.5 grid grid-cols-4 gap-1.5">
          <div className="hud-card rounded-lg px-2 py-1.5">
            <div className="text-[9px] uppercase text-slate-400">Akış</div>
            <div className="font-mono text-xs font-bold text-slate-100 tabular-nums">
              {formatNumber(selectedEdge.current_flow_vph)}
              <span className="ml-0.5 text-[8px] font-normal text-slate-400">a/s</span>
            </div>
          </div>

          <div className="hud-card rounded-lg px-2 py-1.5">
            <div className="text-[9px] uppercase text-slate-400">Hız</div>
            <div
              className="font-mono text-xs font-bold tabular-nums"
              style={{ color: statusMeta.hex }}
            >
              {selectedEdge.current_speed_kmh.toFixed(0)}
              <span className="ml-0.5 text-[8px] font-normal text-slate-400">km/s</span>
            </div>
          </div>

          <div className="hud-card rounded-lg px-2 py-1.5">
            <div className="text-[9px] uppercase text-slate-400">Doygunluk</div>
            <div
              className={cn(
                'font-mono text-xs font-bold tabular-nums',
                vcPct >= 95
                  ? 'text-red-400'
                  : vcPct >= 75
                    ? 'text-orange-300'
                    : vcPct >= 55
                      ? 'text-amber-300'
                      : 'text-emerald-300',
              )}
            >
              %{vcPct}
            </div>
          </div>

          <div className="hud-card rounded-lg px-2 py-1.5">
            <div className="text-[9px] uppercase text-slate-400">Gecikme</div>
            <div className="font-mono text-xs font-bold text-rose-300 tabular-nums">
              +{selectedEdge.delay_min.toFixed(1)}
              <span className="ml-0.5 text-[8px] font-normal text-slate-400">dk</span>
            </div>
          </div>
        </div>

        {/* Diverted Added Load Banner (when side street absorbs rerouted vehicles) */}
        {selectedEdge.diverted_added_vph > 0 && (
          <div className="mt-2 flex items-center justify-between gap-2 rounded-xl border border-sky-400/45 bg-gradient-to-r from-sky-500/18 via-purple-500/15 to-sky-500/10 px-2.5 py-1.5 text-[11px]">
            <div className="flex items-center gap-1.5 text-sky-200">
              <GitFork className="h-3.5 w-3.5 shrink-0 text-sky-300" />
              <span>Yönlendirilen Ek Araç Yükü</span>
            </div>
            <span className="font-mono font-bold text-sky-100 tabular-nums">
              +{formatNumber(selectedEdge.diverted_added_vph)} araç/saat
            </span>
          </div>
        )}

        {/* 4 Instant Incident Action Buttons */}
        <div
          className={cn(
            'mt-3 grid gap-1.5',
            hasIncident ? 'grid-cols-4' : 'grid-cols-3',
          )}
        >
          <button
            type="button"
            disabled={isMutating}
            onClick={() => triggerIncident('roadwork')}
            className={cn(
              'flex items-center justify-center gap-1 rounded-xl border px-2 py-2 text-[11px] font-semibold transition cursor-pointer disabled:opacity-50',
              selectedEdge.incident_type === 'roadwork'
                ? 'border-amber-400/80 bg-amber-500/32 text-white shadow-[0_0_14px_rgba(245,158,11,0.35)]'
                : 'border-amber-500/40 bg-amber-500/14 text-amber-200 hover:bg-amber-500/26',
            )}
          >
            <Construction className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">Yol Çalışması</span>
          </button>

          <button
            type="button"
            disabled={isMutating}
            onClick={() => triggerIncident('closure')}
            className={cn(
              'flex items-center justify-center gap-1 rounded-xl border px-2 py-2 text-[11px] font-semibold transition cursor-pointer disabled:opacity-50',
              selectedEdge.incident_type === 'closure'
                ? 'border-red-400/80 bg-red-500/32 text-white shadow-[0_0_14px_rgba(239,68,68,0.38)]'
                : 'border-red-500/40 bg-red-500/14 text-red-200 hover:bg-red-500/26',
            )}
          >
            <Ban className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">Tam Kapat</span>
          </button>

          <button
            type="button"
            disabled={isMutating}
            onClick={() => triggerIncident('accident')}
            className={cn(
              'flex items-center justify-center gap-1 rounded-xl border px-2 py-2 text-[11px] font-semibold transition cursor-pointer disabled:opacity-50',
              selectedEdge.incident_type === 'accident'
                ? 'border-rose-400/80 bg-rose-500/32 text-white shadow-[0_0_14px_rgba(244,63,94,0.38)]'
                : 'border-rose-500/40 bg-rose-500/14 text-rose-200 hover:bg-rose-500/26',
            )}
          >
            <AlertOctagon className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">Kaza</span>
          </button>

          {hasIncident && (
            <button
              type="button"
              disabled={isMutating}
              onClick={() => triggerIncident('clear')}
              className="flex items-center justify-center gap-1 rounded-xl border border-emerald-400/70 bg-emerald-500/25 px-2 py-2 text-[11px] font-semibold text-emerald-100 shadow-[0_0_12px_rgba(16,185,129,0.28)] transition hover:bg-emerald-500/35 cursor-pointer disabled:opacity-50"
            >
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">Yolu Aç</span>
            </button>
          )}
        </div>

        {/* Live Network Impact Footer */}
        {hasNetworkImpact && summary && (
          <div className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-red-500/30 bg-red-500/10 px-2.5 py-1.5 text-[11px]">
            <div className="flex items-center gap-1.5 text-red-200">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-red-400" />
              <span className="font-semibold tabular-nums">
                {formatNumber(summary.diverted_vehicles_vph)} araç/saat yönlendirildi
              </span>
            </div>
            <span className="font-mono text-[10px] text-amber-200 tabular-nums">
              {summary.gridlocked_roads_count} kilitli • {summary.active_incidents_count} olay
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
