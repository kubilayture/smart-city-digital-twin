"""Pydantic schemas for the AI Command Copilot module."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.cities.registry import DEFAULT_CITY_SLUG


class CopilotCommandRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=400)
    city: str = Field(default=DEFAULT_CITY_SLUG, max_length=64)
