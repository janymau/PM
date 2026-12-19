"""Apply database migrations on container start.

Revision 0001 builds the whole current schema with `create_all()`, so on a FRESH
database the later revisions would fail (their tables/columns already exist):
there we apply 0001 and stamp head. On an EXISTING database we run a normal
`upgrade head`, so new revisions are really applied to production data.

A database sitting exactly at 0001 is a first boot that was interrupted between
the two steps (every completed boot ends at head), so it only needs the stamp.

    python -m scripts.migrate
"""
from __future__ import annotations

import logging

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app.core.sync_db import sync_engine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("migrate")

VERSION_TABLE = "alembic_version"
INITIAL_REVISION = "0001_init"


def current_revision() -> str | None:
    """Applied revision, or None when the database has never been migrated."""
    with sync_engine.connect() as conn:
        if not inspect(conn).has_table(VERSION_TABLE):
            return None
        return conn.execute(text(f"SELECT version_num FROM {VERSION_TABLE}")).scalar()


def main() -> None:
    config = Config("alembic.ini")
    revision = current_revision()
    if revision is None:
        logger.info("fresh database: applying %s and stamping head", INITIAL_REVISION)
        command.upgrade(config, INITIAL_REVISION)
        command.stamp(config, "head")
    elif revision == INITIAL_REVISION:
        logger.info("interrupted first boot detected: stamping head")
        command.stamp(config, "head")
    else:
        logger.info("existing database at %s: upgrading to head", revision)
        command.upgrade(config, "head")


if __name__ == "__main__":
    main()
