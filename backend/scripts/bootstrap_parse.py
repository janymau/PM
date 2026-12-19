"""First-boot data bootstrap: queue a parse of every source when the DB is empty.

A fresh deployment has a catalog but no prices, and the scheduled parse only runs
at night — so the first visitors would see an empty site. This queues the parse
once, right after the first start. It is a no-op as soon as any parse has run.

    python -m scripts.bootstrap_parse
"""
from __future__ import annotations

import logging

from sqlalchemy import func, select

from app.core.config import settings
from app.core.sync_db import SyncSession
from app.models import ParseLog, ServiceOffer
from app.parsers.registry import all_source_keys

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("bootstrap")


def database_has_data() -> bool:
    with SyncSession() as db:
        offers = db.execute(select(func.count(ServiceOffer.id))).scalar_one()
        parses = db.execute(select(func.count(ParseLog.id))).scalar_one()
    return bool(offers or parses)


def main() -> None:
    if not settings.auto_parse_on_empty:
        logger.info("AUTO_PARSE_ON_EMPTY is off: skipping first-boot parse")
        return
    if database_has_data():
        logger.info("database already has data: skipping first-boot parse")
        return

    from app.tasks.parsing import parse_source  # lazy import (Celery)

    keys = all_source_keys()
    for key in keys:
        parse_source.delay(key)
    logger.info("empty database: queued first parse for %d sources", len(keys))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # never block API startup on the bootstrap
        logger.exception("first-boot parse could not be queued; run it from /admin")
