import { ALL_DISTRICTS_TR, getDistrictNameTr } from '../../lib/districts';
import type {
  EnergyEdgeStatus,
  EnergyEdgeType,
  EnergyFacilityImpactLevel,
  EnergyNeighborhoodImpactLevel,
  EnergyNodeStatus,
  EnergyNodeType,
} from './types';

export const ENERGY_DISTRICT_LABELS_TR: Record<string, string> = {
  ...ALL_DISTRICTS_TR,
  all: 'Tüm İlçeler',
};

export function getEnergyDistrictLabelTr(slug?: string | null): string {
  if (!slug || slug === 'all') return 'Tüm İlçeler';
  return getDistrictNameTr(slug);
}

/** Returns true if a substation/transformer name already mentions voltage in kV (e.g. "154kV TM"). */
export function hasVoltageInName(name: string): boolean {
  return /\b\d+(?:[.,]\d+)?\s*k\s*v\b/i.test(name || '');
}

/** Format energy node name + voltage without duplicating "154kV" when already present in the name. */
export function formatEnergyNodeTitle(name: string, voltageKv?: number): string {
  if (!voltageKv || hasVoltageInName(name)) return name;
  return `${name} (${voltageKv} kV)`;
}

export const ENERGY_NODE_TYPE_LABELS_TR: Record<EnergyNodeType, string> = {
  main_substation: '154 kV Ana Trafo Merkezi',
  transformer: '34.5 kV Dağıtım Trafosu',
};

export const ENERGY_EDGE_TYPE_LABELS_TR: Record<EnergyEdgeType, string> = {
  hv_line: '154 kV Yüksek Gerilim',
  mv_feeder: '34.5 kV OG Fideri',
  backup_tie: 'Yedek Ring Fideri',
};

export const ENERGY_NODE_STATUS_META: Record<
  EnergyNodeStatus,
  {
    label: string;
    shortTag: string;
    hex: string;
    rgb: [number, number, number];
    badgeClass: string;
  }
> = {
  normal: {
    label: 'Normal',
    shortTag: 'NORMAL',
    hex: '#a855f7',
    rgb: [168, 85, 247],
    badgeClass: 'border-purple-400/45 bg-purple-500/18 text-purple-200',
  },
  backup_powered: {
    label: 'Yedek Fider',
    shortTag: 'YEDEK FİDER',
    hex: '#22d3ee',
    rgb: [34, 211, 238],
    badgeClass: 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200',
  },
  overload: {
    label: 'Aşırı Yük',
    shortTag: 'AŞIRI YÜK',
    hex: '#f59e0b',
    rgb: [245, 158, 11],
    badgeClass: 'border-amber-400/55 bg-amber-500/22 text-amber-200',
  },
  fault: {
    label: 'Arızalı',
    shortTag: 'ARIZA',
    hex: '#ef4444',
    rgb: [239, 68, 68],
    badgeClass: 'border-red-400/60 bg-red-500/25 text-red-100',
  },
  blackout: {
    label: 'Enerji Kesintisi',
    shortTag: 'KESİNTİ',
    hex: '#dc2626',
    rgb: [220, 38, 38],
    badgeClass: 'border-rose-400/60 bg-rose-500/25 text-rose-100',
  },
};

export const ENERGY_EDGE_STATUS_META: Record<
  EnergyEdgeStatus,
  {
    label: string;
    hex: string;
    rgb: [number, number, number];
    badgeClass: string;
  }
> = {
  normal: {
    label: 'Enerjili',
    hex: '#a855f7',
    rgb: [168, 85, 247],
    badgeClass: 'border-purple-400/45 bg-purple-500/18 text-purple-200',
  },
  backup_transfer: {
    label: 'Yük Aktarımı',
    hex: '#22d3ee',
    rgb: [34, 211, 238],
    badgeClass: 'border-cyan-400/55 bg-cyan-500/22 text-cyan-200',
  },
  standby: {
    label: 'Yedek (Hazır)',
    hex: '#64748b',
    rgb: [100, 116, 139],
    badgeClass: 'border-slate-500/45 bg-slate-700/35 text-slate-300',
  },
  overload: {
    label: 'Aşırı Yüklü',
    hex: '#f59e0b',
    rgb: [245, 158, 11],
    badgeClass: 'border-amber-400/55 bg-amber-500/22 text-amber-200',
  },
  de_energized: {
    label: 'Enerjisiz',
    hex: '#ef4444',
    rgb: [239, 68, 68],
    badgeClass: 'border-red-400/60 bg-red-500/25 text-red-100',
  },
};

export const ENERGY_IMPACT_META: Record<
  EnergyNeighborhoodImpactLevel | EnergyFacilityImpactLevel,
  {
    label: string;
    hex: string;
    badgeClass: string;
  }
> = {
  blackout: {
    label: 'Kesinti',
    hex: '#ef4444',
    badgeClass: 'border-red-400/55 bg-red-500/25 text-red-100',
  },
  fault: {
    label: 'Arıza',
    hex: '#f43f5e',
    badgeClass: 'border-rose-400/55 bg-rose-500/25 text-rose-100',
  },
  overload: {
    label: 'Aşırı Yük',
    hex: '#f59e0b',
    badgeClass: 'border-amber-400/55 bg-amber-500/22 text-amber-200',
  },
  backup_powered: {
    label: 'Yedek Fider',
    hex: '#22d3ee',
    badgeClass: 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200',
  },
};

export function getUtilizationColorHex(
  utilizationPct: number,
  hasBlackout = false,
): string {
  if (hasBlackout) return '#ef4444';
  if (utilizationPct >= 95) return '#ef4444';
  if (utilizationPct >= 82) return '#f59e0b';
  if (utilizationPct >= 65) return '#c084fc';
  return '#a855f7';
}

export function getEnergyFacilityLabelTr(
  facilityType: string,
  domain?: string,
): string {
  const ft = (facilityType || '').toLowerCase();
  const dm = (domain || '').toLowerCase();
  if (ft.includes('hospital') || ft.includes('hastane') || dm === 'health') {
    return 'Hastane';
  }
  if (ft.includes('school') || ft.includes('okul') || dm === 'education') {
    return 'Okul';
  }
  if (ft.includes('metro') || ft.includes('rail')) {
    return 'Raylı Sistem';
  }
  return facilityType || 'Kritik Tesis';
}

export function isHospitalFacility(facilityType: string, domain?: string): boolean {
  const ft = (facilityType || '').toLowerCase();
  const dm = (domain || '').toLowerCase();
  return ft.includes('hospital') || ft.includes('hastane') || dm === 'health';
}

export function isFiniteCoord(lng: unknown, lat: unknown): boolean {
  return (
    typeof lng === 'number' &&
    typeof lat === 'number' &&
    Number.isFinite(lng) &&
    Number.isFinite(lat) &&
    Math.abs(lng) <= 180 &&
    Math.abs(lat) <= 90
  );
}

export function getEnergyPolylineMidpoint(
  coordinates?: [number, number][],
): [number, number] | null {
  if (!Array.isArray(coordinates) || coordinates.length === 0) return null;
  const mid = coordinates[Math.floor(coordinates.length / 2)];
  if (!mid || !isFiniteCoord(mid[0], mid[1])) return null;
  return [mid[0], mid[1]];
}
