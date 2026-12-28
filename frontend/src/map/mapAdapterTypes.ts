import type { ReactNode } from 'react';
import type maplibregl from 'maplibre-gl';
import type { Layer } from '@deck.gl/core';
import { DEFAULT_LOOP_LENGTH } from './deckPrimitives';

export interface ModuleLayerState {
  compose: (baseLayers: Layer[], animTime: number, pulse: number) => Layer[];
  shouldAnimate: boolean;
  loopLength: number;
  speedRate: number;
  isCrosshairActive: boolean;
  onMapClick?: (lng: number, lat: number) => void;
  banner?: ReactNode;
  version: number;
}

export const IDLE_MODULE_LAYER_STATE: ModuleLayerState = {
  compose: (baseLayers) => baseLayers,
  shouldAnimate: false,
  loopLength: DEFAULT_LOOP_LENGTH,
  speedRate: 32,
  isCrosshairActive: false,
  banner: null,
  version: 0,
};

export interface ModuleMapBridgeProps {
  map: maplibregl.Map | null;
  mapReady: boolean;
  setMapCursor: (pointer: boolean) => void;
  onLayerStateChange: (state: ModuleLayerState) => void;
}
