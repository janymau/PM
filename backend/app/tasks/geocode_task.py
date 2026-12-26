"""Refresh source-published clinic locations without running price ingestion."""
from __future__ import annotations

import json
import logging

import redis
from sqlalchemy import func, text
from sqlalchemy.dialects.postgresql import insert

from app.celery_app import celery_app
from app.core.config import settings
from app.core.sync_db import SyncSession
from app.models import Clinic
from app.parsers.doq import DOQ_CITIES, DoqParser

logger = logging.getLogger(__name__)
STATUS_KEY = "clinic-locations:status"
LOCK_KEY = "clinic-locations:lock"


def _branches(pages, city: str, slug: str) -> list[dict]:
    """Use provider coordinates, never replace missing addresses with invented points."""
    by_name = {}
    duplicates = set()
    for _, body in pages:
        for doctor in json.loads(body).get("results", []):
            for branch in doctor.get("clinic_branches") or []:
                name = (branch.get("name") or "").strip()
                address = (branch.get("address") or "").strip()
                loc = branch.get("location") or {}
                try:
                    lat, lng = float(loc["lat"]), float(loc["lng"])
                except (KeyError, TypeError, ValueError):
                    continue
                if not name or not address or not (40 <= lat <= 56 and 46 <= lng <= 88):
                    continue
                # The existing schema has one row per name and city. Do not choose
                # an arbitrary branch if the same name identifies two locations.
                if name in by_name and (by_name[name]["lat"], by_name[name]["lng"]) != (lat, lng):
                    duplicates.add(name)
                    continue
                clinic_slug = (branch.get("clinic_slug") or "").strip()
                by_name[name] = dict(
                    name=name, city=city, address=address, lat=lat, lng=lng,
                    source_url=f"https://doq.kz/clinics/{slug}/{clinic_slug}" if clinic_slug else None,
                    has_online_booking=True, verified=True,
                )
    return [row for name, row in sorted(by_name.items()) if name not in duplicates]


def refresh_clinic_locations() -> dict:
    """One lightweight refresh; commits each city separately and skips locked rows."""
    r = redis.from_url(settings.redis_url, decode_responses=True)
    lock = r.lock(LOCK_KEY, timeout=1800, blocking_timeout=0)
    if not lock.acquire(blocking=False):
        return {"status": "running"}
    result = {"status": "running", "saved": 0, "cities": 0, "errors": []}

    def publish():
        r.set(STATUS_KEY, json.dumps(result), ex=86400)

    try:
        # Avoid repeat clicks and leftover queued jobs repeating the same source requests.
        if r.get("clinic-locations:cooldown"):
            result = json.loads(r.get(STATUS_KEY) or '{"status":"complete","saved":0}')
            return result
        publish()
        logger.info("clinic location refresh started (independent of price parsing)")
        for slug, (_, city) in DOQ_CITIES.items():
            try:
                rows = _branches(DoqParser(slug).fetch(), city, slug)
                if not rows:
                    result["errors"].append(city)
                    publish()
                    continue
                with SyncSession() as db:
                    # A long price-ingestion transaction should not block the map job.
                    db.execute(text("SET LOCAL lock_timeout = '3s'"))
                    stmt = insert(Clinic).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        constraint="uq_clinic_name_city",
                        set_={
                            "lat": func.coalesce(Clinic.lat, stmt.excluded.lat),
                            "lng": func.coalesce(Clinic.lng, stmt.excluded.lng),
                            "address": func.coalesce(Clinic.address, stmt.excluded.address),
                            "source_url": func.coalesce(Clinic.source_url, stmt.excluded.source_url),
                        },
                    )
                    db.execute(stmt)
                    db.commit()
                result["saved"] += len(rows)
                result["cities"] += 1
            except Exception:
                result["errors"].append(city)
                logger.exception("clinic location refresh failed for %s", city)
            publish()
        result["status"] = "complete" if not result["errors"] else "partial" if result["cities"] else "failed"
        if result["cities"]:
            r.set("clinic-locations:cooldown", "1", ex=900)
        logger.info("clinic location refresh: %s", result)
        return result
    except Exception:
        result["status"] = "failed"
        logger.exception("clinic location refresh failed")
        return result
    finally:
        try:
            publish()
        finally:
            if lock.owned():
                lock.release()
            r.close()


@celery_app.task(name="app.tasks.geocode_task.geocode_clinics")
def geocode_clinics(limit: int = 50) -> dict:
    # Keep the published Celery task name compatible with old queued jobs.
    return refresh_clinic_locations()
