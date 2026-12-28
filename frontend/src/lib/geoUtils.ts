/** Single source of truth for finite coordinate checks, numeric formatting, and polyline midpoints. */

export function isFiniteCoord(lng: unknown, lat: unknown): lng is number {
  return (
    typeof lng === 'number' &&
    typeof lat === 'number' &&
    Number.isFinite(lng) &&
    Number.isFinite(lat)
  );
}

export function safeNum(val: unknown, fallback = 0): number {
  const n = typeof val === 'number' ? val : Number(val);
  return Number.isFinite(n) ? n : fallback;
}

export function safeFixed(val: unknown, digits = 1, fallback = '0'): string {
  const n = safeNum(val, Number.NaN);
  return Number.isFinite(n) ? n.toFixed(digits) : fallback;
}

export function getPolylineMidpoint(
  coords: [number, number][] | undefined | null,
  fallback: [number, number] = [29.0, 41.01],
): [number, number] {
  if (!Array.isArray(coords) || coords.length === 0) return fallback;
  const pt = coords[Math.floor(coords.length / 2)];
  if (!Array.isArray(pt) || pt.length < 2 || !isFiniteCoord(pt[0], pt[1])) {
    return fallback;
  }
  return [pt[0], pt[1]];
}
