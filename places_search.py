"""Place search for the page, asked by our server, never by a person's browser.

The public OpenStreetMap search (Nominatim) forbids search-as-you-type from browsers and blocks heavy users: a demo with
two people typing could lose its search. So the server asks, at most once a second, under its own name, and keeps every
answer. Ranking, typo fixes and the nothing-found fallback are code: the same words always give the same list.
"""
from __future__ import annotations

import asyncio
import hashlib
import time
from typing import Awaitable, Callable, Optional

import httpx

BIG = {"country", "state", "region", "province", "continent"}
CITYLIKE = {"city", "town", "municipality"}
PLACE_KINDS = {"place", "boundary", "highway"}
# how people really type Indian cities; held in code so a slip still finds the place
CITY_WORDS = {"gurgoan": "gurgaon", "gurgao": "gurgaon", "gurugaon": "gurgaon", "gurugram": "gurgaon", "ggn": "gurgaon", "banglore": "bangalore",
              "bengalore": "bangalore", "blr": "bangalore", "bombay": "mumbai", "calcutta": "kolkata", "dilli": "delhi",
              "dehli": "delhi", "hydrabad": "hyderabad", "chenai": "chennai", "puna": "pune"}
KEEP_DAYS = 30
_lock, _last = asyncio.Lock(), 0.0

Fetch = Callable[[str, dict], Awaitable[list]]


def fix_words(typed: str) -> str:
    return " ".join(CITY_WORDS.get(w.lower(), w) for w in " ".join(str(typed or "").split())[:80].split(" "))


def slim(h: dict) -> dict:
    """Only what the page draws: a search answer is outside data, shown as text."""
    a = h.get("address") or {}
    try:
        box = [float(x) for x in (h.get("boundingbox") or [])[:4]]
    except (TypeError, ValueError):
        box = []
    return {"place_id": h.get("place_id"), "name": str(h.get("name") or "")[:80], "display_name": str(h.get("display_name") or "")[:200],
            "lat": h.get("lat"), "lon": h.get("lon"), "addresstype": str(h.get("addresstype") or "")[:30], "boundingbox": box,
            "address": {k: str(a[k])[:60] for k in ("suburb", "neighbourhood", "quarter", "city_district", "city", "town", "village",
                                                    "county", "state", "country", "country_code") if a.get(k)}}


def order(text: str, local: list, world: list, split: list) -> list:
    """A country or city typed by its own name leads; then places near the map (or inside the picked country);
    then the rest of the world, real places before shops that only share the name."""
    same = lambda h: str(h.get("name") or "").lower() == text.lower()
    named = [h for h in world if same(h) and (h.get("addresstype") in BIG or h.get("addresstype") in CITYLIKE)]
    weight = lambda h: float(h.get("importance") or 0) + (0.25 if h.get("class") in PLACE_KINDS else 0)
    rest = sorted(world + split, key=weight, reverse=True)
    seen, out = set(), []
    for h in named + local + rest:
        if h.get("place_id") not in seen:
            seen.add(h.get("place_id"))
            out.append(h)
    return out[:5]


async def find(fetch: Fetch, typed: str, lat: Optional[float] = None, lon: Optional[float] = None, cc: str = "") -> dict:
    """{'hits': up to five places, 'used': the words searched when they differ from what was typed}."""
    q = fix_words(typed)
    if len(q) < 3:
        return {"hits": [], "used": ""}

    async def once(text: str) -> list:
        base = {"format": "json", "addressdetails": 1, "limit": 5, "q": text}
        near = {"countrycodes": cc} if cc else ({"bounded": 1, "viewbox": f"{lon - .45:.3f},{lat + .45:.3f},{lon + .45:.3f},{lat - .45:.3f}"}
                                              if lat is not None and lon is not None else None)
        local = await fetch("search", {**base, **near}) if near else []
        world = await fetch("search", base)
        words = text.split(" ")
        split = await fetch("search", {**base, "q": f"{' '.join(words[:-1])}, {words[-1]}"}) if len(words) > 1 and "," not in text and len(world) < 3 else []
        return order(text, local, world, split)

    hits = await once(q)
    used = q if hits and q.lower() != " ".join(str(typed).split()).lower() else ""
    if not hits:   # nothing found: one word may be a slip; try without the first, then without the last
        words = q.split(" ")
        for less in ([" ".join(words[1:]), " ".join(words[:-1])] if len(words) > 1 else []):
            if len(less) >= 3:
                hits = await once(less)
                if hits:
                    used = less
                    break
    return {"hits": [slim(h) for h in hits], "used": used}


def cache_key(typed: str, lat, lon, cc: str) -> str:
    near = f"{round(lat, 1)},{round(lon, 1)}" if lat is not None and lon is not None else ""
    return "geo:" + hashlib.sha256(f"{fix_words(typed).lower()}|{near}|{cc.lower()}".encode()).hexdigest()[:24]


async def ask_osm(path: str, params: dict) -> list | dict:
    """One polite request: never more than one a second from this server, under its own name."""
    global _last
    async with _lock:
        wait = 1.05 - (time.time() - _last)
        if wait > 0:
            await asyncio.sleep(wait)
        _last = time.time()
        async with httpx.AsyncClient(headers={"User-Agent": "AgentMarket/1.0 (place search; server-side, cached)", "Accept-Language": "en"}) as http:
            r = await http.get("https://nominatim.openstreetmap.org/" + path, params=params, timeout=8.0)
    r.raise_for_status()
    return r.json()
