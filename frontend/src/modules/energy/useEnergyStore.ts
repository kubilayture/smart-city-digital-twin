import { create } from 'zustand';
import { registerCityResetCallback } from '../../store/useCommandStore';

interface EnergyState {
  selectedNodeId: string | null;
  showPowerFlow: boolean;
  showBackupTies: boolean;
  isMutating: boolean;

  selectNode: (id: string | null) => void;
  clearSelection: () => void;
  togglePowerFlow: () => void;
  setShowPowerFlow: (show: boolean) => void;
  toggleBackupTies: () => void;
  setShowBackupTies: (show: boolean) => void;
  setIsMutating: (mutating: boolean) => void;
}

export const useEnergyStore = create<EnergyState>((set) => ({
  selectedNodeId: null,
  showPowerFlow: true,
  showBackupTies: true,
  isMutating: false,

  selectNode: (id) =>
    set({
      selectedNodeId: id,
    }),

  clearSelection: () =>
    set({
      selectedNodeId: null,
    }),

  togglePowerFlow: () =>
    set((s) => ({
      showPowerFlow: !s.showPowerFlow,
    })),

  setShowPowerFlow: (showPowerFlow) => set({ showPowerFlow }),

  toggleBackupTies: () =>
    set((s) => ({
      showBackupTies: !s.showBackupTies,
    })),

  setShowBackupTies: (showBackupTies) => set({ showBackupTies }),

  setIsMutating: (isMutating) => set({ isMutating }),
}));

registerCityResetCallback(() => {
  useEnergyStore.setState({
    selectedNodeId: null,
    isMutating: false,
  });
});
