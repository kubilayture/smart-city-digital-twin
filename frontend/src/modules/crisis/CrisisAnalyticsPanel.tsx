import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { EChartsCoreOption } from 'echarts';
import {
  Activity,
  ArrowUpRight,
  BookmarkPlus,
  Check,
  Clock,
  CloudSun,
  Flame,
  GitCompareArrows,
  Layers,
  MapPin,
  Play,
  Radar,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Users,
  Wind,
  Zap,
} from 'lucide-react';
import { createScenario, fetchLiveAirQuality, fetchLiveSeismic, fetchLiveWeather } from '../../lib/api';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { EChartBox } from '../../components/charts/EChartBox';
import { useEnergySimMutations } from '../energy/useEnergyData';
import { CrisisCore3D } from './CrisisCore3D';
import { useCrisisStore } from './useCrisisStore';
import {
  useCascadePresetsQuery,
  useCascadeSimMutations,
  useCascadeStatusQuery,
} from './useCrisisData';
import {
  CRISIS_DOMAIN_META,
  CRISIS_DOMAIN_ORDER,
  getCrisisDomainMeta,
  getCrisisRiskMeta,
  getDistrictFocusLabelTr,
  getRiskScoreColorHex,
  getSeverityBadgeMeta,
  isFiniteCoord,
  safeFixed,
  safeNum,
} from './utils';
import type { CascadePreset, CascadeTimelineStep } from './types';

export function CrisisAnalyticsPanel() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const flyToTarget = useCommandStore((s) => s.flyToTarget);
  const setActiveModule = useCommandStore((s) => s.setActiveModule);
  const setScenariosDrawerOpen = useCommandStore((s) => s.setScenariosDrawerOpen);
  const setSimState = useCommandStore((s) => s.setSimState);

  const selectedStepIndex = useCrisisStore((s) => s.selectedStepIndex);
  const setSelectedStepIndex = useCrisisStore((s) => s.setSelectedStepIndex);
  const showCascadeArcs = useCrisisStore((s) => s.showCascadeArcs);
  const toggleCascadeArcs = useCrisisStore((s) => s.toggleCascadeArcs);
  const showHotspots = useCrisisStore((s) => s.showHotspots);
  const toggleHotspots = useCrisisStore((s) => s.toggleHotspots);
  const openCompareModal = useCrisisStore((s) => s.openCompareModal);
  const isMutating = useCrisisStore((s) => s.isMutating);

  const { data: presetsData } = useCascadePresetsQuery(true);
  const { data: status } = useCascadeStatusQuery(true);
  const { runMutation, resetMutation } = useCascadeSimMutations();
  const { peakLoadMutation: energyLoadMutation } = useEnergySimMutations();

  const { data: liveWeather } = useQuery({
    queryKey: ['live-weather', activeCitySlug],
    queryFn: fetchLiveWeather,
    staleTime: 5 * 60_000,
  });

  const { data: liveSeismic } = useQuery({
    queryKey: ['live-seismic', activeCitySlug],
    queryFn: fetchLiveSeismic,
    staleTime: 3 * 60_000,
  });

  const { data: liveAqi } = useQuery({
    queryKey: ['live-air-quality', activeCitySlug],
    queryFn: fetchLiveAirQuality,
    staleTime: 10 * 60_000,
  });

  const [savedToast, setSavedToast] = useState(false);

  const presets = presetsData?.presets ?? [];
  const overallRisk = Math.round(safeNum(status?.overall_risk_score, 0));
  const riskMeta = getCrisisRiskMeta(status?.risk_level);
  const activePreset = status?.active_preset ?? null;
  const totals = status?.totals;
  const timeline = status?.timeline ?? [];
  const domainImpacts = status?.domain_impacts;

  const hasActiveCrisis =
    Boolean(activePreset) ||
    overallRisk > 15 ||
    (status?.affected_hotspots?.length ?? 0) > 0 ||
    (status?.cascade_links?.length ?? 0) > 0;

  const safeFlyTo = (
    lng: number,
    lat: number,
    zoom = 13.8,
    pitch = 56,
    bearing = 14,
  ) => {
    if (!isFiniteCoord(lng, lat)) return;
    flyToTarget({
      lng,
      lat,
      zoom,
      pitch,
      bearing,
      duration: 1250,
      presetId: 'custom',
    });
  };

  const handleRunPreset = (preset: CascadePreset) => {
    setScenariosDrawerOpen(false);
    if (preset.camera && isFiniteCoord(preset.camera.lng, preset.camera.lat)) {
      flyToTarget({
        lng: preset.camera.lng,
        lat: preset.camera.lat,
        zoom: safeNum(preset.camera.zoom, 12.6),
        pitch: safeNum(preset.camera.pitch, 55),
        bearing: safeNum(preset.camera.bearing, 12),
        duration: 1400,
        presetId: 'custom',
      });
    }
    runMutation.mutate(preset.id);
  };

  const handleClickTimelineStep = (step: CascadeTimelineStep, idx: number) => {
    setSelectedStepIndex(idx);
    safeFlyTo(step.lng, step.lat, 14.3, 56, 16);
  };

  // Save current Cross-Module Crisis snapshot to PostgreSQL via /api/v1/scenarios
  const saveScenarioMutation = useMutation({
    mutationFn: () => {
      const stamp = new Date().toLocaleTimeString('tr-TR', {
        hour: '2-digit',
        minute: '2-digit',
      });
      const baseTitle = activePreset?.short_title || activePreset?.name || 'Çapraz Kriz Durumu';
      return createScenario({
        name: `${baseTitle} (${stamp})`,
        description: `Birleşik Risk: ${overallRisk}/100 (${riskMeta.label}) • Etkilenen: ${formatCompact(safeNum(totals?.total_affected_population, 0))} kişi • Kesilen: ${safeFixed(totals?.total_shed_mw, 1)} MW • Sevk: ${formatNumber(safeNum(totals?.diverted_patients, 0))} hasta`,
        domain: 'crisis',
        parameters: {
          preset_id: activePreset?.id ?? null,
          overall_risk_score: overallRisk,
          risk_level: status?.risk_level ?? 'normal',
          totals: totals ?? {},
          domain_scores: CRISIS_DOMAIN_ORDER.reduce<Record<string, number>>((acc, dk) => {
            acc[dk] = safeNum(domainImpacts?.[dk]?.risk_score, 0);
            return acc;
          }, {}),
        },
      });
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['scenarios'] });
      setSimState({
        active: true,
        scenario_id: created.id,
        scenario_name: created.name,
        domain: 'crisis',
        updated_at: new Date().toISOString(),
      });
      setSavedToast(true);
      window.setTimeout(() => setSavedToast(false), 3000);
    },
  });

  // 5-Axis ECharts Crisis Risk Radar
  const radarOption = useMemo<EChartsCoreOption>(() => {
    const scores = CRISIS_DOMAIN_ORDER.map((dk) =>
      Math.round(safeNum(domainImpacts?.[dk]?.risk_score, 0)),
    );
    const maxScore = Math.max(0, ...scores);
    const radarHex = getRiskScoreColorHex(Math.max(overallRisk, maxScore));

    return {
      backgroundColor: 'transparent',
      animationDuration: 450,
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(5, 13, 29, 0.95)',
        borderColor: 'rgba(244, 63, 94, 0.45)',
        borderWidth: 1,
        textStyle: {
          color: '#e2e8f0',
          fontSize: 11,
          fontFamily: 'Inter, sans-serif',
        },
      },
      radar: {
        center: ['50%', '54%'],
        radius: '66%',
        splitNumber: 4,
        indicator: CRISIS_DOMAIN_ORDER.map((dk) => ({
          name: CRISIS_DOMAIN_META[dk].shortLabel,
          max: 100,
        })),
        axisName: {
          color: '#cbd5e1',
          fontSize: 10,
          fontWeight: 600,
          fontFamily: 'Inter, sans-serif',
        },
        axisLine: {
          lineStyle: { color: 'rgba(148, 163, 184, 0.22)' },
        },
        splitLine: {
          lineStyle: { color: 'rgba(148, 163, 184, 0.16)' },
        },
        splitArea: {
          areaStyle: {
            color: ['rgba(15, 23, 42, 0.35)', 'rgba(15, 23, 42, 0.14)'],
          },
        },
      },
      series: [
        {
          name: 'Kriz Risk Skoru',
          type: 'radar',
          symbol: 'circle',
          symbolSize: 5.5,
          data: [
            {
              value: scores,
              name: activePreset?.short_title || 'Canlı 5-Modül Riski',
              lineStyle: {
                color: radarHex,
                width: 2.2,
                shadowColor: `${radarHex}99`,
                shadowBlur: 10,
              },
              itemStyle: {
                color: radarHex,
                borderColor: '#ffffff',
                borderWidth: 1.2,
              },
              areaStyle: {
                color: `${radarHex}44`,
              },
            },
          ],
        },
      ],
    };
  }, [domainImpacts, overallRisk, activePreset?.short_title]);

  const affectedPop = safeNum(totals?.total_affected_population, 0);
  const shedMw = safeNum(totals?.total_shed_mw, 0);
  const divertedVph = safeNum(totals?.diverted_vehicles_vph, 0);
  const divertedPatients = safeNum(totals?.diverted_patients, 0);
  const affectedHospitals = safeNum(totals?.affected_hospitals, 0);
  const affectedSchools = safeNum(totals?.affected_schools, 0);
  const closedValves = safeNum(totals?.closed_valves, 0);
  const blockedRoads = safeNum(totals?.blocked_roads, 0);
  const faultedSubs = safeNum(totals?.faulted_substations, 0);
  const activeShuttles = safeNum(totals?.active_shuttle_buses, 0);

  return (
    <div className="space-y-3">
      {/* 1. 3D Interactive 5-Ring City Risk Core */}
      <CrisisCore3D status={status} />

      {/* 2. Birleşik Şehir Risk Skoru & Kriz Özet Kartı */}
      <div
        className={cn(
          'rounded-xl border p-3 transition-all',
          overallRisk >= 65
            ? 'border-rose-400/55 bg-gradient-to-br from-rose-950/55 via-[#0e0c1f]/94 to-amber-950/40 shadow-[0_0_24px_rgba(244,63,94,0.2)]'
            : overallRisk >= 30
              ? 'border-amber-400/50 bg-gradient-to-br from-amber-950/45 via-[#0b1326]/92 to-rose-950/35 shadow-[0_0_18px_rgba(245,158,11,0.16)]'
              : 'hud-card',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Flame className="h-4 w-4 text-rose-400" />
            <h3 className="text-xs font-bold tracking-wide text-slate-100">
              Çapraz Kriz Komuta Özeti
            </h3>
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={toggleCascadeArcs}
              className={cn(
                'rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
                showCascadeArcs
                  ? 'border-rose-400/55 bg-rose-500/20 text-rose-200'
                  : 'border-slate-700 bg-slate-900 text-slate-500',
              )}
            >
              Arklar
            </button>
            <button
              type="button"
              onClick={toggleHotspots}
              className={cn(
                'rounded border px-1.5 py-0.5 text-[9.5px] font-semibold transition cursor-pointer',
                showHotspots
                  ? 'border-amber-400/55 bg-amber-500/20 text-amber-200'
                  : 'border-slate-700 bg-slate-900 text-slate-500',
              )}
            >
              Odaklar
            </button>
          </div>
        </div>

        {/* Active Preset Description Banner */}
        {activePreset && (
          <div className="mt-2 rounded-lg border border-rose-400/35 bg-rose-950/40 px-2.5 py-1.5">
            <div className="flex items-center justify-between gap-1.5">
              <span className="truncate text-[11px] font-bold text-rose-100">
                Aktif Tatbikat: {activePreset.name}
              </span>
              <span className="shrink-0 rounded bg-rose-500/25 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-rose-200">
                {getDistrictFocusLabelTr(activePreset.district_focus)}
              </span>
            </div>
            <p className="mt-0.5 text-[10px] leading-relaxed text-slate-300">
              {activePreset.description}
            </p>
          </div>
        )}

        {/* Key Cross-Module Totals Grid */}
        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="flex items-center gap-1 text-[9px] text-slate-400">
              <Users className="h-2.5 w-2.5 text-rose-400" />
              Etkilenen Nüfus
            </div>
            <div className="font-mono text-xs font-bold text-rose-200 tabular-nums">
              {formatCompact(affectedPop)}{' '}
              <span className="text-[9px] font-normal text-slate-400">kişi</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="flex items-center gap-1 text-[9px] text-slate-400">
              <Zap className="h-2.5 w-2.5 text-purple-400" />
              Kesilen Enerji (MW)
            </div>
            <div className="font-mono text-xs font-bold text-purple-200 tabular-nums">
              {safeFixed(shedMw, 1)}{' '}
              <span className="text-[9px] font-normal text-slate-400">MW</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Yönlendirilen Araç/s</div>
            <div className="font-mono text-xs font-bold text-amber-300 tabular-nums">
              {formatNumber(divertedVph)}{' '}
              <span className="text-[9px] font-normal text-slate-400">araç/s</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <div className="text-[9px] text-slate-400">Sevk Edilen Hasta</div>
            <div className="font-mono text-xs font-bold text-emerald-300 tabular-nums">
              {formatNumber(divertedPatients)}{' '}
              <span className="text-[9px] font-normal text-slate-400">hasta</span>
            </div>
          </div>

          <div className="col-span-2 flex items-center justify-between rounded-lg border border-slate-800/80 bg-slate-950/65 px-2.5 py-1.5">
            <span className="text-[9.5px] text-slate-400">Riskli Hastane & Okul</span>
            <div className="flex items-center gap-2 font-mono text-[11px] font-bold tabular-nums">
              <span className={affectedHospitals > 0 ? 'text-rose-300' : 'text-emerald-300'}>
                {formatNumber(affectedHospitals)} Hastane
              </span>
              <span className="text-slate-600">•</span>
              <span className={affectedSchools > 0 ? 'text-indigo-300' : 'text-emerald-300'}>
                {formatNumber(affectedSchools)} Okul
              </span>
            </div>
          </div>
        </div>

        {/* Compact Active Fault Counters */}
        {(closedValves > 0 || blockedRoads > 0 || faultedSubs > 0 || activeShuttles > 0) && (
          <div className="mt-2 flex flex-wrap gap-1 text-[9.5px] font-mono">
            {faultedSubs > 0 && (
              <span className="rounded border border-purple-400/40 bg-purple-500/15 px-1.5 py-0.5 text-purple-200">
                {faultedSubs} Arızalı Trafo
              </span>
            )}
            {closedValves > 0 && (
              <span className="rounded border border-cyan-400/40 bg-cyan-500/15 px-1.5 py-0.5 text-cyan-200">
                {closedValves} Kapalı Vana
              </span>
            )}
            {blockedRoads > 0 && (
              <span className="rounded border border-amber-400/40 bg-amber-500/15 px-1.5 py-0.5 text-amber-200">
                {blockedRoads} Kapalı Yol
              </span>
            )}
            {activeShuttles > 0 && (
              <span className="rounded border border-indigo-400/40 bg-indigo-500/15 px-1.5 py-0.5 text-indigo-200">
                {formatNumber(activeShuttles)} Servis
              </span>
            )}
          </div>
        )}

        {/* Action Buttons: Reset All 5, Save Crisis Scenario, Compare Scenarios */}
        <div className="mt-3 space-y-1.5">
          <div className="grid grid-cols-2 gap-1.5">
            <button
              type="button"
              disabled={isMutating || !hasActiveCrisis}
              onClick={() => resetMutation.mutate()}
              className={cn(
                'flex items-center justify-center gap-1.5 rounded-lg border px-2 py-1.5 text-[10.5px] font-semibold transition disabled:opacity-45 cursor-pointer',
                hasActiveCrisis
                  ? 'border-rose-400/55 bg-rose-500/20 text-rose-100 hover:bg-rose-500/32'
                  : 'border-slate-700/80 bg-slate-900/70 text-slate-400',
              )}
            >
              <RotateCcw className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">Tüm 5 Modülü Sıfırla</span>
            </button>

            <button
              type="button"
              disabled={saveScenarioMutation.isPending}
              onClick={() => saveScenarioMutation.mutate()}
              className="flex items-center justify-center gap-1.5 rounded-lg border border-cyan-400/45 bg-cyan-500/18 px-2 py-1.5 text-[10.5px] font-semibold text-cyan-100 transition hover:bg-cyan-500/30 disabled:opacity-50 cursor-pointer"
            >
              {savedToast ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-300" />
                  <span className="text-emerald-200">Kaydedildi</span>
                </>
              ) : (
                <>
                  <BookmarkPlus className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">Kriz Senaryosu Kaydet</span>
                </>
              )}
            </button>
          </div>

          <button
            type="button"
            onClick={openCompareModal}
            className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-purple-400/50 bg-purple-500/20 px-2.5 py-1.5 text-[11px] font-semibold text-purple-100 transition hover:bg-purple-500/32 cursor-pointer"
          >
            <GitCompareArrows className="h-3.5 w-3.5 text-purple-300" />
            <span>Senaryo Karşılaştır (Yan Yana What-If)</span>
          </button>
        </div>
      </div>

      {/* 3. 4 Hazır İstanbul Çapraz Kriz Tatbikatı */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5 text-rose-400" />
            <h3 className="text-xs font-semibold text-slate-100">
              {activeCity?.name ?? 'Şehir'} Çapraz Kriz Tatbikatları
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
              const isRunningThis = activePreset?.id === preset.id;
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
                      onClick={() => handleRunPreset(preset)}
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

      {/* 3b. Canlı Meteoroloji & Sismik Akış (Open-Meteo · EMSC) */}
      {(liveWeather || liveSeismic) && (
        <div className="hud-card rounded-xl p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <CloudSun className="h-3.5 w-3.5 text-cyan-300" />
              <h3 className="text-xs font-semibold text-slate-100">
                Canlı Meteoroloji & Sismik Akış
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
                      energyLoadMutation.mutate({
                        load_multiplier:
                          liveWeather.infra_coupling?.recommended_energy_multiplier ?? 1,
                        district: 'all',
                      })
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
                  onClick={() => safeFlyTo(ev.lng, ev.lat, 11.2, 46, 0)}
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

      {/* 4. 5 Eksenli ECharts Kriz Risk Radarı */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Radar className="h-3.5 w-3.5 text-rose-400" />
            <div>
              <h3 className="text-xs font-semibold text-slate-100">
                5 Eksenli Kriz Risk Radarı
              </h3>
              <p className="text-[10px] text-slate-400">
                Su • Ulaşım • Enerji • Sağlık • Eğitim (0–100)
              </p>
            </div>
          </div>
          <span
            className="rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold tabular-nums"
            style={{
              borderColor: `${getRiskScoreColorHex(overallRisk)}55`,
              backgroundColor: `${getRiskScoreColorHex(overallRisk)}1c`,
              color: getRiskScoreColorHex(overallRisk),
            }}
          >
            {overallRisk}/100
          </span>
        </div>
        <div className="mt-1 h-[196px] w-full">
          <EChartBox option={radarOption} />
        </div>
      </div>

      {/* 5. Zincirleme Etki Zaman Çizelgesi */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5 text-amber-400" />
            <h3 className="text-xs font-semibold text-slate-100">
              Zincirleme Etki Zaman Çizelgesi
            </h3>
          </div>
          <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[9.5px] text-slate-300">
            {timeline.length} adım
          </span>
        </div>

        {timeline.length === 0 ? (
          <div className="mt-2.5 rounded-lg border border-dashed border-slate-700/80 px-3 py-5 text-center text-[11px] text-slate-400">
            <ShieldAlert className="mx-auto mb-1.5 h-4 w-4 text-emerald-400" />
            Aktif kaskad zinciri bulunmuyor. Yukarıdan bir tatbikat başlatın.
          </div>
        ) : (
          <div className="relative mt-2.5 space-y-2 pl-3">
            {/* Vertical Glowing Timeline Spine */}
            <div className="pointer-events-none absolute top-2 bottom-2 left-[5px] w-0.5 rounded-full bg-gradient-to-b from-purple-500/80 via-rose-500/80 to-amber-500/70" />

            {timeline.map((step, idx) => {
              const dm = getCrisisDomainMeta(step.domain);
              const sevMeta = getSeverityBadgeMeta(step.severity);
              const isSelected = selectedStepIndex === idx;
              return (
                <button
                  key={`${step.step}-${idx}`}
                  type="button"
                  onClick={() => handleClickTimelineStep(step, idx)}
                  className={cn(
                    'relative w-full rounded-lg border px-2.5 py-2 text-left transition cursor-pointer',
                    isSelected
                      ? 'border-rose-300/75 bg-rose-500/20 shadow-[0_0_16px_rgba(244,63,94,0.22)]'
                      : 'border-slate-800/85 bg-slate-950/70 hover:border-cyan-400/45 hover:bg-slate-900/85',
                  )}
                >
                  {/* Timeline Node Dot */}
                  <span
                    className="absolute -left-[12px] top-3 h-2.5 w-2.5 rounded-full border border-slate-950"
                    style={{
                      backgroundColor: dm.hex,
                      boxShadow: `0 0 10px ${dm.hex}`,
                    }}
                  />

                  <div className="flex items-center justify-between gap-1.5">
                    <div className="flex items-center gap-1.5">
                      <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-cyan-300">
                        {step.time_label}
                      </span>
                      <span
                        className={cn(
                          'rounded border px-1.5 py-0.5 text-[9px] font-semibold',
                          dm.badgeClass,
                        )}
                      >
                        {dm.shortLabel}
                      </span>
                    </div>
                    <div className="flex items-center gap-1">
                      <span
                        className={cn(
                          'rounded border px-1 py-0.5 font-mono text-[8.5px] font-bold',
                          sevMeta.badgeClass,
                        )}
                      >
                        {sevMeta.label}
                      </span>
                      {isFiniteCoord(step.lng, step.lat) && (
                        <MapPin className="h-3 w-3 text-slate-400" />
                      )}
                    </div>
                  </div>

                  <div className="mt-1 text-[11px] font-semibold text-slate-100">
                    {step.title}
                  </div>
                  <p className="mt-0.5 text-[10px] leading-snug text-slate-400">
                    {step.detail}
                  </p>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* 6. 5-Modül Hızlı Geçiş Kartları */}
      <div className="hud-card rounded-xl p-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Layers className="h-3.5 w-3.5 text-cyan-400" />
            <h3 className="text-xs font-semibold text-slate-100">
              5-Modül Hızlı İnceleme Geçişi
            </h3>
          </div>
          <span className="text-[9.5px] text-slate-400">Canlı 3B katmana geç →</span>
        </div>

        <div className="mt-2 space-y-1.5">
          {CRISIS_DOMAIN_ORDER.map((dk) => {
            const meta = CRISIS_DOMAIN_META[dk];
            const impact = domainImpacts?.[dk];
            const dScore = Math.round(safeNum(impact?.risk_score, 0));
            const dRiskMeta = getCrisisRiskMeta(impact?.status);
            const scoreHex = getRiskScoreColorHex(dScore);

            return (
              <button
                key={dk}
                type="button"
                onClick={() => setActiveModule(dk)}
                className="group flex w-full items-center justify-between gap-2 rounded-xl border border-slate-800/90 bg-slate-950/65 px-2.5 py-2 text-left transition hover:border-cyan-400/50 hover:bg-slate-900/85 cursor-pointer"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    <span
                      className="h-2 w-2 shrink-0 rounded-full"
                      style={{
                        backgroundColor: meta.hex,
                        boxShadow: `0 0 8px ${meta.hex}`,
                      }}
                    />
                    <span className="text-[11.5px] font-semibold text-slate-100">
                      {impact?.label || meta.label}
                    </span>
                    <span
                      className={cn(
                        'rounded border px-1 py-0.5 font-mono text-[8.5px] font-bold',
                        dRiskMeta.badgeClass,
                      )}
                    >
                      {dRiskMeta.shortTag}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate text-[10px] text-slate-400">
                    {impact?.headline || 'Altyapı normal çalışma aralığında'}
                  </div>
                  {impact?.primary_metric && (
                    <div className="mt-0.5 flex items-center gap-1 font-mono text-[9.5px] text-slate-300">
                      <Activity className="h-2.5 w-2.5" style={{ color: meta.hex }} />
                      <span className="truncate">{impact.primary_metric}</span>
                    </div>
                  )}
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  <div className="text-right">
                    <div
                      className="font-mono text-sm font-bold leading-none tabular-nums"
                      style={{ color: scoreHex }}
                    >
                      {dScore}
                    </div>
                    <div className="text-[8.5px] uppercase text-slate-500">Risk</div>
                  </div>
                  <ArrowUpRight className="h-4 w-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-cyan-300" />
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
