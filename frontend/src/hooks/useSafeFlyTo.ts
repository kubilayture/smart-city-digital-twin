import { useCallback } from 'react';
import { isFiniteCoord } from '../lib/geoUtils';
import { useCommandStore } from '../store/useCommandStore';

/**
 * Safe coordinate-guarded camera flyTo helper that also collapses the Scenarios drawer.
 */
export function useSafeFlyTo() {
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);

  return useCallback(
    (
      lng: number,
      lat: number,
      opts?: { zoom?: number; pitch?: number; bearing?: number; duration?: number },
    ) => {
      if (!isFiniteCoord(lng, lat)) return;
      setScenariosDrawerOpen(false);
      flyToTarget({
        lng,
        lat,
        zoom: opts?.zoom ?? 15.2,
        pitch: opts?.pitch ?? 56,
        bearing: opts?.bearing ?? 16,
        duration: opts?.duration ?? 1050,
        presetId: 'custom',
      });
    },
    [flyToTarget, setScenariosDrawerOpen],
  );
}
