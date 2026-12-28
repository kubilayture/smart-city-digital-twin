#!/usr/bin/env python3
"""Build real-height 3D building PMTiles from TUM GlobalBuildingAtlas (LoD1).

Streams only the requested city bounding boxes directly from Source Cooperative's
cloud-optimized GeoParquet files using DuckDB (bbox row-group pruning, zero full-globe
download, zero PostgreSQL bloat) and compiles a single multi-zoom PMTiles archive via
Tippecanoe for Martin MVT Tile Server.

Data source & license:
  GlobalBuildingAtlas LoD1 (Technical University of Munich, 2025)
  Hosted on Source Cooperative (tge-labs/globalbuildingatlas-lod1)
  License: CC BY-NC 4.0 (non-commercial / research / open-source use)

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
DEFAULT_OUTPUT = Path("data/tiles/city_buildings.pmtiles")


@dataclass(frozen=True)
class CityBbox:
    slug: str
    min_lng: float
    min_lat: float
    max_lng: float
    max_lat: float


# Default ADM2-aligned bounding boxes (with ~0.02 deg padding) for bundled cities.
# Any additional city can be passed via --bbox or discovered via --from-db.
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
            # GBA naming convention: <west>_<north>_<east>_<south>.parquet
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


def export_city_geojsonseq(city: CityBbox, out_file: Path) -> int:
    """Stream a single city's buildings from S3 GeoParquet to newline-delimited GeoJSON."""
    urls = gba_parquet_tiles_for_bbox(city)
    url_list_sql = ", ".join(f"'{u}'" for u in urls)
    out_sql = str(out_file).replace("'", "''")

    print(
        f"[{city.slug}] Streaming GlobalBuildingAtlas LoD1 from {len(urls)} tile(s) "
        f"(bbox: {city.min_lng:.3f},{city.min_lat:.3f} -> {city.max_lng:.3f},{city.max_lat:.3f})..."
    )
    t0 = time.monotonic()

    # Keep only compact height property `h` (meters, clamped 3.0..300.0) for fast 60 FPS MVT tiles.
    # Filter degenerate <2m slivers so vector tiles stay crisp and small.
    sql = f"""
INSTALL httpfs; LOAD httpfs;
INSTALL spatial; LOAD spatial;
COPY (
    SELECT
        '{{"type":"Feature","properties":{{"h":' ||
        CAST(round(greatest(3.0, least(height, 300.0)), 1) AS VARCHAR) ||
        '}},"geometry":' || ST_AsGeoJSON(geometry) || '}}'
    FROM read_parquet([{url_list_sql}], union_by_name=true)
    WHERE bbox.xmin >= {city.min_lng}
      AND bbox.xmax <= {city.max_lng}
      AND bbox.ymin >= {city.min_lat}
      AND bbox.ymax <= {city.max_lat}
      AND geometry IS NOT NULL
      AND height IS NOT NULL
      AND NOT isnan(height)
      AND (bbox.xmax - bbox.xmin) > 0.000018
      AND (bbox.ymax - bbox.ymin) > 0.000018
) TO '{out_sql}' (FORMAT CSV, HEADER false, QUOTE '', ESCAPE '');
"""
    subprocess.run(["duckdb", "-c", sql], check=True)

    count = 0
    with out_file.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            count += chunk.count(b"\n")

    size_mb = out_file.stat().st_size / (1024 * 1024)
    print(
        f"[{city.slug}] Exported {count:,} buildings ({size_mb:.1f} MB geojsonseq) "
        f"in {time.monotonic() - t0:.1f}s"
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
        "--name=Smart City Real 3D Buildings (GlobalBuildingAtlas LoD1)",
        "--attribution=GlobalBuildingAtlas (TUM) CC BY-NC 4.0",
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

    tmp_dir = Path(tempfile.mkdtemp(prefix="gba_buildings_"))
    try:
        exported: list[Path] = []
        total_buildings = 0
        for city in targets:
            out_seq = tmp_dir / f"{city.slug}.geojsonseq"
            total_buildings += export_city_geojsonseq(city, out_seq)
            exported.append(out_seq)

        print(f"Total extracted buildings across {len(targets)} city/cities: {total_buildings:,}")
        build_pmtiles(exported, output_path, args.min_zoom, args.max_zoom)
    finally:
        if not args.keep_temp:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        else:
            print(f"Kept temporary geojsonseq files in: {tmp_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
