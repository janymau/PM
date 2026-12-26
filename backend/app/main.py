"""FastAPI application entrypoint (TZ §7, §11)."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.admin import router as admin_router
from app.api.account import router as account_router
from app.api.analytics import router as analytics_router
from app.api.assistant import router as assistant_router
from app.api.doctors import router as doctors_router
from app.api.public import router as public_router
from app.core.client_ip import client_ip
from app.core.config import production_config_errors, settings
from app.core.db import engine
from app.core.rate_limit import hit_limit
from app.core.redis_client import get_redis

from app.core.logging_setup import setup_logging

setup_logging()  # structured JSON logs (+ Elasticsearch shipping when enabled)

logger = logging.getLogger("app")

# Fail fast: never serve production traffic with development secrets.
_config_errors = production_config_errors(settings)
if _config_errors:
    raise RuntimeError("Unsafe production configuration: " + "; ".join(_config_errors))

RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LIMIT_EXEMPT_PATHS = frozenset({"/health", "/api/health"})

app = FastAPI(
    title=settings.app_name,
    version="2.0.0",
    description="Aggregator of medical service prices in Kazakhstan — real prices from public clinic price lists.",
)
app.add_middleware(GZipMiddleware, minimum_size=512)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,  # specific origin, not "*" (TZ §11)
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(public_router)
app.include_router(admin_router)
app.include_router(assistant_router)
app.include_router(doctors_router)
app.include_router(analytics_router)
app.include_router(account_router)


@app.get("/health", tags=["meta"])
async def health() -> dict:
    """Liveness: the process is up (used by the container healthcheck)."""
    return {"status": "ok", "service": settings.app_name, "env": settings.environment}


async def _database_ok() -> bool:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.exception("readiness: database check failed")
        return False


async def _redis_ok() -> bool:
    try:
        return bool(await get_redis().ping())
    except Exception:
        logger.exception("readiness: redis check failed")
        return False


@app.get("/api/health", tags=["meta"])
async def api_health() -> JSONResponse:
    """Readiness: dependencies are reachable. 503 when the database is down;
    Redis is only a cache/queue, so its outage is reported as 'degraded'."""
    database, redis = await _database_ok(), await _redis_ok()
    status_text = "ok" if database and redis else "degraded" if database else "unavailable"
    return JSONResponse(
        status_code=200 if database else 503,
        content={"status": status_text, "database": database, "redis": redis},
    )


# Rate limiting on every endpoint (TZ §11) — Redis fixed window keyed by the real
# client IP (not the proxy's). Fail-open: a Redis hiccup must not take the API down.
@app.middleware("http")
async def rate_limit(request: Request, call_next):
    limit = settings.rate_limit_per_minute
    if limit > 0 and request.url.path not in RATE_LIMIT_EXEMPT_PATHS:
        key = f"rl:m:{client_ip(request)}"
        if await hit_limit(key, limit, RATE_LIMIT_WINDOW_SECONDS):
            return JSONResponse(
                status_code=429,
                content={"detail": "Слишком много запросов. Попробуйте через минуту."},
                headers={"Retry-After": str(RATE_LIMIT_WINDOW_SECONDS)},
            )
    return await call_next(request)


# Security headers (defense in depth; Nginx also sets these in prod — TZ §11).
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path.startswith("/api/account/"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logging.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
