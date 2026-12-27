"""Mean-reverting live telemetry simulator backed by `CityPack.kpi_profile`."""

from __future__ import annotations

import math
import random
from datetime import datetime, timezone
from typing import Any

from app.api.v1.services.overview_service import build_overview_modules
from app.cities.base import CityPack


class CityTelemetryState:
    """Maintains smooth mean-reverting live state for a single registered `CityPack`."""

    def __init__(self, pack: CityPack) -> None:
        self.pack = pack
        self.city_slug = pack.slug
        prof = pack.resolve_kpi_profile()

        self.dam_fill_pct: float = float(prof.default_dam_pct)
        self.base_water_flow: float = float(prof.default_flow_m3s)
        self.water_flow_m3s: float = float(prof.default_flow_m3s)
        self.base_traffic: float = float(prof.default_traffic_idx)
        self.traffic_index: float = float(prof.default_traffic_idx)
        self.avg_speed_kmh: float = round(max(20.0, 64.0 - self.traffic_index * 0.5), 1)
        self.base_energy_mw: float = float(prof.default_mw)
        self.energy_peak_cap_mw: float = float(prof.peak_cap_mw)
        self.energy_load_mw: float = float(prof.default_mw)
        self.base_er: float = float(prof.default_er_pct)
        self.er_occupancy_pct: float = float(prof.default_er_pct)
        self.base_edu: float = float(prof.default_edu_pct)
        self.school_active_pct: float = float(prof.default_edu_pct)

    def baseline_modules(self) -> dict[str, Any]:
        """Return initial baseline overview modules matching `overview_service`."""
        return build_overview_modules(
            pack=self.pack,
            dam_fill_pct=self.dam_fill_pct,
            water_flow_m3s=self.water_flow_m3s,
            traffic_index=self.traffic_index,
            avg_speed_kmh=self.avg_speed_kmh,
            energy_load_mw=self.energy_load_mw,
            er_occupancy_pct=self.er_occupancy_pct,
            school_active_pct=self.school_active_pct,
        )

    def step(self, now: datetime | None = None) -> dict[str, Any]:
        """Advance telemetry one tick and return the canonical snapshot payload."""
        ts = now or datetime.now(timezone.utc)
        local_hour = (ts.hour + 3) % 24
        daytime = 1.0 if 7 <= local_hour <= 22 else 0.62

        prev_dam = self.dam_fill_pct
        self.dam_fill_pct = round(
            max(35.0, min(94.0, self.dam_fill_pct + random.uniform(-0.03, 0.03))), 2
        )
        target_flow = self.base_water_flow * daytime
        self.water_flow_m3s = round(
            max(
                self.base_water_flow * 0.55,
                min(
                    self.base_water_flow * 1.25,
                    self.water_flow_m3s
                    + (target_flow - self.water_flow_m3s) * 0.06
                    + random.uniform(-0.25, 0.25),
                ),
            ),
            2,
        )

        prev_traffic = self.traffic_index
        if 7 <= local_hour <= 10 or 16 <= local_hour <= 20:
            target_traffic = min(84.0, self.base_traffic * 1.08)
        elif 10 < local_hour < 16:
            target_traffic = self.base_traffic * 0.82
        else:
            target_traffic = max(16.0, self.base_traffic * 0.42)

        self.traffic_index = round(
            max(
                12.0,
                min(
                    94.0,
                    self.traffic_index
                    + (target_traffic - self.traffic_index) * 0.06
                    + random.uniform(-1.2, 1.2),
                ),
            ),
            1,
        )
        self.avg_speed_kmh = round(
            max(16.0, min(72.0, 66.0 - self.traffic_index * 0.5 + random.uniform(-0.7, 0.7))),
            1,
        )

        prev_energy = self.energy_load_mw
        target_energy = self.base_energy_mw * (1.02 if 9 <= local_hour <= 21 else 0.76)
        jitter = self.base_energy_mw * 0.005
        self.energy_load_mw = round(
            max(
                self.base_energy_mw * 0.58,
                min(
                    self.energy_peak_cap_mw * 0.96,
                    self.energy_load_mw
                    + (target_energy - self.energy_load_mw) * 0.05
                    + random.uniform(-jitter, jitter),
                ),
            ),
            1,
        )

        prev_er = self.er_occupancy_pct
        self.er_occupancy_pct = round(
            max(
                45.0,
                min(
                    94.0,
                    self.er_occupancy_pct
                    + (self.base_er - self.er_occupancy_pct) * 0.05
                    + random.uniform(-0.6, 0.6),
                ),
            ),
            1,
        )

        prev_edu = self.school_active_pct
        self.school_active_pct = round(
            max(
                92.0,
                min(
                    99.6,
                    self.school_active_pct
                    + (self.base_edu - self.school_active_pct) * 0.08
                    + random.uniform(-0.1, 0.1),
                ),
            ),
            2,
        )

        trends = {
            "water": round(self.dam_fill_pct - prev_dam, 2),
            "traffic": round(self.traffic_index - prev_traffic, 1),
            "energy": round(
                ((self.energy_load_mw - prev_energy) / max(prev_energy, 1.0)) * 100.0, 2
            ),
            "health": round(self.er_occupancy_pct - prev_er, 1),
            "education": round(self.school_active_pct - prev_edu, 2),
        }
        modules = build_overview_modules(
            pack=self.pack,
            dam_fill_pct=self.dam_fill_pct,
            water_flow_m3s=self.water_flow_m3s,
            traffic_index=self.traffic_index,
            avg_speed_kmh=self.avg_speed_kmh,
            energy_load_mw=self.energy_load_mw,
            er_occupancy_pct=self.er_occupancy_pct,
            school_active_pct=self.school_active_pct,
            trends=trends,
        )

        return {
            "city": self.city_slug,
            "timestamp": ts.isoformat(),
            "metrics": {
                "dam_fill_pct": self.dam_fill_pct,
                "supply_flow_m3s": self.water_flow_m3s,
                "congestion_index": self.traffic_index,
                "avg_speed_kmh": self.avg_speed_kmh,
                "grid_load_mw": self.energy_load_mw,
                "er_occupancy_pct": self.er_occupancy_pct,
                "school_active_pct": self.school_active_pct,
            },
            "modules": modules,
            "wave": round(math.sin(ts.timestamp() / 60.0), 3),
        }
