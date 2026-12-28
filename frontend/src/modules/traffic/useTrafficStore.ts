import { create } from 'zustand';
import { registerCityResetCallback } from '../../store/useCommandStore';

interface TrafficState {
  selectedEdgeId: string | null;
  showVehicleFlow: boolean;
  showTransitLines: boolean;
  showDiversions: boolean;
  isMutating: boolean;

  selectEdge: (id: string | null) => void;
  clearSelection: () => void;
  toggleVehicleFlow: () => void;
  setShowVehicleFlow: (show: boolean) => void;
  toggleTransitLines: () => void;
  setShowTransitLines: (show: boolean) => void;
  toggleDiversions: () => void;
  setShowDiversions: (show: boolean) => void;
  setIsMutating: (mutating: boolean) => void;
}

export const useTrafficStore = create<TrafficState>((set) => ({
  selectedEdgeId: null,
  showVehicleFlow: true,
  showTransitLines: true,
  showDiversions: true,
  isMutating: false,

  selectEdge: (id) =>
    set({
      selectedEdgeId: id,
    }),

  clearSelection: () =>
    set({
      selectedEdgeId: null,
    }),

  toggleVehicleFlow: () =>
    set((s) => ({
      showVehicleFlow: !s.showVehicleFlow,
    })),

  setShowVehicleFlow: (showVehicleFlow) => set({ showVehicleFlow }),

  toggleTransitLines: () =>
    set((s) => ({
      showTransitLines: !s.showTransitLines,
    })),

  setShowTransitLines: (showTransitLines) => set({ showTransitLines }),

  toggleDiversions: () =>
    set((s) => ({
      showDiversions: !s.showDiversions,
    })),

  setShowDiversions: (showDiversions) => set({ showDiversions }),

  setIsMutating: (isMutating) => set({ isMutating }),
}));

registerCityResetCallback(() => {
  useTrafficStore.setState({
    selectedEdgeId: null,
    isMutating: false,
  });
});
