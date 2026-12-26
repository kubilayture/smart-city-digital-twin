import { memo } from 'react';
import { createPortal } from 'react-dom';
import { create } from 'zustand';
import { useCommandStore } from '../store/useCommandStore';
import {
  cn,
  formatCompact,
  formatNumber,
  getDistrictMetricValue,
  MODULE_CONFIGS,
} from '../lib/utils';
import type {
  DistrictProperties,
  LiveSeismicEvent,
  PilotNeighborhoodProperties,
} from '../types';
import {
  DISTRICT_LABELS_TR,
  EDGE_STATUS_META,
  EDGE_TYPE_LABELS_TR,
  getDamFillColorHex,
  getFacilityLabelTr,
  isControllableValve,
  NODE_STATUS_META,
  NODE_TYPE_LABELS_TR,
} from '../modules/water/utils';
import type { WaterHoverTarget } from '../modules/water/types';
import {
  INCIDENT_LABELS_TR,
  ROAD_CLASS_LABELS_TR,
  TRAFFIC_DISTRICT_LABELS_TR,
  TRAFFIC_STATUS_META,
  TRANSIT_MODE_LABELS_TR,
} from '../modules/traffic/utils';
import type { TrafficHoverTarget } from '../modules/traffic/types';
import {
  ENERGY_DISTRICT_LABELS_TR,
  ENERGY_EDGE_STATUS_META,
  ENERGY_EDGE_TYPE_LABELS_TR,
  ENERGY_IMPACT_META,
  ENERGY_NODE_STATUS_META,
  ENERGY_NODE_TYPE_LABELS_TR,
  getEnergyFacilityLabelTr,
} from '../modules/energy/utils';
import type { EnergyHoverTarget } from '../modules/energy/types';
import {
  getDistrictLabelTr as getHealthDistrictLabelTr,
  getFacilityTypeLabelTr,
  getTraumaLevelBadge,
  HOSPITAL_STATUS_META,
  safeFixed,
  safeNum,
} from '../modules/health/utils';
import type { HealthHoverTarget } from '../modules/health/types';
import {
  EDUCATION_STATUS_META,
  getEducationDistrictLabelTr,
  getEducationTypeLabelTr,
  getFacilityColorMeta,
} from '../modules/education/utils';
import type { EducationHoverTarget } from '../modules/education/types';
import {
  getCrisisDomainMeta,
  getSeverityBadgeMeta,
} from '../modules/crisis/utils';
import type { CrisisHoverTarget } from '../modules/crisis/types';

export type HoverTooltipState =
  | {
      x: number;
      y: number;
      kind: 'district';
      district: DistrictProperties;
    }
  | {
      x: number;
      y: number;
      kind: 'neighborhood';
      neighborhood: PilotNeighborhoodProperties;
    }
  | {
      x: number;
      y: number;
      kind: 'seismic-event';
      event: LiveSeismicEvent;
    }
  | ({
      x: number;
      y: number;
    } & WaterHoverTarget)
  | ({
      x: number;
      y: number;
    } & TrafficHoverTarget)
  | ({
      x: number;
      y: number;
    } & EnergyHoverTarget)
  | ({
      x: number;
      y: number;
    } & HealthHoverTarget)
  | ({
      x: number;
      y: number;
    } & EducationHoverTarget)
  | ({
      x: number;
      y: number;
    } & CrisisHoverTarget);

interface HoverTooltipStoreState {
  tooltip: HoverTooltipState | null;
  setTooltip: (next: HoverTooltipState | null) => void;
  clearKinds: (kinds: readonly HoverTooltipState['kind'][]) => void;
}

/**
 * Isolated micro-store for hover tooltips so pointer movement over Deck.gl layers
 * ONLY re-renders `<MapHoverTooltip />` and NEVER re-renders `<IstanbulMap />`.
 */
export const useHoverTooltipStore = create<HoverTooltipStoreState>((set) => ({
  tooltip: null,
  setTooltip: (next) =>
    set((state) => {
      if (state.tooltip === null && next === null) return state;
      return { tooltip: next };
    }),
  clearKinds: (kinds) =>
    set((state) => {
      if (!state.tooltip || !kinds.includes(state.tooltip.kind)) return state;
      return { tooltip: null };
    }),
}));

export function setMapHoverTooltip(next: HoverTooltipState | null): void {
  useHoverTooltipStore.getState().setTooltip(next);
}

export function clearMapHoverTooltipKinds(
  kinds: readonly HoverTooltipState['kind'][],
): void {
  useHoverTooltipStore.getState().clearKinds(kinds);
}

export const MapHoverTooltip = memo(function MapHoverTooltip() {
  const tooltip = useHoverTooltipStore((s) => s.tooltip);
  const activeModule = useCommandStore((s) => s.activeModule);
  const rightDrawerOpen = useCommandStore((s) => s.rightDrawerOpen);

  if (!tooltip) return null;

  const activeModMeta = MODULE_CONFIGS[activeModule];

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
      {/* District Tooltip */}
      {tooltip.kind === 'district' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm">
              {tooltip.district.name}
            </span>
            <div className="flex items-center gap-1">
              {tooltip.district.is_pilot && (
                <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300 border border-cyan-400/30">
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
            <span
              className="font-mono text-sm font-bold"
              style={{ color: activeModMeta.colorHex }}
            >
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
      )}

      {/* Live EMSC Seismic Event Tooltip */}
      {tooltip.kind === 'seismic-event' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-rose-100 text-sm leading-tight">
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
      )}

      {/* Neighborhood Tooltip */}
      {tooltip.kind === 'neighborhood' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-cyan-200 text-sm">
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
      )}

      {/* Water Dam 3D Column Tooltip */}
      {tooltip.kind === 'dam' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm">
              {tooltip.dam.name.toLowerCase().includes('baraj')
                ? tooltip.dam.name
                : `${tooltip.dam.name} Barajı`}
            </span>
            <span
              className="rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold"
              style={{
                color: getDamFillColorHex(tooltip.dam.fill_pct),
                borderColor: `${getDamFillColorHex(tooltip.dam.fill_pct)}55`,
                backgroundColor: `${getDamFillColorHex(tooltip.dam.fill_pct)}1a`,
              }}
            >
              %{tooltip.dam.fill_pct.toFixed(1)}
            </span>
          </div>
          <div className="mt-2 space-y-1 border-t border-cyan-500/15 pt-1.5 text-[11px]">
            <div className="flex justify-between text-slate-400">
              <span>Mevcut / Kapasite</span>
              <span className="font-mono text-slate-100">
                {tooltip.dam.current_mcm.toFixed(1)} / {tooltip.dam.capacity_mcm.toFixed(1)} hm³
              </span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Günlük Su Arzı</span>
              <span className="font-mono text-cyan-300">
                {formatCompact(tooltip.dam.daily_supply_m3)} m³
              </span>
            </div>
          </div>
          <div className="mt-2 text-[10px] text-cyan-300/80">
            3B silindirde incelemek için tıklayın →
          </div>
        </div>
      )}

      {/* Water Valve / Node Tooltip */}
      {tooltip.kind === 'valve' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm leading-tight">
              {tooltip.node.name}
            </span>
            <span
              className={cn(
                'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                NODE_STATUS_META[tooltip.node.status]?.badgeClass,
              )}
            >
              {NODE_STATUS_META[tooltip.node.status]?.label ?? tooltip.node.status}
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            {NODE_TYPE_LABELS_TR[tooltip.node.node_type]} •{' '}
            {DISTRICT_LABELS_TR[tooltip.node.district_slug] ?? tooltip.node.district_slug}
            {tooltip.node.neighborhood ? ` / ${tooltip.node.neighborhood}` : ''}
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2 border-t border-cyan-500/15 pt-1.5 text-[11px]">
            <div>
              <div className="text-[10px] text-slate-400">Açıklık</div>
              <div className="font-mono font-bold text-cyan-300">
                %{Math.round(tooltip.node.open_ratio * 100)}
              </div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">Basınç</div>
              <div className="font-mono font-bold text-slate-100">
                {tooltip.node.pressure_bar.toFixed(2)} bar
              </div>
            </div>
          </div>
          <div className="mt-2 text-[10px] font-medium text-cyan-300">
            {isControllableValve(tooltip.node)
              ? 'Kontrol için tıklayın →'
              : 'Detay için tıklayın →'}
          </div>
        </div>
      )}

      {/* Water Pipe / Edge Tooltip */}
      {tooltip.kind === 'pipe' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm leading-tight">
              {tooltip.edge.street_name || tooltip.edge.name}
            </span>
            <span
              className={cn(
                'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                EDGE_STATUS_META[tooltip.edge.status]?.badgeClass,
              )}
            >
              {EDGE_STATUS_META[tooltip.edge.status]?.label ?? tooltip.edge.status}
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            {EDGE_TYPE_LABELS_TR[tooltip.edge.edge_type]} • Ø{tooltip.edge.diameter_mm} mm
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2 border-t border-cyan-500/15 pt-1.5 text-[11px]">
            <div>
              <div className="text-[10px] text-slate-400">Anlık Debi</div>
              <div className="font-mono font-bold text-cyan-300">
                {tooltip.edge.flow_ls.toFixed(1)} L/s
              </div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">Basınç</div>
              <div className="font-mono font-bold text-amber-300">
                {tooltip.edge.pressure_bar.toFixed(2)} bar
              </div>
            </div>
          </div>
          <div className="mt-2 text-[10px] font-medium text-cyan-300">
            Boru patlağı / detay için tıklayın →
          </div>
        </div>
      )}

      {/* Affected Critical Facility Tooltip */}
      {tooltip.kind === 'facility' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-red-100 text-sm leading-tight">
              {tooltip.facility.name}
            </span>
            <span
              className={cn(
                'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-bold',
                tooltip.facility.impact_level === 'no_water'
                  ? 'border-red-400/55 bg-red-500/25 text-red-200'
                  : 'border-amber-400/55 bg-amber-500/20 text-amber-200',
              )}
            >
              {getFacilityLabelTr(tooltip.facility.facility_type, tooltip.facility.domain)}
            </span>
          </div>
          <div className="mt-1.5 text-[11px] text-slate-300">
            {DISTRICT_LABELS_TR[tooltip.facility.district_slug] ??
              tooltip.facility.district_slug}{' '}
            • {tooltip.facility.neighborhood}
          </div>
          <div className="mt-1.5 text-[10px] font-semibold text-red-300">
            {tooltip.facility.impact_level === 'no_water'
              ? 'KRİTİK: Tesiste su kesintisi!'
              : 'UYARI: Tesiste düşük su basıncı'}
          </div>
        </div>
      )}

      {/* Traffic Road Tooltip */}
      {tooltip.kind === 'traffic-road' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm leading-tight">
              {tooltip.edge.road_name || tooltip.edge.name}
            </span>
            <span
              className={cn(
                'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                TRAFFIC_STATUS_META[tooltip.edge.status]?.badgeClass,
              )}
            >
              {TRAFFIC_STATUS_META[tooltip.edge.status]?.label ?? tooltip.edge.status}
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            {ROAD_CLASS_LABELS_TR[tooltip.edge.road_class]} ({tooltip.edge.lanes} şerit) •{' '}
            {TRAFFIC_DISTRICT_LABELS_TR[tooltip.edge.district_slug] ??
              tooltip.edge.district_slug}
            {tooltip.edge.neighborhood ? ` / ${tooltip.edge.neighborhood}` : ''}
          </div>
          <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-amber-500/15 pt-1.5 text-[11px]">
            <div>
              <div className="text-[9px] text-slate-400">Hız</div>
              <div
                className="font-mono font-bold tabular-nums"
                style={{
                  color: TRAFFIC_STATUS_META[tooltip.edge.status]?.hex ?? '#f59e0b',
                }}
              >
                {tooltip.edge.current_speed_kmh.toFixed(0)} km/s
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">v/C</div>
              <div className="font-mono font-bold text-slate-100 tabular-nums">
                %{Math.round(tooltip.edge.vc_ratio * 100)}
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Gecikme</div>
              <div className="font-mono font-bold text-amber-300 tabular-nums">
                +{tooltip.edge.delay_min.toFixed(1)} dk
              </div>
            </div>
          </div>
          {tooltip.edge.diverted_added_vph > 0 && (
            <div className="mt-1.5 rounded bg-sky-500/15 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
              Yönlendirilen Ek Yük: +{formatNumber(tooltip.edge.diverted_added_vph)} araç/saat
            </div>
          )}
          <div className="mt-2 text-[10px] font-medium text-amber-300">
            Yol çalışması / kapatma için tıklayın →
          </div>
        </div>
      )}

      {/* Istanbul Transit / Rail Line Tooltip */}
      {tooltip.kind === 'transit-line' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 min-w-0">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: tooltip.line.color }}
              />
              <span className="truncate font-semibold text-slate-50 text-sm">
                {tooltip.line.code} {tooltip.line.name}
              </span>
            </div>
            <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-sky-300">
              {TRANSIT_MODE_LABELS_TR[tooltip.line.mode] ?? tooltip.line.mode}
            </span>
          </div>
          <div className="mt-1.5 flex items-center justify-between border-t border-cyan-500/15 pt-1.5 text-[11px]">
            <span className="text-slate-400">Günlük Yolcu</span>
            <span className="font-mono font-bold text-sky-300 tabular-nums">
              {formatNumber(tooltip.line.daily_riders)} yolcu/gün
            </span>
          </div>
        </div>
      )}

      {/* Active Traffic Incident Beacon Tooltip */}
      {tooltip.kind === 'traffic-incident' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-rose-100 text-sm leading-tight">
              {tooltip.incident.road_name}
            </span>
            <span className="shrink-0 rounded border border-rose-400/55 bg-rose-500/25 px-1.5 py-0.5 text-[10px] font-bold text-rose-100">
              {INCIDENT_LABELS_TR[tooltip.incident.incident_type]}
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-300">
            {TRAFFIC_DISTRICT_LABELS_TR[tooltip.incident.district_slug] ??
              tooltip.incident.district_slug}{' '}
            • {tooltip.incident.neighborhood}
          </div>
          <div className="mt-1.5 flex items-center justify-between border-t border-rose-500/20 pt-1.5 text-[11px]">
            <span className="text-slate-400">Yönlendirilen Trafik</span>
            <span className="font-mono font-bold text-sky-300 tabular-nums">
              {formatNumber(tooltip.incident.displaced_vph)} araç/saat
            </span>
          </div>
          <div className="mt-1.5 text-[10px] font-medium text-rose-300">
            Kontrol panelini açmak için tıklayın →
          </div>
        </div>
      )}

      {/* Gridlocked Street Beacon Tooltip */}
      {tooltip.kind === 'traffic-gridlock' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-red-100 text-sm leading-tight">
              {tooltip.street.road_name}
            </span>
            <span className="shrink-0 rounded border border-red-400/55 bg-red-500/25 px-1.5 py-0.5 text-[10px] font-bold text-red-100">
              KİLİTLENDİ
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-300">
            {TRAFFIC_DISTRICT_LABELS_TR[tooltip.street.district_slug] ??
              tooltip.street.district_slug}{' '}
            • {tooltip.street.neighborhood}
          </div>
          <div className="mt-1.5 grid grid-cols-2 gap-2 border-t border-red-500/20 pt-1.5 text-[11px]">
            <div>
              <div className="text-[9px] text-slate-400">Doygunluk / Hız</div>
              <div className="font-mono font-bold text-red-300 tabular-nums">
                %{Math.round(tooltip.street.vc_ratio * 100)} •{' '}
                {tooltip.street.current_speed_kmh.toFixed(0)} km/s
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Ek Yönlendirme</div>
              <div className="font-mono font-bold text-sky-300 tabular-nums">
                +{formatNumber(tooltip.street.diverted_added_vph)} a/s
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Energy Substation / Transformer Tower Tooltip */}
      {tooltip.kind === 'energy-node' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm leading-tight">
              {tooltip.node.name}
            </span>
            <span
              className={cn(
                'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                ENERGY_NODE_STATUS_META[tooltip.node.status]?.badgeClass,
              )}
            >
              {ENERGY_NODE_STATUS_META[tooltip.node.status]?.label ?? tooltip.node.status}
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            {tooltip.node.voltage_kv} kV •{' '}
            {ENERGY_NODE_TYPE_LABELS_TR[tooltip.node.node_type] ?? tooltip.node.node_type} •{' '}
            {ENERGY_DISTRICT_LABELS_TR[tooltip.node.district_slug] ??
              tooltip.node.district_slug}
          </div>
          <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-purple-500/20 pt-1.5 text-[11px]">
            <div>
              <div className="text-[9px] text-slate-400">Yük</div>
              <div className="font-mono font-bold text-purple-200 tabular-nums">
                {tooltip.node.current_load_mw.toFixed(1)} MW
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Kullanım</div>
              <div
                className="font-mono font-bold tabular-nums"
                style={{
                  color: ENERGY_NODE_STATUS_META[tooltip.node.status]?.hex ?? '#a855f7',
                }}
              >
                %{Math.round(tooltip.node.utilization_pct)}
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Abone</div>
              <div className="font-mono font-bold text-slate-100 tabular-nums">
                {formatCompact(tooltip.node.served_customers)}
              </div>
            </div>
          </div>
          <div className="mt-2 text-[10px] font-medium text-purple-300">
            Trafo arıza / enerji kontrolü için tıklayın →
          </div>
        </div>
      )}

      {/* Energy Feeder / Power Line Tooltip */}
      {tooltip.kind === 'energy-edge' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm leading-tight">
              {tooltip.edge.name}
            </span>
            <span
              className={cn(
                'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                ENERGY_EDGE_STATUS_META[tooltip.edge.status]?.badgeClass,
              )}
            >
              {ENERGY_EDGE_STATUS_META[tooltip.edge.status]?.label ?? tooltip.edge.status}
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            {ENERGY_EDGE_TYPE_LABELS_TR[tooltip.edge.edge_type]} • {tooltip.edge.voltage_kv} kV
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2 border-t border-purple-500/20 pt-1.5 text-[11px]">
            <div>
              <div className="text-[9px] text-slate-400">Anlık Akım</div>
              <div className="font-mono font-bold text-purple-200 tabular-nums">
                {tooltip.edge.current_load_mw.toFixed(1)} MW
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Kapasite</div>
              <div className="font-mono font-bold text-slate-200 tabular-nums">
                {tooltip.edge.capacity_mw.toFixed(0)} MW
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Energy Backup Load Transfer Arc Tooltip */}
      {tooltip.kind === 'energy-transfer' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-cyan-100 text-sm leading-tight">
              Yedek Fider Yük Aktarımı
            </span>
            <span className="shrink-0 rounded border border-cyan-400/55 bg-cyan-500/20 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200">
              +{tooltip.transfer.transferred_mw.toFixed(1)} MW
            </span>
          </div>
          <div className="mt-1.5 text-[11px] text-slate-200">
            {tooltip.transfer.from_name} →{' '}
            <strong className="text-cyan-200">{tooltip.transfer.to_name}</strong>
          </div>
          <div className="mt-1.5 flex items-center justify-between border-t border-cyan-500/20 pt-1.5 text-[11px]">
            <span className="text-slate-400">Yedek Trafo Kullanımı</span>
            <span className="font-mono font-bold text-amber-300 tabular-nums">
              %{Math.round(tooltip.transfer.backup_utilization_pct)}
            </span>
          </div>
        </div>
      )}

      {/* Energy Affected Critical Facility Tooltip */}
      {tooltip.kind === 'energy-facility' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm leading-tight">
              {tooltip.facility.name}
            </span>
            {tooltip.facility.generator_active ? (
              <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-emerald-200">
                JENERATÖR
              </span>
            ) : (
              <span
                className={cn(
                  'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-bold',
                  ENERGY_IMPACT_META[tooltip.facility.impact_level]?.badgeClass,
                )}
              >
                {getEnergyFacilityLabelTr(
                  tooltip.facility.facility_type,
                  tooltip.facility.domain,
                )}
              </span>
            )}
          </div>
          <div className="mt-1 text-[11px] text-slate-300">
            {ENERGY_DISTRICT_LABELS_TR[tooltip.facility.district_slug] ??
              tooltip.facility.district_slug}{' '}
            • {tooltip.facility.neighborhood}
          </div>
          <div
            className={cn(
              'mt-1.5 text-[10px] font-semibold',
              tooltip.facility.generator_active ? 'text-emerald-300' : 'text-red-300',
            )}
          >
            {tooltip.facility.generator_active
              ? 'Şebeke kesik — Hastane acil jeneratörü devrede'
              : tooltip.facility.impact_level === 'backup_powered'
                ? 'Yedek fider üzerinden besleniyor'
                : 'KRİTİK: Tesiste şebeke enerjisi kesildi!'}
          </div>
        </div>
      )}

      {/* Health Hospital / Facility Tooltip */}
      {tooltip.kind === 'health-facility' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm leading-tight">
              {tooltip.facility.name}
            </span>
            <span
              className={cn(
                'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                HOSPITAL_STATUS_META[tooltip.facility.status]?.badgeClass,
              )}
            >
              {HOSPITAL_STATUS_META[tooltip.facility.status]?.shortTag ??
                tooltip.facility.status}
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            {getFacilityTypeLabelTr(tooltip.facility.facility_type)} •{' '}
            {getTraumaLevelBadge(tooltip.facility.trauma_level)} •{' '}
            {getHealthDistrictLabelTr(tooltip.facility.district_slug)}
          </div>
          <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-emerald-500/20 pt-1.5 text-[11px]">
            <div>
              <div className="text-[9px] text-slate-400">Acil Doluluk</div>
              <div
                className="font-mono font-bold tabular-nums"
                style={{
                  color: HOSPITAL_STATUS_META[tooltip.facility.status]?.hex ?? '#10b981',
                }}
              >
                %{safeFixed(tooltip.facility.er_occupancy_pct, 0)}
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Boş Acil</div>
              <div className="font-mono font-bold text-emerald-300 tabular-nums">
                {formatNumber(safeNum(tooltip.facility.er_free_beds, 0))}
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Yoğun Bakım</div>
              <div className="font-mono font-bold text-cyan-300 tabular-nums">
                %{safeFixed(tooltip.facility.icu_occupancy_pct, 0)}
              </div>
            </div>
          </div>
          <div className="mt-2 text-[10px] font-medium text-emerald-300">
            Acil yoğunluk / sevk kontrolü için tıklayın →
          </div>
        </div>
      )}

      {/* Health 112 Isochrone Origin Tooltip */}
      {tooltip.kind === 'health-isochrone-origin' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-emerald-100 text-sm leading-tight">
              {tooltip.isochrone.origin_name || '112 Olay Noktası'}
            </span>
            <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-200">
              112 OLAY
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            {getHealthDistrictLabelTr(tooltip.isochrone.district_slug)} • Trafik Yoğunluğu %
            {Math.round(safeNum(tooltip.isochrone.traffic_congestion_pct, 0))}
          </div>
          <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-emerald-500/20 pt-1.5 text-[10px]">
            {(tooltip.isochrone.bands ?? []).map((b) => (
              <div key={b.minutes}>
                <div className="font-mono font-bold text-cyan-300">{b.minutes} dk</div>
                <div className="text-slate-200">
                  {formatNumber(safeNum(b.reachable_hospitals_count, 0))} hast.
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Health Ambulance Dispatch Arc Tooltip */}
      {tooltip.kind === 'health-dispatch-arc' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-cyan-100 text-sm leading-tight">
              112 Ambulans Rotası #{tooltip.dispatch.priority_rank}
            </span>
            <span className="shrink-0 rounded border border-cyan-400/55 bg-cyan-500/20 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200 tabular-nums">
              {safeFixed(tooltip.dispatch.eta_min, 1)} dk
            </span>
          </div>
          <div className="mt-1.5 text-[11px] text-slate-200">
            {tooltip.dispatch.origin_name} →{' '}
            <strong className="text-emerald-200">{tooltip.dispatch.hospital_name}</strong>
          </div>
          <div className="mt-1.5 flex items-center justify-between border-t border-cyan-500/20 pt-1.5 text-[11px]">
            <span className="text-slate-400">
              Mesafe: {safeFixed(tooltip.dispatch.distance_km, 1)} km
            </span>
            <span className="font-mono font-bold text-emerald-300 tabular-nums">
              {formatNumber(safeNum(tooltip.dispatch.er_free_beds, 0))} boş yatak
            </span>
          </div>
        </div>
      )}

      {/* Health Patient Diversion Arc Tooltip */}
      {tooltip.kind === 'health-diversion-arc' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-red-100 text-sm leading-tight">
              Otomatik Hasta Sevki
            </span>
            <span className="shrink-0 rounded border border-red-400/55 bg-red-500/22 px-1.5 py-0.5 font-mono text-[10px] font-bold text-red-200 tabular-nums">
              {formatNumber(safeNum(tooltip.diversion.diverted_patients, 0))} hasta
            </span>
          </div>
          <div className="mt-1.5 text-[11px] text-slate-200">
            {tooltip.diversion.from_name} →{' '}
            <strong className="text-emerald-200">{tooltip.diversion.to_name}</strong>
          </div>
          <div className="mt-1.5 flex items-center justify-between border-t border-red-500/20 pt-1.5 text-[11px]">
            <span className="text-slate-400">Tahmini Transfer</span>
            <span className="font-mono font-bold text-emerald-300 tabular-nums">
              {safeFixed(tooltip.diversion.eta_min, 1)} dk
            </span>
          </div>
        </div>
      )}

      {/* Education Facility Tooltip */}
      {tooltip.kind === 'education-facility' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm leading-tight">
              {tooltip.facility.name}
            </span>
            {tooltip.facility.is_planned ? (
              <span className="shrink-0 rounded border border-emerald-400/60 bg-emerald-500/24 px-1.5 py-0.5 text-[10px] font-bold text-emerald-100">
                YENİ TESİS
              </span>
            ) : (
              <span
                className={cn(
                  'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                  EDUCATION_STATUS_META[tooltip.facility.status]?.badgeClass,
                )}
              >
                {EDUCATION_STATUS_META[tooltip.facility.status]?.shortTag ??
                  tooltip.facility.status}
              </span>
            )}
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            {getEducationTypeLabelTr(tooltip.facility.facility_type)} •{' '}
            {getEducationDistrictLabelTr(tooltip.facility.district_slug)}
            {tooltip.facility.neighborhood ? ` / ${tooltip.facility.neighborhood}` : ''}
          </div>
          <div className="mt-2 grid grid-cols-3 gap-1.5 border-t border-indigo-500/20 pt-1.5 text-[11px]">
            <div>
              <div className="text-[9px] text-slate-400">Doluluk</div>
              <div
                className="font-mono font-bold tabular-nums"
                style={{ color: getFacilityColorMeta(tooltip.facility).hex }}
              >
                %{safeFixed(tooltip.facility.occupancy_pct, 0)}
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Derslik</div>
              <div className="font-mono font-bold text-indigo-200 tabular-nums">
                {safeFixed(tooltip.facility.students_per_classroom, 1)}
              </div>
            </div>
            <div>
              <div className="text-[9px] text-slate-400">Servis</div>
              <div className="font-mono font-bold text-amber-300 tabular-nums">
                {formatNumber(safeNum(tooltip.facility.shuttle_buses, 0))}
              </div>
            </div>
          </div>
          {tooltip.placed ? (
            <div className="mt-1.5 rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-200">
              Kapsam: {formatCompact(safeNum(tooltip.placed.covered_population, 0))} nüfus •{' '}
              -{safeFixed(tooltip.placed.avg_class_size_drop, 1)} öğr/snf
            </div>
          ) : safeNum(tooltip.facility.relieved_students, 0) > 0 ? (
            <div className="mt-1.5 rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-200">
              Rahatlatılan: -{formatNumber(safeNum(tooltip.facility.relieved_students, 0))} öğrenci
            </div>
          ) : null}
          <div className="mt-2 text-[10px] font-medium text-indigo-300">
            Kurum detayları için tıklayın →
          </div>
        </div>
      )}

      {/* Education Overcrowding Relief Arc Tooltip */}
      {tooltip.kind === 'education-relief-arc' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-emerald-100 text-sm leading-tight">
              Yoğunluk Rahatlama Aktarımı
            </span>
            <span className="shrink-0 rounded border border-emerald-400/55 bg-emerald-500/22 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-200 tabular-nums">
              -{formatNumber(safeNum(tooltip.arc.relieved_students, 0))} öğr
            </span>
          </div>
          <div className="mt-1.5 text-[11px] text-slate-200">
            <span className="text-rose-200">{tooltip.arc.from_name}</span> →{' '}
            <strong className="text-emerald-200">{tooltip.arc.to_name}</strong>
          </div>
          {typeof tooltip.arc.old_class_size === 'number' &&
            typeof tooltip.arc.new_class_size === 'number' && (
              <div className="mt-1.5 flex items-center justify-between border-t border-emerald-500/20 pt-1.5 text-[11px]">
                <span className="text-slate-400">Derslik Mevcudu</span>
                <span className="font-mono font-bold text-indigo-200 tabular-nums">
                  {safeFixed(tooltip.arc.old_class_size, 1)} →{' '}
                  {safeFixed(tooltip.arc.new_class_size, 1)} öğr/snf
                </span>
              </div>
            )}
        </div>
      )}

      {/* Education School Rush-Hour Shuttle Zone Tooltip */}
      {tooltip.kind === 'education-shuttle-zone' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-amber-100 text-sm leading-tight">
              {tooltip.zone.name}
            </span>
            <span className="shrink-0 rounded border border-amber-400/60 bg-amber-500/24 px-1.5 py-0.5 font-mono text-[10px] font-bold text-amber-100 tabular-nums">
              +{safeFixed(tooltip.zone.congestion_added_pct, 1)}%
            </span>
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            Okul Servis Trafiği Zonu •{' '}
            {getEducationDistrictLabelTr(tooltip.zone.district_slug)}
            {tooltip.zone.neighborhood ? ` / ${tooltip.zone.neighborhood}` : ''}
          </div>
          <div className="mt-1.5 flex items-center justify-between border-t border-amber-500/20 pt-1.5 text-[11px]">
            <span className="text-slate-400">Aktif Servis Aracı</span>
            <span className="font-mono font-bold text-amber-300 tabular-nums">
              {formatNumber(safeNum(tooltip.zone.shuttle_buses, 0))} servis (
              {Math.round(safeNum(tooltip.zone.radius_m, 0))}m)
            </span>
          </div>
        </div>
      )}

      {/* Crisis Hotspot Tooltip */}
      {tooltip.kind === 'crisis-hotspot' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-50 text-sm leading-tight">
              {tooltip.hotspot.label}
            </span>
            <span
              className={cn(
                'shrink-0 rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold',
                getSeverityBadgeMeta(tooltip.hotspot.severity).badgeClass,
              )}
            >
              {getSeverityBadgeMeta(tooltip.hotspot.severity).label}
            </span>
          </div>
          <div className="mt-1 flex items-center gap-1.5 text-[10px]">
            <span
              className={cn(
                'rounded border px-1.5 py-0.5 font-semibold',
                getCrisisDomainMeta(tooltip.hotspot.domain).badgeClass,
              )}
            >
              {getCrisisDomainMeta(tooltip.hotspot.domain).tag}{' '}
              {getCrisisDomainMeta(tooltip.hotspot.domain).label}
            </span>
            <span className="font-mono text-slate-400">
              Ø{Math.round(safeNum(tooltip.hotspot.radius_m, 0))}m
            </span>
          </div>
          <p className="mt-1.5 border-t border-rose-500/20 pt-1.5 text-[11px] leading-snug text-slate-300">
            {tooltip.hotspot.detail}
          </p>
          <div className="mt-1.5 text-[10px] font-medium text-rose-300">
            Odaklanmak için tıklayın →
          </div>
        </div>
      )}

      {/* Crisis Cascade Arc Tooltip */}
      {tooltip.kind === 'crisis-cascade-arc' && (
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-rose-100 text-sm leading-tight">
              Zincirleme Etki Adımı #{tooltip.link.step_order}
            </span>
            <span className="shrink-0 rounded border border-cyan-400/50 bg-cyan-500/18 px-1.5 py-0.5 font-mono text-[10px] font-bold text-cyan-200">
              T+{safeNum(tooltip.link.time_offset_min, 0)} dk
            </span>
          </div>
          <div className="mt-1.5 flex items-center gap-1.5 text-[10.5px]">
            <span
              className="font-semibold"
              style={{ color: getCrisisDomainMeta(tooltip.link.from_domain).hex }}
            >
              {tooltip.link.from_label}
            </span>
            <span className="text-slate-400">→</span>
            <span
              className="font-semibold"
              style={{ color: getCrisisDomainMeta(tooltip.link.to_domain).hex }}
            >
              {tooltip.link.to_label}
            </span>
          </div>
          <p className="mt-1.5 border-t border-rose-500/20 pt-1.5 text-[11px] leading-snug text-slate-300">
            {tooltip.link.description}
          </p>
        </div>
      )}
    </div>,
    document.body,
  );
});
