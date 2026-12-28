import type { StateCreator } from 'zustand';
import type { TimelineFrame } from '../../types';
import type { CommandState } from '../useCommandStore';

export interface HudSlice {
  rightDrawerOpen: boolean;
  alertsDrawerOpen: boolean;
  scenariosDrawerOpen: boolean;
  timeMachineOpen: boolean;
  timeMachineFrame: TimelineFrame | null;
  copilotOpen: boolean;

  setRightDrawerOpen: (open: boolean) => void;
  toggleRightDrawer: () => void;
  setAlertsDrawerOpen: (open: boolean) => void;
  toggleAlertsDrawer: () => void;
  setScenariosDrawerOpen: (open: boolean) => void;
  toggleScenariosDrawer: () => void;
  toggleTimeMachine: () => void;
  setTimeMachineFrame: (frame: TimelineFrame | null) => void;
  toggleCopilot: () => void;
  setCopilotOpen: (open: boolean) => void;
}

export const createHudSlice: StateCreator<CommandState, [], [], HudSlice> = (set) => ({
  rightDrawerOpen: typeof window !== 'undefined' ? window.innerWidth >= 900 : true,
  alertsDrawerOpen: false,
  scenariosDrawerOpen: false,
  timeMachineOpen: false,
  timeMachineFrame: null,
  copilotOpen: false,

  setRightDrawerOpen: (open) => set({ rightDrawerOpen: open }),
  toggleRightDrawer: () => set((s) => ({ rightDrawerOpen: !s.rightDrawerOpen })),
  setAlertsDrawerOpen: (open) => set({ alertsDrawerOpen: open }),
  toggleAlertsDrawer: () => set((s) => ({ alertsDrawerOpen: !s.alertsDrawerOpen })),
  setScenariosDrawerOpen: (open) => set({ scenariosDrawerOpen: open }),
  toggleScenariosDrawer: () => set((s) => ({ scenariosDrawerOpen: !s.scenariosDrawerOpen })),
  toggleTimeMachine: () =>
    set((s) => ({
      timeMachineOpen: !s.timeMachineOpen,
      timeMachineFrame: s.timeMachineOpen ? null : s.timeMachineFrame,
    })),
  setTimeMachineFrame: (timeMachineFrame) => set({ timeMachineFrame }),
  toggleCopilot: () => set((s) => ({ copilotOpen: !s.copilotOpen })),
  setCopilotOpen: (copilotOpen) => set({ copilotOpen }),
});
