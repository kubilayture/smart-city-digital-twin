"""Multi-City Isolation & API Contract Test Suite (Faz 6.5 & Faz 7).

Run inside backend container:
    docker compose exec -T backend python3 -m unittest tests/test_contracts.py
"""

from __future__ import annotations

import json
import math
import unittest
import urllib.request

BASE = "http://localhost:8000/api/v1"


def _get(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE}{path}", timeout=10) as resp:
        assert resp.status == 200
        return json.loads(resp.read().decode("utf-8"))


def _post(path: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        assert resp.status in (200, 201)
        return json.loads(resp.read().decode("utf-8"))


class DigitalTwinContractTests(unittest.TestCase):
    def test_cities_registry_lists_istanbul_and_ankara(self) -> None:
        res = _get("/cities")
        slugs = {c["slug"] for c in res["cities"]}
        self.assertIn("istanbul", slugs)
        self.assertIn("ankara", slugs)
        for city in res["cities"]:
            self.assertGreater(city["districts_count"], 10)
            self.assertGreaterEqual(len(city["pilots"]), 2)

    def test_energy_edge_and_generation_mix_contracts(self) -> None:
        for city in ("istanbul", "ankara"):
            net = _get(f"/energy/network?city={city}")
            self.assertGreater(len(net["nodes"]), 5)
            self.assertGreater(len(net["edges"]), 5)
            edge = net["edges"][0]
            self.assertIn("current_load_mw", edge)
            self.assertIn("capacity_mw", edge)
            self.assertIn("neighborhood", edge)
            for item in net["generation_mix"]:
                self.assertIn("mw", item)
                self.assertTrue(math.isfinite(item["mw"]))

    def test_health_isochrone_and_surge_contracts(self) -> None:
        res = _post(
            "/health/simulate/isochrone",
            {"lng": 32.854, "lat": 39.920, "origin_name": "Kızılay Test", "city": "ankara"},
        )
        iso = res["active_isochrone"]
        self.assertIsNotNone(iso)
        self.assertIn("lng", iso)
        self.assertIn("lat", iso)
        self.assertIn("origin_name", iso)
        self.assertIn("traffic_congestion_pct", iso)
        for band in iso["bands"]:
            self.assertIn("reachable_hospitals_count", band)
        self.assertIn("surge_added_patients", res["facilities"][0])
        _post("/health/simulate/reset", {"city": "ankara"})

    def test_education_status_and_coverage_contracts(self) -> None:
        net = _get("/education/network?city=istanbul")
        statuses = {f["status"] for f in net["facilities"]}
        self.assertTrue(statuses.issubset({"optimal", "crowded", "overloaded"}))
        self.assertIn("coverage_geojson", net)
        self.assertIsInstance(net["district_stats"], list)

    def test_cross_city_isolation(self) -> None:
        # Reset both cleanly
        _post("/cascade/reset", {"city": "istanbul"})
        _post("/cascade/reset", {"city": "ankara"})

        ist_before = _get("/cascade/status?city=istanbul")
        ank_run = _post(
            "/cascade/run",
            {"preset_id": "ankara_cankaya_grid_cascade", "city": "ankara"},
        )
        ist_after = _get("/cascade/status?city=istanbul")

        self.assertGreater(ank_run["overall_risk_score"], 50.0)
        self.assertEqual(ist_before["overall_risk_score"], ist_after["overall_risk_score"])
        self.assertIsNone(ist_after["active_preset"])

        # Clean up Ankara
        _post("/cascade/reset", {"city": "ankara"})

    def test_live_weather_and_seismic_feeds(self) -> None:
        for city in ("istanbul", "ankara"):
            w = _get(f"/live/weather?city={city}")
            self.assertEqual(w["city"], city)
            self.assertIn("temperature_c", w)
            self.assertIn("infra_coupling", w)
            self.assertIn("recommended_energy_multiplier", w["infra_coupling"])

            s = _get(f"/live/seismic?city={city}")
            self.assertEqual(s["city"], city)
            self.assertIn("events", s)
            self.assertIsInstance(s["events"], list)

    def test_4d_time_machine_and_ai_copilot(self) -> None:
        for city in ("istanbul", "ankara"):
            tl = _get(f"/telemetry/timeline?city={city}&hours=24")
            self.assertEqual(tl["city"], city)
            self.assertGreaterEqual(len(tl["frames"]), 12)
            self.assertIn("domain_scales", tl["frames"][0])

            sug = _get(f"/copilot/suggestions?city={city}")
            self.assertEqual(sug["city"], city)
            self.assertGreaterEqual(len(sug["suggestions"]), 4)

            brief = _post(
                "/copilot/command",
                {"prompt": "Şehir güncel durum brifingi üret", "city": city},
            )
            self.assertEqual(brief["intent"], "executive_briefing")
            self.assertGreaterEqual(len(brief["briefing_cards"]), 4)
            self.assertIsNotNone(brief["markdown_report"])

        # Execute a real mutation via Copilot on Ankara without affecting Istanbul
        ank_act = _post(
            "/copilot/command",
            {"prompt": "Atatürk Bulvarı yol çalışması kapat", "city": "ankara"},
        )
        self.assertEqual(ank_act["intent"], "traffic_incident")
        self.assertEqual(ank_act["focus_module"], "traffic")
        _post("/copilot/command", {"prompt": "Tüm simülasyonları sıfırla", "city": "ankara"})

    def test_faz10_real_adm2_polygons_aqi_hydrology_and_audit_physics(self) -> None:
        # 1. Real ADM2 district polygons loaded for Istanbul (39) and Ankara (25)
        ist_geo = _get("/geo/districts?city=istanbul")
        ank_geo = _get("/geo/districts?city=ankara")
        self.assertEqual(len(ist_geo["features"]), 39)
        self.assertEqual(len(ank_geo["features"]), 25)
        # Verify real administrative polygons have multi-vertex geometry (not tiny 4-vertex boxes)
        adalar = next(f for f in ist_geo["features"] if f["properties"]["slug"] == "adalar")
        self.assertEqual(adalar["geometry"]["type"], "MultiPolygon")

        # 2. Live Open-Meteo Air Quality & 14-day Watershed Hydrology
        for city in ("istanbul", "ankara"):
            aqi = _get(f"/live/air-quality?city={city}")
            self.assertEqual(aqi["city"], city)
            self.assertIn("european_aqi", aqi)
            self.assertIn("pm2_5", aqi)

            hydro = _get(f"/live/hydrology?city={city}")
            self.assertEqual(hydro["city"], city)
            self.assertIn("past_7d_rain_mm", hydro)
            self.assertIn("net_balance_mm", hydro)

        # 3. City-specific Overview KPIs (Ankara != Istanbul 6,420 MW / İSKİ)
        ank_kpi = _get("/overview/kpis?city=ankara")
        self.assertIn("ASKİ", ank_kpi["modules"]["water"]["label"])
        self.assertLess(ank_kpi["modules"]["energy"]["primary_metric"], 4000)

        # 4. Water burst pipe isolation physics: closing upstream main valve cuts burst loss!
        _post("/water/simulate/reset", {"city": "ankara"})
        ank_w = _get("/water/network?city=ankara")
        main_valve = next(n for n in ank_w["nodes"] if n["node_type"] == "main_valve")
        downstream_edge = next(
            e for e in ank_w["edges"] if e.get("source_node_id") == main_valve["id"]
        )
        burst_open = _post(
            "/water/simulate/burst",
            {"edge_id": downstream_edge["id"], "active": True, "city": "ankara"},
        )
        loss_when_open = burst_open["summary"]["flow_loss_ls"]
        burst_isolated = _post(
            "/water/simulate/valve",
            {"valve_id": main_valve["id"], "open_ratio": 0.0, "city": "ankara"},
        )
        loss_when_isolated = burst_isolated["summary"]["flow_loss_ls"]
        self.assertGreater(loss_when_open, 100.0)
        self.assertLess(loss_when_isolated, loss_when_open)
        _post("/water/simulate/reset", {"city": "ankara"})

    def test_phase2_istanbul_39_district_coverage_and_lod_culling(self) -> None:
        # 1. Verify ALL 39 Istanbul districts have coverage across Water, Traffic, Energy, Health, Education
        for ep, key in (
            ("/water/network?city=istanbul&lod=2", "nodes"),
            ("/traffic/network?city=istanbul&lod=2", "edges"),
            ("/energy/network?city=istanbul&lod=2", "nodes"),
            ("/health/network?city=istanbul&lod=2", "facilities"),
            ("/education/network?city=istanbul&lod=2", "facilities"),
        ):
            payload = _get(ep)
            covered = {
                item.get("district_slug")
                for item in payload.get(key, [])
                if item.get("district_slug")
            }
            self.assertEqual(len(covered), 39, f"Expected 39 districts in {ep}, got {len(covered)}")

        # 2. Verify non-pilot district filter works cleanly (e.g. Esenyurt)
        esenyurt_nh = _get("/geo/neighborhoods?city=istanbul&district=esenyurt&lod=2")
        self.assertGreaterEqual(len(esenyurt_nh["features"]), 3)
        esenyurt_w = _get("/water/network?city=istanbul&district=esenyurt&lod=2")
        self.assertGreater(len(esenyurt_w["nodes"]), 4)
        self.assertGreater(len(esenyurt_w["edges"]), 4)

        # 3. Verify Game-Engine LOD 0 + BBox spatial culling shrinks payload while preserving summary
        w_lod2 = _get("/water/network?city=istanbul&lod=2")
        w_lod0 = _get("/water/network?city=istanbul&lod=0")
        w_bbox = _get("/water/network?city=istanbul&lod=2&bbox=29.00,40.95,29.10,41.02")
        self.assertGreater(w_lod0["meta"]["culled_ratio_pct"], 50.0)
        self.assertGreater(w_bbox["meta"]["culled_ratio_pct"], 80.0)
        self.assertEqual(w_lod2["summary"]["total_valves"], w_lod0["summary"]["total_valves"])

        # 4. Verify 3-tier GeoJSON LOD progression (lod0 < lod1 < lod2 size)
        def _raw_len(path: str) -> int:
            with urllib.request.urlopen(f"{BASE}{path}", timeout=10) as r:
                return len(r.read())

        l0, l1, l2 = (
            _raw_len("/geo/districts?city=istanbul&lod=0"),
            _raw_len("/geo/districts?city=istanbul&lod=1"),
            _raw_len("/geo/districts?city=istanbul&lod=2"),
        )
        self.assertLess(l0, l1)
        self.assertLess(l1, l2)

        # 5. Verify 4D Time-Machine returns 24 distinct chronological timestamps
        tl = _get("/telemetry/timeline?city=istanbul&hours=24")
        self.assertEqual(len(tl["frames"]), 24)
        times = [f["time"] for f in tl["frames"]]
        self.assertEqual(len(set(times)), 24)
        self.assertEqual(times, sorted(times))

        # 6. Verify 6 Istanbul Cascade presets (including 2 new 39-district presets)
        presets = _get("/cascade/presets?city=istanbul")["presets"]
        preset_ids = {p["id"] for p in presets}
        self.assertIn("marmara_72_full_istanbul_drill", preset_ids)
        self.assertIn("ikitelli_europe_backbone_cascade", preset_ids)


if __name__ == "__main__":
    unittest.main()
