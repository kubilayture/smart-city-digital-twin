import type { ComponentType, LazyExoticComponent } from 'react';
import type { ModuleId } from '../types';

export interface DomainModuleDescriptor {
  id: Exclude<ModuleId, 'overview'>;
  AnalyticsPanel: LazyExoticComponent<ComponentType>;
  ControlPopover?: LazyExoticComponent<ComponentType>;
  BottomBarActions: LazyExoticComponent<ComponentType>;
}
