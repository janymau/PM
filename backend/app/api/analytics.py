"""Anonymous usage tracking endpoint (audience analytics).

The browser reports page views and key actions with a random visitor id. Reading
the aggregated numbers is admin-only (see GET /api/admin/analytics).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.client_ip import client_ip
from app.core.config import settings
from app.core.db import get_db
from app.core.rate_limit import hit_limit
from app.models import AnalyticsEvent
from app.schemas import TrackEvent
from app.services.analytics import is_bot, normalize_path

logger = logging.getLogger("analytics")

router = APIRouter(prefix="/api", tags=["analytics"])


@router.post("/track", status_code=status.HTTP_204_NO_CONTENT)
async def track(
    payload: TrackEvent, request: Request, db: AsyncSession = Depends(get_db)
) -> Response:
    """Record one event. Always 204: tracking must never break the user's page."""
    if is_bot(request.headers.get("user-agent")):
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    if await hit_limit(f"rl:track:{client_ip(request)}", settings.track_rate_per_minute, 60):
        return Response(status_code=status.HTTP_204_NO_CONTENT)  # dropped, not an error

    label = (payload.label or "").strip() or None
    db.add(
        AnalyticsEvent(
            visitor_id=str(payload.visitor_id),
            event=payload.event,
            path=normalize_path(payload.path),
            label=label,
        )
    )
    try:
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        logger.exception("analytics: failed to store event %s", payload.event)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
