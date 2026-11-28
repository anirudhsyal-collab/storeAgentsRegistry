import json

import httpx
import pytest
import respx

from sources.places import SEARCH_URL, scan_places

BOX = (28.48, 77.07, 28.51, 77.11)


def place(i, photos=3):
    return {
        "id": f"pid{i}",
        "displayName": {"text": f"Store {i}"},
        "formattedAddress": f"{i} Road, Gurugram",
        "location": {"latitude": 28.49 + i / 1000, "longitude": 77.08},
        "rating": 4.2,
        "userRatingCount": 100 + i,
        "websiteUri": f"https://store{i}.example",
        "googleMapsUri": f"https://maps.google.com/?cid={i}",
        "businessStatus": "OPERATIONAL",
        "nationalPhoneNumber": "0124 000",
        "regularOpeningHours": {"weekdayDescriptions": []},
        "photos": [{}] * photos,
    }


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "test")


@respx.mock
async def test_scan_paginates_to_limit():
    route = respx.post(SEARCH_URL).mock(
        side_effect=[
            httpx.Response(200, json={"places": [place(i) for i in range(20)], "nextPageToken": "t2"}),
            httpx.Response(200, json={"places": [place(i) for i in range(20, 40)]}),
        ]
    )
    out = await scan_places("smartphone store", BOX, limit=30)
    assert len(out) == 30
    assert route.call_count == 2
    second = json.loads(route.calls[1].request.content)
    assert second["pageToken"] == "t2"
    first = json.loads(route.calls[0].request.content)
    assert first["locationRestriction"]["rectangle"]["low"] == {"latitude": 28.48, "longitude": 77.07}


@respx.mock
async def test_scan_sparse_area():
    respx.post(SEARCH_URL).mock(return_value=httpx.Response(200, json={"places": [place(i) for i in range(12)]}))
    assert len(await scan_places("smartphone store", BOX)) == 12


@respx.mock
async def test_scan_none():
    respx.post(SEARCH_URL).mock(return_value=httpx.Response(200, json={}))
    assert await scan_places("smartphone store", BOX) == []


@respx.mock
async def test_place_photo_count_from_photos_len():
    respx.post(SEARCH_URL).mock(return_value=httpx.Response(200, json={"places": [place(1, photos=7)]}))
    p = (await scan_places("smartphone store", BOX))[0]
    assert p.photo_count == 7
    assert p.phone is True and p.hours is True
    assert p.place_id == "pid1" and p.name == "Store 1"
