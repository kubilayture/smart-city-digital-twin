/**
 * Complete Turkish district display-name registry for Istanbul (39 districts)
 * and Ankara (25 districts), plus consistent Turkish number formatters.
 */

export const ISTANBUL_DISTRICTS_TR: Record<string, string> = {
  adalar: 'Adalar',
  arnavutkoy: 'Arnavutköy',
  atasehir: 'Ataşehir',
  avcilar: 'Avcılar',
  bagcilar: 'Bağcılar',
  bahcelievler: 'Bahçelievler',
  bakirkoy: 'Bakırköy',
  basaksehir: 'Başakşehir',
  bayrampasa: 'Bayrampaşa',
  besiktas: 'Beşiktaş',
  beykoz: 'Beykoz',
  beylikduzu: 'Beylikdüzü',
  beyoglu: 'Beyoğlu',
  buyukcekmece: 'Büyükçekmece',
  catalca: 'Çatalca',
  cekmekoy: 'Çekmeköy',
  esenler: 'Esenler',
  esenyurt: 'Esenyurt',
  eyupsultan: 'Eyüpsultan',
  fatih: 'Fatih',
  gaziosmanpasa: 'Gaziosmanpaşa',
  gungoren: 'Güngören',
  kadikoy: 'Kadıköy',
  kagithane: 'Kağıthane',
  kartal: 'Kartal',
  kucukcekmece: 'Küçükçekmece',
  maltepe: 'Maltepe',
  pendik: 'Pendik',
  sancaktepe: 'Sancaktepe',
  sariyer: 'Sarıyer',
  sile: 'Şile',
  silivri: 'Silivri',
  sisli: 'Şişli',
  sultanbeyli: 'Sultanbeyli',
  sultangazi: 'Sultangazi',
  tuzla: 'Tuzla',
  umraniye: 'Ümraniye',
  uskudar: 'Üsküdar',
  zeytinburnu: 'Zeytinburnu',
};

export const ANKARA_DISTRICTS_TR: Record<string, string> = {
  altindag: 'Altındağ',
  cankaya: 'Çankaya',
  yenimahalle: 'Yenimahalle',
  kecioren: 'Keçiören',
  mamak: 'Mamak',
  etimesgut: 'Etimesgut',
  sincan: 'Sincan',
  golbasi: 'Gölbaşı',
  pursaklar: 'Pursaklar',
  kahramankazan: 'Kahramankazan',
  polatli: 'Polatlı',
  cubuk: 'Çubuk',
  beypazari: 'Beypazarı',
  elmadag: 'Elmadağ',
  akyurt: 'Akyurt',
  sereflikochisar: 'Şereflikoçhisar',
  bala: 'Balâ',
  haymana: 'Haymana',
  kizilcahamam: 'Kızılcahamam',
  nallihan: 'Nallıhan',
  ayas: 'Ayaş',
  gudul: 'Güdül',
  camlidere: 'Çamlıdere',
  kalecik: 'Kalecik',
  evren: 'Evren',
};

export const SPECIAL_SCOPE_LABELS_TR: Record<string, string> = {
  all: 'Tümü',
  citywide: 'Şehir Geneli',
  istanbul: 'İstanbul Geneli',
  ankara: 'Ankara Geneli',
};

export const ALL_DISTRICTS_TR: Record<string, string> = {
  ...SPECIAL_SCOPE_LABELS_TR,
  ...ISTANBUL_DISTRICTS_TR,
  ...ANKARA_DISTRICTS_TR,
};

export interface DistrictEntry {
  slug: string;
  name: string;
}

export const ISTANBUL_ALL_DISTRICTS: DistrictEntry[] = Object.entries(ISTANBUL_DISTRICTS_TR)
  .map(([slug, name]) => ({ slug, name }))
  .sort((a, b) => a.name.localeCompare(b.name, 'tr'));

export const ANKARA_ALL_DISTRICTS: DistrictEntry[] = Object.entries(ANKARA_DISTRICTS_TR)
  .map(([slug, name]) => ({ slug, name }))
  .sort((a, b) => a.name.localeCompare(b.name, 'tr'));

export function getDistrictsForCity(citySlug?: string | null): DistrictEntry[] {
  const key = (citySlug || 'istanbul').trim().toLowerCase();
  if (key === 'ankara') return ANKARA_ALL_DISTRICTS;
  return ISTANBUL_ALL_DISTRICTS;
}

/**
 * Resolve any district slug (Istanbul 39, Ankara 25, or special scope)
 * to its proper Turkish display name with full diacritics.
 */
export function getDistrictNameTr(slug?: string | null): string {
  if (!slug) return 'İstanbul';
  const raw = slug.trim();
  if (!raw) return 'İstanbul';
  const key = raw.toLowerCase();
  if (key in ALL_DISTRICTS_TR) {
    return ALL_DISTRICTS_TR[key];
  }
  // Fallback: format unknown slug cleanly with Turkish title casing
  return raw
    .split(/[-_\s]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toLocaleUpperCase('tr-TR') + part.slice(1))
    .join(' ');
}

/**
 * Consistent Turkish locale number formatter with safe NaN/Infinity guards.
 */
export function fmtTr(val: number, decimals = 0): string {
  if (typeof val !== 'number' || !Number.isFinite(val)) return '—';
  return new Intl.NumberFormat('tr-TR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(val);
}

/**
 * Compact Turkish formatter for large counts (e.g. 1,25M / 48,2B).
 */
export function fmtTrCompact(val: number): string {
  if (typeof val !== 'number' || !Number.isFinite(val)) return '—';
  const abs = Math.abs(val);
  if (abs >= 1_000_000) return `${fmtTr(val / 1_000_000, 2)}M`;
  if (abs >= 1_000) return `${fmtTr(val / 1_000, 1)}B`;
  return fmtTr(val, 0);
}
