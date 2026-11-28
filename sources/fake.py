"""Test-only stand-ins for the paid sources (DEMO_FAKE_SCAN=1): lets a walk watch a scan at no cost. Never for the demo."""
from __future__ import annotations

import asyncio
import hashlib

from sources.places import Place
from sources.reviews import ReviewStats
from sources.visibility import Visibility
from sources.website import Catalogue

NAMES = ["Mobile Hub", "Galaxy Phones", "Sangeeta Mobiles", "Pixel Point", "PhoneWale", "Gadget Zone", "Smart World",
         "Unicorn Mobiles", "Metro Phones", "Tech Corner", "Ali Mobile Repair", "Phone Bazaar", "Digital Den",
         "Click Mobiles", "Royal Telecom", "Om Sai Mobiles", "CellStar", "The Mobile Store", "Jio Point", "Apna Phone"]


def _h(s: str) -> int:
    return int(hashlib.sha256(s.encode()).hexdigest()[:8], 16)


async def scan_places(category: str, box, limit: int = 30) -> list[Place]:
    await asyncio.sleep(1.2)
    s, w, n, e = box
    out = []
    for i, name in enumerate(NAMES[:limit]):
        h = _h(name)
        out.append(Place(f"fk{i}", name, f"Shop {i + 3}, DLF Phase 2, Gurugram 122002",
                         s + (n - s) * ((h % 97) / 100 + .01), w + (e - w) * ((h // 97 % 97) / 100 + .01),
                         [4.6, 4.2, 3.9, 4.4, 3.6][i % 5], [820, 140, 35, 410, 12][i % 5], [24, 8, 2, 12, 0][i % 5],
                         "https://x.test" if i % 3 else None, f"https://maps.google.com/?cid={h}", True, i % 4 != 0,
                         "OPERATIONAL"))
    return out


async def read_reviews(place: Place, limit: int = 40, meter=None):
    await asyncio.sleep(0.6 + (_h(place.name) % 20) / 10)
    if place.place_id == "fk9":
        raise RuntimeError("reviews service timed out")
    return ReviewStats(40, 2 + _h(place.name) % 60, _h(place.name) % 14, (_h(place.name) % 10) / 10, 4.1)


async def read_visibility(category: str, area: str, centre) -> Visibility:
    await asyncio.sleep(1.0)
    return Visibility(1900, {f"fk{i}": i + 1 for i in range(0, 20, 2)}, keyword=f"{category} near {area}")


async def read_website(place: Place, product: str, meter) -> Catalogue:
    await asyncio.sleep(0.4)
    if not place.website:
        return Catalogue(found=False, reason="no website on the listing")
    return Catalogue(found=True, items=[product], price_for_product=73499 if place.place_id == "fk4" else None, url=place.website)
