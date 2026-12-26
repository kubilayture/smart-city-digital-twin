"""Build full-resolution ADM2 administrative boundary GeoJSON files for Istanbul & Ankara.

Downloads the unsimplified geoBoundaries TUR ADM2 dataset (16.1 MB), matches all
39 Istanbul and 25 Ankara districts using Turkish-aware normalized names + closest
distance to DB district centers, cleans geometries with Shapely, prints BEFORE vs
AFTER geometry fidelity metrics, and removes the temporary download file.

Run inside the backend container:
    python3 /app/scripts/build_adm2_boundaries.py
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import statistics
import sys
import unicodedata
from pathlib import Path
from typing import Any

import httpx
from shapely.geometry import MultiPolygon, Point, Polygon, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.validation import make_valid

# Ensure `/app` is importable when invoked directly as `python3 /app/scripts/...`
BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

GEOBOUNDARIES_TUR_ADM2_URL = (
    "https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/"
    "releaseData/gbOpen/TUR/ADM2/geoBoundaries-TUR-ADM2.geojson"
)
TMP_DOWNLOAD_PATH = Path("/tmp/geoBoundaries-TUR-ADM2.geojson")
CITIES_DIR = BACKEND_ROOT / "app" / "cities"

# Micro-ring / sliver threshold in square degrees (~930 m^2 at 41 deg N)
MIN_RING_AREA_DEG2 = 1e-7
# Gentle Douglas-Peucker tolerance (~3m at 41 deg N) applied only if needed to remove
# redundant/collinear vertices while preserving full coastline fidelity.
LIGHT_SIMPLIFY_TOLERANCE_DEG = 0.00003
COORD_DECIMALS = 6

# Known geoBoundaries TUR ADM2 naming aliases per (city_slug, district_slug)
DISTRICT_ALIASES: dict[str, dict[str, list[str]]] = {
    "istanbul": {
        "adalar": ["adalar", "prince islands", "princes islands", "kiziladalar"],
        "eyupsultan": ["eyupsultan", "eyup", "eyub"],
    },
    "ankara": {
        "kahramankazan": ["kahramankazan", "kazan"],
        "bala": ["bala"],
        "sereflikochisar": ["sereflikochisar", "kochisari"],
    },
}

EXPECTED_COUNTS: dict[str, int] = {
    "istanbul": 39,
    "ankara": 25,
}


def normalize_tr(value: str) -> str:
    """Normalize Turkish and ASCII text into lowercase alphanumeric token."""
    if not value:
        return ""
    # Handle Turkish dotted/dotless I before lowercasing
    trans = str.maketrans(
        {
            "İ": "i",
            "I": "i",
            "ı": "i",
            "Ş": "s",
            "ş": "s",
            "Ğ": "g",
            "ğ": "g",
            "Ü": "u",
            "ü": "u",
            "Ö": "o",
            "ö": "o",
            "Ç": "c",
            "ç": "c",
            "Â": "a",
            "â": "a",
            "Î": "i",
            "î": "i",
            "Û": "u",
            "û": "u",
        }
    )
    text = value.translate(trans).lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", text)


def haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """Great-circle distance in kilometers."""
    r = 6371.0088
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


async def _load_db_districts() -> dict[str, list[dict[str, Any]]]:
    """Load canonical district slugs, names, and centers from PostGIS."""
    from sqlalchemy import text
    from app.core.database import AsyncSessionLocal

    by_city: dict[str, list[dict[str, Any]]] = {}
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                text(
                    """
                    SELECT city_slug, slug, name, center_lng, center_lat
                    FROM districts
                    WHERE city_slug IN ('istanbul', 'ankara')
                    ORDER BY city_slug, slug
                    """
                )
            )
        ).mappings().all()
        for row in rows:
            by_city.setdefault(row["city_slug"], []).append(
                {
                    "slug": str(row["slug"]).strip().lower(),
                    "name": str(row["name"]).strip(),
                    "center_lng": float(row["center_lng"]),
                    "center_lat": float(row["center_lat"]),
                }
            )
    return by_city


def _load_seed_districts() -> dict[str, list[dict[str, Any]]]:
    """Fallback canonical district list from city seed modules."""
    from app.cities.ankara.pack import ANKARA_DISTRICTS
    from app.ingestion.istanbul_seed import ISTANBUL_DISTRICTS

    result: dict[str, list[dict[str, Any]]] = {"istanbul": [], "ankara": []}
    for d in ISTANBUL_DISTRICTS:
        result["istanbul"].append(
            {
                "slug": str(d["slug"]).strip().lower(),
                "name": str(d["name"]).strip(),
                "center_lng": float(d.get("center_lng", d.get("lng"))),
                "center_lat": float(d.get("center_lat", d.get("lat"))),
            }
        )
    for d in ANKARA_DISTRICTS:
        result["ankara"].append(
            {
                "slug": str(d["slug"]).strip().lower(),
                "name": str(d["name"]).strip(),
                "center_lng": float(d.get("center_lng", d.get("lng"))),
                "center_lat": float(d.get("center_lat", d.get("lat"))),
            }
        )
    return result


def load_target_districts() -> dict[str, list[dict[str, Any]]]:
    """Load target districts from DB first, falling back to static seed metadata."""
    try:
        db_data = asyncio.run(_load_db_districts())
    except Exception as exc:
        print(f"[warn] Could not load district centers from DB ({exc}); using seed fallback.")
        db_data = {}

    seed_data: dict[str, list[dict[str, Any]]] | None = None
    merged: dict[str, list[dict[str, Any]]] = {}
    for city, expected in EXPECTED_COUNTS.items():
        if len(db_data.get(city, [])) == expected:
            merged[city] = db_data[city]
        else:
            print(
                f"[warn] DB returned {len(db_data.get(city, []))} rows for {city} "
                f"(expected {expected}); falling back to seed list."
            )
            if seed_data is None:
                seed_data = _load_seed_districts()
            merged[city] = seed_data[city]
    return merged


def download_geoboundaries(url: str, dest: Path) -> None:
    """Stream-download full-resolution geoBoundaries TUR ADM2 GeoJSON to /tmp."""
    print(f"[download] Fetching {url} -> {dest}")
    with httpx.stream("GET", url, follow_redirects=True, timeout=180.0) as resp:
        resp.raise_for_status()
        total = 0
        with dest.open("wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=131_072):
                if chunk:
                    fh.write(chunk)
                    total += len(chunk)
    print(f"[download] Downloaded {total / (1024 * 1024):.2f} MB ({total:,} bytes)")


def _extract_polygons(geom: BaseGeometry) -> list[Polygon]:
    """Recursively extract all non-empty Polygon objects from any Shapely geometry."""
    if geom.is_empty:
        return []
    gtype = geom.geom_type
    if gtype == "Polygon":
        return [geom]  # type: ignore[list-item]
    if gtype == "MultiPolygon":
        return [p for p in geom.geoms if not p.is_empty]  # type: ignore[attr-defined]
    if gtype == "GeometryCollection":
        polys: list[Polygon] = []
        for sub in geom.geoms:  # type: ignore[attr-defined]
            polys.extend(_extract_polygons(sub))
        return polys
    return []


def _round_ring(coords: Any, decimals: int = COORD_DECIMALS) -> list[tuple[float, float]]:
    """Round ring coordinates to N decimals, deduplicating consecutive identical points."""
    rounded: list[tuple[float, float]] = []
    for pt in coords:
        x = round(float(pt[0]), decimals)
        y = round(float(pt[1]), decimals)
        if not rounded or rounded[-1] != (x, y):
            rounded.append((x, y))
    if len(rounded) >= 2 and rounded[0] != rounded[-1]:
        rounded.append(rounded[0])
    return rounded


def _round_and_filter_polygons(
    polys: list[Polygon],
    *,
    keep_small_islands: bool,
    decimals: int = COORD_DECIMALS,
) -> list[Polygon]:
    """Filter degenerate micro-rings and round coordinates to fixed precision."""
    cleaned: list[Polygon] = []
    fallback_largest: Polygon | None = None

    for poly in polys:
        if fallback_largest is None or poly.area > fallback_largest.area:
            fallback_largest = poly

        if not keep_small_islands and poly.area < MIN_RING_AREA_DEG2:
            continue

        ext = _round_ring(poly.exterior.coords, decimals=decimals)
        if len(ext) < 4:
            continue

        interiors: list[list[tuple[float, float]]] = []
        for ring in poly.interiors:
            if Polygon(ring).area < MIN_RING_AREA_DEG2:
                continue
            r_coords = _round_ring(ring.coords, decimals=decimals)
            if len(r_coords) >= 4:
                interiors.append(r_coords)

        candidate = Polygon(ext, interiors)
        if not candidate.is_valid:
            candidate = make_valid(candidate)
        for sub in _extract_polygons(candidate):
            if keep_small_islands or sub.area >= MIN_RING_AREA_DEG2:
                cleaned.append(sub)

    if not cleaned and fallback_largest is not None:
        ext = _round_ring(fallback_largest.exterior.coords, decimals=decimals)
        if len(ext) >= 4:
            cand = make_valid(Polygon(ext))
            cleaned.extend(_extract_polygons(cand))

    return cleaned


def _has_collinear_or_duplicate_vertices(geom: BaseGeometry) -> bool:
    """Return True if a geometry contains consecutive duplicate or near-collinear vertices."""
    for poly in _extract_polygons(geom):
        for ring in [poly.exterior, *poly.interiors]:
            coords = list(ring.coords)
            if len(coords) < 4:
                continue
            # Exclude closing duplicate
            pts = coords[:-1]
            n = len(pts)
            for i in range(n):
                p0 = pts[(i - 1) % n]
                p1 = pts[i]
                p2 = pts[(i + 1) % n]
                v1x, v1y = p1[0] - p0[0], p1[1] - p0[1]
                v2x, v2y = p2[0] - p1[0], p2[1] - p1[1]
                l1 = math.hypot(v1x, v1y)
                l2 = math.hypot(v2x, v2y)
                if l1 < 1e-8 or l2 < 1e-8:
                    return True
                # Perpendicular deviation of p1 from p0->p2 segment
                dx, dy = p2[0] - p0[0], p2[1] - p0[1]
                chord = math.hypot(dx, dy)
                if chord > 1e-9:
                    cross = abs(dx * (p1[1] - p0[1]) - dy * (p1[0] - p0[0]))
                    if cross / chord < LIGHT_SIMPLIFY_TOLERANCE_DEG * 0.5:
                        return True
    return False


def clean_geometry(raw_geojson_geom: dict[str, Any], slug: str) -> BaseGeometry:
    """Clean and validate a district polygon while preserving full coastline fidelity."""
    keep_small_islands = slug == "adalar"

    geom = make_valid(shape(raw_geojson_geom))
    polys = _extract_polygons(geom)

    # First pass: drop micro-rings (< 1e-7 deg^2) except islands in adalar
    filtered_polys: list[Polygon] = []
    largest: Polygon | None = None
    for p in polys:
        if largest is None or p.area > largest.area:
            largest = p
        if not keep_small_islands and p.area < MIN_RING_AREA_DEG2:
            continue
        interiors = [
            ring for ring in p.interiors if Polygon(ring).area >= MIN_RING_AREA_DEG2
        ]
        filtered_polys.append(Polygon(p.exterior, interiors))

    if not filtered_polys and largest is not None:
        filtered_polys = [largest]

    geom = (
        filtered_polys[0]
        if len(filtered_polys) == 1
        else MultiPolygon(filtered_polys)
    )
    geom = make_valid(geom)

    # Gentle light Douglas-Peucker (~3m) ONLY if collinear/redundant micro-vertices exist
    if _has_collinear_or_duplicate_vertices(geom):
        simplified = geom.simplify(LIGHT_SIMPLIFY_TOLERANCE_DEG, preserve_topology=True)
        if not simplified.is_empty:
            geom = make_valid(simplified)

    # Round to 6 decimal places, re-validate, and strip any post-rounding slivers
    final_polys = _round_and_filter_polygons(
        _extract_polygons(geom),
        keep_small_islands=keep_small_islands,
        decimals=COORD_DECIMALS,
    )
    if not final_polys:
        raise ValueError(f"Geometry for '{slug}' became empty after cleaning.")

    # Sort polygons deterministically (largest first)
    final_polys.sort(key=lambda p: p.area, reverse=True)
    result: BaseGeometry = (
        final_polys[0] if len(final_polys) == 1 else MultiPolygon(final_polys)
    )
    if not result.is_valid:
        result = make_valid(result)
        re_polys = _extract_polygons(result)
        re_polys.sort(key=lambda p: p.area, reverse=True)
        result = re_polys[0] if len(re_polys) == 1 else MultiPolygon(re_polys)

    if not result.is_valid or result.is_empty:
        raise ValueError(f"Cleaned geometry for '{slug}' failed validity check.")
    return result


def compute_collection_metrics(geojson_obj: dict[str, Any]) -> dict[str, Any]:
    """Compute polygon fidelity metrics across a GeoJSON FeatureCollection."""
    features = geojson_obj.get("features") or []
    total_points = 0  # Matches PostGIS ST_NPoints (includes closing ring vertex)
    unique_vertices = 0
    edge_lengths_m: list[float] = []
    vertex_angles_deg: list[float] = []
    turn_angles_deg: list[float] = []
    valid_count = 0

    for feat in features:
        geom = shape(feat["geometry"])
        if geom.is_valid and not geom.is_empty:
            valid_count += 1
        for poly in _extract_polygons(geom):
            for ring in [poly.exterior, *poly.interiors]:
                coords = list(ring.coords)
                if len(coords) < 4:
                    continue
                total_points += len(coords)
                pts = coords[:-1] if coords[0] == coords[-1] else coords
                n = len(pts)
                unique_vertices += n
                if n < 3:
                    continue

                # Compute local cos(lat) factor for accurate planar distances & angles
                avg_lat = sum(p[1] for p in pts) / n
                m_per_deg_lat = 111_132.92
                m_per_deg_lon = 111_412.84 * math.cos(math.radians(avg_lat))

                # Edge lengths
                for i in range(n):
                    p1 = pts[i]
                    p2 = pts[(i + 1) % n]
                    dx = (p2[0] - p1[0]) * m_per_deg_lon
                    dy = (p2[1] - p1[1]) * m_per_deg_lat
                    seg = math.hypot(dx, dy)
                    if seg > 0.0:
                        edge_lengths_m.append(seg)

                # Angles at each vertex
                for i in range(n):
                    p_prev = pts[(i - 1) % n]
                    p_curr = pts[i]
                    p_next = pts[(i + 1) % n]

                    # Incoming vector (p_prev -> p_curr) & outgoing vector (p_curr -> p_next)
                    v1x = (p_curr[0] - p_prev[0]) * m_per_deg_lon
                    v1y = (p_curr[1] - p_prev[1]) * m_per_deg_lat
                    v2x = (p_next[0] - p_curr[0]) * m_per_deg_lon
                    v2y = (p_next[1] - p_curr[1]) * m_per_deg_lat

                    l1 = math.hypot(v1x, v1y)
                    l2 = math.hypot(v2x, v2y)
                    if l1 < 1e-6 or l2 < 1e-6:
                        continue

                    cos_turn = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
                    turn_deg = math.degrees(math.acos(cos_turn))
                    vertex_deg = 180.0 - turn_deg
                    turn_angles_deg.append(turn_deg)
                    vertex_angles_deg.append(vertex_deg)

    total_angles = len(vertex_angles_deg)
    spikes_lt_20 = sum(1 for a in vertex_angles_deg if a < 20.0)
    sharp_turns_gt_75 = sum(1 for t in turn_angles_deg if t > 75.0)

    return {
        "features": len(features),
        "valid": valid_count,
        "total_points": total_points,
        "unique_vertices": unique_vertices,
        "median_edge_m": statistics.median(edge_lengths_m) if edge_lengths_m else 0.0,
        "mean_edge_m": statistics.mean(edge_lengths_m) if edge_lengths_m else 0.0,
        "spikes_lt_20": spikes_lt_20,
        "spikes_lt_20_pct": (100.0 * spikes_lt_20 / total_angles) if total_angles else 0.0,
        "sharp_gt_75": sharp_turns_gt_75,
        "sharp_gt_75_pct": (100.0 * sharp_turns_gt_75 / total_angles) if total_angles else 0.0,
        "total_angles": total_angles,
    }


def match_city_districts(
    city_slug: str,
    targets: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Match all target districts for a city against geoBoundaries candidate features."""
    aliases_map = DISTRICT_ALIASES.get(city_slug, {})
    used_indices: set[int] = set()
    matched_features: list[dict[str, Any]] = []

    for target in targets:
        slug = target["slug"]
        name = target["name"]
        cx = target["center_lng"]
        cy = target["center_lat"]
        center_pt = Point(cx, cy)

        target_norms = {normalize_tr(slug), normalize_tr(name)}
        for alias in aliases_map.get(slug, []):
            target_norms.add(normalize_tr(alias))
        target_norms.discard("")

        # Tier 1: Exact normalized name match within 120 km, ranked by closest distance
        exact_matches: list[tuple[float, int]] = []
        for idx, cand in enumerate(candidates):
            if idx in used_indices:
                continue
            if cand["norm_name"] in target_norms:
                dist = haversine_km(cx, cy, cand["cx"], cand["cy"])
                if dist <= 120.0:
                    contains_bonus = 0.0 if cand["geom"].contains(center_pt) else 1.0
                    exact_matches.append((contains_bonus * 50.0 + dist, idx))

        chosen_idx: int | None = None
        match_mode = "name+dist"

        if exact_matches:
            exact_matches.sort(key=lambda item: item[0])
            chosen_idx = exact_matches[0][1]
        else:
            # Tier 2: Substring match within 80 km
            fuzzy_matches: list[tuple[float, int]] = []
            for idx, cand in enumerate(candidates):
                if idx in used_indices:
                    continue
                cn = cand["norm_name"]
                if cn and any(
                    (tn in cn or cn in tn) and min(len(tn), len(cn)) >= 4
                    for tn in target_norms
                ):
                    dist = haversine_km(cx, cy, cand["cx"], cand["cy"])
                    if dist <= 80.0:
                        fuzzy_matches.append((dist, idx))
            if fuzzy_matches:
                fuzzy_matches.sort(key=lambda item: item[0])
                chosen_idx = fuzzy_matches[0][1]
                match_mode = "fuzzy+dist"
            else:
                # Tier 3: Point-in-polygon fallback
                pip_matches: list[tuple[float, int]] = []
                for idx, cand in enumerate(candidates):
                    if idx in used_indices:
                        continue
                    dist = haversine_km(cx, cy, cand["cx"], cand["cy"])
                    if dist <= 40.0 and cand["geom"].contains(center_pt):
                        pip_matches.append((dist, idx))
                if pip_matches:
                    pip_matches.sort(key=lambda item: item[0])
                    chosen_idx = pip_matches[0][1]
                    match_mode = "point-in-poly"

        if chosen_idx is None:
            raise RuntimeError(
                f"Failed to match district '{city_slug}/{slug}' ({name}) at ({cx:.4f}, {cy:.4f})"
            )

        used_indices.add(chosen_idx)
        cand = candidates[chosen_idx]
        dist_km = haversine_km(cx, cy, cand["cx"], cand["cy"])
        cleaned_geom = clean_geometry(cand["raw_geometry"], slug)

        print(
            f"  [{city_slug}] {slug:16s} <- {cand['shape_name']:20s} "
            f"({match_mode:13s}, {dist_km:5.1f} km, {cleaned_geom.geom_type})"
        )

        matched_features.append(
            {
                "type": "Feature",
                "properties": {
                    "slug": slug,
                    "name": name,
                    "shapeName": cand["shape_name"],
                    "source": "geoBoundaries-TUR-ADM2",
                },
                "geometry": mapping(cleaned_geom),
            }
        )

    return matched_features


def _fmt_metrics(label: str, m: dict[str, Any], size_kb: float) -> str:
    return (
        f"  {label:8s} | features={m['features']:2d} (valid {m['valid']}/{m['features']}) "
        f"| vertices={m['total_points']:7,d} (unique {m['unique_vertices']:7,d}) "
        f"| median_edge={m['median_edge_m']:7.1f}m (mean {m['mean_edge_m']:7.1f}m) "
        f"| <20deg={m['spikes_lt_20']:4d} ({m['spikes_lt_20_pct']:4.2f}%) "
        f"| >75deg={m['sharp_gt_75']:5d} ({m['sharp_gt_75_pct']:5.2f}%) "
        f"| size={size_kb:7.1f} KB"
    )


def main() -> None:
    targets_by_city = load_target_districts()
    for city, expected in EXPECTED_COUNTS.items():
        got = len(targets_by_city.get(city, []))
        if got != expected:
            raise RuntimeError(f"Expected {expected} target districts for {city}, got {got}")

    # Load BEFORE metrics before touching files
    before_metrics: dict[str, tuple[dict[str, Any], float]] = {}
    for city in ("istanbul", "ankara"):
        out_path = CITIES_DIR / city / "districts.geojson"
        if out_path.exists():
            raw_before = json.loads(out_path.read_text(encoding="utf-8"))
            before_metrics[city] = (
                compute_collection_metrics(raw_before),
                out_path.stat().st_size / 1024.0,
            )

    try:
        download_geoboundaries(GEOBOUNDARIES_TUR_ADM2_URL, TMP_DOWNLOAD_PATH)
        print("[parse] Loading full-resolution TUR ADM2 GeoJSON...")
        raw_tur = json.loads(TMP_DOWNLOAD_PATH.read_text(encoding="utf-8"))
        raw_features = raw_tur.get("features") or []
        print(f"[parse] Loaded {len(raw_features)} ADM2 features across Türkiye.")

        # Precompute candidate metadata (bbox/centroid) for fast matching
        candidates: list[dict[str, Any]] = []
        for feat in raw_features:
            props = feat.get("properties") or {}
            raw_geom = feat.get("geometry")
            if not raw_geom:
                continue
            shape_name = str(
                props.get("shapeName")
                or props.get("NAME_2")
                or props.get("name")
                or ""
            ).strip()
            geom = shape(raw_geom)
            # Fast bounding-box centroid without expensive topology fix on non-matching provinces
            minx, miny, maxx, maxy = geom.bounds
            cx = (minx + maxx) * 0.5
            cy = (miny + maxy) * 0.5
            candidates.append(
                {
                    "shape_name": shape_name,
                    "norm_name": normalize_tr(shape_name),
                    "cx": cx,
                    "cy": cy,
                    "geom": geom,
                    "raw_geometry": raw_geom,
                }
            )

        after_metrics: dict[str, tuple[dict[str, Any], float]] = {}
        for city in ("istanbul", "ankara"):
            print(f"\n[match] Matching {EXPECTED_COUNTS[city]} districts for '{city}':")
            matched = match_city_districts(city, targets_by_city[city], candidates)
            if len(matched) != EXPECTED_COUNTS[city]:
                raise RuntimeError(
                    f"City '{city}' matched {len(matched)} districts, expected {EXPECTED_COUNTS[city]}"
                )

            collection = {
                "type": "FeatureCollection",
                "city": city,
                "source": "geoBoundaries-TUR-ADM2",
                "features": matched,
            }
            out_path = CITIES_DIR / city / "districts.geojson"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(collection, ensure_ascii=False, separators=(",", ":"))
            out_path.write_text(serialized, encoding="utf-8")
            after_metrics[city] = (
                compute_collection_metrics(collection),
                out_path.stat().st_size / 1024.0,
            )
            print(f"[write] Wrote {out_path} ({out_path.stat().st_size / 1024.0:.1f} KB)")

        print("\n" + "=" * 124)
        print("BEFORE vs AFTER FULL-RESOLUTION ADM2 GEOMETRY METRICS")
        print("=" * 124)
        for city in ("istanbul", "ankara"):
            print(f"\nCity: {city.upper()}")
            if city in before_metrics:
                bm, bkb = before_metrics[city]
                print(_fmt_metrics("BEFORE", bm, bkb))
            am, akb = after_metrics[city]
            print(_fmt_metrics("AFTER", am, akb))
        print("=" * 124)
    finally:
        # Remove temporary /tmp/*.geojson files
        for p in Path("/tmp").glob("*.geojson"):
            try:
                p.unlink()
                print(f"[cleanup] Removed temporary file {p}")
            except OSError as exc:
                print(f"[warn] Could not remove {p}: {exc}")


if __name__ == "__main__":
    main()
