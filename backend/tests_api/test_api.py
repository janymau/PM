"""API tests for the flows where bugs reached final testing (ISS-01..03, CR-01)."""
import uuid

import pytest


def _offers(client, **params):
    return client.get("/api/offers", params=params)


# --- search / offers ---------------------------------------------------------
def test_search_finds_service_by_synonym(client, data):
    r = client.get("/api/services/search", params={"q": "сахар крови"})
    assert r.status_code == 200
    assert r.json()[0]["id"] == str(data.glucose)


def test_offers_sorted_cheapest_first(client, data):
    body = _offers(client, service_id=data.glucose).json()
    assert [o["price_kzt"] for o in body["items"]] == [100, 500, 1000, 1500]
    assert body["items"][0]["is_lowest"] is True


def test_city_filter(client, data):
    body = _offers(client, service_id=data.glucose, city="Almaty").json()
    assert body["total"] == 3 and {o["clinic"]["city"] for o in body["items"]} == {"Almaty"}


def test_price_range_filter(client, data):
    body = _offers(client, service_id=data.glucose, price_min=400, price_max=1100).json()
    assert [o["price_kzt"] for o in body["items"]] == [500, 1000]


def test_stale_offers_are_hidden(client, data):
    body = _offers(client, service_id=data.cbc).json()
    assert [o["price_kzt"] for o in body["items"]] == [2000]


def test_iss02_inverted_price_range_is_rejected(client, data):
    assert _offers(client, service_id=data.glucose, price_min=2000, price_max=500).status_code == 422


def test_page_size_is_capped(client, data):
    assert _offers(client, page_size=101).status_code == 422


# --- subscriptions -----------------------------------------------------------
def test_iss01_subscription_is_stored(client, data, subscriptions):
    r = client.post("/api/subscriptions", json={"email": "a@example.com", "service_id": str(data.glucose)})
    assert r.status_code == 200 and subscriptions() == 1


def test_iss01_same_email_is_not_duplicated(client, data, subscriptions):
    first = client.post("/api/subscriptions", json={"email": "a@example.com", "service_id": str(data.glucose)}).json()
    again = client.post("/api/subscriptions", json={"email": "A@EXAMPLE.com", "service_id": str(data.glucose)}).json()
    assert subscriptions() == 1
    assert again["id"] == first["id"] and again["already_subscribed"] is True


def test_iss01_unknown_service_is_404(client, data, subscriptions):
    r = client.post("/api/subscriptions", json={"email": "a@example.com", "service_id": str(uuid.uuid4())})
    assert r.status_code == 404 and subscriptions() == 0


def test_invalid_email_is_rejected(client, data):
    r = client.post("/api/subscriptions", json={"email": "nope", "service_id": str(data.glucose)})
    assert r.status_code == 422


# --- moderation --------------------------------------------------------------
@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}])
def test_admin_requires_key(client, data, headers):
    assert client.get("/api/admin/unmatched", headers=headers).status_code == 401


def test_iss03_resolved_name_is_visible_immediately(client, data, admin):
    assert _offers(client, service_id=data.cbc).json()["total"] == 1  # fills the cache
    r = client.post(f"/api/admin/unmatched/{data.queue}/resolve", headers=admin,
                    json={"service_id": str(data.cbc), "add_as_synonym": True})
    assert r.status_code == 200
    assert _offers(client, service_id=data.cbc).json()["total"] == 2


# --- map ---------------------------------------------------------------------
def test_map_returns_only_geolocated_clinics(client, data):
    names = {i["name"] for i in client.get("/api/clinics-map").json()["items"]}
    assert names == {"Alpha", "Beta", "Delta"}


def test_map_can_include_approximate_clinics(client, data):
    precise = client.get("/api/clinics-map").json()["items"]
    all_pins = client.get("/api/clinics-map?include_approximate=true").json()["items"]
    assert {p["id"] for p in precise} <= {p["id"] for p in all_pins}
    old_ids = {p["id"] for p in precise}
    assert all(p["approximate"] for p in all_pins if p["id"] not in old_ids)


# --- benchmark (CR-01) -------------------------------------------------------
def test_benchmark_compares_within_city_only(client, data):
    items = client.get(f"/api/clinics/{data.beta}/benchmark").json()["items"]
    g = next(i for i in items if i["service_id"] == str(data.glucose))
    assert (g["city_min"], g["city_median"], g["city_max"]) == (500, 1000, 1500)
    assert g["rank"] == 2 and g["clinics_compared"] == 3 and g["position"] == "at_median"


def test_benchmark_ignores_stale_offers(client, data):
    items = client.get(f"/api/clinics/{data.alpha}/benchmark").json()["items"]
    cbc = next(i for i in items if i["service_id"] == str(data.cbc))
    assert cbc["clinics_compared"] == 1 and cbc["position"] == "no_competitors"


def test_benchmark_csv(client, data):
    r = client.get(f"/api/clinics/{data.alpha}/benchmark.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert len(r.text.strip().splitlines()) == 3  # header + 2 services


def test_benchmark_unknown_clinic_is_404(client, data):
    assert client.get(f"/api/clinics/{uuid.uuid4()}/benchmark").status_code == 404
