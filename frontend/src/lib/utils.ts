import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import type { DistrictProperties, DomainKey, ModuleId } from '../types';

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export interface ModuleMeta {
  id: ModuleId;
  label: string;
  shortLabel: string;
  description: string;
  domain: DomainKey;
  colorHex: string;
  accentRgb: [number, number, number];
  glowClass: string;
  unit: string;
  metricLabel: string;
  phaseNote: string;
}

export const MODULE_CONFIGS: Record<ModuleId, ModuleMeta> = {
  overview: {
    id: 'overview',
    label: 'Genel Bakış',
    shortLabel: 'Genel',
    description: 'Tüm ilçeler gerçek zamanlı dijital ikiz özeti',
    domain: 'traffic',
    colorHex: '#38bdf8',
    accentRgb: [56, 189, 248],
    glowClass: 'text-sky-400',
    unit: 'Endeks',
    metricLabel: 'Bileşik Şehir Yükü',
    phaseNote: 'Canlı Telemetri Aktif',
  },
  water: {
    id: 'water',
    label: 'Su (İSKİ)',
    shortLabel: 'Su',
    description: 'Baraj doluluk, şebeke basıncı ve ilçe su tüketimi',
    domain: 'water',
    colorHex: '#06b6d4',
    accentRgb: [6, 182, 212],
    glowClass: 'text-cyan-400',
    unit: 'm³/gün',
    metricLabel: 'Günlük Su Tüketimi',
    phaseNote: 'Faz 1: Hidrolik & Baraj Simülasyonu',
  },
  traffic: {
    id: 'traffic',
    label: 'Ulaşım',
    shortLabel: 'Ulaşım',
    description: 'Trafik yoğunluk indeksi, koridor akışı ve toplu taşıma',
    domain: 'traffic',
    colorHex: '#f59e0b',
    accentRgb: [245, 158, 11],
    glowClass: 'text-amber-400',
    unit: '%',
    metricLabel: 'Trafik Yoğunluğu',
    phaseNote: 'Faz 2: Mikro-Akış & Kavşak Optimizasyonu',
  },
  energy: {
    id: 'energy',
    label: 'Enerji',
    shortLabel: 'Enerji',
    description: 'Şebeke yükü, yenilenebilir üretim ve trafo dengesi',
    domain: 'energy',
    colorHex: '#a855f7',
    accentRgb: [168, 85, 247],
    glowClass: 'text-purple-400',
    unit: 'MW',
    metricLabel: 'Anlık Enerji Yükü',
    phaseNote: 'Faz 3: Akıllı Şebeke & Kesinti Kestirimi',
  },
  health: {
    id: 'health',
    label: 'Sağlık',
    shortLabel: 'Sağlık',
    description: 'Hastane kapasitesi, acil erişim ve 112 yanıt süreleri',
    domain: 'health',
    colorHex: '#10b981',
    accentRgb: [16, 185, 129],
    glowClass: 'text-emerald-400',
    unit: 'Tesis',
    metricLabel: 'Sağlık Tesisleri',
    phaseNote: 'Faz 4: Acil Müdahale & Kapasite Planlama',
  },
  education: {
    id: 'education',
    label: 'Eğitim',
    shortLabel: 'Eğitim',
    description: 'Okul kapasitesi, erişilebilirlik ve nüfus projeksiyonu',
    domain: 'education',
    colorHex: '#6366f1',
    accentRgb: [99, 102, 241],
    glowClass: 'text-indigo-400',
    unit: 'Okul',
    metricLabel: 'Eğitim Kurumları',
    phaseNote: 'Faz 5: Kampüs & Erişilebilirlik Analizi',
  },
  crisis: {
    id: 'crisis',
    label: 'Çapraz Kriz',
    shortLabel: 'Kriz',
    description: 'Çoklu altyapı kaskad etkisi ve afet senaryo yönetimi',
    domain: 'energy',
    colorHex: '#f43f5e',
    accentRgb: [244, 63, 94],
    glowClass: 'text-rose-400',
    unit: 'Risk',
    metricLabel: 'Kaskad Risk Skoru',
    phaseNote: 'Faz 6: Çoklu Altyapı Afet Simülatörü',
  },
};

export function getModuleLabel(moduleId: ModuleId, waterAgency?: string): string {
  if (moduleId === 'water') {
    return waterAgency ? `Su (${waterAgency})` : 'Su Şebekesi';
  }
  return MODULE_CONFIGS[moduleId].label;
}

export const DOMAIN_LABELS: Record<string, string> = {
  water: 'Su Şebekesi',
  traffic: 'Ulaşım',
  energy: 'Enerji',
  health: 'Sağlık',
  education: 'Eğitim',
  crisis: 'Çapraz Kriz',
  overview: 'Genel',
};

export function getDistrictMetricValue(
  district: DistrictProperties,
  moduleId: ModuleId,
): { value: number; formatted: string; normalized: number } {
  const m = district.metrics;
  switch (moduleId) {
    case 'water': {
      const val = m?.water_usage_m3 ?? 0;
      return {
        value: val,
        formatted: `${formatCompact(val)} m³`,
        normalized: clamp01(val / 160000),
      };
    }
    case 'traffic': {
      const val = m?.traffic_index ?? 0;
      return {
        value: val,
        formatted: `%${Math.round(val)}`,
        normalized: clamp01(val / 100),
      };
    }
    case 'energy': {
      const val = m?.energy_mw ?? 0;
      return {
        value: val,
        formatted: `${val.toFixed(1)} MW`,
        normalized: clamp01(val / 320),
      };
    }
    case 'health': {
      const val = m?.hospital_count ?? 0;
      return {
        value: val,
        formatted: `${val} Hastane`,
        normalized: clamp01(val / 28),
      };
    }
    case 'education': {
      const val = m?.school_count ?? 0;
      return {
        value: val,
        formatted: `${val} Okul`,
        normalized: clamp01(val / 260),
      };
    }
    case 'crisis': {
      // Composite stress index combining traffic, energy and water demand
      const tNorm = clamp01((m?.traffic_index ?? 45) / 100);
      const eNorm = clamp01((m?.energy_mw ?? 120) / 320);
      const wNorm = clamp01((m?.water_usage_m3 ?? 65000) / 160000);
      const score = Math.round((tNorm * 0.4 + eNorm * 0.35 + wNorm * 0.25) * 100);
      return {
        value: score,
        formatted: `${score}/100`,
        normalized: clamp01(score / 100),
      };
    }
    case 'overview':
    default: {
      const tNorm = clamp01((m?.traffic_index ?? 50) / 100);
      const popNorm = clamp01((district.population ?? 350000) / 950000);
      const score = Math.round((tNorm * 0.55 + popNorm * 0.45) * 100);
      return {
        value: score,
        formatted: `${score} idx`,
        normalized: clamp01(score / 100),
      };
    }
  }
}

export function clamp01(n: number): number {
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(1, n));
}

export function formatNumber(n: number, decimals = 0): string {
  if (!Number.isFinite(n)) return '—';
  return new Intl.NumberFormat('tr-TR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(n);
}

export function formatCompact(n: number): string {
  if (!Number.isFinite(n)) return '—';
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2).replace('.', ',')}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1).replace('.', ',')}B`;
  return formatNumber(n);
}

export function formatTimeShort(iso?: string | null): string {
  if (!iso) return '--:--';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(11, 16) || '--:--';
  return d.toLocaleTimeString('tr-TR', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Europe/Istanbul',
  });
}

export function formatIstanbulClock(date: Date): { time: string; dateStr: string } {
  const time = date.toLocaleTimeString('tr-TR', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    timeZone: 'Europe/Istanbul',
  });
  const dateStr = date.toLocaleDateString('tr-TR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: 'Europe/Istanbul',
  });
  return { time, dateStr };
}

export function normalizeSeverity(raw?: string): 'critical' | 'warning' | 'info' {
  const v = (raw || '').toLowerCase();
  if (v === 'critical' || v === 'high' || v === 'error' || v === 'kritik') return 'critical';
  if (v === 'warning' || v === 'medium' || v === 'warn' || v === 'uyarı') return 'warning';
  return 'info';
}

export function severityLabelTr(severity: 'critical' | 'warning' | 'info'): string {
  if (severity === 'critical') return 'Kritik';
  if (severity === 'warning') return 'Uyarı';
  return 'Bilgi';
}
