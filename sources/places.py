"""Finds real businesses inside a map box, from Google's public listings (Places API, New)."""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from typing import Optional

import httpx

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = ",".join(
    [
        "places.id", "places.displayName", "places.formattedAddress", "places.location",
        "places.rating", "places.userRatingCount", "places.websiteUri", "places.googleMapsUri",
        "places.businessStatus", "places.nationalPhoneNumber", "places.regularOpeningHours",
        "places.photos", "nextPageToken",
    ]
)
PAGE_SIZE = 20


@dataclass
class Place:
    place_id: str
    name: str
    address: str
    lat: Optional[float]
    lng: Optional[float]
    rating: Optional[float]
    review_count: int
    photo_count: int
    website: Optional[str]
    maps_url: Optional[str]
    phone: bool
    hours: bool
    open_status: Optional[str]

    def to_dict(self) -> dict:
        return asdict(self)


def _to_place(p: dict) -> Place:
    loc = p.get("location") or {}
    return Place(
        place_id=p["id"],
        name=(p.get("displayName") or {}).get("text") or "Unnamed",
        address=p.get("formattedAddress") or "",
        lat=loc.get("latitude"),
        lng=loc.get("longitude"),
        rating=p.get("rating"),
        review_count=int(p.get("userRatingCount") or 0),
        photo_count=len(p.get("photos") or []),
        website=p.get("websiteUri"),
        maps_url=p.get("googleMapsUri"),
        phone=bool(p.get("nationalPhoneNumber")),
        hours=bool(p.get("regularOpeningHours")),
        open_status=p.get("businessStatus"),
    )


async def scan_places(
    category: str, box: tuple[float, float, float, float], limit: int = 30
) -> list[Place]:
    """box = (south, west, north, east). Returns up to `limit` places; fewer when the area is sparse."""
    south, west, north, east = box
    body: dict = {
        "textQuery": category,
        "pageSize": PAGE_SIZE,
        "locationRestriction": {
            "rectangle": {
                "low": {"latitude": south, "longitude": west},
                "high": {"latitude": north, "longitude": east},
            }
        },
    }
    headers = {"X-Goog-Api-Key": os.environ["GOOGLE_PLACES_API_KEY"], "X-Goog-FieldMask": FIELD_MASK}
    found: list[Place] = []
    seen: set[str] = set()
    async with httpx.AsyncClient(timeout=20.0) as http:
        while len(found) < limit:
            resp = await http.post(SEARCH_URL, json=body, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            for p in data.get("places") or []:
                if p.get("id") and p["id"] not in seen:
                    seen.add(p["id"])
                    found.append(_to_place(p))
            token = data.get("nextPageToken")
            if not token:
                break
            body = {**body, "pageToken": token}
    return found[:limit]
