import { create } from 'zustand';
import { registerCityResetCallback } from '../../store/useCommandStore';

export type EnergySubTab = 'grid' | 'climate';
export type ClimateInterventionType = 'urban_park' | 'cool_roof' | 'solar_pv';

interface EnergyState {
  activeSubTab: EnergySubTab;
  climatePinMode: boolean;
  climateInterventionType: ClimateInterventionType;
  selectedNodeId: string | null;
  showPowerFlow: boolean;
  showBackupTies: boolean;
  isMutating: boolean;

  setActiveSubTab: (tab: EnergySubTab) => void;
  setClimatePinMode: (enabled: boolean) => void;
  toggleClimatePinMode: () => void;
  setClimateInterventionType: (t: ClimateInterventionType) => void;
  selectNode: (id: string | null) => void;
  clearSelection: () => void;
  togglePowerFlow: () => void;
  setShowPowerFlow: (show: boolean) => void;
  toggleBackupTies: () => void;
  setShowBackupTies: (show: boolean) => void;
  setIsMutating: (mutating: boolean) => void;
}

export const useEnergyStore = create<EnergyState>((set) => ({
  activeSubTab: 'grid',
  climatePinMode: false,
  climateInterventionType: 'solar_pv',
  selectedNodeId: null,
  showPowerFlow: true,
  showBackupTies: true,
  isMutating: false,

  setActiveSubTab: (activeSubTab) =>
    set({ activeSubTab, climatePinMode: activeSubTab === 'climate' ? false : false }),
  setClimatePinMode: (climatePinMode) => set({ climatePinMode }),
  toggleClimatePinMode: () => set((s) => ({ climatePinMode: !s.climatePinMode })),
  setClimateInterventionType: (climateInterventionType) => set({ climateInterventionType }),
  selectNode: (id) => set({ selectedNodeId: id }),
  clearSelection: () => set({ selectedNodeId: null }),
  togglePowerFlow: () => set((s) => ({ showPowerFlow: !s.showPowerFlow })),
  setShowPowerFlow: (showPowerFlow) => set({ showPowerFlow }),
  toggleBackupTies: () => set((s) => ({ showBackupTies: !s.showBackupTies })),
  setShowBackupTies: (showBackupTies) => set({ showBackupTies }),
  setIsMutating: (isMutating) => set({ isMutating }),
}));

registerCityResetCallback(() => {
  useEnergyStore.setState({
    climatePinMode: false,
    selectedNodeId: null,
    isMutating: false,
  });
});
