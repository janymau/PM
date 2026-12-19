"""API test fixtures: real FastAPI app + real PostgreSQL/Redis, throwaway data.

The schema is dropped and recreated, so the suite refuses to run against any
database whose name does not end with `_test`.
"""
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import settings  # noqa: E402

if not settings.postgres_db.endswith("_test"):
    pytest.exit(f"refusing to run API tests against database '{settings.postgres_db}'", returncode=2)

import redis  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.db import Base  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Clinic, ServiceCatalog, ServiceOffer, Subscription, UnmatchedQueue  # noqa: E402


@pytest.fixture(scope="session")
def engine():
    eng = create_engine(settings.sync_database_url)
    with eng.begin() as c:
        c.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def client(engine):
    with TestClient(app) as c:  # one event loop for the whole session (async engine + redis)
        yield c


@pytest.fixture
def data(engine):
    """Fresh rows and an empty cache for every test."""
    redis.from_url(settings.redis_url).flushdb()
    now = datetime.now(timezone.utc)
    ids = SimpleNamespace(**{k: uuid.uuid4() for k in (
        "glucose", "cbc", "alpha", "beta", "gamma", "delta", "queue")})
    with Session(engine) as s:
        for table in reversed(Base.metadata.sorted_tables):
            s.execute(table.delete())
        s.add_all([
            ServiceCatalog(id=ids.glucose, name_norm="Глюкоза крови", synonyms=["сахар крови"], category="laboratory"),
            ServiceCatalog(id=ids.cbc, name_norm="Общий анализ крови (ОАК)", synonyms=["ОАК", "CBC"], category="laboratory"),
            Clinic(id=ids.alpha, name="Alpha", city="Almaty", lat=43.2, lng=76.9, socials=[]),
            Clinic(id=ids.beta, name="Beta", city="Almaty", lat=43.3, lng=76.8, socials=[]),
            Clinic(id=ids.gamma, name="Gamma", city="Almaty", socials=[]),
            Clinic(id=ids.delta, name="Delta", city="Astana", lat=51.1, lng=71.4, socials=[]),
        ])
        s.flush()

        def offer(clinic, service, price, raw="x", days_old=0):
            s.add(ServiceOffer(clinic_id=clinic, service_id=service, service_name_raw=raw, price_kzt=price,
                               parsed_at=now - timedelta(days=days_old), offer_hash=uuid.uuid4().hex))

        offer(ids.alpha, ids.glucose, 500)
        offer(ids.beta, ids.glucose, 1000)
        offer(ids.gamma, ids.glucose, 1500)
        offer(ids.delta, ids.glucose, 100)
        offer(ids.alpha, ids.cbc, 2000)
        offer(ids.beta, ids.cbc, 10, days_old=settings.stale_after_days + 5)  # stale: must stay hidden
        offer(ids.gamma, None, 900, raw="Гемограмма №5")                        # not matched yet
        s.add(UnmatchedQueue(id=ids.queue, service_name_raw="Гемограмма №5", source_key="test"))
        s.commit()
    return ids


@pytest.fixture
def admin():
    return {"X-API-Key": settings.admin_api_key}


@pytest.fixture
def subscriptions(engine):
    def count():
        with Session(engine) as s:
            return s.query(Subscription).count()
    return count
