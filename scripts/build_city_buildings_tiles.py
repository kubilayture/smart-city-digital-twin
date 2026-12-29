#!/usr/bin/env python3
"""Build citywide real-height, terrain-conforming 3D building PMTiles.

Data fusion pipeline (100% citywide — every district in each city bbox, zero DB bloat):
  1. Streams TUM GlobalBuildingAtlas LoD1 (3 m satellite-AI building heights across every
     district) from Source Cooperative S3 GeoParquet via DuckDB bbox row-group pruning.
  2. Streams Overture Maps 2026 explicitly height/floor-tagged buildings (OSM `height` &
     `building:levels` + authoritative heights across every district) in a single S3 scan
     and spatially fuses them onto GBA footprints via DuckDB R-Tree SPATIAL_JOIN (plus
     adds newer 2023-2026 towers >= 12 m absent from GBA).
  3. Slices oversized/long polygons (> ~42 m span — e.g. Istanbul Theodosian City Walls,
     Ankara Castle walls, viaducts, stadiums, malls on slopes) into <= 32 m terrain-conforming
     segments so MapLibre GL JS 3D terrain extrusions sit flush on hills without floating.
  4. Compiles a single multi-zoom PMTiles archive via Tippecanoe for Martin MVT Tile Server.

Data sources & licenses:
  - GlobalBuildingAtlas LoD1 (Technical University of Munich, 2025) — CC BY-NC 4.0
  - Overture Maps Foundation Buildings (`2026-12-16.0`, OSM + open footprints) — ODbL / CDLA

Prerequisites:
  brew install duckdb tippecanoe

Usage:
  python3 scripts/build_city_buildings_tiles.py
  python3 scripts/build_city_buildings_tiles.py --cities istanbul ankara
  python3 scripts/build_city_buildings_tiles.py --from-db
  python3 scripts/build_city_buildings_tiles.py --bbox izmir:26.20,37.80,28.50,39.40
"""

from __future__ import annotations

import argparse
import math
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

GBA_BASE_URL = (
    "https://s3.us-west-2.amazonaws.com/"
    "us-west-2.opendata.source.coop/tge-labs/globalbuildingatlas-lod1"
)
OVERTURE_RELEASE = "2026-12-16.0"
OVERTURE_BUILDINGS_S3 = (
    f"s3://overturemaps-us-west-2/release/{OVERTURE_RELEASE}/"
    "theme=buildings/type=building/*.parquet"
)
DEFAULT_OUTPUT = Path("data/tiles/city_buildings.pmtiles")

# Polygons larger than ~42m x ~42m are sliced onto a ~32m grid so long walls, aqueducts,
# and terraced complexes hug 3D DEM hills cleanly instead of floating above valleys.
OVERSIZE_DX_DEG = 0.00050  # ~42m at 40 deg N
OVERSIZE_DY_DEG = 0.00038  # ~42m latitude
SLICE_STEP_X_DEG = 0.00038  # ~32m at 40 deg N
SLICE_STEP_Y_DEG = 0.00029  # ~32m latitude
MAX_SLICE_SPAN_DEG = 0.035  # safety cap (~3.5 km)


@dataclass(frozen=True)
class CityBbox:
    slug: str
    min_lng: float
    min_lat: float
    max_lng: float
    max_lat: float


# Full-province ADM2-aligned bounding boxes (with ~0.02 deg padding) covering ALL districts.
CITY_BBOX_PRESETS: dict[str, CityBbox] = {
    "istanbul": CityBbox("istanbul", 27.95, 40.78, 29.98, 41.61),
    "ankara": CityBbox("ankara", 30.82, 38.64, 33.91, 40.78),
}


def _fmt_lon(deg: int) -> str:
    return f"e{deg:03d}" if deg >= 0 else f"w{abs(deg):03d}"


def _fmt_lat(deg: int) -> str:
    return f"n{deg:02d}" if deg >= 0 else f"s{abs(deg):02d}"


def gba_parquet_tiles_for_bbox(bbox: CityBbox) -> list[str]:
    """Resolve all overlapping 5x5 degree GlobalBuildingAtlas Parquet tile URLs."""
    lon_start = int(math.floor(bbox.min_lng / 5.0) * 5)
    lon_end = int(math.floor((bbox.max_lng - 1e-9) / 5.0) * 5)
    lat_start = int(math.floor(bbox.min_lat / 5.0) * 5)
    lat_end = int(math.floor((bbox.max_lat - 1e-9) / 5.0) * 5)

    urls: list[str] = []
    for lon in range(lon_start, lon_end + 1, 5):
        for lat in range(lat_start, lat_end + 1, 5):
            tile_name = (
                f"{_fmt_lon(lon)}_{_fmt_lat(lat + 5)}_"
                f"{_fmt_lon(lon + 5)}_{_fmt_lat(lat)}.parquet"
            )
            urls.append(f"{GBA_BASE_URL}/{tile_name}")
    return urls


def load_bboxes_from_postgis(repo_root: Path) -> list[CityBbox]:
    """Read exact city bounding boxes dynamically from the running PostGIS districts table."""
    sql = (
        "SELECT city_slug, "
        "round((min(ST_XMin(geom)) - 0.02)::numeric, 4), "
        "round((min(ST_YMin(geom)) - 0.02)::numeric, 4), "
        "round((max(ST_XMax(geom)) + 0.02)::numeric, 4), "
        "round((max(ST_YMax(geom)) + 0.02)::numeric, 4) "
        "FROM districts GROUP BY city_slug ORDER BY city_slug;"
    )
    res = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "istanbul",
            "-d",
            "istanbul_twin",
            "-t",
            "-A",
            "-F",
            ",",
            "-c",
            sql,
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    )
    bboxes: list[CityBbox] = []
    for line in res.stdout.splitlines():
        parts = [p.strip() for p in line.split(",") if p.strip()]
        if len(parts) == 5:
            bboxes.append(
                CityBbox(
                    slug=parts[0],
                    min_lng=float(parts[1]),
                    min_lat=float(parts[2]),
                    max_lng=float(parts[3]),
                    max_lat=float(parts[4]),
                )
            )
    return bboxes


def parse_custom_bbox(raw: str) -> CityBbox:
    """Parse 'slug:min_lng,min_lat,max_lng,max_lat' CLI argument."""
    if ":" not in raw:
        raise ValueError(f"Expected 'name:min_lng,min_lat,max_lng,max_lat', got: {raw!r}")
    slug, coords = raw.split(":", 1)
    vals = [float(v.strip()) for v in coords.split(",")]
    if len(vals) != 4:
        raise ValueError(f"Expected 4 bbox coordinates, got: {raw!r}")
    return CityBbox(slug.strip(), vals[0], vals[1], vals[2], vals[3])


def _run_duckdb(sql: str) -> None:
    subprocess.run(["duckdb", "-c", sql], check=True)


def fetch_overture_tagged_buildings(cities: list[CityBbox], out_parquet: Path) -> None:
    """Fetch explicitly height/floor-tagged Overture Maps buildings for ALL target cities in one scan."""
    where_clauses = [
        f"(bbox.xmin >= {c.min_lng} AND bbox.xmax <= {c.max_lng} "
        f"AND bbox.ymin >= {c.min_lat} AND bbox.ymax <= {c.max_lat})"
        for c in cities
    ]
    bbox_or = " OR ".join(where_clauses)
    out_sql = str(out_parquet).replace("'", "''")

    print(
        f"[overture {OVERTURE_RELEASE}] Streaming citywide explicit height & floor tags "
        f"for {', '.join(c.slug for c in cities)}..."
    )
    t0 = time.monotonic()
    sql = f"""
INSTALL httpfs; LOAD httpfs;
INSTALL spatial; LOAD spatial;
SET geometry_always_xy = true;
CREATE OR REPLACE SECRET overture_s3 (TYPE s3, REGION 'us-west-2', PROVIDER config);

COPY (
    SELECT
        round(
            greatest(
                3.0,
                least(
                    coalesce(
                        CASE WHEN height IS NOT NULL AND NOT isnan(height) AND height >= 2.5 THEN height END,
                        CASE WHEN num_floors IS NOT NULL AND num_floors >= 1 THEN num_floors * 3.25 END
                    ),
                    380.0
                )
            ),
            1
        ) AS ov_h,
        bbox,
        geometry AS geom,
        ST_Centroid(geometry) AS centroid
    FROM read_parquet('{OVERTURE_BUILDINGS_S3}', hive_partitioning=1)
    WHERE ({bbox_or})
      AND geometry IS NOT NULL
      AND coalesce(is_underground, false) = false
      AND coalesce(class, '') NOT IN ('bridge', 'viaduct', 'roof')
      AND (
          (height IS NOT NULL AND NOT isnan(height) AND height >= 2.5)
          OR (num_floors IS NOT NULL AND num_floors >= 1)
      )
      AND (bbox.xmax - bbox.xmin) > 0.000018
      AND (bbox.ymax - bbox.ymin) > 0.000018
) TO '{out_sql}' (FORMAT PARQUET, COMPRESSION ZSTD);
"""
    _run_duckdb(sql)
    size_mb = out_parquet.stat().st_size / (1024 * 1024)
    print(f"[overture] Saved citywide height/floor cache ({size_mb:.1f} MB) in {time.monotonic() - t0:.1f}s")


def export_fused_city_geojsonseq(
    city: CityBbox,
    overture_parquet: Path | None,
    out_file: Path,
) -> int:
    """Fuse GBA LoD1 + Overture explicit heights/floors and slice oversized sloped polygons."""
    urls = gba_parquet_tiles_for_bbox(city)
    url_list_sql = ", ".join(f"'{u}'" for u in urls)
    out_sql = str(out_file).replace("'", "''")
    ov_sql = str(overture_parquet).replace("'", "''") if overture_parquet else ""

    print(
        f"[{city.slug}] Streaming GBA LoD1 ({len(urls)} tile(s)), fusing Overture heights/floors, "
        f"and slicing >42m sloped polygons..."
    )
    t0 = time.monotonic()

    if overture_parquet and overture_parquet.exists():
        fusion_ctes = f"""
CREATE TEMP TABLE ov_city AS
SELECT
    row_number() OVER () AS ov_id,
    ov_h,
    bbox,
    geom,
    centroid
FROM read_parquet('{ov_sql}')
WHERE bbox.xmin >= {city.min_lng}
  AND bbox.xmax <= {city.max_lng}
  AND bbox.ymin >= {city.min_lat}
  AND bbox.ymax <= {city.max_lat};

-- 1. Upgrade GBA buildings whose centroid falls inside an explicitly height/floor-tagged Overture building
CREATE TEMP TABLE gba_fused AS
SELECT
    g.gba_id,
    coalesce(max(o.ov_h), g.gba_h) AS h,
    g.geom,
    g.bbox,
    g.dx,
    g.dy
FROM gba_city g
LEFT JOIN ov_city o ON ST_Intersects(g.centroid, o.geom)
GROUP BY g.gba_id, g.gba_h, g.geom, g.bbox, g.dx, g.dy;

-- 2. Include explicitly tagged Overture towers/buildings (>= 12m) missing from GBA or rising
--    significantly above a lower GBA podium (e.g. modern 2023-2026 residential/office towers)
CREATE TEMP TABLE ov_extra AS
SELECT
    o.ov_h AS h,
    o.geom,
    o.bbox,
    (o.bbox.xmax - o.bbox.xmin) AS dx,
    (o.bbox.ymax - o.bbox.ymin) AS dy
FROM ov_city o
LEFT JOIN (
    SELECT o2.ov_id, max(g2.h) AS covered_h
    FROM ov_city o2
    JOIN gba_fused g2 ON ST_Intersects(o2.centroid, g2.geom)
    GROUP BY o2.ov_id
) cov ON o.ov_id = cov.ov_id
WHERE o.ov_h >= 12.0
  AND (cov.covered_h IS NULL OR o.ov_h > cov.covered_h * 1.18);

CREATE TEMP TABLE combined AS
SELECT h, geom, bbox, dx, dy FROM gba_fused
UNION ALL
SELECT h, geom, bbox, dx, dy FROM ov_extra;
"""
    else:
        fusion_ctes = """
CREATE TEMP TABLE combined AS
SELECT gba_h AS h, geom, bbox, dx, dy FROM gba_city;
"""

    sql = f"""
INSTALL httpfs; LOAD httpfs;
INSTALL spatial; LOAD spatial;
SET geometry_always_xy = true;

CREATE TEMP TABLE gba_city AS
SELECT
    row_number() OVER () AS gba_id,
    round(greatest(3.0, least(height, 300.0)), 1) AS gba_h,
    geometry AS geom,
    ST_Centroid(geometry) AS centroid,
    bbox,
    (bbox.xmax - bbox.xmin) AS dx,
    (bbox.ymax - bbox.ymin) AS dy
FROM read_parquet([{url_list_sql}], union_by_name=true)
WHERE bbox.xmin >= {city.min_lng}
  AND bbox.xmax <= {city.max_lng}
  AND bbox.ymin >= {city.min_lat}
  AND bbox.ymax <= {city.max_lat}
  AND geometry IS NOT NULL
  AND height IS NOT NULL
  AND NOT isnan(height)
  AND (bbox.xmax - bbox.xmin) > 0.000018
  AND (bbox.ymax - bbox.ymin) > 0.000018;

{fusion_ctes}

-- 3. Slice oversized polygons (> ~42m span) onto a ~32m grid so historic walls (Ayvansaray,
--    Ankara Castle), aqueducts, and terraced complexes conform cleanly to 3D DEM hills.
CREATE TEMP TABLE oversized AS
SELECT
    row_number() OVER () AS oid,
    h,
    ST_MakeValid(geom) AS geom,
    bbox
FROM combined
WHERE (dx > {OVERSIZE_DX_DEG} OR dy > {OVERSIZE_DY_DEG})
  AND dx <= {MAX_SLICE_SPAN_DEG}
  AND dy <= {MAX_SLICE_SPAN_DEG};

CREATE TEMP TABLE sliced_parts AS
WITH cells AS (
    SELECT
        o.h,
        o.geom,
        ST_MakeEnvelope(
            ix.generate_series * {SLICE_STEP_X_DEG},
            iy.generate_series * {SLICE_STEP_Y_DEG},
            (ix.generate_series + 1) * {SLICE_STEP_X_DEG},
            (iy.generate_series + 1) * {SLICE_STEP_Y_DEG}
        ) AS cell_box
    FROM oversized o,
         LATERAL generate_series(
             CAST(floor(o.bbox.xmin / {SLICE_STEP_X_DEG}) AS BIGINT),
             CAST(floor(o.bbox.xmax / {SLICE_STEP_X_DEG}) AS BIGINT)
         ) AS ix,
         LATERAL generate_series(
             CAST(floor(o.bbox.ymin / {SLICE_STEP_Y_DEG}) AS BIGINT),
             CAST(floor(o.bbox.ymax / {SLICE_STEP_Y_DEG}) AS BIGINT)
         ) AS iy
),
clipped AS (
    SELECT h, ST_Intersection(geom, cell_box) AS part
    FROM cells
    WHERE ST_Intersects(geom, cell_box)
),
dumped AS (
    SELECT h, unnest(ST_Dump(part)).geom AS poly
    FROM clipped
    WHERE part IS NOT NULL AND NOT ST_IsEmpty(part)
)
SELECT h, poly AS geom
FROM dumped
WHERE ST_GeometryType(poly) = 'POLYGON'
  AND ST_Area_Spheroid(poly) >= 4.0;

SELECT
    (SELECT count(*) FROM gba_city) AS gba_cnt,
    (SELECT count(*) FROM combined) AS fused_cnt,
    (SELECT count(*) FROM combined WHERE h >= 18.0) AS tall_18m_plus,
    (SELECT round(max(h), 1) FROM combined) AS max_h,
    (SELECT count(*) FROM oversized) AS oversized_cnt,
    (SELECT count(*) FROM sliced_parts) AS sliced_pieces;

COPY (
    SELECT
        '{{"type":"Feature","properties":{{"h":' || CAST(h AS VARCHAR) ||
        '}},"geometry":' || ST_AsGeoJSON(geom) || '}}'
    FROM (
        SELECT h, geom
        FROM combined
        WHERE dx <= {OVERSIZE_DX_DEG} AND dy <= {OVERSIZE_DY_DEG}
        UNION ALL
        SELECT h, geom
        FROM sliced_parts
    ) final_buildings
) TO '{out_sql}' (FORMAT CSV, HEADER false, QUOTE '', ESCAPE '');
"""
    _run_duckdb(sql)

    count = 0
    with out_file.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            count += chunk.count(b"\n")

    size_mb = out_file.stat().st_size / (1024 * 1024)
    print(
        f"[{city.slug}] Exported {count:,} terrain-conforming features "
        f"({size_mb:.1f} MB geojsonseq) in {time.monotonic() - t0:.1f}s"
    )
    return count


def build_pmtiles(
    geojsonseq_files: list[Path],
    output_pmtiles: Path,
    min_zoom: int,
    max_zoom: int,
) -> None:
    """Compile all exported city GeoJSONSeq streams into a single optimized PMTiles file."""
    output_pmtiles.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = output_pmtiles.with_name(f".{output_pmtiles.stem}.tmp.pmtiles")
    if tmp_out.exists():
        tmp_out.unlink()

    cmd = [
        "tippecanoe",
        "-o",
        str(tmp_out),
        "--force",
        "--layer=buildings",
        "--name=Smart City Real 3D Buildings (GlobalBuildingAtlas + Overture 2026)",
        "--attribution=GlobalBuildingAtlas (TUM) CC BY-NC 4.0 · Overture Maps",
        f"--minimum-zoom={min_zoom}",
        f"--maximum-zoom={max_zoom}",
        "--read-parallel",
        "--hilbert",
        "--drop-smallest-as-needed",
        "--maximum-tile-bytes=600000",
        "--no-feature-limit",
        "--no-tiny-polygon-reduction-at-maximum-zoom",
        "--simplification=2",
        "--simplification-at-maximum-zoom=1",
        *[str(p) for p in geojsonseq_files],
    ]
    print(f"[tippecanoe] Building {output_pmtiles} (Z{min_zoom}-Z{max_zoom})...")
    t0 = time.monotonic()
    subprocess.run(cmd, check=True)
    tmp_out.replace(output_pmtiles)
    size_mb = output_pmtiles.stat().st_size / (1024 * 1024)
    print(f"[tippecanoe] Done in {time.monotonic() - t0:.1f}s -> {output_pmtiles} ({size_mb:.1f} MB)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cities",
        nargs="+",
        default=None,
        help="Preset city slugs to include (default: istanbul ankara).",
    )
    parser.add_argument(
        "--from-db",
        action="store_true",
        help="Discover all registered city bounding boxes dynamically from PostGIS districts table.",
    )
    parser.add_argument(
        "--bbox",
        action="append",
        default=[],
        help="Custom city bbox in 'slug:min_lng,min_lat,max_lng,max_lat' format (repeatable).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output PMTiles path (default: {DEFAULT_OUTPUT}).",
    )
    parser.add_argument("--min-zoom", type=int, default=12)
    parser.add_argument("--max-zoom", type=int, default=14)
    parser.add_argument(
        "--skip-overture",
        action="store_true",
        help="Skip Overture Maps explicit height/floor fusion (GBA LoD1 only).",
    )
    parser.add_argument("--keep-temp", action="store_true")
    args = parser.parse_args()

    for tool in ("duckdb", "tippecanoe"):
        if shutil.which(tool) is None:
            print(f"ERROR: '{tool}' is not installed. Run: brew install duckdb tippecanoe", file=sys.stderr)
            return 1

    repo_root = Path(__file__).resolve().parent.parent
    output_path = args.output if args.output.is_absolute() else (repo_root / args.output)

    targets: list[CityBbox] = []
    if args.from_db:
        targets.extend(load_bboxes_from_postgis(repo_root))
    else:
        slugs = args.cities or list(CITY_BBOX_PRESETS.keys())
        for slug in slugs:
            key = slug.strip().lower()
            if key not in CITY_BBOX_PRESETS:
                print(
                    f"ERROR: Unknown preset '{slug}'. Available: {', '.join(CITY_BBOX_PRESETS)} "
                    "(or pass --bbox / --from-db).",
                    file=sys.stderr,
                )
                return 1
            targets.append(CITY_BBOX_PRESETS[key])

    for raw in args.bbox:
        targets.append(parse_custom_bbox(raw))

    if not targets:
        print("ERROR: No target cities specified.", file=sys.stderr)
        return 1

    tmp_dir = Path(tempfile.mkdtemp(prefix="gba_overture_buildings_"))
    try:
        overture_parquet: Path | None = None
        if not args.skip_overture:
            overture_parquet = tmp_dir / "overture_tagged.parquet"
            fetch_overture_tagged_buildings(targets, overture_parquet)

        exported: list[Path] = []
        total_features = 0
        for city in targets:
            out_seq = tmp_dir / f"{city.slug}.geojsonseq"
            total_features += export_fused_city_geojsonseq(city, overture_parquet, out_seq)
            exported.append(out_seq)

        print(f"Total fused terrain-conforming features across {len(targets)} city/cities: {total_features:,}")
        build_pmtiles(exported, output_path, args.min_zoom, args.max_zoom)
    finally:
        if not args.keep_temp:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        else:
            print(f"Kept temporary files in: {tmp_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
