"""Real client IP behind the reverse proxy (TZ §11 — rate limiting).

In production the API is reachable only through Nginx, which overwrites
`X-Real-IP` with the address it saw (itself corrected via `real_ip_header` when
Caddy sits in front). Without this every request would appear to come from the
proxy container and all users would share a single rate-limit bucket.

The backend port must NOT be published in production (see docker-compose.prod.yml);
otherwise a direct caller could spoof this header.
"""
from __future__ import annotations

import ipaddress
from typing import Any

REAL_IP_HEADER = "x-real-ip"
UNKNOWN_IP = "unknown"


def _valid_ip(value: str | None) -> str | None:
    candidate = (value or "").strip()
    if not candidate:
        return None
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        return None
    return candidate


def client_ip(request: Any) -> str:
    """Best-effort client address: proxy-provided header first, then the TCP peer."""
    forwarded = _valid_ip(request.headers.get(REAL_IP_HEADER))
    if forwarded:
        return forwarded
    peer = getattr(request, "client", None)
    return getattr(peer, "host", None) or UNKNOWN_IP
