import { useCommandStore } from '../store/useCommandStore';

export const API_BASE = (import.meta.env.VITE_API_BASE || '/api/v1').replace(/\/$/, '');

/** Append `?city=<activeCitySlug>` to any API path unless already specified. */
export function withActiveCity(path: string, explicitCity?: string): string {
  const city = explicitCity || useCommandStore.getState().activeCitySlug || 'istanbul';
  if (/[?&]city=/.test(path) || path.startsWith('/cities')) {
    return path;
  }
  const sep = path.includes('?') ? '&' : '?';
  return `${path}${sep}city=${encodeURIComponent(city)}`;
}

/** Build standardized `?district=...&lod=...&bbox=...` query string for spatial network endpoints. */
export function buildNetworkQueryString(
  district = 'all',
  lod: 0 | 1 | 2 = 2,
  bbox?: string | null,
): string {
  const params = new URLSearchParams({
    district,
    lod: String(lod),
  });
  if (bbox) {
    params.set('bbox', bbox);
  }
  return params.toString();
}

/** Shared JSON HTTP client with automatic active-city scoping and descriptive error wrapping. */
export async function requestJson<T>(
  path: string,
  init?: RequestInit,
  label = 'API',
): Promise<T> {
  const res = await fetch(`${API_BASE}${withActiveCity(path)}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`${label} ${res.status} (${path}): ${text || res.statusText}`);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}
