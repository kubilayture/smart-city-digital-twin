import { ALL_DISTRICTS_TR, getDistrictNameTr } from '../../lib/districts';
import type {
  WaterEdge,
  WaterEdgeStatus,
  WaterEdgeType,
  WaterNode,
  WaterNodeStatus,
  WaterNodeType,
} from './types';

export const DISTRICT_LABELS_TR: Record<string, string> = {
  ...ALL_DISTRICTS_TR,
  all: 'Tüm İlçeler',
};

export function getWaterDistrictLabelTr(slug?: string | null): string {
  if (!slug || slug === 'all') return 'Tüm İlçeler';
  return getDistrictNameTr(slug);
}

export const NODE_TYPE_LABELS_TR: Record<WaterNodeType, string> = {
  reservoir: 'Ana Depo / Hazne',
  pump: 'Terfi İstasyonu',
  main_valve: 'Ana İsale Vanası',
  zone_valve: 'Bölge Vanası',
  junction: 'Şebeke Düğümü',
};

export const EDGE_TYPE_LABELS_TR: Record<WaterEdgeType, string> = {
  transmission: 'Ana İsale Hattı',
  distribution: 'Dağıtım Hattı',
  street_feeder: 'Sokak Besleme',
};

export const EDGE_STATUS_META: Record<
  WaterEdgeStatus,
  { label: string; hex: string; rgb: [number, number, number]; badgeClass: string }
> = {
  normal: {
    label: 'Normal Akış',
    hex: '#06b6d4',
    rgb: [6, 182, 212],
    badgeClass: 'border-cyan-400/35 bg-cyan-500/15 text-cyan-300',
  },
  low_pressure: {
    label: 'Düşük Basınç',
    hex: '#f59e0b',
    rgb: [245, 158, 11],
    badgeClass: 'border-amber-400/40 bg-amber-500/15 text-amber-300',
  },
  no_water: {
    label: 'Su Kesik',
    hex: '#ef4444',
    rgb: [239, 68, 68],
    badgeClass: 'border-red-400/45 bg-red-500/20 text-red-300',
  },
  burst: {
    label: 'Boru Patlağı',
    hex: '#f43f5e',
    rgb: [244, 63, 94],
    badgeClass: 'border-rose-400/50 bg-rose-500/25 text-rose-200',
  },
};

export const NODE_STATUS_META: Record<
  WaterNodeStatus,
  { label: string; hex: string; badgeClass: string }
> = {
  normal: {
    label: 'Açık / Normal',
    hex: '#22d3ee',
    badgeClass: 'border-cyan-400/35 bg-cyan-500/15 text-cyan-300',
  },
  throttled: {
    label: 'Kısık',
    hex: '#f59e0b',
    badgeClass: 'border-amber-400/40 bg-amber-500/15 text-amber-300',
  },
  closed: {
    label: 'Kapalı',
    hex: '#ef4444',
    badgeClass: 'border-red-400/45 bg-red-500/20 text-red-300',
  },
  low_pressure: {
    label: 'Düşük Basınç',
    hex: '#f59e0b',
    badgeClass: 'border-amber-400/40 bg-amber-500/15 text-amber-300',
  },
  no_water: {
    label: 'Su Yok',
    hex: '#ef4444',
    badgeClass: 'border-red-400/45 bg-red-500/20 text-red-300',
  },
};

export function isControllableValve(node: WaterNode): boolean {
  return node.node_type === 'main_valve' || node.node_type === 'zone_valve';
}

export function getDamFillColorHex(fillPct: number): string {
  if (fillPct < 35) return '#ef4444';
  if (fillPct < 60) return '#f59e0b';
  return '#06b6d4';
}

export function getDamFillColorRgb(fillPct: number): [number, number, number] {
  if (fillPct < 35) return [239, 68, 68];
  if (fillPct < 60) return [245, 158, 11];
  return [6, 182, 212];
}

export function getEdgeMidpoint(edge: WaterEdge): [number, number] | null {
  const coords = edge.coordinates;
  if (!coords || coords.length === 0) return null;
  if (coords.length === 1) return [coords[0][0], coords[0][1]];
  const midIdx = Math.floor(coords.length / 2);
  const a = coords[Math.max(0, midIdx - 1)];
  const b = coords[midIdx];
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
}

export function getFacilityLabelTr(facilityType: string, domain?: string): string {
  const f = (facilityType || '').toLowerCase();
  const d = (domain || '').toLowerCase();
  if (f.includes('hospital') || f.includes('hastane') || d === 'health') {
    return 'Hastane';
  }
  if (f.includes('school') || f.includes('okul') || d === 'education') {
    return 'Okul';
  }
  return facilityType || 'Kritik Tesis';
}
