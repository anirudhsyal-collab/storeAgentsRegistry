"""How visible each store is when people nearby search: map rank and monthly searches.

Live-checked 28 Nov 2026:
- MAPS_URL with [{"keyword", "location_coordinate": "lat,lng,14z", "language_code": "en", "depth": 100}]
  -> tasks[0].result[0].items[] with place_id, rank_absolute (cost $0.002 per call).
- VOLUME_URL with [{"keywords": [...], "location_code": 2356 (India), "language_code": "en"}]
  -> tasks[0].result[] with keyword, search_volume (cost $0.09 per call).
One call of each per scan, never per store.
"""
from __future__ import annotations

import base64
import os
from dataclasses import dataclass, field
from typing import Optional

import httpx

MAPS_URL = "https://api.dataforseo.com/v3/serp/google/maps/live/advanced"
VOLUME_URL = "https://api.dataforseo.com/v3/keywords_data/google_ads/search_volume/live"
INDIA = 2356


@dataclass
class Visibility:
    monthly_searches: Optional[int]
    rank_by_place: dict[str, int] = field(default_factory=dict)
    keyword: str = ""
    volume_keywords: list[str] = field(default_factory=list)


def _auth() -> dict:
    raw = f"{os.environ['DATAFORSEO_LOGIN']}:{os.environ['DATAFORSEO_PASSWORD']}".encode()
    return {"Authorization": "Basic " + base64.b64encode(raw).decode()}


def _ok_result(resp: httpx.Response) -> Optional[list]:
    if resp.status_code != 200:
        return None
    try:
        task = (resp.json().get("tasks") or [{}])[0]
    except ValueError:
        return None
    if task.get("status_code") != 20000:
        return None
    return task.get("result") or []


# Search-volume market codes by country (the volume service's own codes). An unlisted country gets no volume,
# never another country's.
MARKETS = {"IN": 2356, "SG": 2702, "US": 2840, "GB": 2826, "AE": 2784, "AU": 2036, "CA": 2124, "MY": 2458,
           "ID": 2360, "TH": 2764, "PH": 2608, "HK": 2344, "JP": 2392, "DE": 2276, "FR": 2250, "SA": 2682, "NZ": 2554}


async def read_visibility(category: str, area: str, centre: tuple[float, float], country: Optional[str] = "IN") -> Visibility:
    keyword = f"{category} near {area}"
    city = area.split()[-1] if area.split() else area
    volume_keywords = [f"{category} near me", f"{category} {city}".lower()]
    vis = Visibility(monthly_searches=None, keyword=keyword, volume_keywords=volume_keywords)
    lat, lng = centre
    async with httpx.AsyncClient(timeout=90.0) as http:
        try:
            r = await http.post(MAPS_URL, headers=_auth(), json=[{
                "keyword": keyword, "location_coordinate": f"{lat:.4f},{lng:.4f},14z",
                "language_code": "en", "depth": 100}])
            result = _ok_result(r)
            if result:
                for item in result[0].get("items") or []:
                    pid, rank = item.get("place_id"), item.get("rank_absolute")
                    if pid and isinstance(rank, int) and pid not in vis.rank_by_place:
                        vis.rank_by_place[pid] = rank
        except httpx.HTTPError:
            pass
        market = MARKETS.get((country or "").upper())
        try:
            if market is None:
                raise httpx.HTTPError("no search-volume market for this country")
            r = await http.post(VOLUME_URL, headers=_auth(), json=[{
                "keywords": volume_keywords, "location_code": market, "language_code": "en"}])
            result = _ok_result(r)
            if result:
                vols = [it.get("search_volume") for it in result if isinstance(it.get("search_volume"), int)]
                vis.monthly_searches = sum(vols) if vols else None
        except httpx.HTTPError:
            pass
    return vis
