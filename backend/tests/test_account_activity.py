"""Regression coverage for bookings of unmatched catalogue offers."""
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.account import ActivityUpdate, account_data, router
from app.core.config import settings
from app.core.db import get_db


def test_unmatched_booking_activity_roundtrip():
    app = FastAPI()
    app.include_router(router)
    account = {"id": "synthetic-account", "email": "qa@example.com", "activity": {}}
    db = AsyncMock()

    async def execute(statement):
        account["activity"] = statement.compile().params["activity"]

    db.execute.side_effect = execute
    app.dependency_overrides[get_db] = lambda: db
    origin = settings.cors_origins_list[0]
    booking = {
        "id": "synthetic-booking",
        "clinic_id": "synthetic-clinic",
        "clinic_name": "Test clinic",
        "clinic_city": "Almaty",
        "service_id": None,
        "service_name": "Unmatched service",
        "category": "laboratory",
        "price_kzt": 200,
        "datetime": "2026-12-28T09:30:00Z",
        "created_at": "2026-12-27T12:42:03Z",
        "status": "upcoming",
    }
    matched = {**booking, "id": "matched-booking", "service_id": "catalogue-service"}
    payload = {
        "account_id": account["id"],
        "activity": {"bookings": [booking, matched], "recentSearches": [{"q": "test", "at": booking["created_at"]}]},
    }

    with TestClient(app) as client, patch("app.api.account.current_account", new=AsyncMock(return_value=account)):
        response = client.post("/api/account/activity", json=payload, headers={"Origin": origin})
        assert response.status_code == 200, response.text
        db.commit.assert_awaited_once()
        assert account["activity"]["bookings"][0]["service_id"] is None
        assert account["activity"]["bookings"][1]["service_id"] == "catalogue-service"

        restored = client.get("/api/account/me")
        assert restored.status_code == 200, restored.text
        assert restored.json()["activity"]["bookings"] == payload["activity"]["bookings"]
        assert restored.json()["activity"]["recentSearches"] == payload["activity"]["recentSearches"]

        bad = {**payload, "activity": {"bookings": [{**booking, "service_id": 123}]}}
        assert client.post("/api/account/activity", json=bad, headers={"Origin": origin}).status_code == 422
        assert client.post("/api/account/activity", json={**payload, "account_id": "another-account"}, headers={"Origin": origin}).status_code == 403
        db.commit.assert_awaited_once()

    # Existing records missing service_id must also remain readable.
    del booking["service_id"]
    assert ActivityUpdate.model_validate(payload).activity.bookings[0].service_id is None
    account["activity"] = payload["activity"]
    assert account_data(account)["activity"]["bookings"][0]["service_id"] is None
