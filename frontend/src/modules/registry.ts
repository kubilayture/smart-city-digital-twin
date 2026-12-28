import { lazy } from 'react';
import type { ModuleId } from '../types';
import type { DomainModuleDescriptor } from './contracts';

export const MODULE_REGISTRY: Record<
  Exclude<ModuleId, 'overview'>,
  DomainModuleDescriptor
> = {
  water: {
    id: 'water',
    AnalyticsPanel: lazy(() =>
      import('./water/WaterAnalyticsPanel').then((m) => ({ default: m.WaterAnalyticsPanel })),
    ),
    ControlPopover: lazy(() =>
      import('./water/ValveControlPopover').then((m) => ({ default: m.ValveControlPopover })),
    ),
    BottomBarActions: lazy(() =>
      import('./water/WaterBottomBar').then((m) => ({ default: m.WaterBottomBar })),
    ),
  },
  traffic: {
    id: 'traffic',
    AnalyticsPanel: lazy(() =>
      import('./traffic/TrafficAnalyticsPanel').then((m) => ({
        default: m.TrafficAnalyticsPanel,
      })),
    ),
    ControlPopover: lazy(() =>
      import('./traffic/RoadIncidentPopover').then((m) => ({ default: m.RoadIncidentPopover })),
    ),
    BottomBarActions: lazy(() =>
      import('./traffic/TrafficBottomBar').then((m) => ({ default: m.TrafficBottomBar })),
    ),
  },
  energy: {
    id: 'energy',
    AnalyticsPanel: lazy(() =>
      import('./energy/EnergyAnalyticsPanel').then((m) => ({ default: m.EnergyAnalyticsPanel })),
    ),
    ControlPopover: lazy(() =>
      import('./energy/SubstationControlPopover').then((m) => ({
        default: m.SubstationControlPopover,
      })),
    ),
    BottomBarActions: lazy(() =>
      import('./energy/EnergyBottomBar').then((m) => ({ default: m.EnergyBottomBar })),
    ),
  },
  health: {
    id: 'health',
    AnalyticsPanel: lazy(() =>
      import('./health/HealthAnalyticsPanel').then((m) => ({ default: m.HealthAnalyticsPanel })),
    ),
    ControlPopover: lazy(() =>
      import('./health/HospitalControlPopover').then((m) => ({
        default: m.HospitalControlPopover,
      })),
    ),
    BottomBarActions: lazy(() =>
      import('./health/HealthBottomBar').then((m) => ({ default: m.HealthBottomBar })),
    ),
  },
  education: {
    id: 'education',
    AnalyticsPanel: lazy(() =>
      import('./education/EducationAnalyticsPanel').then((m) => ({
        default: m.EducationAnalyticsPanel,
      })),
    ),
    ControlPopover: lazy(() =>
      import('./education/EducationControlPopover').then((m) => ({
        default: m.EducationControlPopover,
      })),
    ),
    BottomBarActions: lazy(() =>
      import('./education/EducationBottomBar').then((m) => ({
        default: m.EducationBottomBar,
      })),
    ),
  },
  crisis: {
    id: 'crisis',
    AnalyticsPanel: lazy(() =>
      import('./crisis/CrisisAnalyticsPanel').then((m) => ({ default: m.CrisisAnalyticsPanel })),
    ),
    BottomBarActions: lazy(() =>
      import('./crisis/CrisisBottomBar').then((m) => ({ default: m.CrisisBottomBar })),
    ),
  },
};

export function getDomainModule(moduleId: ModuleId): DomainModuleDescriptor | null {
  if (moduleId === 'overview') return null;
  return MODULE_REGISTRY[moduleId] ?? null;
}
