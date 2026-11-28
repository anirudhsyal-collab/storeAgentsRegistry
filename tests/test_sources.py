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


@respx.mock
async def test_website_read_stops_at_size_cap(monkeypatch):
    import sources.website as w
    monkeypatch.setattr(w, "MAX_BYTES", 10_000)
    served = []

    class Page(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"<html><body>"
            for _ in range(500):                      # a 2 MB page, in 4 KB pieces
                served.append(1)
                yield b"Pixel 9 Pro in stock today. " * 146

    respx.get("https://store.example").mock(return_value=httpx.Response(200, stream=Page()))
    text, reason = await w.fetch_text("https://store.example")
    assert reason is None and "Pixel" in text
    assert len(served) < 10                           # stopped after about 10 KB, never pulled the 2 MB


def test_private_peer_is_refused():
    import sources.website as w

    class Stream:
        def __init__(self, ip): self.ip = ip
        def get_extra_info(self, k): return (self.ip, 443) if k == "server_addr" else None

    class R:
        def __init__(self, ip): self.extensions = {"network_stream": Stream(ip)}
    assert w.peer_is_public(R("93.184.216.34")) is True
    assert w.peer_is_public(R("169.254.169.254")) is False
    assert w.peer_is_public(R("10.0.0.5")) is False


def test_place_carries_country_and_real_attributes():
    from sources.places import _to_place
    p = _to_place({"id": "x", "displayName": {"text": "Banana Leaf"}, "formattedAddress": "48 Serangoon Rd, Singapore",
                   "addressComponents": [{"shortText": "SG", "types": ["country", "political"]}],
                   "currentOpeningHours": {"openNow": True}, "priceLevel": "PRICE_LEVEL_MODERATE",
                   "priceRange": {"startPrice": {"currencyCode": "SGD", "units": "20"}, "endPrice": {"currencyCode": "SGD", "units": "30"}},
                   "servesVegetarianFood": True, "allowsDogs": False, "delivery": True,
                   "primaryTypeDisplayName": {"text": "Indian Restaurant"}})
    assert p.country == "SG" and p.open_now is True and p.price_level == "moderate"
    assert p.price_range == {"currency": "SGD", "low": 20, "high": 30} and p.primary_type == "Indian Restaurant"
    assert p.attributes == {"serves_vegetarian": True, "allows_dogs": False, "delivery": True}   # unknown ones absent, never guessed False


@respx.mock
async def test_visibility_uses_the_places_country():
    sent = []
    respx.post(MAPS_URL).mock(return_value=httpx.Response(200, json=maps_ok()))
    respx.post(VOLUME_URL).mock(side_effect=lambda req: sent.append(req.content) or httpx.Response(200, json=volume_ok()))
    await read_visibility("restaurant", "Tiong Bahru Singapore", (1.28, 103.83), country="SG")
    assert b'"location_code":2702' in sent[0].replace(b" ", b"")
    sent.clear()
    v = await read_visibility("restaurant", "Somewhere", (0, 0), country="ZZ")      # unknown country: no volume, not India's
    assert sent == [] and v.monthly_searches is None


@respx.mock
async def test_reviews_ask_in_the_places_country():
    seen = {}
    def cap(req):
        seen.update(dict(req.url.params))
        return httpx.Response(200, json={"status": "OK", "data": {"reviews": []}})
    respx.get(url__regex=r"https://reviews.test/.*").mock(side_effect=cap)
    p = mk_place(); p.country = "SG"
    await read_reviews(p)
    assert seen.get("region") == "sg"
