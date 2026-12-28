import { create } from 'zustand';
import { createCitySlice, type CitySlice } from './slices/citySlice';
import { createMapSlice, type MapSlice } from './slices/mapSlice';
import { createHudSlice, type HudSlice } from './slices/hudSlice';
import { createTelemetrySlice, type TelemetrySlice } from './slices/telemetrySlice';

export type CommandState = CitySlice & MapSlice & HudSlice & TelemetrySlice;

export {
  DEFAULT_ISTANBUL_CITY,
  getActiveCityManifest,
  registerCityResetCallback,
} from './slices/citySlice';

export const useCommandStore = create<CommandState>()((...args) => ({
  ...createCitySlice(...args),
  ...createMapSlice(...args),
  ...createHudSlice(...args),
  ...createTelemetrySlice(...args),
}));
