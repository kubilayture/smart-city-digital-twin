"""Municipal alert feed and acknowledgement endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import serialize_alert
from app.cities.registry import DEFAULT_CITY_SLUG, city_registry
from app.core.database import get_db
from app.core.models import Alert
from app.core.redis_ws import publish_event

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("")
async def list_alerts(
    domain: str | None = Query(default=None),
    acknowledged: bool | None = Query(default=None),
    city: str = Query(default=DEFAULT_CITY_SLUG),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List municipal operations alerts for the requested city ordered newest first."""
    city_slug = city_registry.normalize_slug(city)
    stmt = (
        select(Alert)
        .where(Alert.city_slug == city_slug)
        .order_by(desc(Alert.created_at))
        .limit(limit)
    )
    if domain:
        stmt = stmt.where(Alert.domain == domain.strip().lower())
    if acknowledged is not None:
        stmt = stmt.where(Alert.acknowledged.is_(acknowledged))

    alerts = (await db.scalars(stmt)).all()
    items = [serialize_alert(a) for a in alerts]
    unack_count = sum(1 for item in items if not item["acknowledged"])
    return {
        "count": len(items),
        "unacknowledged_count": unack_count,
        "alerts": items,
    }


@router.post("/{alert_id}/acknowledge")
async def acknowledge_alert(
    alert_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Acknowledge an alert and broadcast `alerts.ack` via Redis/WebSocket."""
    alert = await db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{alert_id}' not found.",
        )

    alert.acknowledged = True
    await db.commit()
    await db.refresh(alert)

    serialized = serialize_alert(alert)
    await publish_event("alerts.ack", serialized, domain=alert.domain)
    return {"status": "acknowledged", "alert": serialized}
