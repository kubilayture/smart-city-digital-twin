import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useCommandStore } from '../store/useCommandStore';
import { invalidateDomainQueries } from './queryInvalidation';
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

function sendCitySubscription(ws: WebSocket | null, citySlug: string): void {
  if (!ws || ws.readyState !== WebSocket.OPEN) return;
  try {
    ws.send(JSON.stringify({ action: 'subscribe', city: citySlug }));
  } catch {
    // Ignore transient send errors while closing
  }
}

export function useLiveWebSocket(): void {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const reconnectTimerRef = useRef<number | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const attemptRef = useRef(0);

  // Sync city-scoped WS subscription whenever activeCitySlug changes
  useEffect(() => {
    sendCitySubscription(wsRef.current, activeCitySlug);
  }, [activeCitySlug]);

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
        const current = useCommandStore.getState();
        current.setWsStatus('connected');
        sendCitySubscription(ws, current.activeCitySlug);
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
              if (msgCity && msgCity !== current.activeCitySlug) {
                break;
              }
              const simPayload = payload as SimStatePayload;
              current.setSimState(simPayload);
              const simDomain = String(simPayload.domain ?? raw.domain ?? '').toLowerCase();

              const now = Date.now();
              const lastLocalTs = simDomain ? (localMutationTsByDomain.get(simDomain) ?? 0) : 0;
              const isLocalEcho = Boolean(simDomain) && now - lastLocalTs <= LOCAL_MUTATION_SUPPRESS_MS;

              queryClient.invalidateQueries({ queryKey: ['cascade-status', current.activeCitySlug] });
              if (isLocalEcho) {
                break;
              }

              if (simDomain) {
                invalidateDomainQueries(queryClient, simDomain, current.activeCitySlug);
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
