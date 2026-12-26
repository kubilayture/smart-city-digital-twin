import { useEffect, useState } from 'react';
import type { ViewportLod } from './viewportLod';

export interface PerfTelemetrySnapshot {
  fps: number;
  frameTimeP95Ms: number;
  lod: ViewportLod;
  zoom: number;
  activeDeckLayers: number;
  renderedEntities: number;
  culledRatioPct: number;
  jsHeapMB: number | null;
}

const RING_SIZE = 60;

// Zero-allocation circular buffer for 60-frame timing window
const frameTimes = new Float64Array(RING_SIZE);
const sortedScratch = new Float64Array(RING_SIZE);
let writeIdx = 0;
let filledCount = 0;
let lastExternalFrameTs = 0;

const metaState: Omit<PerfTelemetrySnapshot, 'fps' | 'frameTimeP95Ms' | 'jsHeapMB'> = {
  lod: 0,
  zoom: 10.6,
  activeDeckLayers: 0,
  renderedEntities: 0,
  culledRatioPct: 0,
};

function readJsHeapMB(): number | null {
  const perf = performance as Performance & {
    memory?: { usedJSHeapSize?: number };
  };
  const used = perf?.memory?.usedJSHeapSize;
  if (typeof used === 'number' && Number.isFinite(used) && used > 0) {
    return Number((used / (1024 * 1024)).toFixed(1));
  }
  return null;
}

function pushFrameSample(dtMs: number): void {
  if (!Number.isFinite(dtMs) || dtMs <= 0.1 || dtMs > 2000) return;
  frameTimes[writeIdx] = dtMs;
  writeIdx = (writeIdx + 1) % RING_SIZE;
  if (filledCount < RING_SIZE) {
    filledCount += 1;
  }
}

/**
 * Record one frame delta (ms) into the zero-allocation 60-frame ring buffer.
 * Called from the Deck.gl rAF animation loop.
 */
export function recordPerfFrame(dtMs: number): void {
  lastExternalFrameTs = performance.now();
  pushFrameSample(dtMs);
}

/**
 * Update non-frame telemetry metadata (LOD, zoom, active Deck layers, entity counts, culled %).
 * Zero React re-renders: stored in module-level state and sampled only when Perf HUD is open.
 */
export function updatePerfMeta(
  partial: Partial<Omit<PerfTelemetrySnapshot, 'fps' | 'frameTimeP95Ms' | 'jsHeapMB'>>,
): void {
  if (partial.lod !== undefined) metaState.lod = partial.lod;
  if (partial.zoom !== undefined && Number.isFinite(partial.zoom)) {
    metaState.zoom = partial.zoom;
  }
  if (partial.activeDeckLayers !== undefined) {
    metaState.activeDeckLayers = partial.activeDeckLayers;
  }
  if (partial.renderedEntities !== undefined) {
    metaState.renderedEntities = partial.renderedEntities;
  }
  if (partial.culledRatioPct !== undefined && Number.isFinite(partial.culledRatioPct)) {
    metaState.culledRatioPct = partial.culledRatioPct;
  }
}

function readCurrentSnapshot(): PerfTelemetrySnapshot {
  let fps = 0;
  let frameTimeP95Ms = 0;

  if (filledCount > 0) {
    let sum = 0;
    for (let i = 0; i < filledCount; i += 1) {
      const dt = frameTimes[i];
      sortedScratch[i] = dt;
      sum += dt;
    }
    const slice = sortedScratch.subarray(0, filledCount);
    slice.sort();

    const avgDt = sum / filledCount;
    fps = avgDt > 0 ? Math.min(240, Math.round(1000 / avgDt)) : 0;
    const p95Idx = Math.min(filledCount - 1, Math.floor(filledCount * 0.95));
    frameTimeP95Ms = Number(slice[p95Idx].toFixed(1));
  }

  return {
    fps,
    frameTimeP95Ms,
    lod: metaState.lod,
    zoom: metaState.zoom,
    activeDeckLayers: metaState.activeDeckLayers,
    renderedEntities: metaState.renderedEntities,
    culledRatioPct: metaState.culledRatioPct,
    jsHeapMB: readJsHeapMB(),
  };
}

const IDLE_SNAPSHOT: PerfTelemetrySnapshot = {
  fps: 0,
  frameTimeP95Ms: 0,
  lod: 0,
  zoom: 10.6,
  activeDeckLayers: 0,
  renderedEntities: 0,
  culledRatioPct: 0,
  jsHeapMB: null,
};

/**
 * Subscribe to performance telemetry at 2 Hz (500ms interval) ONLY when `enabled === true`.
 * Causes ZERO re-renders and runs zero timers/rAF when `enabled === false`.
 */
export function usePerfTelemetrySnapshot(enabled: boolean): PerfTelemetrySnapshot {
  const [snapshot, setSnapshot] = useState<PerfTelemetrySnapshot>(() =>
    enabled ? readCurrentSnapshot() : IDLE_SNAPSHOT,
  );

  useEffect(() => {
    if (!enabled) return;

    setSnapshot(readCurrentSnapshot());

    // Lightweight passive rAF fallback only when Perf HUD is open and no active Deck rAF is ticking
    let rafId = 0;
    let prevNow: number | null = null;

    const passiveTick = (now: number) => {
      if (!document.hidden && now - lastExternalFrameTs > 140) {
        if (prevNow !== null) {
          pushFrameSample(now - prevNow);
        }
        prevNow = now;
      } else {
        prevNow = null;
      }
      rafId = window.requestAnimationFrame(passiveTick);
    };

    rafId = window.requestAnimationFrame(passiveTick);

    const intervalId = window.setInterval(() => {
      if (!document.hidden) {
        setSnapshot(readCurrentSnapshot());
      }
    }, 500);

    return () => {
      window.clearInterval(intervalId);
      window.cancelAnimationFrame(rafId);
    };
  }, [enabled]);

  return snapshot;
}
