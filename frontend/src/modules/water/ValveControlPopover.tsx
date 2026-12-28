import { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Droplets, Gauge, Lock } from 'lucide-react';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { FloatingControlPopover } from '../../components/hud/FloatingControlPopover';
import { useWaterStore } from './useWaterStore';
import { useWaterNetworkQuery, useWaterSimMutations } from './useWaterData';
import { WaterPipePopoverBody } from './WaterPipePopoverBody';
import {
  DISTRICT_LABELS_TR,
  EDGE_STATUS_META,
  EDGE_TYPE_LABELS_TR,
  getEdgeMidpoint,
  isControllableValve,
  NODE_STATUS_META,
  NODE_TYPE_LABELS_TR,
} from './utils';

export function ValveControlPopover() {
  const activeModule = useCommandStore((s) => s.activeModule);
  const scenariosDrawerOpen = useCommandStore((s) => s.scenariosDrawerOpen);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const selectedValveId = useWaterStore((s) => s.selectedValveId);
  const selectedEdgeId = useWaterStore((s) => s.selectedEdgeId);
  const clearSelection = useWaterStore((s) => s.clearSelection);
  const isMutating = useWaterStore((s) => s.isMutating);

  const { data: network } = useWaterNetworkQuery(activeModule === 'water', 'all');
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

  const statusColorHex = selectedNode
    ? NODE_STATUS_META[selectedNode.status]?.hex ?? '#22d3ee'
    : EDGE_STATUS_META[selectedEdge!.status]?.hex ?? '#06b6d4';

  const title = selectedNode
    ? selectedNode.name
    : selectedEdge!.street_name || selectedEdge!.name;

  const typeLabel = selectedNode
    ? NODE_TYPE_LABELS_TR[selectedNode.node_type] ?? selectedNode.node_type
    : EDGE_TYPE_LABELS_TR[selectedEdge!.edge_type] ?? selectedEdge!.edge_type;

  const districtSlug = selectedNode ? selectedNode.district_slug : selectedEdge!.district_slug;
  const neighborhood = selectedNode ? selectedNode.neighborhood : selectedEdge!.neighborhood;

  const footer =
    hasImpact && summary ? (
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
    ) : null;

  return (
    <FloatingControlPopover
      accent="cyan"
      widthClass="w-[410px]"
      isMutating={isMutating}
      statusColorHex={statusColorHex}
      title={title}
      subtitle={
        <>
          <span className="rounded border border-cyan-400/25 bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-medium text-cyan-200">
            {typeLabel}
          </span>
          <span>{DISTRICT_LABELS_TR[districtSlug] ?? districtSlug}</span>
          {neighborhood && (
            <>
              <span className="text-slate-600">•</span>
              <span className="text-slate-300">{neighborhood}</span>
            </>
          )}
        </>
      }
      flyToTitle={selectedNode ? 'Kamerayı Vanaya Odakla' : 'Kamerayı Boru Hattına Odakla'}
      onFlyTo={handleFlyToSelected}
      onClose={clearSelection}
      footer={footer}
    >
      {selectedNode ? (
        <>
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

          {isControllableValve(selectedNode) ? (
            <div className="mt-3 space-y-2.5">
              <div className="space-y-1">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-medium text-slate-300">Vana Açıklık Kontrolü</span>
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
                Bu düğüm bir <strong>{NODE_TYPE_LABELS_TR[selectedNode.node_type]}</strong>{' '}
                noktasıdır. Akışı kesmek için Ana İsale veya Bölge Vanalarını seçin.
              </span>
            </div>
          )}
        </>
      ) : (
        <WaterPipePopoverBody
          edge={selectedEdge!}
          isMutating={isMutating}
          onToggleBurst={() =>
            burstMutation.mutate({
              edge_id: selectedEdge!.id,
              active: selectedEdge!.status !== 'burst',
              district: 'all',
            })
          }
        />
      )}
    </FloatingControlPopover>
  );
}
