import type { StateCreator } from 'zustand';
import type {
  AlertItem,
  DomainKey,
  ModuleKpi,
  OverviewKpisResponse,
  SimStatePayload,
  TelemetryPoint,
  ToastNotification,
  WsStatus,
} from '../../types';
import { normalizeSeverity } from '../../lib/utils';
import type { CommandState } from '../useCommandStore';

export interface TelemetrySlice {
  wsStatus: WsStatus;
  liveKpis: OverviewKpisResponse | null;
  liveTelemetryByDomain: Record<string, TelemetryPoint[]>;
  alerts: AlertItem[];
  toasts: ToastNotification[];
  simState: SimStatePayload | null;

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

const ALL_DOMAINS: DomainKey[] = ['water', 'traffic', 'energy', 'health', 'education'];

export const createTelemetrySlice: StateCreator<CommandState, [], [], TelemetrySlice> = (set) => ({
  wsStatus: 'connecting',
  liveKpis: null,
  liveTelemetryByDomain: {},
  alerts: [],
  toasts: [],
  simState: null,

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

      // Single domain point { domain, value, metric, ... }
      if (typeof tick.domain === 'string' && typeof tick.value === 'number') {
        const domain = tick.domain;
        const prev = nextTelemetry[domain] ?? [];
        const pt: TelemetryPoint = {
          time: nowIso,
          domain,
          entity_id: typeof tick.entity_id === 'string' ? tick.entity_id : state.activeCitySlug,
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

      // Multi-domain modules/kpis/metrics payload
      const modulesBlob = (tick.modules ?? tick.kpis ?? tick.metrics) as
        | Record<string, unknown>
        | undefined;
      if (modulesBlob && typeof modulesBlob === 'object') {
        const updatedModules: Partial<Record<DomainKey, ModuleKpi>> = {};

        for (const dk of ALL_DOMAINS) {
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
                entity_id: state.activeCitySlug,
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
});
