import { create } from 'zustand';
import type {
  AlertItem,
  CameraTarget,
  CityManifest,
  DomainKey,
  ModuleId,
  ModuleKpi,
  OverviewKpisResponse,
  PilotSlug,
  SimStatePayload,
  TelemetryPoint,
  TimelineFrame,
  ToastNotification,
  WsStatus,
} from '../types';
import { CAMERA_PRESETS } from '../map/cameraPresets';
import { normalizeSeverity } from '../lib/utils';

interface CommandState {
  // Multi-city registry & active city
  activeCitySlug: string;
  cities: CityManifest[];

  // Navigation & selection
  activeModule: ModuleId;
  selectedDistrictSlug: string | null;
  selectedDistrictName: string | null;
  activePilotSlug: PilotSlug | null;

  // Camera
  cameraTarget: CameraTarget;
  cameraNonce: number;

  // Map toggles
  show3DBuildings: boolean;
  show3DColumns: boolean;
  is3DPitch: boolean;
  showMartinMvt: boolean;
  showSeismicLayer: boolean;

  // Game-engine viewport LOD & performance telemetry HUD
  viewportLod: 0 | 1 | 2;
  viewportZoom: number;
  viewportBbox: string | null;
  showPerfHud: boolean;

  // UI drawers & overlays
  rightDrawerOpen: boolean;
  alertsDrawerOpen: boolean;
  scenariosDrawerOpen: boolean;
  timeMachineOpen: boolean;
  timeMachineFrame: TimelineFrame | null;
  copilotOpen: boolean;

  // Live WebSocket state & data
  wsStatus: WsStatus;
  liveKpis: OverviewKpisResponse | null;
  liveTelemetryByDomain: Record<string, TelemetryPoint[]>;
  alerts: AlertItem[];
  toasts: ToastNotification[];
  simState: SimStatePayload | null;

  // Actions
  setCities: (cities: CityManifest[]) => void;
  setActiveCity: (citySlug: string) => void;
  setActiveModule: (moduleId: ModuleId) => void;
  selectDistrict: (slug: string | null, name?: string | null, center?: [number, number]) => void;
  flyToPreset: (presetId: string) => void;
  flyToTarget: (target: CameraTarget) => void;
  toggle3DBuildings: () => void;
  toggle3DColumns: () => void;
  toggle3DPitch: () => void;
  toggleMartinMvt: () => void;
  toggleSeismicLayer: () => void;
  setViewportLodState: (lod: 0 | 1 | 2, zoom: number, bbox: string | null) => void;
  togglePerfHud: () => void;
  resetCamera: () => void;
  setRightDrawerOpen: (open: boolean) => void;
  toggleRightDrawer: () => void;
  setAlertsDrawerOpen: (open: boolean) => void;
  toggleAlertsDrawer: () => void;
  setScenariosDrawerOpen: (open: boolean) => void;
  toggleScenariosDrawer: () => void;
  toggleTimeMachine: () => void;
  setTimeMachineFrame: (frame: TimelineFrame | null) => void;
  toggleCopilot: () => void;
  setCopilotOpen: (open: boolean) => void;

  // Data hydration & WS updates
  setWsStatus: (status: WsStatus) => void;
  setLiveKpis: (kpis: OverviewKpisResponse) => void;
  applyTelemetryTick: (tick: Record<string, unknown>) => void;
  seedTelemetryHistory: (domain: string, points: TelemetryPoint[]) => void;
  setAlerts: (alerts: AlertItem[]) => void;
  addAlert: (alert: AlertItem, showToast?: boolean) => void;
  markAlertAcknowledged: (id: string | number) => void;
  dismissToast: (id: string) => void;
  setSimState: (sim: SimStatePayload | null) => void;
}

const DEFAULT_ISTANBUL_CITY: CityManifest = {
  slug: 'istanbul',
  name: 'İstanbul',
  plate_code: '34',
  region: 'Marmara',
  population: 15_655_924,
  districts_count: 39,
  camera: { ...CAMERA_PRESETS.istanbul },
  bbox: [27.95, 40.8, 29.95, 41.35],
  branding: {
    title: 'İSTANBUL DİJİTAL İKİZ',
    subtitle: 'Akıllı Şehir Kontrol Merkezi',
    water_agency: 'İSKİ',
  },
  pilots: [
    { slug: 'kadikoy', name: 'Kadıköy', camera: { ...CAMERA_PRESETS.kadikoy } },
    { slug: 'besiktas', name: 'Beşiktaş', camera: { ...CAMERA_PRESETS.besiktas } },
    { slug: 'fatih', name: 'Fatih', camera: { ...CAMERA_PRESETS.fatih } },
  ],
  pilot_slugs: ['kadikoy', 'besiktas', 'fatih'],
  open_data: { portal_name: 'İBB Açık Veri Portalı', portal_type: 'ckan' },
  enabled: true,
};

function getActiveCityManifest(state: { activeCitySlug: string; cities: CityManifest[] }): CityManifest {
  return (
    state.cities.find((c) => c.slug === state.activeCitySlug) ??
    state.cities[0] ??
    DEFAULT_ISTANBUL_CITY
  );
}

export const useCommandStore = create<CommandState>((set) => ({
  activeCitySlug: 'istanbul',
  cities: [DEFAULT_ISTANBUL_CITY],

  activeModule: 'overview',
  selectedDistrictSlug: null,
  selectedDistrictName: null,
  activePilotSlug: null,

  cameraTarget: { ...CAMERA_PRESETS.istanbul, presetId: 'istanbul' },
  cameraNonce: 0,

  show3DBuildings: true,
  show3DColumns: true,
  is3DPitch: true,
  showMartinMvt: false,
  showSeismicLayer: false,

  viewportLod: 0,
  viewportZoom: 10.6,
  viewportBbox: null,
  showPerfHud: false,

  rightDrawerOpen: typeof window !== 'undefined' ? window.innerWidth >= 900 : true,
  alertsDrawerOpen: false,
  scenariosDrawerOpen: false,
  timeMachineOpen: false,
  timeMachineFrame: null,
  copilotOpen: false,

  wsStatus: 'connecting',
  liveKpis: null,
  liveTelemetryByDomain: {},
  alerts: [],
  toasts: [],
  simState: null,

  setCities: (cities) =>
    set((state) => ({
      cities: cities.length > 0 ? cities : state.cities,
    })),

  setActiveCity: (citySlug) =>
    set((state) => {
      const targetCity =
        state.cities.find((c) => c.slug === citySlug) ?? DEFAULT_ISTANBUL_CITY;
      return {
        activeCitySlug: targetCity.slug,
        selectedDistrictSlug: null,
        selectedDistrictName: null,
        activePilotSlug: null,
        viewportLod: 0,
        viewportZoom: targetCity.camera.zoom,
        viewportBbox: null,
        simState: null,
        liveKpis: null,
        liveTelemetryByDomain: {},
        timeMachineFrame: null,
        cameraTarget: {
          ...targetCity.camera,
          pitch: state.is3DPitch ? targetCity.camera.pitch : 0,
          duration: 1800,
          presetId: targetCity.slug,
        },
        cameraNonce: state.cameraNonce + 1,
      };
    }),

  setActiveModule: (moduleId) => set({ activeModule: moduleId }),

  selectDistrict: (slug, name, center) =>
    set((state) => {
      const city = getActiveCityManifest(state);
      const pilot = slug ? city.pilots.find((p) => p.slug === slug) : undefined;
      if (pilot) {
        return {
          selectedDistrictSlug: pilot.slug,
          selectedDistrictName: name ?? pilot.name,
          activePilotSlug: pilot.slug,
          cameraTarget: { ...pilot.camera, presetId: pilot.slug },
          cameraNonce: state.cameraNonce + 1,
          is3DPitch: true,
        };
      }
      if (slug && center && Number.isFinite(center[0]) && Number.isFinite(center[1])) {
        return {
          selectedDistrictSlug: slug,
          selectedDistrictName: name ?? slug,
          activePilotSlug: null,
          is3DPitch: true,
          cameraTarget: {
            lng: center[0],
            lat: center[1],
            zoom: 14.2,
            pitch: 58,
            bearing: -10,
            duration: 1500,
            presetId: 'custom',
          },
          cameraNonce: state.cameraNonce + 1,
        };
      }
      return {
        selectedDistrictSlug: slug,
        selectedDistrictName: slug ? (name ?? slug) : null,
        activePilotSlug: null,
      };
    }),

  flyToPreset: (presetId) =>
    set((state) => {
      const city = getActiveCityManifest(state);
      if (presetId === city.slug || presetId === 'city' || presetId === 'istanbul' && city.slug === 'istanbul') {
        return {
          cameraTarget: {
            ...city.camera,
            pitch: state.is3DPitch ? city.camera.pitch : 0,
            presetId: city.slug,
          },
          cameraNonce: state.cameraNonce + 1,
          activePilotSlug: null,
          selectedDistrictSlug: null,
          selectedDistrictName: null,
        };
      }
      const pilot = city.pilots.find((p) => p.slug === presetId);
      if (pilot) {
        return {
          cameraTarget: {
            ...pilot.camera,
            pitch: state.is3DPitch ? pilot.camera.pitch : 0,
            presetId: pilot.slug,
          },
          cameraNonce: state.cameraNonce + 1,
          activePilotSlug: pilot.slug,
          selectedDistrictSlug: pilot.slug,
          selectedDistrictName: pilot.name,
        };
      }
      const legacy = CAMERA_PRESETS[presetId as keyof typeof CAMERA_PRESETS];
      if (legacy) {
        return {
          cameraTarget: {
            ...legacy,
            pitch: state.is3DPitch ? legacy.pitch : 0,
            presetId,
          },
          cameraNonce: state.cameraNonce + 1,
        };
      }
      return state;
    }),

  flyToTarget: (target) =>
    set((state) => {
      if (!Number.isFinite(target.lng) || !Number.isFinite(target.lat)) {
        return state;
      }
      return {
        cameraTarget: target,
        cameraNonce: state.cameraNonce + 1,
      };
    }),

  toggle3DBuildings: () => set((s) => ({ show3DBuildings: !s.show3DBuildings })),
  toggle3DColumns: () => set((s) => ({ show3DColumns: !s.show3DColumns })),
  toggleMartinMvt: () => set((s) => ({ showMartinMvt: !s.showMartinMvt })),
  toggleSeismicLayer: () => set((s) => ({ showSeismicLayer: !s.showSeismicLayer })),
  setViewportLodState: (lod, zoom, bbox) =>
    set((s) => {
      const nextZoom = Number.isFinite(zoom) ? Number(zoom.toFixed(2)) : s.viewportZoom;
      const nextBbox = lod === 0 ? null : bbox;
      if (
        s.viewportLod === lod &&
        s.viewportZoom === nextZoom &&
        s.viewportBbox === nextBbox
      ) {
        return s;
      }
      return {
        viewportLod: lod,
        viewportZoom: nextZoom,
        viewportBbox: nextBbox,
      };
    }),
  togglePerfHud: () => set((s) => ({ showPerfHud: !s.showPerfHud })),
  toggle3DPitch: () =>
    set((s) => {
      const next3D = !s.is3DPitch;
      return {
        is3DPitch: next3D,
        cameraTarget: {
          ...s.cameraTarget,
          pitch: next3D ? (s.activePilotSlug ? 58 : 48) : 0,
          bearing: next3D ? s.cameraTarget.bearing : 0,
          duration: 750,
        },
        cameraNonce: s.cameraNonce + 1,
      };
    }),

  resetCamera: () =>
    set((s) => {
      const city = getActiveCityManifest(s);
      return {
        selectedDistrictSlug: null,
        selectedDistrictName: null,
        activePilotSlug: null,
        is3DPitch: true,
        cameraTarget: { ...city.camera, presetId: city.slug },
        cameraNonce: s.cameraNonce + 1,
      };
    }),

  setRightDrawerOpen: (open) => set({ rightDrawerOpen: open }),
  toggleRightDrawer: () => set((s) => ({ rightDrawerOpen: !s.rightDrawerOpen })),
  setAlertsDrawerOpen: (open) => set({ alertsDrawerOpen: open }),
  toggleAlertsDrawer: () => set((s) => ({ alertsDrawerOpen: !s.alertsDrawerOpen })),
  setScenariosDrawerOpen: (open) => set({ scenariosDrawerOpen: open }),
  toggleScenariosDrawer: () => set((s) => ({ scenariosDrawerOpen: !s.scenariosDrawerOpen })),
  toggleTimeMachine: () =>
    set((s) => ({
      timeMachineOpen: !s.timeMachineOpen,
      timeMachineFrame: s.timeMachineOpen ? null : s.timeMachineFrame,
    })),
  setTimeMachineFrame: (timeMachineFrame) => set({ timeMachineFrame }),
  toggleCopilot: () => set((s) => ({ copilotOpen: !s.copilotOpen })),
  setCopilotOpen: (copilotOpen) => set({ copilotOpen }),

  setWsStatus: (wsStatus) => set({ wsStatus }),

  setLiveKpis: (liveKpis) => set({ liveKpis }),

  seedTelemetryHistory: (domain, points) =>
    set((state) => ({
      liveTelemetryByDomain: {
        ...state.liveTelemetryByDomain,
        [domain]: points.slice(-120),
      },
    })),

  applyTelemetryTick: (tick) =>
    set((state) => {
      const nowIso =
        (typeof tick.timestamp === 'string' && tick.timestamp) ||
        (typeof tick.time === 'string' && tick.time) ||
        new Date().toISOString();

      const nextTelemetry = { ...state.liveTelemetryByDomain };
      let nextKpis = state.liveKpis;

      // Case 1: tick carries a single domain point { domain, value, metric, ... }
      if (typeof tick.domain === 'string' && typeof tick.value === 'number') {
        const domain = tick.domain;
        const prev = nextTelemetry[domain] ?? [];
        const pt: TelemetryPoint = {
          time: nowIso,
          domain,
          entity_id: typeof tick.entity_id === 'string' ? tick.entity_id : 'city',
          metric: typeof tick.metric === 'string' ? tick.metric : 'live',
          value: tick.value,
        };
        nextTelemetry[domain] = [...prev.slice(-119), pt];

        if (nextKpis && domain in nextKpis.modules) {
          const dk = domain as DomainKey;
          nextKpis = {
            ...nextKpis,
            timestamp: nowIso,
            modules: {
              ...nextKpis.modules,
              [dk]: {
                ...nextKpis.modules[dk],
                primary_metric: tick.value,
              },
            },
          };
        }
      }

      // Case 2: tick carries a `modules` object or `metrics` map with all domains
      const modulesBlob = (tick.modules ?? tick.kpis ?? tick.metrics) as
        | Record<string, unknown>
        | undefined;
      if (modulesBlob && typeof modulesBlob === 'object') {
        const updatedModules: Partial<Record<DomainKey, ModuleKpi>> = {};
        const domains: DomainKey[] = ['water', 'traffic', 'energy', 'health', 'education'];

        for (const dk of domains) {
          const entry = modulesBlob[dk];
          if (entry === undefined || entry === null) continue;

          let numericVal: number | null = null;
          if (typeof entry === 'number') {
            numericVal = entry;
            if (nextKpis?.modules[dk]) {
              updatedModules[dk] = {
                ...nextKpis.modules[dk],
                primary_metric: entry,
              };
            }
          } else if (typeof entry === 'object') {
            const obj = entry as Partial<ModuleKpi> & { value?: number };
            const candidate =
              typeof obj.primary_metric === 'number'
                ? obj.primary_metric
                : typeof obj.value === 'number'
                  ? obj.value
                  : null;
            if (candidate !== null) numericVal = candidate;
            if (nextKpis?.modules[dk]) {
              updatedModules[dk] = {
                ...nextKpis.modules[dk],
                ...obj,
                primary_metric: candidate ?? nextKpis.modules[dk].primary_metric,
              };
            }
          }

          if (numericVal !== null) {
            const prev = nextTelemetry[dk] ?? [];
            nextTelemetry[dk] = [
              ...prev.slice(-119),
              {
                time: nowIso,
                domain: dk,
                entity_id: 'istanbul',
                metric: 'primary',
                value: numericVal,
              },
            ];
          }
        }

        if (nextKpis && Object.keys(updatedModules).length > 0) {
          nextKpis = {
            ...nextKpis,
            timestamp: nowIso,
            modules: {
              ...nextKpis.modules,
              ...updatedModules,
            },
          };
        }
      }

      return {
        liveKpis: nextKpis,
        liveTelemetryByDomain: nextTelemetry,
      };
    }),

  setAlerts: (alerts) => set({ alerts }),

  addAlert: (rawAlert, showToast = true) =>
    set((state) => {
      const alert: AlertItem = {
        ...rawAlert,
        severity: normalizeSeverity(rawAlert.severity),
        created_at: rawAlert.created_at || new Date().toISOString(),
        acknowledged: Boolean(rawAlert.acknowledged),
      };
      const exists = state.alerts.some((a) => String(a.id) === String(alert.id));
      const nextAlerts = exists
        ? state.alerts.map((a) => (String(a.id) === String(alert.id) ? alert : a))
        : [alert, ...state.alerts].slice(0, 60);

      const nextToasts = showToast
        ? [
            {
              id: `toast-${alert.id}-${Date.now()}`,
              title: alert.title || 'Yeni Sistem Uyarısı',
              message: alert.message || '',
              severity: alert.severity,
              domain: alert.domain,
              createdAt: Date.now(),
            },
            ...state.toasts,
          ].slice(0, 4)
        : state.toasts;

      return {
        alerts: nextAlerts,
        toasts: nextToasts,
      };
    }),

  markAlertAcknowledged: (id) =>
    set((state) => ({
      alerts: state.alerts.map((a) =>
        String(a.id) === String(id)
          ? { ...a, acknowledged: true, acknowledged_at: new Date().toISOString() }
          : a,
      ),
    })),

  dismissToast: (id) =>
    set((state) => ({
      toasts: state.toasts.filter((t) => t.id !== id),
    })),

  setSimState: (simState) => set({ simState }),
}));
