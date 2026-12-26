export type ViewportLod = 0 | 1 | 2;

export type ViewportBbox = [number, number, number, number]; // [minLng, minLat, maxLng, maxLat]

/**
 * Compute discrete map LOD (0 = macro city, 1 = district corridor, 2 = street detail)
 * with zoom hysteresis so zooming near a boundary never causes oscillation or fetch thrash:
 * - LOD 0: z < 11.0 (promote to 1 at >= 11.15)
 * - LOD 1: 11.0 <= z < 13.0 (demote to 0 at < 10.85, promote to 2 at >= 13.15)
 * - LOD 2: z >= 13.0 (demote to 1 at < 12.85)
 */
export function computeLodWithHysteresis(
  zoom: number,
  prevLod: ViewportLod,
): ViewportLod {
  if (!Number.isFinite(zoom)) return prevLod;

  if (prevLod === 0) {
    if (zoom >= 13.15) return 2;
    if (zoom >= 11.15) return 1;
    return 0;
  }

  if (prevLod === 1) {
    if (zoom >= 13.15) return 2;
    if (zoom < 10.85) return 0;
    return 1;
  }

  // prevLod === 2
  if (zoom < 10.85) return 0;
  if (zoom < 12.85) return 1;
  return 2;
}

/**
 * Expand viewport bounds by +30% padding on each axis and quantize to stable grid steps
 * (`0.02°` at LOD 1, `0.005°` at LOD 2) to maximize backend & TanStack Query cache hits.
 * Returns `null` at LOD 0 so macro city queries fetch the entire city without spatial clipping.
 */
export function expandAndQuantizeBbox(
  bounds: ViewportBbox,
  lod: ViewportLod,
): ViewportBbox | null {
  if (lod === 0) return null;

  const [rawMinLng, rawMinLat, rawMaxLng, rawMaxLat] = bounds;
  if (
    !Number.isFinite(rawMinLng) ||
    !Number.isFinite(rawMinLat) ||
    !Number.isFinite(rawMaxLng) ||
    !Number.isFinite(rawMaxLat)
  ) {
    return null;
  }

  const minLng = Math.min(rawMinLng, rawMaxLng);
  const maxLng = Math.max(rawMinLng, rawMaxLng);
  const minLat = Math.min(rawMinLat, rawMaxLat);
  const maxLat = Math.max(rawMinLat, rawMaxLat);

  const step = lod === 1 ? 0.02 : 0.005;
  const spanLng = Math.max(maxLng - minLng, step);
  const spanLat = Math.max(maxLat - minLat, step);

  const padLng = spanLng * 0.3;
  const padLat = spanLat * 0.3;

  const qMinLng = Math.max(-180, Math.floor((minLng - padLng) / step) * step);
  const qMinLat = Math.max(-85, Math.floor((minLat - padLat) / step) * step);
  const qMaxLng = Math.min(180, Math.ceil((maxLng + padLng) / step) * step);
  const qMaxLat = Math.min(85, Math.ceil((maxLat + padLat) / step) * step);

  return [
    Number(qMinLng.toFixed(5)),
    Number(qMinLat.toFixed(5)),
    Number(qMaxLng.toFixed(5)),
    Number(qMaxLat.toFixed(5)),
  ];
}

/**
 * Frustum containment test: returns `true` when the live viewport is still completely
 * contained inside the previously fetched padded bbox, allowing small pans to skip network fetches.
 */
export function isViewportInsidePadded(
  view: ViewportBbox,
  padded: ViewportBbox | null,
): boolean {
  if (!padded) return false;
  const [vMinLng, vMinLat, vMaxLng, vMaxLat] = view;
  const [pMinLng, pMinLat, pMaxLng, pMaxLat] = padded;
  if (
    !Number.isFinite(vMinLng) ||
    !Number.isFinite(vMinLat) ||
    !Number.isFinite(vMaxLng) ||
    !Number.isFinite(vMaxLat)
  ) {
    return false;
  }
  return (
    vMinLng >= pMinLng &&
    vMinLat >= pMinLat &&
    vMaxLng <= pMaxLng &&
    vMaxLat <= pMaxLat
  );
}

/**
 * Format a bounding box tuple into the backend query param string `minx,miny,maxx,maxy`.
 */
export function formatBboxParam(bbox: ViewportBbox | null): string | null {
  if (!bbox) return null;
  const [minLng, minLat, maxLng, maxLat] = bbox;
  if (
    !Number.isFinite(minLng) ||
    !Number.isFinite(minLat) ||
    !Number.isFinite(maxLng) ||
    !Number.isFinite(maxLat)
  ) {
    return null;
  }
  return `${minLng.toFixed(4)},${minLat.toFixed(4)},${maxLng.toFixed(4)},${maxLat.toFixed(4)}`;
}
