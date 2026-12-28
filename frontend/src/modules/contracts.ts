import type { ComponentType, LazyExoticComponent } from 'react';
import type { ModuleMapBridgeProps } from '../map/mapAdapterTypes';
import type { ModuleId } from '../types';

export interface DomainModuleDescriptor {
  id: Exclude<ModuleId, 'overview'>;
  AnalyticsPanel: LazyExoticComponent<ComponentType>;
  ControlPopover?: LazyExoticComponent<ComponentType>;
  BottomBarActions: LazyExoticComponent<ComponentType>;
  MapBridge: LazyExoticComponent<ComponentType<ModuleMapBridgeProps>>;
}
