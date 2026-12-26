import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useCommandStore } from '../store/useCommandStore';
import type { AlertItem, SimStatePayload } from '../types';

const LOCAL_MUTATION_SUPPRESS_MS = 800;
const localMutationTsByDomain = new Map<string, number>();

/**
 * Record timestamp of a local simulation mutation so incoming WS `sim.state` echoes
 * within 800ms do not trigger redundant full-network query refetches.
 */
export function markLocalSimMutation(domain: string): void {
  if (!domain) return;
  localMutationTsByDomain.set(domain.toLowerCase(), Date.now());
}

function getWsUrl(): string {
  const protocol = window.location.protocol === 'https:' ? 'wss://' : 'ws://';
  const path = import.meta.env.VITE_WS_PATH || '/ws/live';
  if (path.startsWith('ws://') || path.startsWith('wss://')) {
    return path;
  }
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${protocol}${window.location.host}${normalizedPath}`;
}

export function useLiveWebSocket(): void {
  const queryClient = useQueryClient();
  const reconnectTimerRef = useRef<number | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const attemptRef = useRef(0);

  useEffect(() => {
    let unmounted = false;

    const connect = () => {
      if (unmounted) return;
      const store = useCommandStore.getState();
      store.setWsStatus('connecting');

      let ws: WebSocket;
      try {
        ws = new WebSocket(getWsUrl());
      } catch {
        store.setWsStatus('disconnected');
        scheduleReconnect();
        return;
      }

      wsRef.current = ws;

      ws.onopen = () => {
        if (unmounted) {
          ws.close();
          return;
        }
        attemptRef.current = 0;
        useCommandStore.getState().setWsStatus('connected');
      };

      ws.onmessage = (event) => {
        if (unmounted) return;
        try {
          const raw = JSON.parse(event.data) as Record<string, unknown>;
          const msgType = String(raw.type ?? raw.event ?? raw.channel ?? '');
          const payload = (raw.data ?? raw.payload ?? raw) as Record<string, unknown>;
          const current = useCommandStore.getState();

          const msgCity = String(payload.city ?? raw.city ?? '').toLowerCase();

          switch (msgType) {
            case 'telemetry.tick': {
              if (!msgCity || msgCity === current.activeCitySlug) {
                current.applyTelemetryTick(payload);
              }
              break;
            }
            case 'alerts.new': {
              if (msgCity && msgCity !== current.activeCitySlug) {
                break;
              }
              const alertObj = (payload.alert ?? payload) as unknown as AlertItem;
              if (alertObj && (alertObj.id !== undefined || alertObj.title)) {
                current.addAlert(
                  {
                    ...alertObj,
                    id: alertObj.id ?? `live-${Date.now()}`,
                  },
                  true,
                );
              }
              break;
            }
            case 'alerts.ack': {
              const ackId = (payload.id ?? payload.alert_id ?? raw.id) as
                | string
                | number
                | undefined;
              if (ackId !== undefined) {
                current.markAlertAcknowledged(ackId);
              }
              break;
            }
            case 'sim.state': {
              const simPayload = payload as SimStatePayload;
              current.setSimState(simPayload);
              const simDomain = String(simPayload.domain ?? raw.domain ?? '').toLowerCase();

              // Skip redundant query invalidations when this frame echoes a local mutation within 800ms
              const now = Date.now();
              const lastLocalTs = simDomain ? (localMutationTsByDomain.get(simDomain) ?? 0) : 0;
              const isLocalEcho = Boolean(simDomain) && now - lastLocalTs <= LOCAL_MUTATION_SUPPRESS_MS;

              // Keep cross-module cascade status in sync when any domain changes
              queryClient.invalidateQueries({ queryKey: ['cascade-status'] });
              if (isLocalEcho) {
                break;
              }

              if (simDomain === 'crisis') {
                queryClient.invalidateQueries({ queryKey: ['water-network'] });
                queryClient.invalidateQueries({ queryKey: ['water-dams'] });
                queryClient.invalidateQueries({ queryKey: ['traffic-network'] });
                queryClient.invalidateQueries({ queryKey: ['energy-network'] });
                queryClient.invalidateQueries({ queryKey: ['health-network'] });
                queryClient.invalidateQueries({ queryKey: ['education-network'] });
                queryClient.invalidateQueries({ queryKey: ['overview-kpis'] });
              } else if (simDomain === 'water') {
                queryClient.invalidateQueries({ queryKey: ['water-network'] });
                queryClient.invalidateQueries({ queryKey: ['water-dams'] });
                queryClient.invalidateQueries({ queryKey: ['overview-kpis'] });
              } else if (simDomain === 'traffic') {
                queryClient.invalidateQueries({ queryKey: ['traffic-network'] });
                queryClient.invalidateQueries({ queryKey: ['overview-kpis'] });
              } else if (simDomain === 'energy') {
                queryClient.invalidateQueries({ queryKey: ['energy-network'] });
                queryClient.invalidateQueries({ queryKey: ['overview-kpis'] });
              } else if (simDomain === 'health') {
                queryClient.invalidateQueries({ queryKey: ['health-network'] });
                queryClient.invalidateQueries({ queryKey: ['overview-kpis'] });
              } else if (simDomain === 'education') {
                queryClient.invalidateQueries({ queryKey: ['education-network'] });
                queryClient.invalidateQueries({ queryKey: ['overview-kpis'] });
              }
              break;
            }
            default:
              break;
          }
        } catch {
          // Ignore non-JSON frames (e.g. heartbeat pong)
        }
      };

      ws.onerror = () => {
        // onclose will handle status update & backoff reconnect
      };

      ws.onclose = () => {
        if (unmounted) return;
        useCommandStore.getState().setWsStatus('disconnected');
        scheduleReconnect();
      };
    };

    const scheduleReconnect = () => {
      if (unmounted) return;
      attemptRef.current += 1;
      const delay = Math.min(12000, 1200 * Math.pow(1.45, Math.min(attemptRef.current, 6)));
      reconnectTimerRef.current = window.setTimeout(connect, delay);
    };

    connect();

    return () => {
      unmounted = true;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.close();
      }
    };
  }, [queryClient]);
}
