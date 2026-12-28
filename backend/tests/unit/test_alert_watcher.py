"""Unit tests for real-feed operational threshold alert watcher."""

from __future__ import annotations

from app.worker.alert_watcher import evaluate_real_feed_alerts


def test_normal_feeds_emit_zero_alerts() -> None:
    feeds = {
        "seismic": {"events": [{"id": "eq-small", "magnitude": 2.1, "distance_km": 40, "depth_km": 8.0, "place": "Marmara", "lng": 29.0, "lat": 40.9}]},
        "air_quality": {"european_aqi": 32, "pm2_5": 8.2, "pm10": 16.0, "category_tr": "İyi"},
        "weather": {"temperature_c": 18.5, "wind_kmh": 14.0, "precipitation_mm": 1.2},
        "hydrology": {"net_balance_mm": 5.4},
    }
    alerts = evaluate_real_feed_alerts("istanbul", "İstanbul", feeds, city_center=[29.0, 41.0], dam_fill_pct=65.0)
    assert alerts == []


def test_seismic_thresholds_warning_and_critical() -> None:
    feeds = {
        "seismic": {
            "events": [
                {"id": "eq-warn", "magnitude": 3.4, "distance_km": 85.0, "depth_km": 9.5, "place": "Silivri", "lng": 28.3, "lat": 41.0},
                {"id": "eq-crit", "magnitude": 4.6, "distance_km": 150.0, "depth_km": 11.0, "place": "Gemlik", "lng": 29.1, "lat": 40.4},
                {"id": "eq-far", "magnitude": 3.5, "distance_km": 180.0, "depth_km": 10.0, "place": "Ege", "lng": 26.5, "lat": 39.2},
            ]
        }
    }
    alerts = evaluate_real_feed_alerts("istanbul", "İstanbul", feeds)
    by_key = {a.event_key: a for a in alerts}
    assert set(by_key.keys()) == {"seismic:eq-warn", "seismic:eq-crit"}
    assert by_key["seismic:eq-warn"].severity == "warning"
    assert by_key["seismic:eq-crit"].severity == "critical"
    assert by_key["seismic:eq-crit"].coords == [29.1, 40.4]
    assert by_key["seismic:eq-crit"].metadata["feed_kind"] == "seismic"


def test_weather_aqi_and_hydrology_thresholds() -> None:
    feeds = {
        "air_quality": {"european_aqi": 84, "pm2_5": 42.0, "pm10": 78.0, "category_tr": "Çok Kötü"},
        "weather": {"temperature_c": 39.2, "wind_kmh": 68.0, "precipitation_mm": 27.5},
        "hydrology": {"net_balance_mm": -52.0},
    }
    alerts = evaluate_real_feed_alerts("ankara", "Ankara", feeds, city_center=[32.85, 39.93], dam_fill_pct=38.0)
    kinds = {a.metadata["feed_kind"]: a.severity for a in alerts}
    assert kinds == {
        "air_quality": "critical",
        "heat": "critical",
        "wind": "critical",
        "flood_rain": "critical",
        "drought": "critical",
    }
    assert all(a.coords == [32.85, 39.93] for a in alerts)


def test_frost_warning_threshold() -> None:
    feeds = {"weather": {"temperature_c": -2.4, "wind_kmh": 12.0, "precipitation_mm": 0.0}}
    alerts = evaluate_real_feed_alerts("ankara", "Ankara", feeds, city_center=[32.85, 39.93])
    assert len(alerts) == 1
    assert alerts[0].domain == "water"
    assert alerts[0].severity == "warning"
    assert alerts[0].metadata["feed_kind"] == "frost"
