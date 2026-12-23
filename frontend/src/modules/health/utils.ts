import type { HealthFacility, HealthFacilityStatus } from './types';

export const HEALTH_DISTRICT_LABELS_TR: Record<string, string> = {
  all: 'Tümü',
  kadikoy: 'Kadıköy',
  besiktas: 'Beşiktaş',
  fatih: 'Fatih',
  citywide: 'Şehir Geneli',
  basaksehir: 'Başakşehir',
  sisli: 'Şişli',
  uskudar: 'Üsküdar',
  umraniye: 'Ümraniye',
  kartal: 'Kartal',
  bakirkoy: 'Bakırköy',
  sariyer: 'Sarıyer',
  pendik: 'Pendik',
  beyoglu: 'Beyoğlu',
  maltepe: 'Maltepe',
  atasehir: 'Ataşehir',
  zeytinburnu: 'Zeytinburnu',
  eyupsultan: 'Eyüpsultan',
  gaziosmanpasa: 'Gaziosmanpaşa',
  bahcelievler: 'Bahçelievler',
  cankaya: 'Çankaya',
  yenimahalle: 'Yenimahalle',
  kecioren: 'Keçiören',
  altindag: 'Altındağ',
  mamak: 'Mamak',
  etimesgut: 'Etimesgut',
  sincan: 'Sincan',
  golbasi: 'Gölbaşı',
  pursaklar: 'Pursaklar',
};

export const PILOT_SLUGS = new Set(['kadikoy', 'besiktas', 'fatih', 'cankaya', 'yenimahalle']);

export const FACILITY_TYPE_LABELS_TR: Record<string, string> = {
  city_hospital: 'Şehir Hastanesi',
  training_hospital: 'Eğitim & Araştırma',
  state_hospital: 'Devlet Hastanesi',
  private_hospital: 'Özel Hastane',
  university_hospital: 'Üniversite Hastanesi',
  asm: 'Aile Sağlığı Merkezi (ASM)',
  pharmacy: 'Nöbetçi Eczane',
};

export const HOSPITAL_STATUS_META: Record<
  HealthFacilityStatus,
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
    hex: '#10b981',
    rgb: [16, 185, 129],
    badgeClass: 'border-emerald-400/45 bg-emerald-500/18 text-emerald-200',
  },
  busy: {
    label: 'Yoğun',
    shortTag: 'YOĞUN',
    hex: '#f59e0b',
    rgb: [245, 158, 11],
    badgeClass: 'border-amber-400/55 bg-amber-500/20 text-amber-200',
  },
  critical: {
    label: 'Kritik',
    shortTag: 'KRİTİK',
    hex: '#f97316',
    rgb: [249, 115, 22],
    badgeClass: 'border-orange-400/60 bg-orange-500/22 text-orange-200',
  },
  diverting: {
    label: 'Hasta Sevk Ediyor',
    shortTag: 'SEVK',
    hex: '#ef4444',
    rgb: [239, 68, 68],
    badgeClass: 'border-red-400/65 bg-red-500/25 text-red-100',
  },
};

export interface IncidentPreset {
  id: string;
  label: string;
  district_slug: 'kadikoy' | 'besiktas' | 'fatih';
  origin_name: string;
  lng: number;
  lat: number;
}

export const HEALTH_INCIDENT_PRESETS: IncidentPreset[] = [
  {
    id: 'kadikoy-rihtim',
    label: 'Kadıköy Rıhtım',
    district_slug: 'kadikoy',
    origin_name: 'Kadıköy Rıhtım 112 Olay Noktası',
    lng: 29.0235,
    lat: 40.9906,
  },
  {
    id: 'besiktas-meydan',
    label: 'Beşiktaş Meydan',
    district_slug: 'besiktas',
    origin_name: 'Beşiktaş Meydan 112 Olay Noktası',
    lng: 29.0068,
    lat: 41.0422,
  },
  {
    id: 'fatih-aksaray',
    label: 'Fatih Aksaray',
    district_slug: 'fatih',
    origin_name: 'Fatih Aksaray 112 Olay Noktası',
    lng: 28.9522,
    lat: 41.0117,
  },
];

export function safeNum(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

export function safeFixed(value: unknown, digits = 1, fallback = '0'): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return fallback;
  return value.toFixed(digits);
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

export function getFacilityTypeLabelTr(facilityType?: string): string {
  if (!facilityType) return 'Sağlık Tesisi';
  return FACILITY_TYPE_LABELS_TR[facilityType] ?? facilityType;
}

export function getDistrictLabelTr(slug?: string): string {
  if (!slug) return 'İstanbul';
  return HEALTH_DISTRICT_LABELS_TR[slug] ?? slug;
}

export function isHospitalFacility(f: Pick<HealthFacility, 'facility_type' | 'bed_capacity'>): boolean {
  const ft = String(f.facility_type ?? '').toLowerCase();
  if (ft === 'asm' || ft === 'pharmacy') return false;
  if (ft.includes('hospital')) return true;
  return safeNum(f.bed_capacity, 0) > 0;
}

export function getErOccupancyColorHex(
  erOccupancyPct: number,
  hasDiversions = false,
): string {
  const pct = safeNum(erOccupancyPct, 0);
  if (hasDiversions || pct >= 95) return '#ef4444';
  if (pct >= 85) return '#f97316';
  if (pct >= 72) return '#f59e0b';
  return '#10b981';
}

export function getTraumaLevelBadge(level: number): string {
  const lv = safeNum(level, 0);
  if (lv <= 0) return '1. Basamak';
  if (lv === 1) return 'Travma Seviye I';
  if (lv === 2) return 'Travma Seviye II';
  return `Travma Seviye ${lv}`;
}

export function getBandColorMeta(minutes: number): {
  hex: string;
  rgb: [number, number, number];
  label: string;
  badgeClass: string;
} {
  if (minutes <= 5) {
    return {
      hex: '#10b981',
      rgb: [16, 185, 129],
      label: '5 dk',
      badgeClass: 'border-emerald-400/55 bg-emerald-500/20 text-emerald-200',
    };
  }
  if (minutes <= 10) {
    return {
      hex: '#06b6d4',
      rgb: [6, 182, 212],
      label: '10 dk',
      badgeClass: 'border-cyan-400/55 bg-cyan-500/20 text-cyan-200',
    };
  }
  return {
    hex: '#f59e0b',
    rgb: [245, 158, 11],
    label: '15 dk',
    badgeClass: 'border-amber-400/55 bg-amber-500/20 text-amber-200',
  };
}
