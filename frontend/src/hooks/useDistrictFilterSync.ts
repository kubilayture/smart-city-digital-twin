import { useCallback, useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { getDistrictNameTr } from '../lib/districts';
import { findDistrictCenterInCache } from '../components/hud/DistrictFilterSelect';
import { useCommandStore } from '../store/useCommandStore';

/**
 * Synchronizes a domain panel's local district filter with the global `selectedDistrictSlug`,
 * flying smoothly to the district centroid from the GeoJSON cache when picked from the filter.
 */
export function useDistrictFilterSync(initialFallback = 'all') {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const selectedDistrictSlug = useCommandStore((s) => s.selectedDistrictSlug);
  const selectDistrict = useCommandStore((s) => s.selectDistrict);

  const [districtFilter, setDistrictFilter] = useState<string>(
    () => selectedDistrictSlug ?? initialFallback,
  );

  useEffect(() => {
    setDistrictFilter(selectedDistrictSlug ?? initialFallback);
  }, [selectedDistrictSlug, initialFallback]);

  const handleDistrictFilterChange = useCallback(
    (slug: string) => {
      setDistrictFilter(slug);
      if (slug === 'all' || slug === 'citywide') {
        selectDistrict(null);
      } else {
        const center = findDistrictCenterInCache(queryClient, activeCitySlug, slug);
        selectDistrict(slug, getDistrictNameTr(slug), center);
      }
    },
    [queryClient, activeCitySlug, selectDistrict],
  );

  return { districtFilter, setDistrictFilter, handleDistrictFilterChange };
}
