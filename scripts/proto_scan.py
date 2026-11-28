"""A real scan for the prototype: real businesses, their reviews, websites and local search, scored.
Writes static/proto/scan.json; never touches the live market. Run: python scripts/proto_scan.py"""
import asyncio, json, sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(".env")
sys.path.insert(0, ".")
from llm import SpendMeter
from scoring import score_agent
from sources.places import scan_places
from sources.reviews import read_reviews
from sources.visibility import read_visibility
from sources.website import read_website

CATEGORY, AREA = "restaurant", "Tanjong Pagar, Singapore"
BOX = (1.2735, 103.8385, 1.2835, 103.8505)          # south, west, north, east
WANT = "vegetarian Indian dinner for two"


async def main():
    meter = SpendMeter()
    places = await scan_places(CATEGORY, BOX, limit=30)
    country = next((p.country for p in places if p.country), None)
    centre = ((BOX[0] + BOX[2]) / 2, (BOX[1] + BOX[3]) / 2)
    vis = await read_visibility(CATEGORY, AREA, centre, country=country)
    sem = asyncio.Semaphore(6)

    async def one(p):
        async with sem:
            rev, cat = await asyncio.gather(read_reviews(p, meter=meter), read_website(p, WANT, meter))
            return {"place": p.to_dict(), "reviews": rev.to_dict() if rev else None, "website": cat.to_dict(),
                    "score": score_agent(p, rev, vis, cat), "local_rank": vis.rank_by_place.get(p.place_id)}
    shops = await asyncio.gather(*(one(p) for p in places))
    out = {"category": CATEGORY, "area": AREA, "box": BOX, "country": country, "want": WANT,
           "monthly_searches": vis.monthly_searches, "keyword": vis.keyword,
           "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "spend_usd": round(meter.dollars, 4),
           "shops": shops}
    Path("static/proto/scan.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(len(shops), "shops ·", country, "· searches", vis.monthly_searches, "· $", round(meter.dollars, 4))

asyncio.run(main())
