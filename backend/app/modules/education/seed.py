"""Backward-compatible re-export shim for Istanbul education facility seeder & catalog."""

from app.cities.istanbul.data.education_catalog import ISTANBUL_EDUCATION_FACILITIES
from app.cities.istanbul.seeders.facilities_seeder import (
    seed_istanbul_facilities as seed_education_network,
)

__all__ = ["ISTANBUL_EDUCATION_FACILITIES", "seed_education_network"]
