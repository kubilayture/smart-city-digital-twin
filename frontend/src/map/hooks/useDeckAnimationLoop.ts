import { useEffect, type RefObject } from 'react';
import type { MapboxOverlay } from '@deck.gl/mapbox';
import type { Layer } from '@deck.gl/core';
import { countRenderedEntities } from '../mapGeometry';
import type { ModuleLayerState } from '../mapAdapterTypes';
import { recordPerfFrame, updatePerfMeta } from '../../lib/usePerfTelemetry';
import type { ViewportLod } from '../../lib/viewportLod';

interface UseDeckAnimationLoopParams {
  overlayRef: RefObject<MapboxOverlay | null>;
  mapReady: boolean;
  baseLayers: Layer[];
  nativeLayersCount: number;
  nativeEntitiesCount: number;
  moduleState: ModuleLayerState;
  viewportLod: ViewportLod;
  viewportZoom: number;
}

/**
 * Visibility-aware 60 FPS GPU animation loop with perf telemetry recording.
 * Zero React re-renders per frame; pauses cleanly when document is hidden.
 */
export function useDeckAnimationLoop({
  overlayRef,
  mapReady,
  baseLayers,
  nativeLayersCount,
  nativeEntitiesCount,
  moduleState,
  viewportLod,
  viewportZoom,
}: UseDeckAnimationLoopParams): void {
  useEffect(() => {
    const overlay = overlayRef.current;
    if (!overlay || !mapReady) return;

    const { compose, shouldAnimate, loopLength, speedRate } = moduleState;

    if (!shouldAnimate) {
      const staticLayers = compose(baseLayers, 0, 0.5);
      overlay.setProps({ layers: staticLayers });
      updatePerfMeta({
        lod: viewportLod,
        zoom: viewportZoom,
        activeDeckLayers: staticLayers.length + nativeLayersCount,
        renderedEntities: countRenderedEntities(staticLayers) + nativeEntitiesCount,
      });
      return;
    }

    let rafId = 0;
    let startTs: number | null = null;
    let prevTs: number | null = null;
    let metaTickCounter = 0;

    const tick = (now: number) => {
      rafId = 0;
      if (document.hidden) {
        prevTs = null;
        return;
      }

      if (startTs === null) startTs = now;
      if (prevTs !== null) {
        recordPerfFrame(now - prevTs);
      }
      prevTs = now;

      const elapsedSec = (now - startTs) / 1000;
      const animTime = (elapsedSec * speedRate) % loopLength;
      const pulse = 0.5 + 0.5 * Math.sin(elapsedSec * 3.8);

      const layers = compose(baseLayers, animTime, pulse);
      overlayRef.current?.setProps({ layers });

      metaTickCounter += 1;
      if (metaTickCounter % 30 === 1) {
        updatePerfMeta({
          lod: viewportLod,
          zoom: viewportZoom,
          activeDeckLayers: layers.length + nativeLayersCount,
          renderedEntities: countRenderedEntities(layers) + nativeEntitiesCount,
        });
      }

      rafId = window.requestAnimationFrame(tick);
    };

    const startLoop = () => {
      if (!document.hidden && rafId === 0) {
        prevTs = null;
        rafId = window.requestAnimationFrame(tick);
      }
    };

    const handleVisibilityChange = () => {
      if (document.hidden) {
        if (rafId !== 0) {
          window.cancelAnimationFrame(rafId);
          rafId = 0;
        }
        prevTs = null;
      } else {
        startLoop();
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);
    startLoop();

    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      if (rafId !== 0) {
        window.cancelAnimationFrame(rafId);
      }
    };
  }, [
    overlayRef,
    mapReady,
    baseLayers,
    nativeLayersCount,
    nativeEntitiesCount,
    moduleState,
    viewportLod,
    viewportZoom,
  ]);
}
