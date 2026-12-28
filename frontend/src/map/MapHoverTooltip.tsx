import { memo } from 'react';
import { createPortal } from 'react-dom';
import { useCommandStore } from '../store/useCommandStore';
import {
  formatCompact,
  formatNumber,
  getDistrictMetricValue,
  MODULE_CONFIGS,
} from '../lib/utils';
import {
  clearMapHoverTooltipKinds,
  setMapHoverTooltip,
  useHoverTooltipStore,
  type HoverTooltipState,
} from './tooltipStore';
import { WaterTooltip } from '../modules/water/WaterTooltip';
import { TrafficTooltip } from '../modules/traffic/TrafficTooltip';
import { EnergyTooltip } from '../modules/energy/EnergyTooltip';
import { HealthTooltip } from '../modules/health/HealthTooltip';
import { EducationTooltip } from '../modules/education/EducationTooltip';
import { CrisisTooltip } from '../modules/crisis/CrisisTooltip';

export { clearMapHoverTooltipKinds, setMapHoverTooltip, useHoverTooltipStore };
export type { HoverTooltipState };

function renderTooltipBody(
  tooltip: HoverTooltipState,
  activeModule: ReturnType<typeof useCommandStore.getState>['activeModule'],
) {
  const activeModMeta = MODULE_CONFIGS[activeModule];

  switch (tooltip.kind) {
    case 'district':
      return (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-slate-50">
              {tooltip.district.name}
            </span>
            <div className="flex items-center gap-1">
              {tooltip.district.is_pilot && (
                <span className="rounded border border-cyan-400/30 bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300">
                  PİLOT
                </span>
              )}
              <span className="rounded bg-slate-800/90 px-1.5 py-0.5 text-[10px] text-slate-300">
                {tooltip.district.side === 'europe' || tooltip.district.side === 'Avrupa'
                  ? 'Avrupa'
                  : tooltip.district.side === 'asia' || tooltip.district.side === 'Anadolu'
                    ? 'Anadolu'
                    : tooltip.district.side}
              </span>
            </div>
          </div>

          <div className="mt-2 flex items-baseline justify-between border-y border-cyan-500/15 py-1.5">
            <span className="text-[11px] text-slate-400">{activeModMeta.metricLabel}</span>
            <span className="font-mono text-sm font-bold" style={{ color: activeModMeta.colorHex }}>
              {getDistrictMetricValue(tooltip.district, activeModule).formatted}
            </span>
          </div>

          <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
            <div className="flex justify-between text-slate-400">
              <span>Nüfus</span>
              <span className="font-mono text-slate-200">
                {formatCompact(tooltip.district.population)}
              </span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Alan</span>
              <span className="font-mono text-slate-200">
                {formatNumber(tooltip.district.area_km2, 1)} km²
              </span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Trafik</span>
              <span className="font-mono text-amber-300">
                %{Math.round(tooltip.district.metrics?.traffic_index ?? 0)}
              </span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Enerji</span>
              <span className="font-mono text-purple-300">
                {(tooltip.district.metrics?.energy_mw ?? 0).toFixed(0)} MW
              </span>
            </div>
          </div>

          <div className="mt-2 text-[10px] text-cyan-300/80">
            Kamera odaklamak için tıklayın →
          </div>
        </div>
      );

    case 'seismic-event':
      return (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-semibold leading-tight text-rose-100">
              M{tooltip.event.magnitude.toFixed(1)} Deprem
            </span>
            <span className="shrink-0 rounded border border-rose-400/55 bg-rose-500/20 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-rose-200">
              CANLI EMSC
            </span>
          </div>
          <div className="mt-1 text-[11px] font-medium text-slate-200">
            {tooltip.event.place}
          </div>
          <div className="mt-1.5 grid grid-cols-2 gap-2 border-t border-rose-500/20 pt-1.5 text-[11px]">
            <div>
              <div className="text-[9px] text-slate-400">Derinlik</div>
              <div className="font-mono font-bold text-amber-300">
                {tooltip.event.depth_km.toFixed(1)} km
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Merkeze Uzaklık</div>
              <div className="font-mono font-bold text-cyan-300">
                {tooltip.event.distance_km.toFixed(0)} km
              </div>
            </div>
          </div>
          <div className="mt-1.5 text-[10px] text-slate-400">
            Merkeze odaklanmak için tıklayın →
          </div>
        </div>
      );

    case 'neighborhood':
      return (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-cyan-200">
              {String(tooltip.neighborhood.name || tooltip.neighborhood.mahalle || 'Mahalle')}
            </span>
            <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-medium text-cyan-300">
              Mahalle
            </span>
          </div>
          {typeof tooltip.neighborhood.population === 'number' && (
            <div className="mt-1.5 flex justify-between text-[11px] text-slate-400">
              <span>Nüfus</span>
              <span className="font-mono text-slate-200">
                {formatNumber(tooltip.neighborhood.population)}
              </span>
            </div>
          )}
        </div>
      );

    case 'dam':
    case 'valve':
    case 'pipe':
    case 'facility':
      return <WaterTooltip target={tooltip} />;

    case 'traffic-road':
    case 'transit-line':
    case 'traffic-incident':
    case 'traffic-gridlock':
      return <TrafficTooltip target={tooltip} />;

    case 'energy-node':
    case 'energy-edge':
    case 'energy-transfer':
    case 'energy-facility':
      return <EnergyTooltip target={tooltip} />;

    case 'health-facility':
    case 'health-isochrone-origin':
    case 'health-dispatch-arc':
    case 'health-diversion-arc':
      return <HealthTooltip target={tooltip} />;

    case 'education-facility':
    case 'education-relief-arc':
    case 'education-shuttle-zone':
      return <EducationTooltip target={tooltip} />;

    case 'crisis-hotspot':
    case 'crisis-cascade-arc':
      return <CrisisTooltip target={tooltip} />;

    default:
      return null;
  }
}

export const MapHoverTooltip = memo(function MapHoverTooltip() {
  const tooltip = useHoverTooltipStore((s) => s.tooltip);
  const activeModule = useCommandStore((s) => s.activeModule);
  const rightDrawerOpen = useCommandStore((s) => s.rightDrawerOpen);

  if (!tooltip) return null;

  return createPortal(
    <div
      className="pointer-events-none fixed z-[9990] min-w-[228px] max-w-[280px] rounded-xl border border-cyan-400/35 bg-[#050d1d]/95 p-3 text-xs shadow-2xl backdrop-blur-xl transition-opacity duration-100"
      style={{
        left: Math.max(
          84,
          Math.min(
            tooltip.x + 16,
            window.innerWidth - (rightDrawerOpen ? 396 : 16) - 288,
          ),
        ),
        top: Math.max(74, Math.min(tooltip.y + 16, window.innerHeight - 260)),
      }}
    >
      {renderTooltipBody(tooltip, activeModule)}
    </div>,
    document.body,
  );
});
