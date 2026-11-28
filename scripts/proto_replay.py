"""Rebuilds the saved run that /proto replays (static/proto/scan.json and talk.json) from one live journey.
Same pipeline as a live run (journey.py). Costs about $0.10. Run: python scripts/proto_replay.py"""
import asyncio, json, sys
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(".env")
sys.path.insert(0, ".")
import journey
from llm import SpendMeter

BOX = (1.2735, 103.8385, 1.2835, 103.8505)          # Tanjong Pagar, Singapore: south, west, north, east
PASSPORT = {"persona": "Founder & CEO", "objective": "Save my time", "contact": "WhatsApp",
            "loves": {"Food": ["Indian", "South Indian", "Vegetarian"], "Movies": ["Thrillers", "Sci-fi"],
                      "Gadgets": ["Apple", "Audio"], "Travel": ["City breaks"]},
            "style": {"price": "Fair price", "pace": "Decides fast", "talk": "Polite, firm", "new": "Likes new places"},
            "budget_coins": 68, "limit_coins": 38, "day": "Friday", "time": "8 pm"}


async def main():
    meter = SpendMeter()
    async for ev in journey.run(BOX, "Tanjong Pagar, Singapore", PASSPORT, "Anirudh", meter):
        if ev["type"] == "error":
            raise SystemExit(ev["message"])
        if ev["type"] == "result":
            Path("static/proto/scan.json").write_text(json.dumps(ev["scan"], ensure_ascii=False, indent=1))
            Path("static/proto/talk.json").write_text(json.dumps({**ev["talk"], "live": False}, ensure_ascii=False, indent=1))
            print("winner", ev["talk"]["decision"]["winner"], "· $", round(meter.dollars, 4))

asyncio.run(main())
