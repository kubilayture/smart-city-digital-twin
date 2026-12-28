import { create } from 'zustand';
import { registerCityResetCallback } from '../../store/useCommandStore';

interface HealthState {
  selectedFacilityId: string | null;
  isochronePinMode: boolean;
  showIsochrone: boolean;
  showDiversionArcs: boolean;
  isMutating: boolean;

  selectFacility: (id: string | null) => void;
  clearSelection: () => void;
  toggleIsochronePinMode: () => void;
  setIsochronePinMode: (enabled: boolean) => void;
  toggleShowIsochrone: () => void;
  setShowIsochrone: (show: boolean) => void;
  toggleShowDiversionArcs: () => void;
  setShowDiversionArcs: (show: boolean) => void;
  setIsMutating: (mutating: boolean) => void;
}

export const useHealthStore = create<HealthState>((set) => ({
  selectedFacilityId: null,
  isochronePinMode: false,
  showIsochrone: true,
  showDiversionArcs: true,
  isMutating: false,

  selectFacility: (id) =>
    set({
      selectedFacilityId: id,
    }),

  clearSelection: () =>
    set({
      selectedFacilityId: null,
    }),

  toggleIsochronePinMode: () =>
    set((s) => ({
      isochronePinMode: !s.isochronePinMode,
    })),

  setIsochronePinMode: (isochronePinMode) => set({ isochronePinMode }),

  toggleShowIsochrone: () =>
    set((s) => ({
      showIsochrone: !s.showIsochrone,
    })),

  setShowIsochrone: (showIsochrone) => set({ showIsochrone }),

  toggleShowDiversionArcs: () =>
    set((s) => ({
      showDiversionArcs: !s.showDiversionArcs,
    })),

  setShowDiversionArcs: (showDiversionArcs) => set({ showDiversionArcs }),

  setIsMutating: (isMutating) => set({ isMutating }),
}));

registerCityResetCallback(() => {
  useHealthStore.setState({
    selectedFacilityId: null,
    isochronePinMode: false,
    isMutating: false,
  });
});
