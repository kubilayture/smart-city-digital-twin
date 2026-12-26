import { ALL_DISTRICTS_TR, getDistrictNameTr } from '../../lib/districts';
import type {
  TrafficEdge,
  TrafficEdgeStatus,
  TrafficIncidentType,
  TrafficRoadClass,
} from './types';

export const TRAFFIC_DISTRICT_LABELS_TR: Record<string, string> = {
  ...ALL_DISTRICTS_TR,
  all: 'Tüm İlçeler',
};

export function getTrafficDistrictLabelTr(slug?: string | null): string {
  if (!slug || slug === 'all') return 'Tüm İlçeler';
  return getDistrictNameTr(slug);
}

export const ROAD_CLASS_LABELS_TR: Record<TrafficRoadClass, string> = {
  highway: 'Otoyol / Çevre Yolu',
  arterial: 'Ana Arter',
  collector: 'Toplayıcı Cadde',
  local: 'Bağlantı Sokağı',
};

export const INCIDENT_LABELS_TR: Record<TrafficIncidentType, string> = {
  roadwork: 'Yol Çalışması',
  closure: 'Tam Kapalı',
  accident: 'Trafik Kazası',
};

export const INCIDENT_BADGE_TAG_TR: Record<TrafficIncidentType, string> = {
  roadwork: 'YOL ÇALIŞMASI',
  closure: 'KAPALI',
  accident: 'KAZA',
};

export const TRANSIT_MODE_LABELS_TR: Record<string, string> = {
  metro: 'Metro',
  metrobus: 'Metrobüs',
  marmaray: 'Marmaray',
  baskentray: 'Başkentray',
  commuter_rail: 'Banliyö Treni',
  tram: 'Tramvay',
  ferry: 'Vapur',
};

export const TRAFFIC_STATUS_META: Record<
  TrafficEdgeStatus,
  {
    label: string;
    shortLabel: string;
    hex: string;
    rgb: [number, number, number];
    badgeClass: string;
  }
> = {
  free: {
    label: 'Akıcı',
    shortLabel: 'Akıcı',
    hex: '#10b981',
    rgb: [16, 185, 129],
    badgeClass: 'border-emerald-400/40 bg-emerald-500/15 text-emerald-300',
  },
  moderate: {
    label: 'Orta Yoğun',
    shortLabel: 'Orta',
    hex: '#f59e0b',
    rgb: [245, 158, 11],
    badgeClass: 'border-amber-400/40 bg-amber-500/15 text-amber-300',
  },
  congested: {
    label: 'Yoğun',
    shortLabel: 'Yoğun',
    hex: '#f97316',
    rgb: [249, 115, 22],
    badgeClass: 'border-orange-400/45 bg-orange-500/20 text-orange-200',
  },
  gridlock: {
    label: 'Kilitli',
    shortLabel: 'Kilitli',
    hex: '#ef4444',
    rgb: [239, 68, 68],
    badgeClass: 'border-red-400/50 bg-red-500/25 text-red-200',
  },
  closed: {
    label: 'Tam Kapalı',
    shortLabel: 'Kapalı',
    hex: '#f43f5e',
    rgb: [244, 63, 94],
    badgeClass: 'border-rose-400/55 bg-rose-500/25 text-rose-100',
  },
  roadwork: {
    label: 'Yol Çalışması',
    shortLabel: 'Çalışma',
    hex: '#f43f5e',
    rgb: [244, 63, 94],
    badgeClass: 'border-rose-400/55 bg-rose-500/25 text-rose-100',
  },
  accident: {
    label: 'Trafik Kazası',
    shortLabel: 'Kaza',
    hex: '#f43f5e',
    rgb: [244, 63, 94],
    badgeClass: 'border-rose-400/55 bg-rose-500/25 text-rose-100',
  },
};

export function hexToRgb(hex: string, fallback: [number, number, number] = [56, 189, 248]): [number, number, number] {
  const clean = (hex || '').trim().replace(/^#/, '');
  if (clean.length === 3) {
    const r = parseInt(clean[0] + clean[0], 16);
    const g = parseInt(clean[1] + clean[1], 16);
    const b = parseInt(clean[2] + clean[2], 16);
    if (!Number.isNaN(r) && !Number.isNaN(g) && !Number.isNaN(b)) {
      return [r, g, b];
    }
  }
  if (clean.length === 6) {
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    if (!Number.isNaN(r) && !Number.isNaN(g) && !Number.isNaN(b)) {
      return [r, g, b];
    }
  }
  return fallback;
}

export function getCongestionColorHex(congestionIndex: number): string {
  if (congestionIndex >= 72) return '#ef4444';
  if (congestionIndex >= 54) return '#f97316';
  if (congestionIndex >= 36) return '#f59e0b';
  return '#10b981';
}

export function getTrafficEdgeMidpoint(edge: TrafficEdge): [number, number] | null {
  const coords = edge.coordinates;
  if (!coords || coords.length === 0) return null;
  if (coords.length === 1) return [coords[0][0], coords[0][1]];
  const midIdx = Math.floor(coords.length / 2);
  const a = coords[Math.max(0, midIdx - 1)];
  const b = coords[midIdx];
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
}

export function getPolylineMidpoint(coords?: [number, number][]): [number, number] | null {
  if (!coords || coords.length === 0) return null;
  if (coords.length === 1) return [coords[0][0], coords[0][1]];
  const midIdx = Math.floor(coords.length / 2);
  const a = coords[Math.max(0, midIdx - 1)];
  const b = coords[midIdx];
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
}

export function isIncidentEdge(edge: TrafficEdge): boolean {
  return (
    edge.incident_type !== null ||
    edge.status === 'closed' ||
    edge.status === 'roadwork' ||
    edge.status === 'accident'
  );
}
