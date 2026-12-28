"""Canonical alert serialization and DB-persisted WebSocket broadcast service."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Alert
from app.core.redis_ws import publish_event

EventPublisher = Callable[[str, dict[str, Any], str | None], Awaitable[None]]


def serialize_alert(alert: Alert) -> dict[str, Any]:
    """Single canonical serializer for `Alert` ORM rows across REST & WebSocket.

    ALWAYS includes `"city"` (`alert.city_slug`) and `"affected_summary"` so
    frontend alert streams and multi-city filters receive an identical schema.
    """
    summary = dict(alert.affected_summary or {})
    return {
        "id": str(alert.id),
        "city": alert.city_slug,
        "severity": alert.severity,
        "domain": alert.domain,
        "source": str(summary.get("source") or "simulation"),
        "event_coords": summary.get("coords"),
        "title": alert.title,
        "message": alert.message,
        "district": alert.district,
        "affected_summary": summary,
        "acknowledged": bool(alert.acknowledged),
        "created_at": alert.created_at.isoformat() if alert.created_at else None,
    }


class AlertService:
    """Persists operational alerts to PostgreSQL and broadcasts them via Redis/WS."""

    def __init__(self, publisher: EventPublisher | None = None) -> None:
        self._publisher = publisher

    async def _publish(
        self,
        event_type: str,
        data: dict[str, Any],
        domain: str | None = None,
    ) -> None:
        if self._publisher is not None:
            await self._publisher(event_type, data, domain)
            return
        await publish_event(event_type, data, domain=domain)

    async def create_and_broadcast(
        self,
        db: AsyncSession,
        *,
        city_slug: str,
        domain: str,
        severity: str,
        title: str,
        message: str,
        district: str = "",
        affected_summary: dict[str, Any] | None = None,
        source: str = "simulation",
        coords: list[float] | None = None,
        commit: bool = True,
        event_type: str = "alert",
    ) -> dict[str, Any]:
        """Insert an `Alert`, commit or flush transaction, serialize, and publish WS event."""
        summary = dict(affected_summary or {})
        if source != "simulation":
            summary.setdefault("source", source)
        if coords and len(coords) >= 2:
            summary.setdefault("coords", [float(coords[0]), float(coords[1])])

        alert = Alert(
            city_slug=city_slug,
            severity=severity,
            domain=domain,
            title=title,
            message=message,
            district=district,
            affected_summary=summary,
        )
        db.add(alert)
        if commit:
            await db.commit()
            await db.refresh(alert)
        else:
            await db.flush()

        serialized = serialize_alert(alert)
        await self._publish(event_type, serialized, domain)
        return serialized


alert_service = AlertService()
