import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Crosshair,
  Droplets,
  Flame,
  Gauge,
  Loader2,
  Lock,
  Wrench,
  X,
} from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { useWaterStore } from './useWaterStore';
import { useWaterSimMutations } from './useWaterData';
import {
  DISTRICT_LABELS_TR,
  EDGE_STATUS_META,
  EDGE_TYPE_LABELS_TR,
  getEdgeMidpoint,
  isControllableValve,
  NODE_STATUS_META,
  NODE_TYPE_LABELS_TR,
} from './utils';
import type { WaterNetworkResponse } from './types';

interface ValveControlPopoverProps {
  network?: WaterNetworkResponse;
}

export function ValveControlPopover({ network }: ValveControlPopoverProps) {
  const activeModule = useCommandStore((s) => s.activeModule);
  const scenariosDrawerOpen = useCommandStore((s) => s.scenariosDrawerOpen);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const selectedValveId = useWaterStore((s) => s.selectedValveId);
  const selectedEdgeId = useWaterStore((s) => s.selectedEdgeId);
  const clearSelection = useWaterStore((s) => s.clearSelection);
  const isMutating = useWaterStore((s) => s.isMutating);

  const { valveMutation, burstMutation } = useWaterSimMutations();

  const selectedNode =
    selectedValveId && network
      ? network.nodes.find((n) => n.id === selectedValveId) ?? null
      : null;

  const selectedEdge =
    selectedEdgeId && network
      ? network.edges.find((e) => e.id === selectedEdgeId) ?? null
      : null;

  const [sliderPct, setSliderPct] = useState<number>(100);

  useEffect(() => {
    if (selectedNode) {
      setSliderPct(Math.round(selectedNode.open_ratio * 100));
    }
  }, [selectedNode?.id, selectedNode?.open_ratio]);

  if (activeModule !== 'water' || scenariosDrawerOpen || (!selectedNode && !selectedEdge)) {
    return null;
  }

  const summary = network?.summary;
  const hasImpact =
    Boolean(summary) &&
    ((summary?.closed_valves ?? 0) > 0 ||
      (summary?.throttled_valves ?? 0) > 0 ||
      (summary?.burst_pipes ?? 0) > 0 ||
      (summary?.affected_population ?? 0) > 0);

  const applyValveRatio = (ratioPct: number) => {
    if (!selectedNode) return;
    const clamped = Math.max(0, Math.min(100, ratioPct));
    setSliderPct(clamped);
    valveMutation.mutate({
      valve_id: selectedNode.id,
      open_ratio: Number((clamped / 100).toFixed(2)),
      district: 'all',
    });
  };

  const handleToggleBurst = () => {
    if (!selectedEdge) return;
    const nextActive = selectedEdge.status !== 'burst';
    burstMutation.mutate({
      edge_id: selectedEdge.id,
      active: nextActive,
      district: 'all',
    });
  };

  const handleFlyToSelected = () => {
    if (selectedNode) {
      flyToTarget({
        lng: selectedNode.lng,
        lat: selectedNode.lat,
        zoom: 15.6,
        pitch: 58,
        bearing: 15,
        duration: 1000,
        presetId: 'custom',
      });
    } else if (selectedEdge) {
      const mid = getEdgeMidpoint(selectedEdge);
      if (mid) {
        flyToTarget({
          lng: mid[0],
          lat: mid[1],
          zoom: 15.6,
          pitch: 58,
          bearing: 15,
          duration: 1000,
          presetId: 'custom',
        });
      }
    }
  };

  return (
    <div className="pointer-events-none fixed bottom-[76px] left-1/2 z-30 w-[410px] max-w-[calc(100vw-24px)] -translate-x-1/2">
      <div className="hud-glass pointer-events-auto relative overflow-hidden rounded-2xl border border-cyan-400/35 p-3.5 shadow-[0_16px_48px_rgba(0,0,0,0.68)]">
        {/* Subtle loading overlay bar */}
        {isMutating && (
          <div className="absolute inset-x-0 top-0 h-0.5 overflow-hidden bg-cyan-950">
            <div className="h-full w-1/2 animate-pulse bg-gradient-to-r from-transparent via-cyan-400 to-transparent" />
          </div>
        )}

        {/* VALVE / NODE MODE */}
        {selectedNode && (
          <div>
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{
                      backgroundColor:
                        NODE_STATUS_META[selectedNode.status]?.hex ?? '#22d3ee',
                      boxShadow: `0 0 10px ${NODE_STATUS_META[selectedNode.status]?.hex ?? '#22d3ee'}`,
                    }}
                  />
                  <h3 className="truncate text-sm font-semibold text-slate-50">
                    {selectedNode.name}
                  </h3>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
                  <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-medium text-cyan-200 border border-cyan-400/25">
                    {NODE_TYPE_LABELS_TR[selectedNode.node_type] ?? selectedNode.node_type}
                  </span>
                  <span>
                    {DISTRICT_LABELS_TR[selectedNode.district_slug] ?? selectedNode.district_slug}
                  </span>
                  {selectedNode.neighborhood && (
                    <>
                      <span className="text-slate-600">•</span>
                      <span className="text-slate-300">{selectedNode.neighborhood}</span>
                    </>
                  )}
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-1">
                {isMutating && (
                  <Loader2 className="h-4 w-4 animate-spin text-cyan-300" />
                )}
                <button
                  type="button"
                  onClick={handleFlyToSelected}
                  title="Kamerayı Vanaya Odakla"
                  className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 hover:text-cyan-300 cursor-pointer"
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

            {/* Live Pressure + Open Ratio Strip */}
            <div className="mt-2.5 grid grid-cols-3 gap-2">
              <div className="hud-card rounded-lg px-2.5 py-1.5">
                <div className="text-[10px] text-slate-400">Açıklık Oranı</div>
                <div
                  className={cn(
                    'font-mono text-sm font-bold tabular-nums',
                    sliderPct === 0
                      ? 'text-red-400'
                      : sliderPct < 100
                        ? 'text-amber-300'
                        : 'text-emerald-300',
                  )}
                >
                  %{sliderPct}
                </div>
              </div>
              <div className="hud-card rounded-lg px-2.5 py-1.5">
                <div className="text-[10px] text-slate-400">Anlık Basınç</div>
                <div className="font-mono text-sm font-bold text-cyan-300 tabular-nums">
                  {selectedNode.pressure_bar.toFixed(2)}{' '}
                  <span className="text-[10px] font-normal text-slate-400">bar</span>
                </div>
              </div>
              <div className="hud-card rounded-lg px-2.5 py-1.5">
                <div className="text-[10px] text-slate-400">Durum</div>
                <div className="mt-0.5">
                  <span
                    className={cn(
                      'inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                      NODE_STATUS_META[selectedNode.status]?.badgeClass ??
                        'border-cyan-500/30 text-cyan-300',
                    )}
                  >
                    {NODE_STATUS_META[selectedNode.status]?.label ?? selectedNode.status}
                  </span>
                </div>
              </div>
            </div>

            {/* Controllable Valve Slider & Instant Action Buttons */}
            {isControllableValve(selectedNode) ? (
              <div className="mt-3 space-y-2.5">
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-300 font-medium">Vana Açıklık Kontrolü</span>
                    <span className="font-mono text-cyan-300 tabular-nums">%{sliderPct}</span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    step={5}
                    value={sliderPct}
                    disabled={isMutating}
                    onChange={(e) => setSliderPct(Number(e.target.value))}
                    onPointerUp={() => applyValveRatio(sliderPct)}
                    onKeyUp={() => applyValveRatio(sliderPct)}
                    className="h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-cyan-400"
                  />
                  <div className="flex justify-between font-mono text-[9px] text-slate-500">
                    <span>%0 Kapalı</span>
                    <span>%50 Kısık</span>
                    <span>%100 Tam Açık</span>
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <button
                    type="button"
                    disabled={isMutating}
                    onClick={() => applyValveRatio(0)}
                    className={cn(
                      'flex items-center justify-center gap-1 rounded-xl border px-2 py-2 text-[11px] font-semibold transition cursor-pointer disabled:opacity-50',
                      sliderPct === 0
                        ? 'border-red-400/75 bg-red-500/30 text-white shadow-[0_0_14px_rgba(239,68,68,0.35)]'
                        : 'border-red-500/35 bg-red-500/12 text-red-200 hover:bg-red-500/25',
                    )}
                  >
                    <Lock className="h-3.5 w-3.5" />
                    <span>Kapat (%0)</span>
                  </button>

                  <button
                    type="button"
                    disabled={isMutating}
                    onClick={() => applyValveRatio(50)}
                    className={cn(
                      'flex items-center justify-center gap-1 rounded-xl border px-2 py-2 text-[11px] font-semibold transition cursor-pointer disabled:opacity-50',
                      sliderPct > 0 && sliderPct < 100
                        ? 'border-amber-400/75 bg-amber-500/30 text-white shadow-[0_0_14px_rgba(245,158,11,0.35)]'
                        : 'border-amber-500/35 bg-amber-500/12 text-amber-200 hover:bg-amber-500/25',
                    )}
                  >
                    <Gauge className="h-3.5 w-3.5" />
                    <span>Yarı Kıs (%50)</span>
                  </button>

                  <button
                    type="button"
                    disabled={isMutating}
                    onClick={() => applyValveRatio(100)}
                    className={cn(
                      'flex items-center justify-center gap-1 rounded-xl border px-2 py-2 text-[11px] font-semibold transition cursor-pointer disabled:opacity-50',
                      sliderPct === 100
                        ? 'border-emerald-400/75 bg-emerald-500/28 text-white shadow-[0_0_14px_rgba(16,185,129,0.3)]'
                        : 'border-emerald-500/35 bg-emerald-500/12 text-emerald-200 hover:bg-emerald-500/25',
                    )}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    <span>Tam Aç (%100)</span>
                  </button>
                </div>
              </div>
            ) : (
              <div className="mt-2.5 flex items-center gap-2 rounded-lg border border-cyan-500/20 bg-cyan-500/8 px-2.5 py-2 text-[11px] text-slate-300">
                <Droplets className="h-3.5 w-3.5 shrink-0 text-cyan-400" />
                <span>
                  Bu düğüm bir{' '}
                  <strong>{NODE_TYPE_LABELS_TR[selectedNode.node_type]}</strong> noktasıdır.
                  Akışı kesmek için Ana İsale veya Bölge Vanalarını seçin.
                </span>
              </div>
            )}
          </div>
        )}

        {/* PIPE / EDGE MODE */}
        {selectedEdge && (
          <div>
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{
                      backgroundColor:
                        EDGE_STATUS_META[selectedEdge.status]?.hex ?? '#06b6d4',
                      boxShadow: `0 0 10px ${EDGE_STATUS_META[selectedEdge.status]?.hex ?? '#06b6d4'}`,
                    }}
                  />
                  <h3 className="truncate text-sm font-semibold text-slate-50">
                    {selectedEdge.street_name || selectedEdge.name}
                  </h3>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
                  <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-medium text-cyan-200 border border-cyan-400/25">
                    {EDGE_TYPE_LABELS_TR[selectedEdge.edge_type] ?? selectedEdge.edge_type}
                  </span>
                  <span>
                    {DISTRICT_LABELS_TR[selectedEdge.district_slug] ?? selectedEdge.district_slug}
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
                {isMutating && (
                  <Loader2 className="h-4 w-4 animate-spin text-cyan-300" />
                )}
                <button
                  type="button"
                  onClick={handleFlyToSelected}
                  title="Kamerayı Boru Hattına Odakla"
                  className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 hover:text-cyan-300 cursor-pointer"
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

            {/* 4-cell hydraulic telemetry */}
            <div className="mt-2.5 grid grid-cols-4 gap-1.5">
              <div className="hud-card rounded-lg px-2 py-1.5">
                <div className="text-[9px] uppercase text-slate-400">Çap</div>
                <div className="font-mono text-xs font-bold text-slate-100 tabular-nums">
                  Ø{selectedEdge.diameter_mm}
                  <span className="ml-0.5 text-[9px] font-normal text-slate-400">mm</span>
                </div>
              </div>
              <div className="hud-card rounded-lg px-2 py-1.5">
                <div className="text-[9px] uppercase text-slate-400">Debi</div>
                <div className="font-mono text-xs font-bold text-cyan-300 tabular-nums">
                  {selectedEdge.flow_ls.toFixed(1)}
                  <span className="ml-0.5 text-[9px] font-normal text-slate-400">L/s</span>
                </div>
              </div>
              <div className="hud-card rounded-lg px-2 py-1.5">
                <div className="text-[9px] uppercase text-slate-400">Basınç</div>
                <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
                  {selectedEdge.pressure_bar.toFixed(2)}
                  <span className="ml-0.5 text-[9px] font-normal text-slate-400">bar</span>
                </div>
              </div>
              <div className="hud-card rounded-lg px-2 py-1.5">
                <div className="text-[9px] uppercase text-slate-400">Durum</div>
                <div className="mt-0.5 truncate">
                  <span
                    className={cn(
                      'inline-block rounded border px-1 py-0.5 text-[9px] font-semibold',
                      EDGE_STATUS_META[selectedEdge.status]?.badgeClass,
                    )}
                  >
                    {EDGE_STATUS_META[selectedEdge.status]?.label ?? selectedEdge.status}
                  </span>
                </div>
              </div>
            </div>

            {/* Pipe Burst Toggle Button */}
            <div className="mt-3">
              <button
                type="button"
                disabled={isMutating}
                onClick={handleToggleBurst}
                className={cn(
                  'flex w-full items-center justify-center gap-2 rounded-xl border px-3 py-2 text-xs font-semibold transition cursor-pointer disabled:opacity-50',
                  selectedEdge.status === 'burst'
                    ? 'border-emerald-400/60 bg-emerald-500/22 text-emerald-100 hover:bg-emerald-500/32'
                    : 'border-rose-400/60 bg-rose-500/22 text-rose-100 hover:bg-rose-500/32 shadow-[0_0_16px_rgba(244,63,94,0.28)]',
                )}
              >
                {selectedEdge.status === 'burst' ? (
                  <>
                    <Wrench className="h-3.5 w-3.5" />
                    <span>Patlağı Onar (Normal Akışa Dön)</span>
                  </>
                ) : (
                  <>
                    <Flame className="h-3.5 w-3.5" />
                    <span>Boru Patlağı Simüle Et</span>
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Live Impact Summary Footer inside Popover */}
        {hasImpact && summary && (
          <div className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-red-500/30 bg-red-500/10 px-2.5 py-1.5 text-[11px]">
            <div className="flex items-center gap-1.5 text-red-200">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-red-400" />
              <span className="font-semibold tabular-nums">
                {formatNumber(summary.affected_population)} kişi etkilendi
              </span>
            </div>
            <span className="font-mono text-[10px] text-amber-200 tabular-nums">
              {summary.affected_neighborhoods_count} mahalle • {summary.affected_streets_count} sokak
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
