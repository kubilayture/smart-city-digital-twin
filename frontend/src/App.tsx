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
import { useCommandStore } from './store/useCommandStore';
import { useCrisisStore } from './modules/crisis/useCrisisStore';
import { IstanbulMap } from './map/IstanbulMap';
import { TopHudBar } from './components/hud/TopHudBar';
import { LeftModuleDock } from './components/hud/LeftModuleDock';
import { RightAnalyticsDrawer } from './components/hud/RightAnalyticsDrawer';
import { BottomScenarioBar } from './components/hud/BottomScenarioBar';
import { ToastStack } from './components/hud/ToastStack';
import { useWaterNetworkQuery } from './modules/water/useWaterData';
import { useTrafficNetworkQuery } from './modules/traffic/useTrafficData';
import { useEnergyNetworkQuery } from './modules/energy/useEnergyData';
import { useHealthNetworkQuery } from './modules/health/useHealthData';
import { useEducationNetworkQuery } from './modules/education/useEducationData';

// Code-split secondary drawers, modals, telemetry badge & module popovers
const TimeMachineBar = lazy(() =>
  import('./components/hud/TimeMachineBar').then((m) => ({ default: m.TimeMachineBar })),
);
const CopilotDrawer = lazy(() =>
  import('./components/hud/CopilotDrawer').then((m) => ({ default: m.CopilotDrawer })),
);
const AlertCenterDrawer = lazy(() =>
  import('./components/hud/AlertCenterDrawer').then((m) => ({
    default: m.AlertCenterDrawer,
  })),
);
const PerfHudBadge = lazy(() =>
  import('./components/hud/PerfHudBadge').then((m) => ({ default: m.PerfHudBadge })),
);
const ScenarioCompareModal = lazy(() =>
  import('./modules/crisis/ScenarioCompareModal').then((m) => ({
    default: m.ScenarioCompareModal,
  })),
);
const ValveControlPopover = lazy(() =>
  import('./modules/water/ValveControlPopover').then((m) => ({
    default: m.ValveControlPopover,
  })),
);
const RoadIncidentPopover = lazy(() =>
  import('./modules/traffic/RoadIncidentPopover').then((m) => ({
    default: m.RoadIncidentPopover,
  })),
);
const SubstationControlPopover = lazy(() =>
  import('./modules/energy/SubstationControlPopover').then((m) => ({
    default: m.SubstationControlPopover,
  })),
);
const HospitalControlPopover = lazy(() =>
  import('./modules/health/HospitalControlPopover').then((m) => ({
    default: m.HospitalControlPopover,
  })),
);
const EducationControlPopover = lazy(() =>
  import('./modules/education/EducationControlPopover').then((m) => ({
    default: m.EducationControlPopover,
  })),
);

export function App() {
  const appRootRef = useRef<HTMLDivElement | null>(null);

  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const setCities = useCommandStore((s) => s.setCities);

  useEffect(() => {
    const city = cities.find((c) => c.slug === activeCitySlug);
    if (city) {
      document.title = `${city.name} Dijital İkiz — ${city.branding?.subtitle || 'Modüler Akıllı Şehir Kontrol Merkezi'}`;
    } else {
      document.title = 'Akıllı Şehir Dijital İkiz — Modüler Şehir Kontrol Merkezi';
    }
  }, [activeCitySlug, cities]);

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

  // Defer CopilotDrawer chunk download until first open, then keep mounted to retain chat history
  const [copilotEverOpened, setCopilotEverOpened] = useState(false);
  useEffect(() => {
    if (copilotOpen && !copilotEverOpened) {
      setCopilotEverOpened(true);
    }
  }, [copilotOpen, copilotEverOpened]);

  const activeDomain = MODULE_CONFIGS[activeModule].domain;

  // Connect live WebSocket stream (/ws/live)
  useLiveWebSocket();

  // 0. Registered Modular City Packs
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

  // 1. Overview KPIs (city-scoped)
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

  // 2. Districts GeoJSON (city-scoped + zoom LOD with seamless placeholderData)
  const { data: districtsGeoJson } = useQuery({
    queryKey: ['geo-districts', activeCitySlug, viewportLod],
    queryFn: () => fetchDistrictsGeoJson(viewportLod),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
    retry: 1,
  });

  // 3. Selected District Neighborhoods GeoJSON (all 39 Istanbul districts!)
  const { data: neighborhoodsGeoJson } = useQuery({
    queryKey: ['geo-neighborhoods', activeCitySlug, selectedDistrictSlug],
    queryFn: () => fetchNeighborhoodsGeoJson(selectedDistrictSlug, 2),
    enabled: Boolean(selectedDistrictSlug),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
    retry: 1,
  });

  // 4. 24h Telemetry History for Active Domain (city-scoped)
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

  // 5. Initial Alerts (city-scoped)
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

  // 6. Open Data Portal Status (city-scoped)
  const { data: ibbStatus } = useQuery({
    queryKey: ['ibb-status', activeCitySlug],
    queryFn: fetchIbbStatus,
    refetchInterval: 60_000,
    retry: 1,
  });

  // 6b. Live Open-Meteo Weather & EMSC Seismic Feeds (city-scoped)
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

  // 7. Phase 1 Water Network (shared cache for ValveControlPopover, Map & Drawer)
  const { data: waterNetwork } = useWaterNetworkQuery(activeModule === 'water', 'all');

  // 8. Phase 2 Traffic Network (shared cache for RoadIncidentPopover, Map & Drawer)
  const { data: trafficNetwork } = useTrafficNetworkQuery(activeModule === 'traffic', 'all');

  // 9. Phase 3 Energy Network (shared cache for SubstationControlPopover, Map & Drawer)
  const { data: energyNetwork } = useEnergyNetworkQuery(activeModule === 'energy', 'all');

  // 10. Phase 4 Health Network (shared cache for HospitalControlPopover, Map & Drawer)
  const { data: healthNetwork } = useHealthNetworkQuery(activeModule === 'health', 'all');

  // 11. Phase 5 Education Network (shared cache for EducationControlPopover, Map & Drawer)
  const { data: educationNetwork } = useEducationNetworkQuery(
    activeModule === 'education',
    'all',
  );

  return (
    <div
      ref={appRootRef}
      className="relative h-screen w-screen overflow-hidden bg-[#040812] text-slate-100"
    >
      {/* Full-Screen 3D MapLibre + Deck.gl Map */}
      <IstanbulMap
        districts={districtsGeoJson}
        pilotNeighborhoods={selectedDistrictSlug ? neighborhoodsGeoJson : undefined}
        seismic={liveSeismic}
      />

      {/* Command Center Glassmorphic HUD */}
      <TopHudBar ibbStatus={ibbStatus} weather={liveWeather} seismic={liveSeismic} />
      <LeftModuleDock />
      <RightAnalyticsDrawer districts={districtsGeoJson?.features ?? []} />

      <Suspense fallback={null}>
        {activeModule === 'water' && <ValveControlPopover network={waterNetwork} />}
        {activeModule === 'traffic' && <RoadIncidentPopover network={trafficNetwork} />}
        {activeModule === 'energy' && <SubstationControlPopover network={energyNetwork} />}
        {activeModule === 'health' && <HospitalControlPopover network={healthNetwork} />}
        {activeModule === 'education' && <EducationControlPopover network={educationNetwork} />}
        {timeMachineOpen && <TimeMachineBar />}
        {copilotEverOpened && <CopilotDrawer />}
        <PerfHudBadge />
      </Suspense>

      <BottomScenarioBar />

      {/* Alerts Slide-Over, Scenario Comparison Modal & Live Toast Stack */}
      <Suspense fallback={null}>
        {alertsDrawerOpen && <AlertCenterDrawer />}
        {compareModalOpen && <ScenarioCompareModal />}
      </Suspense>
      <ToastStack />
    </div>
  );
}

export default App;
