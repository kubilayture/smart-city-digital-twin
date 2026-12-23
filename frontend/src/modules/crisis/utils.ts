import type { DomainKey } from '../../types';
import type { CrisisRiskLevel } from './types';

export const CRISIS_DOMAIN_ORDER: DomainKey[] = [
  'water',
  'traffic',
  'energy',
  'health',
  'education',
];

export interface CrisisDomainMeta {
  key: DomainKey;
  label: string;
  shortLabel: string;
  tag: string;
  hex: string;
  rgb: [number, number, number];
  badgeClass: string;
  ringBgClass: string;
}

export const CRISIS_DOMAIN_META: Record<DomainKey, CrisisDomainMeta> = {
  water: {
    key: 'water',
    label: 'Su Şebekesi',
    shortLabel: 'Su',
    tag: '[SU]',
    hex: '#06b6d4',
    rgb: [6, 182, 212],
    badgeClass: 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200',
    ringBgClass: 'bg-cyan-500/15',
  },
  traffic: {
    key: 'traffic',
    label: 'Ulaşım',
    shortLabel: 'Ulaşım',
    tag: '[ULAŞIM]',
    hex: '#f59e0b',
    rgb: [245, 158, 11],
    badgeClass: 'border-amber-400/50 bg-amber-500/20 text-amber-200',
    ringBgClass: 'bg-amber-500/15',
  },
  energy: {
    key: 'energy',
    label: 'Enerji',
    shortLabel: 'Enerji',
    tag: '[ENERJİ]',
    hex: '#a855f7',
    rgb: [168, 85, 247],
    badgeClass: 'border-purple-400/50 bg-purple-500/20 text-purple-200',
    ringBgClass: 'bg-purple-500/15',
  },
  health: {
    key: 'health',
    label: 'Sağlık',
    shortLabel: 'Sağlık',
    tag: '[SAĞLIK]',
    hex: '#f43f5e',
    rgb: [244, 63, 94],
    badgeClass: 'border-rose-400/50 bg-rose-500/20 text-rose-200',
    ringBgClass: 'bg-rose-500/15',
  },
  education: {
    key: 'education',
    label: 'Eğitim',
    shortLabel: 'Eğitim',
    tag: '[EĞİTİM]',
    hex: '#6366f1',
    rgb: [99, 102, 241],
    badgeClass: 'border-indigo-400/50 bg-indigo-500/20 text-indigo-200',
    ringBgClass: 'bg-indigo-500/15',
  },
};

export const CRISIS_RISK_META: Record<
  CrisisRiskLevel,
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
    badgeClass: 'border-emerald-400/50 bg-emerald-500/18 text-emerald-200',
  },
  elevated: {
    label: 'Yükselmiş',
    shortTag: 'YÜKSELMİŞ',
    hex: '#f59e0b',
    rgb: [245, 158, 11],
    badgeClass: 'border-amber-400/55 bg-amber-500/20 text-amber-200',
  },
  high: {
    label: 'Yüksek Risk',
    shortTag: 'YÜKSEK',
    hex: '#f97316',
    rgb: [249, 115, 22],
    badgeClass: 'border-orange-400/60 bg-orange-500/22 text-orange-100',
  },
  critical: {
    label: 'Kritik Kriz',
    shortTag: 'KRİTİK',
    hex: '#f43f5e',
    rgb: [244, 63, 94],
    badgeClass: 'border-rose-400/65 bg-rose-500/25 text-rose-100',
  },
};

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

export function getCrisisDomainMeta(domain?: string): CrisisDomainMeta {
  const key = String(domain ?? '').toLowerCase() as DomainKey;
  return CRISIS_DOMAIN_META[key] ?? CRISIS_DOMAIN_META.energy;
}

export function getCrisisRiskMeta(level?: string) {
  const normalized = String(level ?? 'normal').toLowerCase() as CrisisRiskLevel;
  return CRISIS_RISK_META[normalized] ?? CRISIS_RISK_META.normal;
}

export function getRiskScoreColorHex(score: number): string {
  const s = safeNum(score, 0);
  if (s >= 70) return '#f43f5e';
  if (s >= 48) return '#f97316';
  if (s >= 25) return '#f59e0b';
  return '#10b981';
}

export function getSeverityBadgeMeta(severity?: string): {
  label: string;
  badgeClass: string;
  hex: string;
} {
  const s = String(severity ?? 'normal').toLowerCase();
  if (s === 'critical') {
    return {
      label: 'KRİTİK',
      badgeClass: 'border-rose-400/65 bg-rose-500/25 text-rose-100',
      hex: '#f43f5e',
    };
  }
  if (s === 'high') {
    return {
      label: 'YÜKSEK',
      badgeClass: 'border-orange-400/60 bg-orange-500/22 text-orange-100',
      hex: '#f97316',
    };
  }
  if (s === 'elevated' || s === 'medium' || s === 'warning') {
    return {
      label: 'ORTA',
      badgeClass: 'border-amber-400/55 bg-amber-500/20 text-amber-200',
      hex: '#f59e0b',
    };
  }
  return {
    label: 'NORMAL',
    badgeClass: 'border-emerald-400/50 bg-emerald-500/18 text-emerald-200',
    hex: '#10b981',
  };
}

export function getDistrictFocusLabelTr(slug?: string): string {
  const s = String(slug ?? '').toLowerCase();
  if (s === 'besiktas') return 'Beşiktaş';
  if (s === 'kadikoy') return 'Kadıköy';
  if (s === 'fatih') return 'Fatih';
  if (s === 'cankaya') return 'Çankaya';
  if (s === 'yenimahalle') return 'Yenimahalle';
  if (s === 'ankara') return 'Tüm Ankara';
  if (s === 'istanbul' || s === 'citywide' || s === 'all') return 'Tüm İstanbul';
  return slug || 'Şehir Geneli';
}

export function getPresetShortBarLabel(preset: { id: string; short_title?: string; name: string }): string {
  if (preset.short_title && preset.short_title.trim().length > 0) {
    return preset.short_title;
  }
  const lower = `${preset.id} ${preset.name}`.toLowerCase();
  if (lower.includes('besiktas') || lower.includes('beşiktaş')) return 'Beşiktaş Kaskad';
  if (lower.includes('kadikoy') || lower.includes('kadıköy')) return 'Kadıköy İsale+Yol';
  if (lower.includes('fatih') || lower.includes('heat') || lower.includes('sıcak')) return 'Fatih Sıcak';
  if (lower.includes('marmara') || lower.includes('deprem') || lower.includes('quake')) return 'Marmara 6.2';
  return preset.name.slice(0, 18);
}
