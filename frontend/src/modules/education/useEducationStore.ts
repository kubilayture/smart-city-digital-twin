import { create } from 'zustand';
import { registerCityResetCallback } from '../../store/useCommandStore';
import type { PlacementFacilityType } from './types';

interface EducationState {
  selectedFacilityId: string | null;
  placementMode: boolean;
  placementType: PlacementFacilityType;
  showCoverageRings: boolean;
  showShuttleZones: boolean;
  isMutating: boolean;

  selectFacility: (id: string | null) => void;
  clearSelection: () => void;
  togglePlacementMode: () => void;
  setPlacementMode: (enabled: boolean) => void;
  setPlacementType: (type: PlacementFacilityType) => void;
  toggleShowCoverageRings: () => void;
  setShowCoverageRings: (show: boolean) => void;
  toggleShowShuttleZones: () => void;
  setShowShuttleZones: (show: boolean) => void;
  setIsMutating: (mutating: boolean) => void;
}

export const useEducationStore = create<EducationState>((set) => ({
  selectedFacilityId: null,
  placementMode: false,
  placementType: 'primary_school',
  showCoverageRings: true,
  showShuttleZones: true,
  isMutating: false,

  selectFacility: (id) =>
    set({
      selectedFacilityId: id,
    }),

  clearSelection: () =>
    set({
      selectedFacilityId: null,
    }),

  togglePlacementMode: () =>
    set((s) => ({
      placementMode: !s.placementMode,
    })),

  setPlacementMode: (placementMode) => set({ placementMode }),

  setPlacementType: (placementType) => set({ placementType }),

  toggleShowCoverageRings: () =>
    set((s) => ({
      showCoverageRings: !s.showCoverageRings,
    })),

  setShowCoverageRings: (showCoverageRings) => set({ showCoverageRings }),

  toggleShowShuttleZones: () =>
    set((s) => ({
      showShuttleZones: !s.showShuttleZones,
    })),

  setShowShuttleZones: (showShuttleZones) => set({ showShuttleZones }),

  setIsMutating: (isMutating) => set({ isMutating }),
}));

registerCityResetCallback(() => {
  useEducationStore.setState({
    selectedFacilityId: null,
    placementMode: false,
    isMutating: false,
  });
});
