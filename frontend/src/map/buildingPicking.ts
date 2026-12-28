import type maplibregl from 'maplibre-gl';

type Ring = GeoJSON.Position[];

export interface PickedSingleBuilding {
  polygon: GeoJSON.Polygon;
  queryLngLat: [number, number];
  heightM: number;
  baseM: number;
}

function pointInRing(x: number, y: number, ring: Ring): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0];
    const yi = ring[i][1];
    const xj = ring[j][0];
    const yj = ring[j][1];
    const intersects =
      yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi + 1e-12) + xi;
    if (intersects) inside = !inside;
  }
  return inside;
}

function ringCentroid(ring: Ring): [number, number] {
  if (ring.length === 0) return [0, 0];
  const hasClosing =
    ring.length > 1 &&
    ring[0][0] === ring[ring.length - 1][0] &&
    ring[0][1] === ring[ring.length - 1][1];
  const len = hasClosing ? ring.length - 1 : ring.length;
  let sx = 0;
  let sy = 0;
  for (let i = 0; i < len; i++) {
    sx += ring[i][0];
    sy += ring[i][1];
  }
  return [sx / Math.max(1, len), sy / Math.max(1, len)];
}

function pointToSegmentDistSq(
  px: number,
  py: number,
  ax: number,
  ay: number,
  bx: number,
  by: number,
): number {
  const dx = bx - ax;
  const dy = by - ay;
  const lenSq = dx * dx + dy * dy;
  if (lenSq < 1e-9) return (px - ax) * (px - ax) + (py - ay) * (py - ay);
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lenSq));
  const cx = ax + t * dx;
  const cy = ay + t * dy;
  return (px - cx) * (px - cx) + (py - cy) * (py - cy);
}

/**
 * OpenMapTiles vector tiles merge multiple equal-height buildings inside a tile into one
 * MultiPolygon feature. Extract ONLY the single clicked building polygon using both 2D ground
 * point-in-polygon and pitch-compensated 3D screen-space extrusion hit-testing.
 */
export function pickSingleBuildingFromHits(
  map: maplibregl.Map,
  hits: maplibregl.MapGeoJSONFeature[],
  point: { x: number; y: number },
  lngLat: { lng: number; lat: number },
): PickedSingleBuilding | null {
  const zoom = map.getZoom();
  const pitchRad = (map.getPitch() * Math.PI) / 180;
  const metersPerPx =
    (156543.03392 * Math.cos((lngLat.lat * Math.PI) / 180)) / Math.pow(2, zoom);
  const sinPitch = Math.sin(pitchRad);

  let bestScore = Number.POSITIVE_INFINITY;
  let best: PickedSingleBuilding | null = null;

  for (const hit of hits) {
    const geom = hit.geometry;
    if (!geom || (geom.type !== 'Polygon' && geom.type !== 'MultiPolygon')) continue;

    const props = (hit.properties ?? {}) as Record<string, unknown>;
    const rawH = Number(props.render_height ?? props.height ?? 14);
    const rawBase = Number(props.render_min_height ?? props.min_height ?? 0);
    const heightM = Number.isFinite(rawH) && rawH > 0 ? Math.round(rawH * 10) / 10 : 14;
    const baseM = Number.isFinite(rawBase) && rawBase >= 0 ? rawBase : 0;

    const dyRoofPx = (heightM / Math.max(0.01, metersPerPx)) * sinPitch;
    const dyBasePx = (baseM / Math.max(0.01, metersPerPx)) * sinPitch;
    const dyMidPx = (dyRoofPx + dyBasePx) * 0.5;

    const polyList: GeoJSON.Position[][][] =
      geom.type === 'Polygon' ? [geom.coordinates] : geom.coordinates;

    for (const polyCoords of polyList) {
      const outerRing = polyCoords[0];
      if (!outerRing || outerRing.length < 3) continue;

      const centroid = ringCentroid(outerRing);
      // Fast geo pre-filter (~400m radius) so large tile MultiPolygons stay O(1)
      if (
        Math.abs(centroid[0] - lngLat.lng) > 0.004 ||
        Math.abs(centroid[1] - lngLat.lat) > 0.004
      ) {
        continue;
      }

      const groundInside = pointInRing(lngLat.lng, lngLat.lat, outerRing);
      const screenGround: Ring = outerRing.map((pt) => {
        const projected = map.project([pt[0], pt[1]]);
        return [projected.x, projected.y];
      });
      const screenRoof: Ring = screenGround.map(([sx, sy]) => [sx, sy - dyRoofPx]);
      const screenMid: Ring = screenGround.map(([sx, sy]) => [sx, sy - dyMidPx]);
      const cScreen = map.project(centroid);
      // Tie-breaker: closer to camera (larger screen Y) wins when buildings overlap in 3D pitch
      const depthTie = -cScreen.y * 1e-6;

      let score: number;
      if (pointInRing(point.x, point.y, screenRoof)) {
        score = 0 + depthTie;
      } else if (pointInRing(point.x, point.y, screenMid)) {
        score = 0.5 + depthTie;
      } else if (groundInside || pointInRing(point.x, point.y, screenGround)) {
        score = 1 + depthTie;
      } else {
        const distPx = Math.sqrt(
          pointToSegmentDistSq(
            point.x,
            point.y,
            cScreen.x,
            cScreen.y - dyBasePx,
            cScreen.x,
            cScreen.y - dyRoofPx,
          ),
        );
        score = 10 + distPx;
      }

      if (score < bestScore) {
        bestScore = score;
        best = {
          polygon: { type: 'Polygon', coordinates: polyCoords },
          queryLngLat: groundInside ? [lngLat.lng, lngLat.lat] : centroid,
          heightM,
          baseM,
        };
      }
    }
  }

  // Reject candidates more than 48 screen pixels from the click point
  if (!best || bestScore > 58) return null;
  return best;
}
