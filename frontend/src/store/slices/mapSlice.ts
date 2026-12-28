import type { StateCreator } from 'zustand';
import type { CameraTarget } from '../../types';
import { CAMERA_PRESETS } from '../../map/cameraPresets';
import { getActiveCityManifest } from './citySlice';
import type { CommandState } from '../useCommandStore';

export type MapThemeMode = 'night' | 'sunset' | 'day';

export interface MapSlice {
  cameraTarget: CameraTarget;
  cameraNonce: number;

  mapThemeMode: MapThemeMode;
  show3DBuildings: boolean;
  show3DTerrain: boolean;
  show3DColumns: boolean;
  is3DPitch: boolean;
  showMartinMvt: boolean;
  showSeismicLayer: boolean;

  viewportLod: 0 | 1 | 2;
  viewportZoom: number;
  viewportBbox: string | null;
  showPerfHud: boolean;

  flyToPreset: (presetId: string) => void;
  flyToTarget: (target: CameraTarget) => void;
  setMapThemeMode: (mode: MapThemeMode) => void;
  cycleMapThemeMode: () => void;
  toggle3DBuildings: () => void;
  toggle3DTerrain: () => void;
  toggle3DColumns: () => void;
  toggle3DPitch: () => void;
  toggleMartinMvt: () => void;
  toggleSeismicLayer: () => void;
  setViewportLodState: (lod: 0 | 1 | 2, zoom: number, bbox: string | null) => void;
  togglePerfHud: () => void;
  resetCamera: () => void;
}

export const createMapSlice: StateCreator<CommandState, [], [], MapSlice> = (set) => ({
  cameraTarget: { ...CAMERA_PRESETS.istanbul, presetId: 'istanbul' },
  cameraNonce: 0,

  mapThemeMode: 'night',
  show3DBuildings: true,
  show3DTerrain: true,
  show3DColumns: true,
  is3DPitch: true,
  showMartinMvt: false,
  showSeismicLayer: false,

  viewportLod: 0,
  viewportZoom: 10.6,
  viewportBbox: null,
  showPerfHud: false,

  flyToPreset: (presetId) =>
    set((state) => {
      const city = getActiveCityManifest(state);
      if (
        presetId === city.slug ||
        presetId === 'city' ||
        (presetId === 'istanbul' && city.slug === 'istanbul')
      ) {
        return {
          cameraTarget: {
            ...city.camera,
            pitch: state.is3DPitch ? city.camera.pitch : 0,
            presetId: city.slug,
          },
          cameraNonce: state.cameraNonce + 1,
          activePilotSlug: null,
          selectedDistrictSlug: null,
          selectedDistrictName: null,
        };
      }
      const pilot = city.pilots.find((p) => p.slug === presetId);
      if (pilot) {
        return {
          cameraTarget: {
            ...pilot.camera,
            pitch: state.is3DPitch ? pilot.camera.pitch : 0,
            presetId: pilot.slug,
          },
          cameraNonce: state.cameraNonce + 1,
          activePilotSlug: pilot.slug,
          selectedDistrictSlug: pilot.slug,
          selectedDistrictName: pilot.name,
        };
      }
      const legacy = CAMERA_PRESETS[presetId as keyof typeof CAMERA_PRESETS];
      if (legacy) {
        return {
          cameraTarget: {
            ...legacy,
            pitch: state.is3DPitch ? legacy.pitch : 0,
            presetId,
          },
          cameraNonce: state.cameraNonce + 1,
        };
      }
      return state;
    }),

  flyToTarget: (target) =>
    set((state) => {
      if (!Number.isFinite(target.lng) || !Number.isFinite(target.lat)) {
        return state;
      }
      return {
        cameraTarget: target,
        cameraNonce: state.cameraNonce + 1,
      };
    }),

  setMapThemeMode: (mapThemeMode) => set({ mapThemeMode }),
  cycleMapThemeMode: () =>
    set((s) => ({
      mapThemeMode:
        s.mapThemeMode === 'night'
          ? 'sunset'
          : s.mapThemeMode === 'sunset'
            ? 'day'
            : 'night',
    })),
  toggle3DBuildings: () => set((s) => ({ show3DBuildings: !s.show3DBuildings })),
  toggle3DTerrain: () => set((s) => ({ show3DTerrain: !s.show3DTerrain })),
  toggle3DColumns: () => set((s) => ({ show3DColumns: !s.show3DColumns })),
  toggleMartinMvt: () => set((s) => ({ showMartinMvt: !s.showMartinMvt })),
  toggleSeismicLayer: () => set((s) => ({ showSeismicLayer: !s.showSeismicLayer })),

  setViewportLodState: (lod, zoom, bbox) =>
    set((s) => {
      const nextZoom = Number.isFinite(zoom) ? Number(zoom.toFixed(2)) : s.viewportZoom;
      const nextBbox = lod === 0 ? null : bbox;
      if (
        s.viewportLod === lod &&
        s.viewportZoom === nextZoom &&
        s.viewportBbox === nextBbox
      ) {
        return s;
      }
      return {
        viewportLod: lod,
        viewportZoom: nextZoom,
        viewportBbox: nextBbox,
      };
    }),

  togglePerfHud: () => set((s) => ({ showPerfHud: !s.showPerfHud })),

  toggle3DPitch: () =>
    set((s) => {
      const next3D = !s.is3DPitch;
      return {
        is3DPitch: next3D,
        cameraTarget: {
          ...s.cameraTarget,
          pitch: next3D ? (s.activePilotSlug ? 58 : 48) : 0,
          bearing: next3D ? s.cameraTarget.bearing : 0,
          duration: 750,
        },
        cameraNonce: s.cameraNonce + 1,
      };
    }),

  resetCamera: () =>
    set((s) => {
      const city = getActiveCityManifest(s);
      return {
        selectedDistrictSlug: null,
        selectedDistrictName: null,
        activePilotSlug: null,
        is3DPitch: true,
        cameraTarget: { ...city.camera, presetId: city.slug },
        cameraNonce: s.cameraNonce + 1,
      };
    }),
});
