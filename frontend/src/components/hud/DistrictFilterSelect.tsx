import { useMemo } from 'react';
import type { QueryClient } from '@tanstack/react-query';
import { MapPin } from 'lucide-react';
import { useCommandStore } from '../../store/useCommandStore';
import { getDistrictNameTr, getDistrictsForCity } from '../../lib/districts';
import { cn } from '../../lib/utils';
import type { DistrictFeatureCollection } from '../../types';

/**
 * Look up a district's [lng, lat] center from any cached `['geo-districts', city]` query
 * so selecting any of the 39 Istanbul (or 25 Ankara) districts flies the 3D map camera directly to it.
 */
export function findDistrictCenterInCache(
  queryClient: QueryClient,
  citySlug: string,
  districtSlug: string,
): [number, number] | undefined {
  const entries = queryClient.getQueriesData<DistrictFeatureCollection>({
    queryKey: ['geo-districts', citySlug],
  });
  for (const [, fc] of entries) {
    const feat = fc?.features?.find((f) => f.properties?.slug === districtSlug);
    const center = feat?.properties?.center;
    if (
      Array.isArray(center) &&
      center.length >= 2 &&
      Number.isFinite(center[0]) &&
      Number.isFinite(center[1])
    ) {
      return [center[0], center[1]];
    }
  }
  return undefined;
}

export interface DistrictFilterSelectProps {
  value: string;
  onChange: (slug: string) => void;
  availableDistricts: string[];
  accentClass?: string;
  includeCitywide?: boolean;
}

const DEFAULT_ACCENT = 'border-cyan-400/55 bg-cyan-500/20 text-cyan-100';

export function DistrictFilterSelect({
  value,
  onChange,
  availableDistricts,
  accentClass = DEFAULT_ACCENT,
  includeCitywide = false,
}: DistrictFilterSelectProps) {
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const pilots = activeCity?.pilots ?? [];

  const pilotSlugSet = useMemo(() => new Set(pilots.map((p) => p.slug)), [pilots]);

  const sortedDistrictOptions = useMemo(() => {
    const cityDefaults = getDistrictsForCity(activeCitySlug).map((d) => d.slug);
    const merged = new Set<string>(cityDefaults);
    for (const raw of availableDistricts) {
      const slug = (raw || '').trim().toLowerCase();
      if (!slug || slug === 'all' || slug === 'citywide') continue;
      merged.add(slug);
    }
    return Array.from(merged)
      .map((slug) => ({
        slug,
        name: getDistrictNameTr(slug),
        isPilot: pilotSlugSet.has(slug),
      }))
      .sort((a, b) => a.name.localeCompare(b.name, 'tr'));
  }, [activeCitySlug, availableDistricts, pilotSlugSet]);

  const isCustomDistrictSelected =
    value !== 'all' && value !== 'citywide' && !pilotSlugSet.has(value);

  return (
    <div className="space-y-1.5">
      {/* Compact Quick-Filter Pills: Tümü + Flagship Pilots (+ optional Şehir Geneli) */}
      <div className="flex flex-wrap items-center gap-1">
        <button
          type="button"
          onClick={() => onChange('all')}
          className={cn(
            'rounded-lg border px-2 py-1 text-[10px] font-medium whitespace-nowrap transition cursor-pointer',
            value === 'all'
              ? accentClass
              : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:border-slate-600 hover:text-slate-200',
          )}
        >
          Tümü
        </button>

        {pilots.map((p) => {
          const active = value === p.slug;
          return (
            <button
              key={p.slug}
              type="button"
              onClick={() => onChange(p.slug)}
              className={cn(
                'rounded-lg border px-2 py-1 text-[10px] font-medium whitespace-nowrap transition cursor-pointer',
                active
                  ? accentClass
                  : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:border-slate-600 hover:text-slate-200',
              )}
            >
              {p.name}
            </button>
          );
        })}

        {includeCitywide && (
          <button
            type="button"
            onClick={() => onChange('citywide')}
            className={cn(
              'rounded-lg border px-2 py-1 text-[10px] font-medium whitespace-nowrap transition cursor-pointer',
              value === 'citywide'
                ? accentClass
                : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:border-slate-600 hover:text-slate-200',
            )}
          >
            Şehir Geneli
          </button>
        )}
      </div>

      {/* Full 39-Istanbul / 25-Ankara District Selector */}
      <div
        className={cn(
          'flex items-center gap-1.5 rounded-lg border px-2 py-1 transition',
          isCustomDistrictSelected
            ? accentClass
            : 'border-slate-800/90 bg-slate-950/75 text-slate-200 focus-within:border-cyan-400/50',
        )}
      >
        <MapPin className="h-3 w-3 shrink-0 opacity-80" />
        <select
          aria-label="İlçe Filtresi"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="w-full min-w-0 bg-transparent text-[11px] font-medium text-inherit outline-none cursor-pointer"
        >
          <option value="all" className="bg-slate-950 text-slate-100">
            Tüm İlçeler ({sortedDistrictOptions.length} İlçe)
          </option>
          {includeCitywide && (
            <option value="citywide" className="bg-slate-950 text-slate-100">
              Şehir Geneli (Pilot Dışı)
            </option>
          )}
          {sortedDistrictOptions.map((d) => (
            <option key={d.slug} value={d.slug} className="bg-slate-950 text-slate-100">
              {d.name}
              {d.isPilot ? ' ★' : ''}
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
