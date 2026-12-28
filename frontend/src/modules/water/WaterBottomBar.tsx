import { RotateCcw, Waves, Zap } from 'lucide-react';
import { cn } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { PilotQuickPills } from '../../components/hud/PilotQuickPills';
import { useWaterStore } from './useWaterStore';
import { useWaterNetworkQuery, useWaterSimMutations } from './useWaterData';

export function WaterBottomBar() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const flyToPreset = useCommandStore((s) => s.flyToPreset);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const showFlowAnimation = useWaterStore((s) => s.showFlowAnimation);
  const toggleFlowAnimation = useWaterStore((s) => s.toggleFlowAnimation);
  const selectValve = useWaterStore((s) => s.selectValve);
  const isMutating = useWaterStore((s) => s.isMutating);

  const { data: waterNetwork } = useWaterNetworkQuery(true, 'all');
  const { valveMutation, resetMutation } = useWaterSimMutations();

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const firstPilot = activeCity?.pilots?.[0];
  const waterDemoLabel =
    firstPilot?.default_water_demo_label || `${firstPilot?.name ?? 'Merkez'} Ana İsale`;

  const hasImpact =
    Boolean(waterNetwork?.summary) &&
    ((waterNetwork?.summary.closed_valves ?? 0) > 0 ||
      (waterNetwork?.summary.throttled_valves ?? 0) > 0 ||
      (waterNetwork?.summary.burst_pipes ?? 0) > 0);

  const handleValveDemo = () => {
    setScenariosDrawerOpen(false);
    const targetSlug = firstPilot?.slug ?? activeCitySlug;
    flyToPreset(targetSlug);
    const nodes = waterNetwork?.nodes ?? [];
    const targetValve =
      nodes.find((n) => n.district_slug === targetSlug && n.node_type === 'main_valve') ??
      nodes.find((n) => n.district_slug === targetSlug && n.node_type === 'zone_valve') ??
      nodes.find((n) => n.node_type === 'main_valve') ??
      nodes.find((n) => n.node_type === 'zone_valve');
    if (targetValve) {
      selectValve(targetValve.id);
      valveMutation.mutate({ valve_id: targetValve.id, open_ratio: 0, district: 'all' });
    }
  };

  return (
    <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
      <PilotQuickPills accent="cyan" />

      <button
        type="button"
        onClick={toggleFlowAnimation}
        title="Boru içi canlı su akış parçacıklarını aç/kapat"
        className={cn(
          'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
          showFlowAnimation
            ? 'border-cyan-400/50 bg-cyan-500/18 text-cyan-200 hover:bg-cyan-500/28'
            : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
        )}
      >
        <Waves className="h-3.5 w-3.5 shrink-0" />
        <span className="hidden xl:inline">Su Akışı</span>
      </button>

      {!hasImpact ? (
        <button
          type="button"
          disabled={isMutating}
          onClick={handleValveDemo}
          title={`Vana Testi (${waterDemoLabel})`}
          className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/50 bg-amber-500/18 px-2.5 py-1.5 text-[11px] font-semibold text-amber-100 transition hover:bg-amber-500/30 disabled:opacity-50 cursor-pointer"
        >
          <Zap className="h-3.5 w-3.5 shrink-0 text-amber-300" />
          <span>Vana Testi</span>
        </button>
      ) : (
        <button
          type="button"
          disabled={isMutating}
          onClick={() => resetMutation.mutate('all')}
          className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-red-400/60 bg-red-500/22 px-2.5 py-1.5 text-[11px] font-semibold text-red-100 shadow-[0_0_14px_rgba(239,68,68,0.28)] transition hover:bg-red-500/35 disabled:opacity-50 cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5 shrink-0" />
          <span>Sıfırla</span>
        </button>
      )}
    </div>
  );
}
