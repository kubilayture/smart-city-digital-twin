import {
  AlertTriangle,
  Crosshair,
  Loader2,
  Power,
  Users,
  X,
  Zap,
  ZapOff,
} from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { useEnergyStore } from './useEnergyStore';
import { useEnergySimMutations } from './useEnergyData';
import {
  ENERGY_DISTRICT_LABELS_TR,
  ENERGY_NODE_STATUS_META,
  ENERGY_NODE_TYPE_LABELS_TR,
  isFiniteCoord,
} from './utils';
import type { EnergyNetworkResponse } from './types';

interface SubstationControlPopoverProps {
  network?: EnergyNetworkResponse;
}

export function SubstationControlPopover({ network }: SubstationControlPopoverProps) {
  const activeModule = useCommandStore((s) => s.activeModule);
  const scenariosDrawerOpen = useCommandStore((s) => s.scenariosDrawerOpen);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const selectedNodeId = useEnergyStore((s) => s.selectedNodeId);
  const clearSelection = useEnergyStore((s) => s.clearSelection);
  const isMutating = useEnergyStore((s) => s.isMutating);

  const { faultMutation } = useEnergySimMutations();

  const selectedNode =
    selectedNodeId && network
      ? network.nodes.find((n) => n.id === selectedNodeId) ?? null
      : null;

  if (activeModule !== 'energy' || scenariosDrawerOpen || !selectedNode) {
    return null;
  }

  const summary = network?.summary;
  const statusMeta =
    ENERGY_NODE_STATUS_META[selectedNode.status] ?? ENERGY_NODE_STATUS_META.normal;
  const isFaulted = selectedNode.status === 'fault';
  const utilPct = Math.round(selectedNode.utilization_pct);
  const hasNetworkImpact =
    Boolean(summary) &&
    ((summary?.faulted_count ?? 0) > 0 ||
      (summary?.overloaded_count ?? 0) > 0 ||
      (summary?.active_transfers_count ?? 0) > 0);

  const handleToggleFault = () => {
    faultMutation.mutate({
      node_id: selectedNode.id,
      faulted: !isFaulted,
      district: 'all',
    });
  };

  const handleFlyToNode = () => {
    if (!isFiniteCoord(selectedNode.lng, selectedNode.lat)) return;
    flyToTarget({
      lng: selectedNode.lng,
      lat: selectedNode.lat,
      zoom: 15.6,
      pitch: 58,
      bearing: 16,
      duration: 1000,
      presetId: 'custom',
    });
  };

  return (
    <div className="pointer-events-none fixed bottom-[76px] left-1/2 z-30 w-[430px] max-w-[calc(100vw-24px)] -translate-x-1/2">
      <div className="hud-glass pointer-events-auto relative overflow-hidden rounded-2xl border border-purple-400/35 p-3.5 shadow-[0_16px_48px_rgba(0,0,0,0.72)]">
        {/* Loading top progress bar */}
        {isMutating && (
          <div className="absolute inset-x-0 top-0 h-0.5 overflow-hidden bg-purple-950">
            <div className="h-full w-1/2 animate-pulse bg-gradient-to-r from-transparent via-purple-400 to-transparent" />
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
                {selectedNode.name}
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
              <span className="rounded border border-purple-400/30 bg-purple-500/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-purple-200">
                {selectedNode.voltage_kv} kV
              </span>
              <span className="text-[10px] text-slate-300">
                {ENERGY_NODE_TYPE_LABELS_TR[selectedNode.node_type] ?? selectedNode.node_type}
              </span>
              <span className="text-slate-600">•</span>
              <span>
                {ENERGY_DISTRICT_LABELS_TR[selectedNode.district_slug] ??
                  selectedNode.district_slug}
              </span>
              {selectedNode.neighborhood && (
                <>
                  <span className="text-slate-600">/</span>
                  <span className="text-slate-300">{selectedNode.neighborhood}</span>
                </>
              )}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {isMutating && <Loader2 className="h-4 w-4 animate-spin text-purple-300" />}
            <button
              type="button"
              onClick={handleFlyToNode}
              title="Kamerayı Trafoya Odakla"
              className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 hover:text-purple-300 cursor-pointer"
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

        {/* Live Telemetry Grid */}
        <div className="mt-2.5 grid grid-cols-3 gap-1.5">
          <div className="hud-card rounded-lg px-2.5 py-1.5">
            <div className="text-[9px] uppercase text-slate-400">Yük (MW / MVA)</div>
            <div className="font-mono text-xs font-bold text-slate-100 tabular-nums">
              {selectedNode.current_load_mw.toFixed(1)}
              <span className="text-[9px] font-normal text-slate-400">
                {' '}
                / {selectedNode.capacity_mva.toFixed(0)}
              </span>
            </div>
          </div>

          <div className="hud-card rounded-lg px-2.5 py-1.5">
            <div className="text-[9px] uppercase text-slate-400">Kullanım (%)</div>
            <div
              className="font-mono text-xs font-bold tabular-nums"
              style={{ color: statusMeta.hex }}
            >
              %{utilPct}
            </div>
          </div>

          <div className="hud-card rounded-lg px-2.5 py-1.5">
            <div className="flex items-center gap-1 text-[9px] uppercase text-slate-400">
              <Users className="h-2.5 w-2.5 text-purple-300" />
              <span>Abone Sayısı</span>
            </div>
            <div className="font-mono text-xs font-bold text-purple-200 tabular-nums">
              {formatNumber(selectedNode.served_customers)}
            </div>
          </div>
        </div>

        {/* Utilization Bar */}
        <div className="mt-2 space-y-1">
          <div className="flex items-center justify-between text-[10px]">
            <span className="text-slate-400">Anlık Trafo Yüklenme Oranı</span>
            <span className="font-mono font-semibold text-slate-200 tabular-nums">
              Baz: {selectedNode.base_load_mw.toFixed(1)} MW • %{utilPct}
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{
                width: `${Math.max(2, Math.min(100, utilPct))}%`,
                backgroundColor: statusMeta.hex,
                boxShadow: `0 0 10px ${statusMeta.hex}`,
              }}
            />
          </div>
        </div>

        {/* Instant Fault / Restore Toggle Button */}
        <div className="mt-3">
          {!isFaulted ? (
            <button
              type="button"
              disabled={isMutating}
              onClick={handleToggleFault}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-red-400/70 bg-red-500/24 px-3 py-2 text-xs font-semibold text-red-100 shadow-[0_0_16px_rgba(239,68,68,0.28)] transition hover:bg-red-500/35 disabled:opacity-50 cursor-pointer"
            >
              <ZapOff className="h-4 w-4 text-red-300" />
              <span>Trafo Arızası Tetikle</span>
            </button>
          ) : (
            <button
              type="button"
              disabled={isMutating}
              onClick={handleToggleFault}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-emerald-400/70 bg-emerald-500/24 px-3 py-2 text-xs font-semibold text-emerald-100 shadow-[0_0_16px_rgba(16,185,129,0.28)] transition hover:bg-emerald-500/35 disabled:opacity-50 cursor-pointer"
            >
              <Power className="h-4 w-4 text-emerald-300" />
              <span>Enerjiyi Geri Ver</span>
            </button>
          )}
        </div>

        {/* Live Network Impact Footer */}
        {hasNetworkImpact && summary && (
          <div className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-red-500/35 bg-red-500/12 px-2.5 py-1.5 text-[11px]">
            <div className="flex items-center gap-1.5 text-red-200">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-red-400" />
              <span className="font-semibold tabular-nums">
                {formatNumber(summary.affected_population)} etkilenen kişi
              </span>
            </div>
            <div className="flex items-center gap-1.5 font-mono text-[10px] tabular-nums">
              <span className="text-amber-200">{summary.shed_mw.toFixed(1)} MW kesinti</span>
              {summary.active_transfers_count > 0 && (
                <span className="inline-flex items-center gap-0.5 text-cyan-300">
                  <Zap className="h-3 w-3" />
                  {summary.active_transfers_count} aktarım
                </span>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
