import { create } from 'zustand';
import { registerCityResetCallback } from '../../store/useCommandStore';
import type { BudgetOptimizeResponse } from './hazardTypes';

export type CrisisSubTab = 'cascade' | 'earthquake' | 'flood' | 'optimizer';

interface CrisisState {
  activeSubTab: CrisisSubTab;
  earthquakePinMode: boolean;
  optimizerResult: BudgetOptimizeResponse | null;
  selectedStepIndex: number | null;
  showCascadeArcs: boolean;
  showHotspots: boolean;
  compareModalOpen: boolean;
  isMutating: boolean;

  setActiveSubTab: (tab: CrisisSubTab) => void;
  setEarthquakePinMode: (enabled: boolean) => void;
  toggleEarthquakePinMode: () => void;
  setOptimizerResult: (res: BudgetOptimizeResponse | null) => void;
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
  activeSubTab: 'cascade',
  earthquakePinMode: false,
  optimizerResult: null,
  selectedStepIndex: null,
  showCascadeArcs: true,
  showHotspots: true,
  compareModalOpen: false,
  isMutating: false,

  setActiveSubTab: (activeSubTab) =>
    set({ activeSubTab, earthquakePinMode: activeSubTab === 'earthquake' ? false : false }),
  setEarthquakePinMode: (earthquakePinMode) => set({ earthquakePinMode }),
  toggleEarthquakePinMode: () => set((s) => ({ earthquakePinMode: !s.earthquakePinMode })),
  setOptimizerResult: (optimizerResult) => set({ optimizerResult }),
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
    earthquakePinMode: false,
    optimizerResult: null,
    selectedStepIndex: null,
    compareModalOpen: false,
    isMutating: false,
  });
});
