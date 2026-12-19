"""Admin auth (TZ §7.2, §11) — API-key guard for the admin endpoints."""
from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, status

from app.core.config import settings


async def require_admin(x_api_key: str | None = Header(default=None)) -> None:
    """Dependency: rejects requests without the correct admin API key."""
    # Constant-time comparison: the key must not leak through response timing.
    supplied = (x_api_key or "").encode("utf-8")
    expected = settings.admin_api_key.encode("utf-8")
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin API key",
        )
