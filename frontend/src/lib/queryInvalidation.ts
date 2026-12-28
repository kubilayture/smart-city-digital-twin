import type { QueryClient } from '@tanstack/react-query';

export const DOMAIN_QUERY_PREFIXES: Record<string, readonly string[]> = {
  water: ['water-network', 'water-dams'],
  traffic: ['traffic-network'],
  energy: ['energy-network'],
  health: ['health-network'],
  education: ['education-network'],
  crisis: ['cascade-status', 'cascade-presets'],
};

export const ALL_MODULE_QUERY_PREFIXES: readonly string[] = [
  'water-network',
  'water-dams',
  'traffic-network',
  'energy-network',
  'health-network',
  'education-network',
  'cascade-status',
  'overview-kpis',
];

/** Invalidate all TanStack queries belonging to a single simulation domain (plus overview KPIs). */
export function invalidateDomainQueries(
  queryClient: QueryClient,
  domain: string,
  citySlug?: string,
): void {
  const normalized = domain.toLowerCase();
  if (normalized === 'crisis' || normalized === 'all') {
    invalidateAllCityModules(queryClient, citySlug);
    return;
  }
  const prefixes = DOMAIN_QUERY_PREFIXES[normalized] ?? [];
  for (const prefix of prefixes) {
    queryClient.invalidateQueries({
      queryKey: citySlug ? [prefix, citySlug] : [prefix],
    });
  }
  queryClient.invalidateQueries({
    queryKey: citySlug ? ['overview-kpis', citySlug] : ['overview-kpis'],
  });
}

/** Invalidate every domain network, cascade status, and overview KPI cache cleanly in one place. */
export function invalidateAllCityModules(
  queryClient: QueryClient,
  citySlug?: string,
): void {
  for (const prefix of ALL_MODULE_QUERY_PREFIXES) {
    queryClient.invalidateQueries({
      queryKey: citySlug ? [prefix, citySlug] : [prefix],
    });
  }
}
