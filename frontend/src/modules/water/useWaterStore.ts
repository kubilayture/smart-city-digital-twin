import { create } from 'zustand';
import { registerCityResetCallback } from '../../store/useCommandStore';

interface WaterState {
  selectedValveId: string | null;
  selectedEdgeId: string | null;
  selectedDamId: string | null;
  showFlowAnimation: boolean;
  isMutating: boolean;

  selectValve: (id: string | null) => void;
  selectEdge: (id: string | null) => void;
  selectDam: (id: string | null) => void;
  clearSelection: () => void;
  toggleFlowAnimation: () => void;
  setShowFlowAnimation: (show: boolean) => void;
  setIsMutating: (mutating: boolean) => void;
}

export const useWaterStore = create<WaterState>((set) => ({
  selectedValveId: null,
  selectedEdgeId: null,
  selectedDamId: null,
  showFlowAnimation: true,
  isMutating: false,

  selectValve: (id) =>
    set({
      selectedValveId: id,
      selectedEdgeId: null,
    }),

  selectEdge: (id) =>
    set({
      selectedEdgeId: id,
      selectedValveId: null,
    }),

  selectDam: (id) =>
    set({
      selectedDamId: id,
    }),

  clearSelection: () =>
    set({
      selectedValveId: null,
      selectedEdgeId: null,
    }),

  toggleFlowAnimation: () =>
    set((s) => ({
      showFlowAnimation: !s.showFlowAnimation,
    })),

  setShowFlowAnimation: (showFlowAnimation) => set({ showFlowAnimation }),

  setIsMutating: (isMutating) => set({ isMutating }),
}));

registerCityResetCallback(() => {
  useWaterStore.setState({
    selectedValveId: null,
    selectedEdgeId: null,
    selectedDamId: null,
    isMutating: false,
  });
});
