from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx

from sources.places import Place
from sources.reviews import read_reviews
from sources.visibility import MAPS_URL, VOLUME_URL, read_visibility
from sources.website import read_website


def mk_place(website="https://store.example", pid="pid1"):
    return Place(pid, "Store", "Addr", 28.49, 77.08, 4.2, 100, 5, website, None, True, True, "OPERATIONAL")


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    for k in ("RAPIDAPI_KEY", "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD", "GOOGLE_PLACES_API_KEY"):
        monkeypatch.setenv(k, "test")
    monkeypatch.setenv("RAPIDAPI_REVIEWS_HOST", "reviews.test")
    monkeypatch.setenv("ALLOW_PRIVATE_AGENT_URLS", "1")  # no DNS in tests


def rv(days_ago, reply):
    ts = (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {"rating": 4, "review_text": f"text {days_ago}", "review_datetime_utc": ts,
            "owner_response_text": "thanks" if reply else None}


@respx.mock
async def test_reviews_stats():
    respx.get("https://reviews.test/business-reviews-v2").mock(return_value=httpx.Response(
        200, json={"status": "OK", "data": {"reviews": [rv(3, True), rv(40, False), rv(100, True), rv(200, False), rv(400, False)]}}))
    s = await read_reviews(mk_place())
    assert s.count_read == 5
    assert s.owner_reply_rate == pytest.approx(0.4)
    assert s.newest_days == 3
    assert s.last_90d == 2


@respx.mock
async def test_reviews_service_down_is_none():
    respx.get("https://reviews.test/business-reviews-v2").mock(return_value=httpx.Response(500))
    assert await read_reviews(mk_place()) is None


def maps_ok():
    return {"tasks": [{"status_code": 20000, "result": [{"items": [
        {"place_id": "pidA", "rank_absolute": 1}, {"place_id": "pid1", "rank_absolute": 7}, {"place_id": None, "rank_absolute": 8}]}]}]}


def volume_ok():
    return {"tasks": [{"status_code": 20000, "result": [{"keyword": "a", "search_volume": 880}, {"keyword": "b", "search_volume": None}]}]}


@respx.mock
async def test_visibility_matches_by_place_id():
    respx.post(MAPS_URL).mock(return_value=httpx.Response(200, json=maps_ok()))
    respx.post(VOLUME_URL).mock(return_value=httpx.Response(200, json=volume_ok()))
    v = await read_visibility("smartphone store", "DLF Phase 2 Gurgaon", (28.495, 77.0895))
    assert v.rank_by_place == {"pidA": 1, "pid1": 7}
    assert v.monthly_searches == 880


@respx.mock
async def test_visibility_service_down_returns_none():
    respx.post(MAPS_URL).mock(return_value=httpx.Response(500))
    respx.post(VOLUME_URL).mock(return_value=httpx.Response(500))
    v = await read_visibility("smartphone store", "DLF Phase 2 Gurgaon", (28.495, 77.0895))
    assert v.monthly_searches is None and v.rank_by_place == {}


async def test_website_missing_is_not_scanned():
    c = await read_website(mk_place(website=None), "Pixel 9 Pro 256GB", meter=None)
    assert c.found is False and c.reason == "no website on the listing"


@respx.mock
async def test_website_blocked():
    respx.get("https://store.example").mock(return_value=httpx.Response(403))
    c = await read_website(mk_place(), "Pixel 9 Pro 256GB", meter=None)
    assert c.found is False and c.reason == "website refused the read"
