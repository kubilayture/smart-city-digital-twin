-- Idempotent LOD-aware PostGIS MVT tile functions for Martin.

CREATE OR REPLACE FUNCTION public.mvt_districts(
    z integer,
    x integer,
    y integer,
    query_params json
)
RETURNS bytea
LANGUAGE plpgsql
STABLE
PARALLEL SAFE
AS $$
DECLARE
    v_city text := COALESCE(NULLIF(query_params->>'city', ''), 'istanbul');
    v_bounds geometry := ST_TileEnvelope(z, x, y);
    v_bounds_4326 geometry := ST_Expand(ST_Transform(v_bounds, 4326), 0.005);
    v_mvt bytea;
BEGIN
    WITH selected AS (
        SELECT
            d.id,
            d.slug,
            d.name,
            d.is_pilot,
            d.population,
            d.city_slug,
            CASE
                WHEN z < 11 THEN COALESCE(d.geom_lod0, d.geom)
                WHEN z < 13 THEN COALESCE(d.geom_lod1, d.geom)
                ELSE COALESCE(d.geom_lod2, d.geom)
            END AS g
        FROM public.districts d
        WHERE d.city_slug = v_city
          AND d.geom && v_bounds_4326
    ),
    mvtgeom AS (
        SELECT
            s.id,
            s.slug,
            s.name,
            s.is_pilot,
            s.population,
            s.city_slug,
            ST_AsMVTGeom(
                ST_Transform(s.g, 3857),
                v_bounds,
                4096,
                64,
                true
            ) AS geom
        FROM selected s
        WHERE s.g IS NOT NULL
          AND NOT ST_IsEmpty(s.g)
    )
    SELECT COALESCE(ST_AsMVT(mvtgeom, 'mvt_districts', 4096, 'geom'), ''::bytea)
    INTO v_mvt
    FROM mvtgeom
    WHERE geom IS NOT NULL;

    RETURN v_mvt;
END;
$$;

CREATE OR REPLACE FUNCTION public.mvt_neighborhoods(
    z integer,
    x integer,
    y integer,
    query_params json
)
RETURNS bytea
LANGUAGE plpgsql
STABLE
PARALLEL SAFE
AS $$
DECLARE
    v_city text;
    v_district_slug text;
    v_bounds geometry;
    v_bounds_4326 geometry;
    v_mvt bytea;
BEGIN
    IF z < 12 THEN
        RETURN ''::bytea;
    END IF;

    v_city := COALESCE(NULLIF(query_params->>'city', ''), 'istanbul');
    v_district_slug := COALESCE(
        NULLIF(query_params->>'district_slug', ''),
        NULLIF(query_params->>'district', '')
    );
    v_bounds := ST_TileEnvelope(z, x, y);
    v_bounds_4326 := ST_Expand(ST_Transform(v_bounds, 4326), 0.003);

    WITH selected AS (
        SELECT
            n.id,
            n.name,
            n.district_id,
            d.slug AS district_slug,
            n.is_pilot,
            n.population,
            n.city_slug,
            COALESCE(n.geom_lod2, n.geom) AS g
        FROM public.neighborhoods n
        JOIN public.districts d ON d.id = n.district_id
        WHERE n.city_slug = v_city
          AND (v_district_slug IS NULL OR d.slug = v_district_slug)
          AND n.geom && v_bounds_4326
    ),
    mvtgeom AS (
        SELECT
            s.id,
            s.name,
            s.district_id,
            s.district_slug,
            s.is_pilot,
            s.population,
            s.city_slug,
            ST_AsMVTGeom(
                ST_Transform(s.g, 3857),
                v_bounds,
                4096,
                64,
                true
            ) AS geom
        FROM selected s
        WHERE s.g IS NOT NULL
          AND NOT ST_IsEmpty(s.g)
    )
    SELECT COALESCE(ST_AsMVT(mvtgeom, 'mvt_neighborhoods', 4096, 'geom'), ''::bytea)
    INTO v_mvt
    FROM mvtgeom
    WHERE geom IS NOT NULL;

    RETURN v_mvt;
END;
$$;
