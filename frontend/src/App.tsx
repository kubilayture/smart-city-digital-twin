import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import {
  fetchAlerts,
  fetchCities,
  fetchDistrictsGeoJson,
  fetchIbbStatus,
  fetchLiveSeismic,
  fetchLiveWeather,
  fetchNeighborhoodsGeoJson,
  fetchOverviewKpis,
  fetchTelemetryHistory,
} from './lib/api';
import { useLiveWebSocket } from './lib/ws';
import { MODULE_CONFIGS } from './lib/utils';
import { getDomainModule } from './modules/registry';
import { useCommandStore } from './store/useCommandStore';
import { useCrisisStore } from './modules/crisis/useCrisisStore';
import { IstanbulMap } from './map/IstanbulMap';
import { TopHudBar } from './components/hud/TopHudBar';
import { LeftModuleDock } from './components/hud/LeftModuleDock';
import { RightAnalyticsDrawer } from './components/hud/RightAnalyticsDrawer';
import { BottomScenarioBar } from './components/hud/BottomScenarioBar';
import { ToastStack } from './components/hud/ToastStack';

const TimeMachineBar = lazy(() =>
  import('./components/hud/TimeMachineBar').then((m) => ({ default: m.TimeMachineBar })),
);
const CopilotDrawer = lazy(() =>
  import('./components/hud/CopilotDrawer').then((m) => ({ default: m.CopilotDrawer })),
);
const AlertCenterDrawer = lazy(() =>
  import('./components/hud/AlertCenterDrawer').then((m) => ({ default: m.AlertCenterDrawer })),
);
const PerfHudBadge = lazy(() =>
  import('./components/hud/PerfHudBadge').then((m) => ({ default: m.PerfHudBadge })),
);
const ScenarioCompareModal = lazy(() =>
  import('./modules/crisis/ScenarioCompareModal').then((m) => ({
    default: m.ScenarioCompareModal,
  })),
);

export function App() {
  const appRootRef = useRef<HTMLDivElement | null>(null);

  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const setCities = useCommandStore((s) => s.setCities);
  const activeModule = useCommandStore((s) => s.activeModule);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const viewportLod = useCommandStore((s) => s.viewportLod);
  const timeMachineOpen = useCommandStore((s) => s.timeMachineOpen);
  const copilotOpen = useCommandStore((s) => s.copilotOpen);
  const alertsDrawerOpen = useCommandStore((s) => s.alertsDrawerOpen);
  const compareModalOpen = useCrisisStore((s) => s.compareModalOpen);
  const setLiveKpis = useCommandStore((s) => s.setLiveKpis);
  const seedTelemetryHistory = useCommandStore((s) => s.seedTelemetryHistory);
  const setAlerts = useCommandStore((s) => s.setAlerts);

  useEffect(() => {
    const city = cities.find((c) => c.slug === activeCitySlug);
    document.title = city
      ? `${city.name} Dijital İkiz — ${city.branding?.subtitle || 'Modüler Akıllı Şehir Kontrol Merkezi'}`
      : 'Akıllı Şehir Dijital İkiz — Modüler Şehir Kontrol Merkezi';
  }, [activeCitySlug, cities]);

  const [copilotEverOpened, setCopilotEverOpened] = useState(false);
  useEffect(() => {
    if (copilotOpen && !copilotEverOpened) {
      setCopilotEverOpened(true);
    }
  }, [copilotOpen, copilotEverOpened]);

  const activeDomain = MODULE_CONFIGS[activeModule].domain;
  const ActivePopover = getDomainModule(activeModule)?.ControlPopover ?? null;

  useLiveWebSocket();

  const { data: citiesData } = useQuery({
    queryKey: ['cities'],
    queryFn: fetchCities,
    staleTime: 10 * 60_000,
    retry: 1,
  });

  useEffect(() => {
    if (citiesData?.cities && citiesData.cities.length > 0) {
      setCities(citiesData.cities);
    }
  }, [citiesData, setCities]);

  const { data: overviewKpis } = useQuery({
    queryKey: ['overview-kpis', activeCitySlug],
    queryFn: fetchOverviewKpis,
    refetchInterval: 30_000,
    retry: 1,
  });

  useEffect(() => {
    if (overviewKpis) {
      setLiveKpis(overviewKpis);
    }
  }, [overviewKpis, setLiveKpis]);

  const { data: districtsGeoJson } = useQuery({
    queryKey: ['geo-districts', activeCitySlug, viewportLod],
    queryFn: () => fetchDistrictsGeoJson(viewportLod),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
    retry: 1,
  });

  const { data: neighborhoodsGeoJson } = useQuery({
    queryKey: ['geo-neighborhoods', activeCitySlug, selectedDistrictSlug],
    queryFn: () => fetchNeighborhoodsGeoJson(selectedDistrictSlug, 2),
    enabled: Boolean(selectedDistrictSlug),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
    retry: 1,
  });

  const { data: telemetryHistory } = useQuery({
    queryKey: ['telemetry-history', activeCitySlug, activeDomain],
    queryFn: () => fetchTelemetryHistory(activeDomain, 24),
    staleTime: 30_000,
    retry: 1,
  });

  useEffect(() => {
    if (telemetryHistory && telemetryHistory.length > 0) {
      seedTelemetryHistory(activeDomain, telemetryHistory);
    }
  }, [activeDomain, telemetryHistory, seedTelemetryHistory]);

  const { data: initialAlerts } = useQuery({
    queryKey: ['alerts', activeCitySlug],
    queryFn: () => fetchAlerts(30),
    refetchInterval: 45_000,
    retry: 1,
  });

  useEffect(() => {
    if (initialAlerts) {
      setAlerts(initialAlerts);
    }
  }, [initialAlerts, setAlerts]);

  const { data: ibbStatus } = useQuery({
    queryKey: ['ibb-status', activeCitySlug],
    queryFn: fetchIbbStatus,
    refetchInterval: 60_000,
    retry: 1,
  });

  const { data: liveWeather } = useQuery({
    queryKey: ['live-weather', activeCitySlug],
    queryFn: fetchLiveWeather,
    staleTime: 5 * 60_000,
    refetchInterval: 5 * 60_000,
    retry: 1,
  });

  const { data: liveSeismic } = useQuery({
    queryKey: ['live-seismic', activeCitySlug],
    queryFn: fetchLiveSeismic,
    staleTime: 3 * 60_000,
    refetchInterval: 3 * 60_000,
    retry: 1,
  });

  return (
    <div
      ref={appRootRef}
      className="relative h-screen w-screen overflow-hidden bg-[#040812] text-slate-100"
    >
      <IstanbulMap
        districts={districtsGeoJson}
        pilotNeighborhoods={selectedDistrictSlug ? neighborhoodsGeoJson : undefined}
        seismic={liveSeismic}
      />

      <TopHudBar ibbStatus={ibbStatus} weather={liveWeather} seismic={liveSeismic} />
      <LeftModuleDock />
      <RightAnalyticsDrawer districts={districtsGeoJson?.features ?? []} />

      <Suspense fallback={null}>
        {ActivePopover && <ActivePopover />}
        {timeMachineOpen && <TimeMachineBar />}
        {copilotEverOpened && <CopilotDrawer />}
        <PerfHudBadge />
      </Suspense>

      <BottomScenarioBar />

      <Suspense fallback={null}>
        {alertsDrawerOpen && <AlertCenterDrawer />}
        {compareModalOpen && <ScenarioCompareModal />}
      </Suspense>
      <ToastStack />
    </div>
  );
}

export default App;
