import { useEffect, useState } from 'react';
import {
  Activity,
  Bell,
  Bot,
  Building2,
  Clock,
  CloudSun,
  Database,
  MapPin,
  Radio,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { useCommandStore } from '../../store/useCommandStore';
import { getDistrictNameTr } from '../../lib/districts';
import { cn, formatIstanbulClock } from '../../lib/utils';
import type {
  IbbStatusResponse,
  LiveSeismicResponse,
  LiveWeatherResponse,
} from '../../types';

interface TopHudBarProps {
  ibbStatus?: IbbStatusResponse;
  weather?: LiveWeatherResponse;
  seismic?: LiveSeismicResponse;
}

export function TopHudBar({ ibbStatus, weather, seismic }: TopHudBarProps) {
  const [clock, setClock] = useState(() => formatIstanbulClock(new Date()));

  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const setActiveCity = useCommandStore((s) => s.setActiveCity);
  const cameraPresetId = useCommandStore((s) => s.cameraTarget.presetId);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const flyToPreset = useCommandStore((s) => s.flyToPreset);
  const wsStatus = useCommandStore((s) => s.wsStatus);
  const alerts = useCommandStore((s) => s.alerts);
  const alertsDrawerOpen = useCommandStore((s) => s.alertsDrawerOpen);
  const toggleAlertsDrawer = useCommandStore((s) => s.toggleAlertsDrawer);
  const showSeismicLayer = useCommandStore((s) => s.showSeismicLayer);
  const toggleSeismicLayer = useCommandStore((s) => s.toggleSeismicLayer);
  const timeMachineOpen = useCommandStore((s) => s.timeMachineOpen);
  const toggleTimeMachine = useCommandStore((s) => s.toggleTimeMachine);
  const copilotOpen = useCommandStore((s) => s.copilotOpen);
  const toggleCopilot = useCommandStore((s) => s.toggleCopilot);

  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const unreadCount = alerts.filter((a) => !a.acknowledged).length;

  useEffect(() => {
    const id = window.setInterval(() => {
      setClock(formatIstanbulClock(new Date()));
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const ibbHealthy =
    ibbStatus?.connected === true ||
    ibbStatus?.status === 'ok' ||
    ibbStatus?.status === 'online' ||
    ibbStatus?.status === 'synced' ||
    ibbStatus?.status === 'healthy';

  const dynamicPresets = activeCity
    ? [
        { id: activeCity.slug, label: `${activeCity.name} Geneli`, isPilot: false },
        ...activeCity.pilots.map((p) => ({ id: p.slug, label: p.name, isPilot: true })),
      ]
    : [];

  const presetIdSet = new Set(dynamicPresets.map((p) => p.id));
  const hasCustomSelectedDistrict =
    Boolean(selectedDistrictSlug) && !presetIdSet.has(selectedDistrictSlug!);
  const compactPresetValue =
    cameraPresetId && presetIdSet.has(cameraPresetId)
      ? cameraPresetId
      : hasCustomSelectedDistrict && selectedDistrictSlug
        ? selectedDistrictSlug
        : activeCity?.slug ?? '';

  return (
    <header className="pointer-events-none fixed inset-x-0 top-0 z-20 p-3">
      <div className="hud-glass pointer-events-auto mx-auto flex h-14 max-w-[1920px] items-center justify-between gap-2 rounded-2xl px-3">
        {/* Brand Identity + Modular City Switcher */}
        <div className="flex shrink-0 items-center gap-2">
          <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-cyan-400/35 bg-gradient-to-br from-cyan-500/25 via-sky-500/15 to-blue-900/40 shadow-[0_0_20px_rgba(56,189,248,0.28)]">
            <Sparkles className="h-4 w-4 text-cyan-300" />
            <span className="absolute -right-0.5 -top-0.5 h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_8px_#22d3ee]" />
          </div>

          <div className="shrink-0">
            <div className="flex items-center gap-1.5">
              <h1 className="whitespace-nowrap text-sm font-bold tracking-[0.05em] text-slate-50">
                <span className="2xl:hidden">
                  {activeCity?.name ?? 'Şehir'} İkiz
                </span>
                <span className="hidden 2xl:inline">
                  {activeCity?.branding?.title ?? 'ŞEHİR DİJİTAL İKİZ'}
                </span>
              </h1>
              <span className="hidden shrink-0 whitespace-nowrap rounded border border-cyan-500/30 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-cyan-300 lg:inline-block">
                v1.2
              </span>
            </div>
            <p className="hidden whitespace-nowrap text-[10.5px] text-slate-400 2xl:block">
              {activeCity?.branding?.subtitle ?? 'Modüler Akıllı Şehir Kontrol Merkezi'}
            </p>
          </div>

          {/* Modular Province / City Pack Switcher */}
          {cities.length > 0 && (
            <div
              className="ml-0.5 flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border border-cyan-500/25 bg-slate-950/75 px-2 py-1"
              title={`${activeCity?.name ?? 'Şehir'} (${activeCity?.districts_count ?? activeCity?.pilots.length ?? 0} ilçe)`}
            >
              <Building2 className="h-3.5 w-3.5 shrink-0 text-cyan-400" />
              <select
                aria-label="Aktif İl Seçimi"
                value={activeCitySlug}
                onChange={(e) => setActiveCity(e.target.value)}
                className="shrink-0 cursor-pointer whitespace-nowrap bg-transparent pr-1 font-mono text-[11px] font-semibold text-cyan-100 outline-none"
              >
                {cities.map((c) => (
                  <option key={c.slug} value={c.slug} className="bg-slate-950 text-slate-100">
                    {c.plate_code} {c.name}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Dynamic Camera Quick Presets: Compact Select on md..2xl, Full Horizontal Buttons on 2xl+ */}
        {dynamicPresets.length > 0 && (
          <>
            <div className="hidden shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl border border-cyan-500/20 bg-slate-950/70 px-2.5 py-1.5 md:flex 2xl:hidden">
              <MapPin className="h-3.5 w-3.5 shrink-0 text-cyan-300" />
              <span className="shrink-0 whitespace-nowrap text-[11px] font-medium text-slate-400">
                Odak:
              </span>
              <select
                aria-label="Hızlı Kamera Görünümü"
                value={compactPresetValue}
                onChange={(e) => {
                  const next = e.target.value;
                  if (presetIdSet.has(next)) {
                    flyToPreset(next);
                  }
                }}
                className="cursor-pointer whitespace-nowrap bg-transparent pr-1 text-xs font-semibold text-cyan-100 outline-none"
              >
                {dynamicPresets.map((preset) => (
                  <option
                    key={preset.id}
                    value={preset.id}
                    className="bg-slate-950 text-slate-100"
                  >
                    {preset.label}
                  </option>
                ))}
                {hasCustomSelectedDistrict && selectedDistrictSlug && (
                  <option
                    value={selectedDistrictSlug}
                    className="bg-slate-950 text-cyan-200"
                  >
                    {getDistrictNameTr(selectedDistrictSlug)}
                  </option>
                )}
              </select>
            </div>

            <nav
              aria-label="Hızlı Kamera Görünümleri"
              className="hidden shrink-0 items-center gap-1 rounded-xl border border-cyan-500/15 bg-slate-950/60 p-1 2xl:flex"
            >
              {dynamicPresets.map((preset) => {
                const active = cameraPresetId === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => flyToPreset(preset.id)}
                    className={cn(
                      'flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-xs font-medium transition-all duration-200 cursor-pointer',
                      active
                        ? 'bg-cyan-500/20 text-cyan-200 shadow-[inset_0_0_0_1px_rgba(56,189,248,0.45)]'
                        : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100',
                    )}
                  >
                    <MapPin
                      className={cn(
                        'h-3.5 w-3.5 shrink-0',
                        active ? 'text-cyan-300' : 'text-slate-500',
                      )}
                    />
                    <span className="whitespace-nowrap">{preset.label}</span>
                    {preset.isPilot && (
                      <span
                        className={cn(
                          'shrink-0 whitespace-nowrap rounded px-1 py-0.5 text-[9px] font-semibold tracking-wider',
                          active
                            ? 'bg-cyan-400/25 text-cyan-200'
                            : 'bg-slate-800 text-cyan-400/80',
                        )}
                      >
                        PİLOT
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>
          </>
        )}

        {/* Live Telemetry & System Indicators */}
        <div className="flex shrink-0 items-center gap-1.5">
          {/* WebSocket Live Indicator */}
          <div
            className={cn(
              'flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border px-2 py-1.5 text-xs font-medium',
              wsStatus === 'connected'
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                : wsStatus === 'connecting'
                  ? 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                  : 'border-rose-500/30 bg-rose-500/10 text-rose-300',
            )}
            title="Gerçek Zamanlı WebSocket Akışı + Hibrit Simülasyon Motoru"
          >
            <span className="relative flex h-2 w-2 shrink-0">
              <span
                className={cn(
                  'absolute inline-flex h-full w-full rounded-full opacity-75',
                  wsStatus === 'connected'
                    ? 'animate-ping bg-emerald-400'
                    : wsStatus === 'connecting'
                      ? 'animate-ping bg-amber-400'
                      : 'bg-rose-500',
                )}
              />
              <span
                className={cn(
                  'relative inline-flex h-2 w-2 rounded-full',
                  wsStatus === 'connected'
                    ? 'bg-emerald-400'
                    : wsStatus === 'connecting'
                      ? 'bg-amber-400'
                      : 'bg-rose-500',
                )}
              />
            </span>
            <Radio className="hidden h-3.5 w-3.5 shrink-0 sm:block" />
            <span className="whitespace-nowrap">
              {wsStatus === 'connected'
                ? 'Canlı'
                : wsStatus === 'connecting'
                  ? 'Bağlanıyor'
                  : 'Beklemede'}
            </span>
          </div>

          {/* Live Open-Meteo Weather Badge */}
          {weather && (
            <div
              className="hidden shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border border-cyan-500/25 bg-cyan-500/10 px-2 py-1.5 text-xs text-cyan-100 lg:flex"
              title={`${weather.city_name} Canlı Meteoroloji (${weather.source}) • ${weather.weather_label_tr} • Nem: %${weather.humidity_pct} • Rüzgar: ${weather.wind_kmh} km/s • ${weather.infra_coupling?.stress_note ?? ''}`}
            >
              <CloudSun className="h-3.5 w-3.5 shrink-0 text-amber-300" />
              <span className="whitespace-nowrap font-mono font-semibold tabular-nums">
                {weather.temperature_c.toFixed(1)}°C
              </span>
              <span className="hidden max-w-[82px] truncate whitespace-nowrap text-[10px] text-cyan-200/85 2xl:inline">
                {weather.weather_label_tr}
              </span>
            </div>
          )}

          {/* Live EMSC Seismic Badge (click to toggle map epicenters) */}
          {seismic && (
            <button
              type="button"
              onClick={toggleSeismicLayer}
              title={`Canlı Bölgesel Deprem Akışı (${seismic.source}) • Haritada sismik merkezleri aç/kapat`}
              className={cn(
                'hidden shrink-0 items-center gap-1 whitespace-nowrap rounded-lg border px-2 py-1.5 text-xs transition cursor-pointer lg:flex',
                showSeismicLayer
                  ? 'border-rose-400/60 bg-rose-500/20 text-rose-100 shadow-[0_0_12px_rgba(244,63,94,0.28)]'
                  : seismic.max_magnitude >= 3.0
                    ? 'border-amber-400/45 bg-amber-500/15 text-amber-200 hover:bg-amber-500/25'
                    : 'border-slate-700/75 bg-slate-900/75 text-slate-300 hover:border-cyan-400/40',
              )}
            >
              <Activity className="h-3.5 w-3.5 shrink-0 text-rose-400" />
              <span className="whitespace-nowrap font-mono text-[11px] font-semibold tabular-nums">
                {seismic.count > 0 ? `M${seismic.max_magnitude.toFixed(1)}` : 'Sakin'}
              </span>
              <span className="whitespace-nowrap text-[10px] text-slate-400">
                ({seismic.count})
              </span>
            </button>
          )}

          {/* City Open Data Sync & Transparency Pill (2xl+ only to keep 1280/1440 spacious) */}
          <div
            className={cn(
              'hidden shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border px-2.5 py-1.5 text-xs 2xl:flex',
              ibbHealthy
                ? 'border-sky-500/25 bg-sky-500/10 text-sky-200'
                : 'border-slate-700/70 bg-slate-900/70 text-slate-400',
            )}
            title={`${activeCity?.open_data?.portal_name ?? 'Açık Veri Portalı'} · Altlık harita & açık veri kataloğu gerçek; şebeke akışları hibrit simülasyon modelidir.`}
          >
            {ibbHealthy ? (
              <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-sky-400" />
            ) : (
              <Database className="h-3.5 w-3.5 shrink-0 text-slate-400" />
            )}
            <span className="whitespace-nowrap font-medium">
              {activeCitySlug === 'istanbul'
                ? 'İBB'
                : activeCity?.open_data?.portal_name?.split(' ')[0] ?? 'Açık Veri'}
            </span>
            {typeof ibbStatus?.datasets_count === 'number' && (
              <span className="whitespace-nowrap font-mono text-[10px] text-sky-300/90">
                {ibbStatus.datasets_count} set
              </span>
            )}
            <span className="whitespace-nowrap rounded bg-slate-900/80 px-1 py-0.5 text-[9px] text-amber-300/90">
              Hibrit Sim
            </span>
          </div>

          {/* Clock */}
          <div className="hidden shrink-0 flex-col items-end whitespace-nowrap rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1 xl:flex">
            <span className="whitespace-nowrap font-mono text-xs font-semibold leading-none text-slate-100 tabular-nums">
              {clock.time}
            </span>
            <span className="mt-0.5 whitespace-nowrap text-[10px] leading-none text-slate-400">
              {clock.dateStr}
            </span>
          </div>

          {/* 4D Time-Machine Toggle */}
          <button
            type="button"
            onClick={toggleTimeMachine}
            title="4D Zaman Makinesi (24 Saatlik TimescaleDB Oynatımı)"
            className={cn(
              'flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-2 py-1.5 text-xs font-semibold transition cursor-pointer',
              timeMachineOpen
                ? 'border-amber-400/55 bg-amber-500/20 text-amber-100 shadow-[0_0_12px_rgba(245,158,11,0.28)]'
                : 'border-cyan-500/20 bg-slate-900/70 text-slate-300 hover:border-cyan-400/45 hover:text-white',
            )}
          >
            <Clock className="h-3.5 w-3.5 shrink-0 text-amber-300" />
            <span className="hidden whitespace-nowrap lg:inline">4D</span>
          </button>

          {/* AI Command Copilot Toggle */}
          <button
            type="button"
            onClick={toggleCopilot}
            title="AI Şehir Komuta Copilot'u (Doğal Dil Simülasyon & Brifing)"
            className={cn(
              'flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl border px-2.5 py-1.5 text-xs font-semibold transition cursor-pointer',
              copilotOpen
                ? 'border-cyan-300/70 bg-cyan-500/25 text-cyan-50 shadow-[0_0_16px_rgba(34,211,238,0.35)]'
                : 'border-cyan-500/30 bg-cyan-500/12 text-cyan-200 hover:bg-cyan-500/22',
            )}
          >
            <Bot className="h-3.5 w-3.5 shrink-0 text-cyan-300" />
            <span className="hidden whitespace-nowrap sm:inline">AI Copilot</span>
          </button>

          {/* Alarm Bell */}
          <button
            type="button"
            onClick={toggleAlertsDrawer}
            aria-label="Uyarı Merkezi"
            className={cn(
              'relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border transition-all cursor-pointer',
              alertsDrawerOpen
                ? 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200'
                : unreadCount > 0
                  ? 'border-rose-500/35 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20'
                  : 'border-cyan-500/20 bg-slate-900/70 text-slate-300 hover:border-cyan-400/40 hover:text-white',
            )}
          >
            <Bell className="h-4 w-4 shrink-0" />
            {unreadCount > 0 && (
              <span className="absolute -right-1 -top-1 flex h-4.5 min-w-[18px] items-center justify-center whitespace-nowrap rounded-full bg-rose-500 px-1 font-mono text-[10px] font-bold text-white shadow-[0_0_10px_rgba(244,63,94,0.8)]">
                {unreadCount > 99 ? '99+' : unreadCount}
              </span>
            )}
          </button>
        </div>
      </div>
    </header>
  );
}
