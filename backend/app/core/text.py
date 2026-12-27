"""Single source of truth for Turkish text normalization and numeric formatting."""

from __future__ import annotations

import math
from typing import Any

_TR_FOLD = str.maketrans(
    {
        "ç": "c",
        "ğ": "g",
        "ı": "i",
        "ö": "o",
        "ş": "s",
        "ü": "u",
        "Ç": "c",
        "Ğ": "g",
        "İ": "i",
        "I": "i",
        "Ö": "o",
        "Ş": "s",
        "Ü": "u",
    }
)


def normalize_tr(text: str) -> str:
    """Fold Turkish diacritics to ASCII, lowercase, and strip surrounding whitespace."""
    if not text:
        return ""
    return text.translate(_TR_FOLD).replace("\u0307", "").lower().strip()


def finite_float(val: Any, fallback: float = 0.0) -> float:
    """Parse `val` as a finite float, returning `fallback` for NaN, Inf, or invalid inputs."""
    try:
        num = float(val)
        return num if math.isfinite(num) else float(fallback)
    except (TypeError, ValueError):
        return float(fallback)


def format_tr_int(val: int | float) -> str:
    """Format an integer with Turkish dot thousands separators (e.g. `12345` -> `'12.345'`)."""
    return f"{int(round(finite_float(val, 0.0))):,}".replace(",", ".")
