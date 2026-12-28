import { create } from 'zustand';
import type {
  DistrictProperties,
  LiveSeismicEvent,
  PilotNeighborhoodProperties,
} from '../types';
import type { WaterHoverTarget } from '../modules/water/types';
import type { TrafficHoverTarget } from '../modules/traffic/types';
import type { EnergyHoverTarget } from '../modules/energy/types';
import type { HealthHoverTarget } from '../modules/health/types';
import type { EducationHoverTarget } from '../modules/education/types';
import type { CrisisHoverTarget } from '../modules/crisis/types';

export type HoverTooltipState =
  | { x: number; y: number; kind: 'district'; district: DistrictProperties }
  | { x: number; y: number; kind: 'neighborhood'; neighborhood: PilotNeighborhoodProperties }
  | { x: number; y: number; kind: 'seismic-event'; event: LiveSeismicEvent }
  | ({ x: number; y: number } & WaterHoverTarget)
  | ({ x: number; y: number } & TrafficHoverTarget)
  | ({ x: number; y: number } & EnergyHoverTarget)
  | ({ x: number; y: number } & HealthHoverTarget)
  | ({ x: number; y: number } & EducationHoverTarget)
  | ({ x: number; y: number } & CrisisHoverTarget);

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
