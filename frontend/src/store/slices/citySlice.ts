import type { StateCreator } from 'zustand';
import type { CityManifest, ModuleId, PilotSlug } from '../../types';
import { CAMERA_PRESETS } from '../../map/cameraPresets';
import type { CommandState } from '../useCommandStore';

const cityResetCallbacks = new Set<() => void>();

/**
 * Register a module store reset callback executed automatically whenever the active city switches.
 * Prevents stale selections, popovers, or crosshair pin modes from leaking across cities.
 */
export function registerCityResetCallback(cb: () => void): () => void {
  cityResetCallbacks.add(cb);
  return () => {
    cityResetCallbacks.delete(cb);
  };
}

export function runCityResetCallbacks(): void {
  cityResetCallbacks.forEach((cb) => {
    try {
      cb();
    } catch {
      // Isolate module reset errors so city switching always completes cleanly
    }
  });
}

export const DEFAULT_ISTANBUL_CITY: CityManifest = {
  slug: 'istanbul',
  name: 'İstanbul',
  plate_code: '34',
  region: 'Marmara',
  population: 15_655_924,
  districts_count: 39,
  camera: { ...CAMERA_PRESETS.istanbul },
  bbox: [27.95, 40.8, 29.95, 41.35],
  branding: {
    title: 'İSTANBUL DİJİTAL İKİZ',
    subtitle: 'Akıllı Şehir Kontrol Merkezi',
    water_agency: 'İSKİ',
  },
  pilots: [
    { slug: 'kadikoy', name: 'Kadıköy', camera: { ...CAMERA_PRESETS.kadikoy } },
    { slug: 'besiktas', name: 'Beşiktaş', camera: { ...CAMERA_PRESETS.besiktas } },
    { slug: 'fatih', name: 'Fatih', camera: { ...CAMERA_PRESETS.fatih } },
  ],
  pilot_slugs: ['kadikoy', 'besiktas', 'fatih'],
  open_data: { portal_name: 'İBB Açık Veri Portalı', portal_type: 'ckan' },
  enabled: true,
};

export function getActiveCityManifest(state: {
  activeCitySlug: string;
  cities: CityManifest[];
}): CityManifest {
  return (
    state.cities.find((c) => c.slug === state.activeCitySlug) ??
    state.cities[0] ??
    DEFAULT_ISTANBUL_CITY
  );
}

export interface CitySlice {
  activeCitySlug: string;
  cities: CityManifest[];
  activeModule: ModuleId;
  selectedDistrictSlug: string | null;
  selectedDistrictName: string | null;
  activePilotSlug: PilotSlug | null;

  setCities: (cities: CityManifest[]) => void;
  setActiveCity: (citySlug: string) => void;
  setActiveModule: (moduleId: ModuleId) => void;
  selectDistrict: (slug: string | null, name?: string | null, center?: [number, number]) => void;
}

export const createCitySlice: StateCreator<CommandState, [], [], CitySlice> = (set) => ({
  activeCitySlug: 'istanbul',
  cities: [DEFAULT_ISTANBUL_CITY],
  activeModule: 'overview',
  selectedDistrictSlug: null,
  selectedDistrictName: null,
  activePilotSlug: null,

  setCities: (cities) =>
    set((state) => ({
      cities: cities.length > 0 ? cities : state.cities,
    })),

  setActiveCity: (citySlug) => {
    runCityResetCallbacks();
    set((state) => {
      const targetCity =
        state.cities.find((c) => c.slug === citySlug) ?? DEFAULT_ISTANBUL_CITY;
      return {
        activeCitySlug: targetCity.slug,
        selectedDistrictSlug: null,
        selectedDistrictName: null,
        activePilotSlug: null,
        viewportLod: 0,
        viewportZoom: targetCity.camera.zoom,
        viewportBbox: null,
        simState: null,
        liveKpis: null,
        liveTelemetryByDomain: {},
        timeMachineFrame: null,
        cameraTarget: {
          ...targetCity.camera,
          pitch: state.is3DPitch ? targetCity.camera.pitch : 0,
          duration: 1800,
          presetId: targetCity.slug,
        },
        cameraNonce: state.cameraNonce + 1,
      };
    });
  },

  setActiveModule: (moduleId) => set({ activeModule: moduleId }),

  selectDistrict: (slug, name, center) =>
    set((state) => {
      const city = getActiveCityManifest(state);
      const pilot = slug ? city.pilots.find((p) => p.slug === slug) : undefined;
      if (pilot) {
        return {
          selectedDistrictSlug: pilot.slug,
          selectedDistrictName: name ?? pilot.name,
          activePilotSlug: pilot.slug,
          cameraTarget: { ...pilot.camera, presetId: pilot.slug },
          cameraNonce: state.cameraNonce + 1,
          is3DPitch: true,
        };
      }
      if (slug && center && Number.isFinite(center[0]) && Number.isFinite(center[1])) {
        return {
          selectedDistrictSlug: slug,
          selectedDistrictName: name ?? slug,
          activePilotSlug: null,
          is3DPitch: true,
          cameraTarget: {
            lng: center[0],
            lat: center[1],
            zoom: 14.2,
            pitch: 58,
            bearing: -10,
            duration: 1500,
            presetId: 'custom',
          },
          cameraNonce: state.cameraNonce + 1,
        };
      }
      return {
        selectedDistrictSlug: slug,
        selectedDistrictName: slug ? (name ?? slug) : null,
        activePilotSlug: null,
      };
    }),
});
