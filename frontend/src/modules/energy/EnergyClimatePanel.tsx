import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Crosshair, Flame, Leaf, MapPin, RotateCcw, Sun, ThermometerSun } from 'lucide-react';
import { requestJson } from '../../lib/httpClient';
import { cn, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { invalidateDomainQueries } from '../../lib/queryInvalidation';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { useEnergyStore, type ClimateInterventionType } from './useEnergyStore';

export interface ClimateUhiStatus {
  city: string;
  active: boolean;
  ambient_temp_c: number;
  solar_radiation_wm2: number;
  heat_zones: {
    id: string;
    name: string;
    district_slug: string;
    lng: number;
    lat: number;
    base_anomaly_c: number;
    effective_anomaly_c: number;
    cooling_applied_c: number;
    surface_temp_c: number;
    radius_m: number;
  }[];
  interventions: {
    id: string;
    type: ClimateInterventionType;
    label: string;
    name: string;
    lng: number;
    lat: number;
    radius_m: number;
    cooling_c: number;
    solar_mw: number;
    total_relief_mw: number;
    annual_co2_tons: number;
    cost_m_tl: number;
    hex: string;
  }[];
  summary: {
    interventions_count: number;
    max_uhi_anomaly_c: number;
    avg_cooling_c: number;
    solar_generated_mw: number;
    hvac_relief_mw: number;
    total_grid_relief_mw: number;
    annual_mwh_saved: number;
    annual_co2_tons: number;
    annual_savings_m_tl: number;
    total_capex_m_tl: number;
  };
}

export const fetchClimateUhiStatus = (): Promise<ClimateUhiStatus> =>
  requestJson<ClimateUhiStatus>('/energy/climate/status', undefined, 'Climate API');

const INTERVENTION_TABS: { id: ClimateInterventionType; label: string; desc: string }[] = [
  { id: 'solar_pv', label: 'Çatı GES', desc: '+5.2 MW · -0.5°C' },
  { id: 'urban_park', label: 'Kent Parkı', desc: '-1.6°C · -2.4 MW' },
  { id: 'cool_roof', label: 'Soğuk Çatı', desc: '-1.1°C · -1.9 MW' },
];

export function EnergyClimatePanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const climatePinMode = useEnergyStore((s) => s.climatePinMode);
  const toggleClimatePinMode = useEnergyStore((s) => s.toggleClimatePinMode);
  const setClimatePinMode = useEnergyStore((s) => s.setClimatePinMode);
  const interventionType = useEnergyStore((s) => s.climateInterventionType);
  const setInterventionType = useEnergyStore((s) => s.setClimateInterventionType);
  const safeFlyTo = useSafeFlyTo();

  const { data } = useQuery({
    queryKey: ['energy-climate-status', activeCitySlug],
    queryFn: fetchClimateUhiStatus,
    staleTime: 15_000,
  });

  const placeMutation = useMutation({
    mutationFn: (payload: { lng: number; lat: number; intervention_type: string; name?: string }) =>
      requestJson<ClimateUhiStatus>(
        '/energy/climate/intervene',
        { method: 'POST', body: JSON.stringify(payload) },
        'Climate API',
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(['energy-climate-status', activeCitySlug], updated);
      setClimatePinMode(false);
      invalidateDomainQueries(queryClient, 'energy', activeCitySlug);
    },
  });

  const resetMutation = useMutation({
    mutationFn: () =>
      requestJson<ClimateUhiStatus>(
        '/energy/climate/reset',
        { method: 'POST', body: JSON.stringify({}) },
        'Climate API',
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(['energy-climate-status', activeCitySlug], updated);
      setClimatePinMode(false);
      invalidateDomainQueries(queryClient, 'energy', activeCitySlug);
    },
  });

  const summary = data?.summary;
  const zones = data?.heat_zones ?? [];
  const interventions = data?.interventions ?? [];
  const isPending = placeMutation.isPending || resetMutation.isPending;

  return (
    <div className="space-y-3">
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <ThermometerSun className="h-4 w-4 text-amber-400" />
            <h3 className="text-xs font-bold text-slate-100">
              Kentsel Isı Adası (UHI) &amp; Çatı GES / Yeşil
            </h3>
          </div>
          <span className="rounded border border-amber-400/40 bg-amber-500/15 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-amber-200">
            {data ? `${data.ambient_temp_c.toFixed(1)}°C` : '—'}
          </span>
        </div>

        {/* 3 Intervention Type Buttons */}
        <div className="mt-2.5 grid grid-cols-3 gap-1">
          {INTERVENTION_TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setInterventionType(t.id)}
              className={cn(
                'rounded-lg border px-1.5 py-1.5 text-center transition cursor-pointer',
                interventionType === t.id
                  ? 'border-emerald-400/65 bg-emerald-500/20 text-emerald-100'
                  : 'border-slate-800 bg-slate-950/65 text-slate-400 hover:text-slate-200',
              )}
            >
              <div className="flex items-center justify-center gap-1 text-[10px] font-semibold">
                {t.id === 'solar_pv' ? (
                  <Sun className="h-3 w-3 text-amber-300" />
                ) : t.id === 'urban_park' ? (
                  <Leaf className="h-3 w-3 text-emerald-300" />
                ) : (
                  <Flame className="h-3 w-3 text-sky-300" />
                )}
                <span>{t.label}</span>
              </div>
              <div className="mt-0.5 font-mono text-[8.5px] opacity-80">{t.desc}</div>
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={toggleClimatePinMode}
          className={cn(
            'mt-2 flex w-full items-center justify-center gap-1.5 rounded-xl border px-3 py-2 text-[11px] font-semibold transition cursor-pointer',
            climatePinMode
              ? 'border-emerald-300/80 bg-emerald-500/28 text-emerald-50'
              : 'border-emerald-400/50 bg-emerald-500/16 text-emerald-100 hover:bg-emerald-500/26',
          )}
        >
          <Crosshair className={cn('h-3.5 w-3.5', climatePinMode && 'animate-pulse')} />
          <span>
            {climatePinMode
              ? 'Haritada Bir Isı Odağına Tıklayın'
              : 'Haritadan Müdahale Yerleştir'}
          </span>
        </button>

        {/* Quick-Place on Top 3 Hottest UHI Zones */}
        {zones.length > 0 && (
          <div className="mt-2.5">
            <div className="mb-1 text-[9.5px] font-semibold uppercase text-slate-400">
              En Sıcak 3 Isı Adası Odağı (Tek Tıkla Uygula)
            </div>
            <div className="space-y-1">
              {zones.slice(0, 3).map((z) => (
                <button
                  key={z.id}
                  type="button"
                  disabled={isPending}
                  onClick={() => {
                    safeFlyTo(z.lng, z.lat, { zoom: 14.0, pitch: 54 });
                    placeMutation.mutate({
                      lng: z.lng,
                      lat: z.lat,
                      intervention_type: interventionType,
                      name: `${z.name} Müdahalesi`,
                    });
                  }}
                  className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/65 px-2 py-1.5 text-left hover:border-amber-400/50 cursor-pointer"
                >
                  <span className="flex min-w-0 items-center gap-1 text-[10.5px] font-medium text-slate-100">
                    <MapPin className="h-2.5 w-2.5 shrink-0 text-orange-400" />
                    <span className="truncate">{z.name}</span>
                  </span>
                  <span className="shrink-0 font-mono text-[9.5px] font-bold text-orange-300">
                    +{z.effective_anomaly_c.toFixed(1)}°C ({z.surface_temp_c.toFixed(1)}°C)
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}

        {interventions.length > 0 && (
          <button
            type="button"
            disabled={isPending}
            onClick={() => resetMutation.mutate()}
            className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/75 py-1 text-[10.5px] font-semibold text-slate-300 hover:text-white cursor-pointer"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Tüm İklim Müdahalelerini Sıfırla</span>
          </button>
        )}
      </div>

      {/* Live Impact KPIs */}
      {summary && (
        <div className="hud-card rounded-xl p-3 space-y-2">
          <div className="grid grid-cols-2 gap-1.5">
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Şebeke Pik Rahatlaması</div>
              <div className="font-mono text-xs font-bold text-emerald-300 tabular-nums">
                -{summary.total_grid_relief_mw.toFixed(1)} MW
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Ort. Soğutma Etkisi</div>
              <div className="font-mono text-xs font-bold text-sky-300 tabular-nums">
                -{summary.avg_cooling_c.toFixed(2)}°C
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Yıllık CO₂ Azaltımı</div>
              <div className="font-mono text-xs font-bold text-emerald-200 tabular-nums">
                {formatNumber(summary.annual_co2_tons)} ton
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5">
              <div className="text-[9px] text-slate-400">Yıllık Elektrik Tasarrufu</div>
              <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
                {summary.annual_savings_m_tl.toFixed(1)}M TL/yıl
              </div>
            </div>
          </div>

          {interventions.length > 0 && (
            <div className="hud-scroll max-h-[140px] space-y-1 overflow-y-auto pr-0.5">
              {interventions.map((iv) => (
                <button
                  key={iv.id}
                  type="button"
                  onClick={() => safeFlyTo(iv.lng, iv.lat, { zoom: 14.5, pitch: 55 })}
                  className="flex w-full items-center justify-between gap-2 rounded-lg border border-emerald-400/35 bg-emerald-950/30 px-2 py-1 text-left cursor-pointer"
                >
                  <span className="truncate text-[10px] font-semibold text-emerald-100">
                    {iv.name}
                  </span>
                  <span className="shrink-0 font-mono text-[9.5px] text-amber-200">
                    -{iv.total_relief_mw.toFixed(1)} MW
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
