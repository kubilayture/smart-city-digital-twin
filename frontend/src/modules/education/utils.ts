import type {
  EducationFacility,
  EducationFacilityStatus,
  PlacementFacilityType,
  RushHourMode,
} from './types';

export const EDUCATION_DISTRICT_LABELS_TR: Record<string, string> = {
  all: 'Tümü',
  kadikoy: 'Kadıköy',
  besiktas: 'Beşiktaş',
  fatih: 'Fatih',
  citywide: 'Şehir Geneli',
  uskudar: 'Üsküdar',
  sisli: 'Şişli',
  beyoglu: 'Beyoğlu',
  sariyer: 'Sarıyer',
  bakirkoy: 'Bakırköy',
  maltepe: 'Maltepe',
  atasehir: 'Ataşehir',
  umraniye: 'Ümraniye',
  zeytinburnu: 'Zeytinburnu',
  eyupsultan: 'Eyüpsultan',
  basaksehir: 'Başakşehir',
  kartal: 'Kartal',
  pendik: 'Pendik',
  cankaya: 'Çankaya',
  yenimahalle: 'Yenimahalle',
  kecioren: 'Keçiören',
  altindag: 'Altındağ',
  mamak: 'Mamak',
  etimesgut: 'Etimesgut',
  sincan: 'Sincan',
  golbasi: 'Gölbaşı',
};

export const EDUCATION_PILOT_SLUGS = new Set(['kadikoy', 'besiktas', 'fatih', 'cankaya', 'yenimahalle']);

export const EDUCATION_TYPE_LABELS_TR: Record<string, string> = {
  primary_school: 'İlkokul',
  high_school: 'Lise',
  university: 'Üniversite',
  library: 'Kütüphane',
};

export const PLACEMENT_TYPE_META: Record<
  PlacementFacilityType,
  {
    label: string;
    newLabel: string;
    defaultCapacity: number;
    shortDesc: string;
    hex: string;
  }
> = {
  primary_school: {
    label: 'İlkokul',
    newLabel: 'Yeni İlkokul',
    defaultCapacity: 720,
    shortDesc: '24 derslik • 800m yürüme alanı',
    hex: '#10b981',
  },
  high_school: {
    label: 'Lise',
    newLabel: 'Yeni Lise',
    defaultCapacity: 960,
    shortDesc: '32 derslik • 1200m erişim alanı',
    hex: '#6366f1',
  },
  library: {
    label: 'Kütüphane',
    newLabel: 'Yeni Kütüphane',
    defaultCapacity: 450,
    shortDesc: '450 okuma kapasitesi • 900m erişim',
    hex: '#14b8a6',
  },
};

export const EDUCATION_STATUS_META: Record<
  EducationFacilityStatus,
  {
    label: string;
    shortTag: string;
    hex: string;
    rgb: [number, number, number];
    badgeClass: string;
  }
> = {
  optimal: {
    label: 'Optimal',
    shortTag: 'OPTİMAL',
    hex: '#6366f1',
    rgb: [99, 102, 241],
    badgeClass: 'border-indigo-400/50 bg-indigo-500/20 text-indigo-200',
  },
  crowded: {
    label: 'Yoğun',
    shortTag: 'YOĞUN',
    hex: '#f59e0b',
    rgb: [245, 158, 11],
    badgeClass: 'border-amber-400/55 bg-amber-500/20 text-amber-200',
  },
  overloaded: {
    label: 'Aşırı Yoğun',
    shortTag: 'AŞIRI',
    hex: '#f43f5e',
    rgb: [244, 63, 94],
    badgeClass: 'border-rose-400/60 bg-rose-500/24 text-rose-100',
  },
};

export const RUSH_HOUR_META: Record<
  RushHourMode,
  {
    label: string;
    shortLabel: string;
    timeTag: string;
    hex: string;
    badgeClass: string;
  }
> = {
  normal: {
    label: 'Normal',
    shortLabel: 'Normal',
    timeTag: 'Ders Saati',
    hex: '#6366f1',
    badgeClass: 'border-indigo-400/45 bg-indigo-500/18 text-indigo-200',
  },
  morning_dropoff: {
    label: 'Sabah Giriş (07:30)',
    shortLabel: 'Sabah (07:30)',
    timeTag: '07:30',
    hex: '#f59e0b',
    badgeClass: 'border-amber-400/60 bg-amber-500/22 text-amber-100',
  },
  afternoon_pickup: {
    label: 'Akşam Çıkış (15:30)',
    shortLabel: 'Akşam (15:30)',
    timeTag: '15:30',
    hex: '#f97316',
    badgeClass: 'border-orange-400/60 bg-orange-500/22 text-orange-100',
  },
};

export interface EducationPlacementPreset {
  id: string;
  label: string;
  district_slug: 'kadikoy' | 'besiktas' | 'fatih';
  neighborhood: string;
  default_name_prefix: string;
  lng: number;
  lat: number;
}

export const EDUCATION_DEFICIT_PRESETS: EducationPlacementPreset[] = [
  {
    id: 'kadikoy-goztepe',
    label: 'Kadıköy Göztepe',
    district_slug: 'kadikoy',
    neighborhood: 'Göztepe',
    default_name_prefix: 'Göztepe',
    lng: 29.0625,
    lat: 40.9794,
  },
  {
    id: 'besiktas-dikilitas',
    label: 'Beşiktaş Dikilitaş',
    district_slug: 'besiktas',
    neighborhood: 'Dikilitaş',
    default_name_prefix: 'Dikilitaş',
    lng: 29.0052,
    lat: 41.0538,
  },
  {
    id: 'fatih-karagumruk',
    label: 'Fatih Karagümrük',
    district_slug: 'fatih',
    neighborhood: 'Karagümrük',
    default_name_prefix: 'Karagümrük',
    lng: 28.9388,
    lat: 41.0242,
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

export function getEducationTypeLabelTr(facilityType?: string): string {
  if (!facilityType) return 'Eğitim Kurumu';
  return EDUCATION_TYPE_LABELS_TR[facilityType] ?? facilityType;
}

export function getEducationDistrictLabelTr(slug?: string): string {
  if (!slug) return 'İstanbul';
  return EDUCATION_DISTRICT_LABELS_TR[slug] ?? slug;
}

export function getFacilityColorMeta(
  facility: Pick<EducationFacility, 'facility_type' | 'status' | 'is_planned'>,
): { hex: string; rgb: [number, number, number] } {
  if (facility.is_planned) {
    return { hex: '#10b981', rgb: [16, 185, 129] };
  }
  const ft = String(facility.facility_type ?? '').toLowerCase();
  if (ft === 'university') {
    return { hex: '#8b5cf6', rgb: [139, 92, 246] };
  }
  if (ft === 'library') {
    return { hex: '#14b8a6', rgb: [20, 184, 166] };
  }
  const st = EDUCATION_STATUS_META[facility.status];
  if (st) return { hex: st.hex, rgb: st.rgb };
  return { hex: '#6366f1', rgb: [99, 102, 241] };
}

export function getClassSizeColorHex(avgClassSize: number, placedCount = 0): string {
  const val = safeNum(avgClassSize, 0);
  if (val >= 36) return '#f43f5e';
  if (val >= 31) return '#f59e0b';
  if (placedCount > 0 && val <= 29) return '#10b981';
  return '#6366f1';
}
