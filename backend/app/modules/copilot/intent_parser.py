"""Pure Turkish NLP intent and parameter parser for AI Command Copilot (zero IO)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.core.text import normalize_tr


@dataclass(frozen=True)
class ParsedIntent:
    """Structured operational intent extracted from a Turkish user command."""

    intent: str
    raw_prompt: str
    normalized: str
    numeric_value: float | None = None
    open_action: bool = False
    incident_type: str | None = None
    rush_mode: str | None = None
    matched_preset_id: str | None = None


def extract_number(text: str, default: float) -> float:
    """Extract first decimal/integer token from free-form Turkish command text."""
    match = re.search(r"(\d+(?:[.,]\d+)?)", text)
    if not match:
        return default
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:
        return default


def match_entity_by_tokens(
    items: Sequence[Mapping[str, Any]],
    normalized_query: str,
    fields: Sequence[str],
    fallback_predicate: Any = None,
) -> Mapping[str, Any] | None:
    """Match the first entity whose normalized fields share a >=4-char token with the prompt."""
    for item in items:
        combined = " ".join(str(item.get(f, "") or "") for f in fields)
        tokens = [tok for tok in normalize_tr(combined).split() if len(tok) >= 4]
        if any(tok in normalized_query for tok in tokens):
            return item
    if callable(fallback_predicate):
        for item in items:
            if fallback_predicate(item):
                return item
    return items[0] if items else None


def parse_copilot_intent(
    prompt: str,
    available_presets: Sequence[Mapping[str, Any]] = (),
) -> ParsedIntent:
    """Classify a Turkish natural-language command into a deterministic operational intent."""
    raw = prompt.strip()
    q = normalize_tr(raw)

    if any(k in q for k in ("sifirla", "reset", "normale don", "temizle")):
        return ParsedIntent(intent="reset_all", raw_prompt=raw, normalized=q)

    if any(k in q for k in ("brifing", "rapor", "ozet", "durum", "analiz", "hava", "deprem")):
        return ParsedIntent(intent="executive_briefing", raw_prompt=raw, normalized=q)

    matched_preset = match_entity_by_tokens(available_presets, q, ("id", "name", "short_title"))
    preset_hit = (
        matched_preset
        if matched_preset
        and any(
            tok in q
            for tok in normalize_tr(
                f"{matched_preset.get('id', '')} {matched_preset.get('name', '')} {matched_preset.get('short_title', '')}"
            ).split()
            if len(tok) >= 4
        )
        else None
    )
    if preset_hit or any(k in q for k in ("tatbikat", "kriz", "kaskad", "firtina", "sel", "senaryo baslat")):
        target = preset_hit or (available_presets[0] if available_presets else None)
        return ParsedIntent(
            intent="cascade_run",
            raw_prompt=raw,
            normalized=q,
            matched_preset_id=str(target["id"]) if target else None,
        )

    if any(k in q for k in ("vana", "su kes", "isale", "suyu ac", "suyu kapat", "boru")):
        is_open = "ac" in q and "kapat" not in q and "kes" not in q
        return ParsedIntent(intent="water_valve", raw_prompt=raw, normalized=q, open_action=is_open)

    if any(k in q for k in ("yol", "cadde", "bulvar", "kaza", "calisma", "trafik", "arter", "kapat")):
        inc_type = "accident" if "kaza" in q else ("closure" if "tam kapat" in q else "roadwork")
        return ParsedIntent(intent="traffic_incident", raw_prompt=raw, normalized=q, incident_type=inc_type)

    if any(k in q for k in ("trafo", "elektrik", "enerji", "fider", "kesinti", "pik", "yuk")):
        if "pik" in q or "carpan" in q or "%" in raw:
            pct = extract_number(raw, 125.0)
            mult = max(0.75, min(1.5, pct / 100.0 if pct > 3 else pct))
            return ParsedIntent(intent="energy_peak", raw_prompt=raw, normalized=q, numeric_value=mult)
        return ParsedIntent(intent="energy_fault", raw_prompt=raw, normalized=q)

    if any(k in q for k in ("hastane", "acil", "hasta", "112", "ambulans", "saglik")):
        added = float(int(max(10, min(200, extract_number(raw, 65)))))
        return ParsedIntent(intent="health_surge", raw_prompt=raw, normalized=q, numeric_value=added)

    if any(k in q for k in ("okul", "servis", "egitim", "kampus", "sabah")):
        mode = "normal" if ("kapat" in q or "normal" in q) else "morning_dropoff"
        return ParsedIntent(intent="education_rush_hour", raw_prompt=raw, normalized=q, rush_mode=mode)

    return ParsedIntent(intent="help", raw_prompt=raw, normalized=q)
