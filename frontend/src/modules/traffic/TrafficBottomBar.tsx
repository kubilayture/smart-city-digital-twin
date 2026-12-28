import { Car, Construction, RotateCcw, TrainFront } from 'lucide-react';
import { cn } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { PilotQuickPills } from '../../components/hud/PilotQuickPills';
import { useTrafficStore } from './useTrafficStore';
import { useTrafficNetworkQuery, useTrafficSimMutations } from './useTrafficData';
import { getTrafficEdgeMidpoint } from './utils';

export function TrafficBottomBar() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const flyToPreset = useCommandStore((s) => s.flyToPreset);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const showVehicleFlow = useTrafficStore((s) => s.showVehicleFlow);
  const showTransitLines = useTrafficStore((s) => s.showTransitLines);
  const toggleVehicleFlow = useTrafficStore((s) => s.toggleVehicleFlow);
  const toggleTransitLines = useTrafficStore((s) => s.toggleTransitLines);
  const selectTrafficEdge = useTrafficStore((s) => s.selectEdge);
  const isMutating = useTrafficStore((s) => s.isMutating);

  const { data: trafficNetwork } = useTrafficNetworkQuery(true, 'all');
  const { incidentMutation, resetMutation } = useTrafficSimMutations();

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const firstPilot = activeCity?.pilots?.[0];
  const trafficDemoLabel =
    firstPilot?.default_traffic_demo_label || `${firstPilot?.name ?? 'Merkez'} Ana Arter`;

  const hasImpact =
    Boolean(trafficNetwork) &&
    ((trafficNetwork?.summary.active_incidents_count ?? 0) > 0 ||
      Math.abs((trafficNetwork?.demand_multiplier ?? 1) - 1) > 0.01);

  const handleRoadworkDemo = () => {
    setScenariosDrawerOpen(false);
    const edges = trafficNetwork?.edges ?? [];
    const targetSlug = firstPilot?.slug ?? activeCitySlug;
    const targetEdge =
      edges.find((e) => e.district_slug === targetSlug && e.road_class === 'arterial') ??
      edges.find((e) => e.district_slug === targetSlug) ??
      edges[0];

    if (targetEdge) {
      selectTrafficEdge(targetEdge.id);
      const mid = getTrafficEdgeMidpoint(targetEdge);
      if (mid) {
        flyToTarget({
          lng: mid[0],
          lat: mid[1],
          zoom: 14.5,
          pitch: 56,
          bearing: 16,
          duration: 1300,
          presetId: targetEdge.district_slug || targetSlug,
        });
      } else {
        flyToPreset(targetSlug);
      }
      incidentMutation.mutate({
        edge_id: targetEdge.id,
        incident_type: 'roadwork',
        district: 'all',
      });
    } else {
      flyToPreset(targetSlug);
    }
  };

  return (
    <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
      <PilotQuickPills accent="amber" />

      <button
        type="button"
        onClick={toggleVehicleFlow}
        title="Canlı 3B araç akış parçacıklarını aç/kapat"
        className={cn(
          'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
          showVehicleFlow
            ? 'border-amber-400/50 bg-amber-500/18 text-amber-200 hover:bg-amber-500/28'
            : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
        )}
      >
        <Car className="h-3.5 w-3.5 shrink-0" />
        <span className="hidden xl:inline">Akış</span>
      </button>

      <button
        type="button"
        onClick={toggleTransitLines}
        title="Metro, Metrobüs, Marmaray ve Tramvay hatlarını göster/gizle"
        className={cn(
          'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
          showTransitLines
            ? 'border-sky-400/50 bg-sky-500/18 text-sky-200 hover:bg-sky-500/28'
            : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
        )}
      >
        <TrainFront className="h-3.5 w-3.5 shrink-0" />
        <span className="hidden xl:inline">Raylı</span>
      </button>

      {!hasImpact ? (
        <button
          type="button"
          disabled={isMutating}
          onClick={handleRoadworkDemo}
          title={`Yol Çalışması Testi (${trafficDemoLabel})`}
          className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/55 bg-amber-500/20 px-2.5 py-1.5 text-[11px] font-semibold text-amber-100 transition hover:bg-amber-500/32 disabled:opacity-50 cursor-pointer"
        >
          <Construction className="h-3.5 w-3.5 shrink-0 text-amber-300" />
          <span>Yol Testi</span>
        </button>
      ) : (
        <button
          type="button"
          disabled={isMutating}
          onClick={() => resetMutation.mutate('all')}
          className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-rose-400/60 bg-rose-500/22 px-2.5 py-1.5 text-[11px] font-semibold text-rose-100 shadow-[0_0_14px_rgba(244,63,94,0.28)] transition hover:bg-rose-500/35 disabled:opacity-50 cursor-pointer"
        >
          <RotateCcw className="h-3.5 w-3.5 shrink-0" />
          <span>Sıfırla</span>
        </button>
      )}
    </div>
  );
}
