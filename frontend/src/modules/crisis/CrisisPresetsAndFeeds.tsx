import { CloudSun, Play, Sparkles, Wind } from 'lucide-react';
import { fetchLiveAirQuality, fetchLiveSeismic, fetchLiveWeather } from '../../lib/api';
import { cn } from '../../lib/utils';
import { getCrisisDomainMeta, getSeverityBadgeMeta } from './utils';
import type { CascadePreset } from './types';

type LiveWeatherData = Awaited<ReturnType<typeof fetchLiveWeather>>;
type LiveSeismicData = Awaited<ReturnType<typeof fetchLiveSeismic>>;
type LiveAqiData = Awaited<ReturnType<typeof fetchLiveAirQuality>>;

interface CrisisPresetsAndFeedsProps {
  cityName: string;
  presets: CascadePreset[];
  activePresetId: string | null;
  isMutating: boolean;
  liveWeather?: LiveWeatherData;
  liveSeismic?: LiveSeismicData;
  liveAqi?: LiveAqiData;
  onRunPreset: (preset: CascadePreset) => void;
  onApplyEnergyMultiplier: (multiplier: number) => void;
  onFlyToSeismicEvent: (lng: number, lat: number) => void;
}

export function CrisisPresetsAndFeeds({
  cityName,
  presets,
  activePresetId,
  isMutating,
  liveWeather,
  liveSeismic,
  liveAqi,
  onRunPreset,
  onApplyEnergyMultiplier,
  onFlyToSeismicEvent,
}: CrisisPresetsAndFeedsProps) {
  return (
    <>
      {/* City Cross-Module Crisis Drills */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5 text-rose-400" />
            <h3 className="text-xs font-semibold text-slate-100">
              {cityName} Çapraz Kriz Tatbikatları
            </h3>
          </div>
          <span className="rounded bg-rose-500/15 px-1.5 py-0.5 font-mono text-[9.5px] text-rose-300">
            {presets.length} senaryo
          </span>
        </div>

        <div className="mt-2.5 space-y-2">
          {presets.length === 0 ? (
            <div className="space-y-2">
              <div className="h-16 animate-pulse rounded-lg bg-slate-900/70" />
              <div className="h-16 animate-pulse rounded-lg bg-slate-900/70" />
            </div>
          ) : (
            presets.map((preset) => {
              const isRunningThis = activePresetId === preset.id;
              const sevMeta = getSeverityBadgeMeta(preset.severity);
              return (
                <div
                  key={preset.id}
                  className={cn(
                    'rounded-xl border p-2.5 transition-all',
                    isRunningThis
                      ? 'border-rose-400/65 bg-rose-500/16 shadow-[0_0_18px_rgba(244,63,94,0.2)]'
                      : 'border-slate-800/90 bg-slate-950/65 hover:border-rose-400/35',
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="truncate text-[11.5px] font-bold text-slate-100">
                          {preset.short_title || preset.name}
                        </span>
                        <span
                          className={cn(
                            'shrink-0 rounded border px-1 py-0.5 font-mono text-[8.5px] font-bold',
                            sevMeta.badgeClass,
                          )}
                        >
                          {sevMeta.label}
                        </span>
                      </div>
                      <p className="mt-0.5 line-clamp-2 text-[10px] leading-snug text-slate-400">
                        {preset.description}
                      </p>
                    </div>
                  </div>

                  <div className="mt-2 flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1">
                      {(preset.domains_involved ?? []).map((dom) => {
                        const dm = getCrisisDomainMeta(dom);
                        return (
                          <span
                            key={dom}
                            className={cn(
                              'rounded border px-1.5 py-0.5 text-[9px] font-semibold',
                              dm.badgeClass,
                            )}
                          >
                            {dm.shortLabel}
                          </span>
                        );
                      })}
                    </div>

                    <button
                      type="button"
                      disabled={isMutating}
                      onClick={() => onRunPreset(preset)}
                      className={cn(
                        'inline-flex shrink-0 items-center gap-1 rounded-lg border px-2 py-1 text-[10px] font-semibold transition disabled:opacity-50 cursor-pointer',
                        isRunningThis
                          ? 'border-rose-300/75 bg-rose-500/35 text-white'
                          : 'border-rose-400/50 bg-rose-500/20 text-rose-100 hover:bg-rose-500/35',
                      )}
                    >
                      <Play className="h-2.5 w-2.5 fill-current" />
                      <span>{isRunningThis ? 'Aktif' : 'Tatbikatı Başlat'}</span>
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Live Weather, EAQI & EMSC Seismic Feeds */}
      {(liveWeather || liveSeismic) && (
        <div className="hud-card rounded-xl p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <CloudSun className="h-3.5 w-3.5 text-cyan-300" />
              <h3 className="text-xs font-semibold text-slate-100">
                Canlı Meteoroloji &amp; Sismik Akış
              </h3>
            </div>
            <span className="rounded border border-emerald-400/40 bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[9px] font-bold text-emerald-300">
              GERÇEK VERİ
            </span>
          </div>

          {liveWeather && (
            <div className="mt-2 rounded-lg border border-cyan-500/20 bg-slate-950/65 p-2">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-base font-bold text-cyan-200 tabular-nums">
                    {liveWeather.temperature_c.toFixed(1)}°C
                  </span>
                  <span className="text-[11px] font-medium text-slate-200">
                    {liveWeather.weather_label_tr}
                  </span>
                </div>
                <span className="flex items-center gap-1 font-mono text-[10px] text-slate-400">
                  <Wind className="h-3 w-3 text-sky-400" />
                  {liveWeather.wind_kmh.toFixed(0)} km/s · %{liveWeather.humidity_pct}
                </span>
              </div>
              {liveWeather.infra_coupling && (
                <div className="mt-1.5 flex items-center justify-between gap-2 border-t border-slate-800/80 pt-1.5">
                  <span className="text-[10px] text-slate-400">
                    {liveWeather.infra_coupling.stress_note}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      onApplyEnergyMultiplier(
                        liveWeather.infra_coupling?.recommended_energy_multiplier ?? 1,
                      )
                    }
                    className="shrink-0 rounded border border-purple-400/45 bg-purple-500/20 px-1.5 py-0.5 font-mono text-[9.5px] font-semibold text-purple-200 hover:bg-purple-500/35 cursor-pointer"
                  >
                    Enerji ×{liveWeather.infra_coupling.recommended_energy_multiplier.toFixed(2)}
                  </button>
                </div>
              )}
            </div>
          )}

          {liveAqi && (
            <div className="mt-2 rounded-lg border border-emerald-500/20 bg-slate-950/65 p-2">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <span className="text-[10.5px] font-semibold text-slate-200">
                    Canlı Hava Kalitesi (EAQI)
                  </span>
                  <span
                    className={cn(
                      'rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold',
                      liveAqi.tone === 'rose'
                        ? 'border-rose-400/50 bg-rose-500/20 text-rose-200'
                        : liveAqi.tone === 'amber'
                          ? 'border-amber-400/50 bg-amber-500/20 text-amber-200'
                          : 'border-emerald-400/45 bg-emerald-500/15 text-emerald-200',
                    )}
                  >
                    {liveAqi.european_aqi} · {liveAqi.category_tr}
                  </span>
                </div>
                <span className="font-mono text-[9.5px] text-slate-400">
                  PM2.5 {liveAqi.pm2_5} · PM10 {liveAqi.pm10}
                </span>
              </div>
              <p className="mt-1 text-[10px] text-slate-400">{liveAqi.advisory_tr}</p>
            </div>
          )}

          {liveSeismic && (
            <div className="mt-2 space-y-1">
              <div className="flex items-center justify-between text-[10px] text-slate-400">
                <span>Bölgesel Depremler ({liveSeismic.source})</span>
                <span className="font-mono text-rose-300">
                  {liveSeismic.count} kayıt · Maks M{liveSeismic.max_magnitude.toFixed(1)}
                </span>
              </div>
              {liveSeismic.events.slice(0, 4).map((ev) => (
                <button
                  key={ev.id}
                  type="button"
                  onClick={() => onFlyToSeismicEvent(ev.lng, ev.lat)}
                  className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1 text-left transition hover:border-rose-400/45 cursor-pointer"
                >
                  <div className="min-w-0">
                    <div className="truncate text-[10.5px] font-medium text-slate-200">
                      {ev.place}
                    </div>
                    <div className="font-mono text-[9.5px] text-slate-500">
                      Derinlik {ev.depth_km.toFixed(1)} km · {ev.distance_km.toFixed(0)} km uzaklık
                    </div>
                  </div>
                  <span
                    className={cn(
                      'shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold',
                      ev.magnitude >= 4.0
                        ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                        : ev.magnitude >= 2.8
                          ? 'border-amber-400/50 bg-amber-500/18 text-amber-200'
                          : 'border-cyan-500/35 bg-cyan-500/12 text-cyan-200',
                    )}
                  >
                    M{ev.magnitude.toFixed(1)}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </>
  );
}
