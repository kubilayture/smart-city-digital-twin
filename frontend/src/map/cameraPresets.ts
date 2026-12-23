import type { CameraPresetId, CameraTarget } from '../types';

export interface CameraPresetConfig extends CameraTarget {
  id: CameraPresetId;
  label: string;
  isPilot: boolean;
}

export const CAMERA_PRESETS: Record<CameraPresetId, CameraPresetConfig> = {
  istanbul: {
    id: 'istanbul',
    label: 'İstanbul Geneli',
    isPilot: false,
    lng: 29.01,
    lat: 41.03,
    zoom: 10.6,
    pitch: 48,
    bearing: -12,
    duration: 1600,
  },
  kadikoy: {
    id: 'kadikoy',
    label: 'Kadıköy',
    isPilot: true,
    lng: 29.035,
    lat: 40.988,
    zoom: 14.5,
    pitch: 58,
    bearing: 25,
    duration: 1800,
  },
  besiktas: {
    id: 'besiktas',
    label: 'Beşiktaş',
    isPilot: true,
    lng: 29.007,
    lat: 41.043,
    zoom: 14.6,
    pitch: 58,
    bearing: -20,
    duration: 1800,
  },
  fatih: {
    id: 'fatih',
    label: 'Fatih',
    isPilot: true,
    lng: 28.949,
    lat: 41.015,
    zoom: 14.5,
    pitch: 56,
    bearing: 10,
    duration: 1800,
  },
};

export const CAMERA_PRESET_LIST: CameraPresetConfig[] = [
  CAMERA_PRESETS.istanbul,
  CAMERA_PRESETS.kadikoy,
  CAMERA_PRESETS.besiktas,
  CAMERA_PRESETS.fatih,
];
