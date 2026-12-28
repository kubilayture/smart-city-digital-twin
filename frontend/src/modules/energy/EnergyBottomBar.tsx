import { Activity, GitBranch, RotateCcw, ZapOff } from 'lucide-react';
import { cn } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { PilotQuickPills } from '../../components/hud/PilotQuickPills';
import { useEnergyStore } from './useEnergyStore';
import { useEnergyNetworkQuery, useEnergySimMutations } from './useEnergyData';
import { isFiniteCoord } from './utils';

export function EnergyBottomBar() {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const flyToPreset = useCommandStore((s) => s.flyToPreset);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  const showPowerFlow = useEnergyStore((s) => s.showPowerFlow);
  const showBackupTies = useEnergyStore((s) => s.showBackupTies);
  const togglePowerFlow = useEnergyStore((s) => s.togglePowerFlow);
  const toggleBackupTies = useEnergyStore((s) => s.toggleBackupTies);
  const selectEnergyNode = useEnergyStore((s) => s.selectNode);
  const isMutating = useEnergyStore((s) => s.isMutating);

  const { data: energyNetwork } = useEnergyNetworkQuery(true, 'all');
  const { faultMutation, resetMutation } = useEnergySimMutations();

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const secondPilot = activeCity?.pilots?.[1] ?? activeCity?.pilots?.[0];
  const energyDemoLabel =
    secondPilot?.default_energy_demo_label || `${secondPilot?.name ?? 'Merkez'} 154kV`;

  const hasImpact =
    Boolean(energyNetwork) &&
    ((energyNetwork?.summary.faulted_count ?? 0) > 0 ||
      (energyNetwork?.summary.overloaded_count ?? 0) > 0 ||
      (energyNetwork?.summary.blackout_neighborhoods_count ?? 0) > 0 ||
      Math.abs((energyNetwork?.load_multiplier ?? 1) - 1) > 0.01);

  const handleSubstationDemo = () => {
    setScenariosDrawerOpen(false);
    const nodes = energyNetwork?.nodes ?? [];
    const targetSlug = secondPilot?.slug ?? activeCitySlug;
    const targetSub =
      nodes.find(
        (n) =>
          n.district_slug === targetSlug &&
          (n.node_type === 'main_substation' || n.voltage_kv >= 154),
      ) ??
      nodes.find((n) => n.node_type === 'main_substation' || n.voltage_kv >= 154) ??
      nodes.find((n) => n.district_slug === targetSlug) ??
      nodes[0];

    if (targetSub) {
      selectEnergyNode(targetSub.id);
      if (isFiniteCoord(targetSub.lng, targetSub.lat)) {
        flyToTarget({
          lng: targetSub.lng,
          lat: targetSub.lat,
          zoom: 14.4,
          pitch: 56,
          bearing: 16,
          duration: 1300,
          presetId: targetSub.district_slug || targetSlug,
        });
      } else {
        flyToPreset(targetSlug);
      }
      faultMutation.mutate({ node_id: targetSub.id, faulted: true, district: 'all' });
    } else {
      flyToPreset(targetSlug);
    }
  };

  return (
    <div className="flex shrink-0 flex-nowrap items-center gap-1.5">
      <PilotQuickPills accent="purple" />

      <button
        type="button"
        onClick={togglePowerFlow}
        title="Canlı elektrik akımı darbelerini aç/kapat"
        className={cn(
          'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
          showPowerFlow
            ? 'border-purple-400/55 bg-purple-500/20 text-purple-200 hover:bg-purple-500/30'
            : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
        )}
      >
        <Activity className="h-3.5 w-3.5 shrink-0" />
        <span className="hidden xl:inline">Akış</span>
      </button>

      <button
        type="button"
        onClick={toggleBackupTies}
        title="Yedek ring fider hatlarını göster/gizle"
        className={cn(
          'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-[11px] font-medium transition cursor-pointer',
          showBackupTies
            ? 'border-cyan-400/50 bg-cyan-500/18 text-cyan-200 hover:bg-cyan-500/28'
            : 'border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-200',
        )}
      >
        <GitBranch className="h-3.5 w-3.5 shrink-0" />
        <span className="hidden 2xl:inline">Ring</span>
      </button>

      {!hasImpact ? (
        <button
          type="button"
          disabled={isMutating}
          onClick={handleSubstationDemo}
          title={`Trafo Testi (${energyDemoLabel})`}
          className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-purple-400/60 bg-purple-500/22 px-2.5 py-1.5 text-[11px] font-semibold text-purple-100 transition hover:bg-purple-500/35 disabled:opacity-50 cursor-pointer"
        >
          <ZapOff className="h-3.5 w-3.5 shrink-0 text-purple-300" />
          <span>Trafo Testi</span>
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
