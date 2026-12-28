import { ScatterplotLayer } from '@deck.gl/layers';
import type { Color, Layer } from '@deck.gl/core';
import {
  create3DColumnLayer,
  createBillboardLabelLayer,
  createPulsingBeaconLayer,
} from '../../map/deckPrimitives';
import type {
  AssemblyAreaResult,
  BudgetOptimizeResponse,
  BudgetProjectItem,
  EarthquakeDistrictImpact,
  EarthquakeStatusResponse,
  FloodBasinResult,
  FloodStatusResponse,
} from './hazardTypes';

function hexToRgba(hex: string, alpha: number): Color {
  const clean = hex.replace('#', '');
  const n = Number.parseInt(clean, 16);
  if (Number.isNaN(n)) return [239, 68, 68, alpha];
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255, alpha];
}

export function buildEarthquakeLayers(
  eq: EarthquakeStatusResponse | undefined,
  pulse: number,
  visible: boolean,
): Layer[] {
  if (!visible || !eq) return [];
  const layers: Layer[] = [];

  // AFAD assembly area 3D cylinders (always visible on Earthquake tab)
  if (eq.assembly_areas.length > 0) {
    layers.push(
      create3DColumnLayer<AssemblyAreaResult>({
        id: 'eq-assembly-columns',
        data: eq.assembly_areas,
        radius: 260,
        diskResolution: 12,
        getPosition: (a) => [a.lng, a.lat],
        getElevation: (a) => Math.max(90, Math.min(950, a.occupancy_pct * 7.5 + 90)),
        getFillColor: (a) =>
          a.status === 'overloaded'
            ? [239, 68, 68, 220]
            : a.status === 'busy'
              ? [245, 158, 11, 210]
              : [16, 185, 129, 195],
        getLineColor: (a) =>
          a.status === 'overloaded' ? [254, 202, 202, 255] : [167, 243, 208, 230],
        updateTriggers: {
          getElevation: [eq.event?.simulated_at],
          getFillColor: [eq.event?.simulated_at],
        },
      }),
    );
  }

  if (!eq.active || !eq.event) return layers;

  // Seismic wave rings expanding from epicenter
  layers.push(
    createPulsingBeaconLayer({
      id: 'eq-epicenter-waves',
      data: eq.wave_rings,
      pulse,
      radiusMinPixels: 18,
      radiusMaxPixels: 240,
      radiusScaleRange: [0.55, 0.72],
      opacityRange: [0.16, 0.54],
      getPosition: () => [eq.event!.lng, eq.event!.lat, 12],
      getRadius: (r) => r.radius_m,
      getFillColor: (r) => [r.color[0], r.color[1], r.color[2], 32],
      getLineColor: (r) => [r.color[0], r.color[1], r.color[2], 220],
    }),
  );

  // District MMI shaking intensity markers
  const shaken = eq.district_impacts.filter((d) => d.mmi >= 5.0);
  if (shaken.length > 0) {
    layers.push(
      new ScatterplotLayer<EarthquakeDistrictImpact>({
        id: 'eq-mmi-discs',
        data: shaken,
        pickable: false,
        stroked: true,
        filled: true,
        radiusUnits: 'meters',
        radiusMinPixels: 8,
        radiusMaxPixels: 42,
        getPosition: (d) => [d.lng, d.lat, 8],
        getRadius: (d) => 600 + d.mmi * 140,
        getFillColor: (d) => hexToRgba(d.hex, 75),
        getLineColor: (d) => hexToRgba(d.hex, 210),
        lineWidthMinPixels: 1.5,
      }),
      createBillboardLabelLayer<EarthquakeDistrictImpact>({
        id: 'eq-mmi-labels',
        data: shaken.slice(0, 12),
        getPosition: (d) => [d.lng, d.lat, 240],
        getText: (d) => `${d.name} · MMI ${d.mmi_roman}`,
        getColor: [254, 242, 242, 255],
        outlineColor: [127, 29, 29, 240],
        size: 11,
      }),
    );
  }

  return layers;
}

export function buildFloodLayers(
  flood: FloodStatusResponse | undefined,
  pulse: number,
  visible: boolean,
): Layer[] {
  if (!visible || !flood || flood.basins.length === 0) return [];
  const layers: Layer[] = [];

  layers.push(
    create3DColumnLayer<FloodBasinResult>({
      id: 'flood-basin-columns',
      data: flood.basins,
      radius: 340,
      diskResolution: 16,
      getPosition: (b) => [b.lng, b.lat],
      getElevation: (b) => Math.max(45, b.water_depth_m * 520),
      getFillColor: (b) => hexToRgba(b.hex, flood.active ? 205 : 105),
      getLineColor: (b) => (b.road_closed ? [254, 202, 202, 255] : [186, 230, 253, 220]),
      updateTriggers: {
        getElevation: [flood.event?.simulated_at],
        getFillColor: [flood.event?.simulated_at, flood.active],
      },
    }),
  );

  const flooded = flood.basins.filter((b) => b.road_closed || b.water_depth_m >= 0.35);
  if (flood.active && flooded.length > 0) {
    layers.push(
      createPulsingBeaconLayer<FloodBasinResult>({
        id: 'flood-closed-pulses',
        data: flooded,
        pulse,
        radiusMinPixels: 12,
        radiusMaxPixels: 68,
        getPosition: (b) => [b.lng, b.lat, 10],
        getRadius: (b) => b.radius_m,
        getFillColor: (b) => hexToRgba(b.hex, 42),
        getLineColor: (b) => hexToRgba(b.hex, 230),
      }),
      createBillboardLabelLayer<FloodBasinResult>({
        id: 'flood-basin-labels',
        data: flooded,
        getPosition: (b) => [b.lng, b.lat, Math.max(120, b.water_depth_m * 560)],
        getText: (b) => `${b.water_depth_m.toFixed(2)} m · ${b.status_label}`,
        getColor: [224, 242, 254, 255],
        outlineColor: [12, 74, 110, 245],
        size: 11,
      }),
    );
  }
  return layers;
}

export function buildOptimizerLayers(
  opt: BudgetOptimizeResponse | null,
  pulse: number,
  visible: boolean,
): Layer[] {
  if (!visible || !opt || opt.selected_projects.length === 0) return [];
  return [
    createPulsingBeaconLayer<BudgetProjectItem>({
      id: 'roi-selected-pulses',
      data: opt.selected_projects,
      pulse,
      radiusMinPixels: 14,
      radiusMaxPixels: 56,
      getPosition: (p) => [p.lng, p.lat, 12],
      getRadius: 720,
      getFillColor: [16, 185, 129, 48],
      getLineColor: [250, 204, 21, 235],
    }),
    create3DColumnLayer<BudgetProjectItem>({
      id: 'roi-selected-columns',
      data: opt.selected_projects,
      radius: 210,
      diskResolution: 8,
      getPosition: (p) => [p.lng, p.lat],
      getElevation: (p) => 220 + p.roi_score * 16,
      getFillColor: [250, 204, 21, 225],
      getLineColor: [16, 185, 129, 255],
    }),
    createBillboardLabelLayer<BudgetProjectItem>({
      id: 'roi-selected-labels',
      data: opt.selected_projects,
      getPosition: (p) => [p.lng, p.lat, 320 + p.roi_score * 16],
      getText: (p) => `ROI ${p.roi_score} · ${p.cost_m_tl}M TL`,
      getColor: [254, 249, 195, 255],
      outlineColor: [6, 78, 59, 245],
      size: 11,
    }),
  ];
}
