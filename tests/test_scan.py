import pytest

import scan
from llm import SpendMeter
from sources.places import Place
from sources.reviews import ReviewStats
from sources.visibility import Visibility
from sources.website import Catalogue
from store import RegistryStore


def P(i):
    return Place(f"pid{i}", f"Store {i}", "Addr", 28.49, 77.08, 4.3, 120, 6, None, None, True, True, "OPERATIONAL")


@pytest.fixture
def fakes(monkeypatch, tmp_path):
    async def places(category, box, limit=30):
        return [P(1), P(2), P(3)]

    async def reviews(place, limit=40, meter=None):
        if place.place_id == "pid2":
            raise RuntimeError("reviews service timed out")
        return ReviewStats(10, 5, 4, 0.5, 4.2)

    async def vis(category, area, centre):
        return Visibility(880, {"pid1": 2}, keyword="k")

    async def site(place, product, meter):
        return Catalogue(found=False, reason="no website on the listing")

    async def price(product, meter):
        return {"list_price_inr": 72000, "source_url": "https://x", "as_of": "2026-11-28"}

    monkeypatch.setattr(scan, "scan_places", places)
    monkeypatch.setattr(scan, "read_reviews", reviews)
    monkeypatch.setattr(scan, "read_visibility", vis)
    monkeypatch.setattr(scan, "read_website", site)
    monkeypatch.setattr(scan, "lookup_list_price", price)
    return RegistryStore(str(tmp_path / "t.db"))


async def collect(store, **kw):
    args = dict(category="smartphone store", area="DLF Phase 2 Gurgaon", box=(28.48, 77.07, 28.51, 77.11),
                product="Pixel 9 Pro 256GB", meter=SpendMeter(), store=store)
    args.update(kw)
    return [e async for e in scan.run_scan(**args)]


async def test_scan_one_store_failing_continues(fakes):
    events = await collect(fakes)
    types = [e["type"] for e in events]
    assert types[0] == "step"
    live = {e["merchant"]["place_id"] for e in events if e["type"] == "agent_live"}
    failed = [e for e in events if e["type"] == "store_failed"]
    assert live == {"pid1", "pid3"}
    assert failed[0]["place_id"] == "pid2" and "timed out" in failed[0]["reason"]
    done = events[-1]
    assert done["type"] == "done" and done["live"] == 2 and done["failed"] == 1 and done["found"] == 3
    m = fakes.list_merchants()
    assert len(m) == 2
    assert m[0].price_state == "estimated" and m[0].start_price == 72000
    assert m[0].sim["state"] == "simulated"
    assert fakes.latest_scan()["live"] == 2


async def test_scan_none_found_says_widen(fakes, monkeypatch):
    async def none(category, box, limit=30):
        return []
    monkeypatch.setattr(scan, "scan_places", none)
    events = await collect(fakes)
    assert events[-1]["type"] == "done" and events[-1]["found"] == 0
    assert "widen" in events[-1]["message"].lower()


async def test_closing_a_scan_cancels_its_store_builds(fakes, monkeypatch):
    import asyncio
    started = []

    async def slow_reviews(place, limit=40, meter=None):
        started.append(place.place_id)
        await asyncio.sleep(5)
        return ReviewStats(10, 5, 4, 0.5, 4.2)
    monkeypatch.setattr(scan, "read_reviews", slow_reviews)
    gen = scan.run_scan("smartphone store", "A", (28.48, 77.07, 28.51, 77.11), "Pixel 9 Pro 256GB", SpendMeter(), fakes)
    async for ev in gen:
        if ev["type"] == "step" and ev.get("agent") == "Reputation":
            break
    await asyncio.sleep(0.01)
    assert started                              # store builds are mid-flight
    await gen.aclose()
    await asyncio.sleep(0)
    await asyncio.sleep(0.01)
    left = [t for t in asyncio.all_tasks() if not t.done() and "run_scan.<locals>.build" in t.get_coro().__qualname__]
    assert not left


async def test_list_price_lookup_retries_a_stale_page_and_labels_it(monkeypatch):
    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).date().isoformat()  # the code's clock (UTC); a local date differs near midnight
    asks = []
    replies = iter([{"product": "P", "list_price_inr": 89900, "source_url": "u1", "as_of": "2025-02-01"},
                    {"product": "P", "list_price_inr": 69900, "source_url": "u2", "as_of": today}])

    async def ask(system, prompt, schema, **kw):
        asks.append(prompt)
        return next(replies)
    monkeypatch.setattr(scan, "ask_json", ask)
    res = await scan.lookup_list_price("P", SpendMeter())
    assert len(asks) == 2 and res["list_price_inr"] == 69900 and res["fresh"] is True
    assert today in asks[0]


async def test_list_price_still_stale_after_retry_is_kept_but_marked(monkeypatch):
    async def ask(system, prompt, schema, **kw):
        return {"product": "P", "list_price_inr": 89900, "source_url": "u1", "as_of": "not dated"}
    monkeypatch.setattr(scan, "ask_json", ask)
    res = await scan.lookup_list_price("P", SpendMeter())
    assert res["list_price_inr"] == 89900 and res["fresh"] is False
