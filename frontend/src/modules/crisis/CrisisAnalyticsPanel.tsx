import { useQuery } from '@tanstack/react-query';
import { fetchLiveAirQuality, fetchLiveSeismic, fetchLiveWeather } from '../../lib/api';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { getActiveCityManifest } from '../../store/slices/citySlice';
import { useSaveScenarioAction } from '../../hooks/useSaveScenarioAction';
import { useSafeFlyTo } from '../../hooks/useSafeFlyTo';
import { useEnergySimMutations } from '../energy/useEnergyData';
import { CrisisCore3D } from './CrisisCore3D';
import { CrisisSummaryCard } from './CrisisSummaryCard';
import { CrisisPresetsAndFeeds } from './CrisisPresetsAndFeeds';
import { CrisisRadarAndTimeline } from './CrisisRadarAndTimeline';
import { EarthquakeSimPanel } from './EarthquakeSimPanel';
import { FloodSimPanel } from './FloodSimPanel';
import { CrisisOptimizerPanel } from './CrisisOptimizerPanel';
import { useCrisisStore, type CrisisSubTab } from './useCrisisStore';
import {
  useCascadePresetsQuery,
  useCascadeSimMutations,
  useCascadeStatusQuery,
} from './useCrisisData';
import {
  CRISIS_DOMAIN_ORDER,
  getCrisisRiskMeta,
  isFiniteCoord,
  safeFixed,
  safeNum,
} from './utils';
import type { CascadePreset, CascadeTimelineStep } from './types';

const CRISIS_TABS: { id: CrisisSubTab; label: string }[] = [
  { id: 'cascade', label: 'Tatbikat' },
  { id: 'earthquake', label: 'Deprem' },
  { id: 'flood', label: 'Sel' },
  { id: 'optimizer', label: 'Yatırım ROI' },
];

export function CrisisAnalyticsPanel() {
  const activeCity = useCommandStore(getActiveCityManifest);
  const setActiveModule = useCommandStore((s) => s.setActiveModule);

  const activeSubTab = useCrisisStore((s) => s.activeSubTab);
  const setActiveSubTab = useCrisisStore((s) => s.setActiveSubTab);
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
  const safeFlyTo = useSafeFlyTo();

  const { data: liveWeather } = useQuery({
    queryKey: ['live-weather', activeCity.slug],
    queryFn: fetchLiveWeather,
    staleTime: 5 * 60_000,
  });

  const { data: liveSeismic } = useQuery({
    queryKey: ['live-seismic', activeCity.slug],
    queryFn: fetchLiveSeismic,
    staleTime: 3 * 60_000,
  });

  const { data: liveAqi } = useQuery({
    queryKey: ['live-air-quality', activeCity.slug],
    queryFn: fetchLiveAirQuality,
    staleTime: 10 * 60_000,
  });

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

  const { saveScenario, isSaving, savedToast } = useSaveScenarioAction('crisis', () => {
    const stamp = new Date().toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
    const baseTitle = activePreset?.short_title || activePreset?.name || 'Çapraz Kriz Durumu';
    return {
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
    };
  });

  const handleRunPreset = (preset: CascadePreset) => {
    if (preset.camera && isFiniteCoord(preset.camera.lng, preset.camera.lat)) {
      safeFlyTo(preset.camera.lng, preset.camera.lat, {
        zoom: safeNum(preset.camera.zoom, 12.6),
        pitch: safeNum(preset.camera.pitch, 55),
        bearing: safeNum(preset.camera.bearing, 12),
        duration: 1400,
      });
    }
    runMutation.mutate(preset.id);
  };

  const handleSelectTimelineStep = (step: CascadeTimelineStep, idx: number) => {
    setSelectedStepIndex(idx);
    safeFlyTo(step.lng, step.lat, { zoom: 14.3, pitch: 56, bearing: 16, duration: 1250 });
  };

  return (
    <div className="space-y-3">
      {/* Sub-module tab bar (Tatbikat | Deprem | Sel | Yatırım ROI) */}
      <div className="grid grid-cols-4 gap-1 rounded-xl border border-slate-800/90 bg-slate-950/75 p-1">
        {CRISIS_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setActiveSubTab(t.id)}
            className={cn(
              'whitespace-nowrap rounded-lg px-1.5 py-1.5 text-[10px] font-semibold transition cursor-pointer',
              activeSubTab === t.id
                ? 'border border-rose-400/50 bg-rose-500/22 text-rose-100 shadow-[0_0_10px_rgba(244,63,94,0.2)]'
                : 'border border-transparent text-slate-400 hover:text-slate-100',
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeSubTab === 'earthquake' ? (
        <EarthquakeSimPanel />
      ) : activeSubTab === 'flood' ? (
        <FloodSimPanel />
      ) : activeSubTab === 'optimizer' ? (
        <CrisisOptimizerPanel />
      ) : (
        <>
          <CrisisCore3D status={status} />

          <CrisisSummaryCard
            status={status}
            overallRisk={overallRisk}
            hasActiveCrisis={hasActiveCrisis}
            showCascadeArcs={showCascadeArcs}
            showHotspots={showHotspots}
            isMutating={isMutating}
            isSaving={isSaving}
            savedToast={savedToast}
            onToggleCascadeArcs={toggleCascadeArcs}
            onToggleHotspots={toggleHotspots}
            onResetAll={() => resetMutation.mutate()}
            onSaveScenario={saveScenario}
            onOpenCompareModal={openCompareModal}
          />

          <CrisisPresetsAndFeeds
            cityName={activeCity.name}
            presets={presets}
            activePresetId={activePreset?.id ?? null}
            isMutating={isMutating}
            liveWeather={liveWeather}
            liveSeismic={liveSeismic}
            liveAqi={liveAqi}
            onRunPreset={handleRunPreset}
            onApplyEnergyMultiplier={(mult) =>
              energyLoadMutation.mutate({ load_multiplier: mult, district: 'all' })
            }
            onFlyToSeismicEvent={(lng, lat) =>
              safeFlyTo(lng, lat, { zoom: 11.2, pitch: 46, bearing: 0, duration: 1250 })
            }
          />

          <CrisisRadarAndTimeline
            overallRisk={overallRisk}
            activePresetShortTitle={activePreset?.short_title}
            domainImpacts={domainImpacts}
            timeline={timeline}
            selectedStepIndex={selectedStepIndex}
            onSelectTimelineStep={handleSelectTimelineStep}
            onJumpToModule={setActiveModule}
          />
        </>
      )}
    </div>
  );
}
