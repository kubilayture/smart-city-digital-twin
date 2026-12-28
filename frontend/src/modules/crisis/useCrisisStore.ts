import { create } from 'zustand';
import { registerCityResetCallback } from '../../store/useCommandStore';

interface CrisisState {
  selectedStepIndex: number | null;
  showCascadeArcs: boolean;
  showHotspots: boolean;
  compareModalOpen: boolean;
  isMutating: boolean;

  setSelectedStepIndex: (index: number | null) => void;
  toggleCascadeArcs: () => void;
  setShowCascadeArcs: (show: boolean) => void;
  toggleHotspots: () => void;
  setShowHotspots: (show: boolean) => void;
  openCompareModal: () => void;
  closeCompareModal: () => void;
  setCompareModalOpen: (open: boolean) => void;
  setIsMutating: (mutating: boolean) => void;
}

export const useCrisisStore = create<CrisisState>((set) => ({
  selectedStepIndex: null,
  showCascadeArcs: true,
  showHotspots: true,
  compareModalOpen: false,
  isMutating: false,

  setSelectedStepIndex: (selectedStepIndex) => set({ selectedStepIndex }),

  toggleCascadeArcs: () => set((s) => ({ showCascadeArcs: !s.showCascadeArcs })),
  setShowCascadeArcs: (showCascadeArcs) => set({ showCascadeArcs }),

  toggleHotspots: () => set((s) => ({ showHotspots: !s.showHotspots })),
  setShowHotspots: (showHotspots) => set({ showHotspots }),

  openCompareModal: () => set({ compareModalOpen: true }),
  closeCompareModal: () => set({ compareModalOpen: false }),
  setCompareModalOpen: (compareModalOpen) => set({ compareModalOpen }),

  setIsMutating: (isMutating) => set({ isMutating }),
}));

registerCityResetCallback(() => {
  useCrisisStore.setState({
    selectedStepIndex: null,
    compareModalOpen: false,
    isMutating: false,
  });
});
