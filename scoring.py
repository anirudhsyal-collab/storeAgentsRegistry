"""The agent score: how good a business's agent can be, from its public data. One function per figure."""
from __future__ import annotations

import hashlib
import random
from typing import Optional

from sources.places import Place
from sources.reviews import ReviewStats
from sources.visibility import Visibility
from sources.website import Catalogue

WEIGHTS = {"profile": 30, "trust": 30, "visibility": 20, "catalogue": 20}
NAMES = {"profile": "profile", "trust": "trust", "visibility": "visibility", "catalogue": "catalogue"}


def metric(value, state, source, *, unit="score", proxy=None, detail=None) -> dict:
    m = {"value": value, "unit": unit, "state": state, "source": source}
    if proxy:
        m["proxy"] = proxy
    if detail:
        m["detail"] = detail
    return m


def profile_part(p: Place) -> dict:
    s = 0
    r = p.rating or 0
    s += 30 if r >= 4.5 else 22 if r >= 4.0 else 12 if r >= 3.5 else 5 if r > 0 else 0
    n = p.review_count
    s += 25 if n >= 500 else 18 if n >= 100 else 10 if n >= 20 else 4 if n > 0 else 0
    ph = p.photo_count
    s += 15 if ph >= 10 else 8 if ph >= 3 else 4 if ph > 0 else 0
    s += 10 if p.hours else 0
    s += 10 if p.phone else 0
    s += 5 if p.website else 0
    s += 5 if p.open_status == "OPERATIONAL" else 0
    detail = f"{r:.1f}★ · {n} reviews · {ph} photos · hours {'yes' if p.hours else 'no'} · phone {'yes' if p.phone else 'no'}"
    return metric(min(100, s), "measured", "Google listing", detail=detail)


def trust_part(rv: Optional[ReviewStats]) -> dict:
    if rv is None:
        return metric(None, "not_scanned", "Google reviews", detail="reviews could not be read")
    if rv.count_read == 0:
        return metric(0, "measured", "Google reviews", detail="no reviews yet")
    s = 0
    d = rv.newest_days
    s += 30 if d is not None and d <= 30 else 20 if d is not None and d <= 90 else 10 if d is not None and d <= 365 else 0
    s += 25 if rv.last_90d >= 10 else 15 if rv.last_90d >= 3 else 8 if rv.last_90d >= 1 else 0
    s += round(25 * (rv.owner_reply_rate or 0))
    if rv.avg_rating_read is not None:
        s += max(0, min(20, round((rv.avg_rating_read - 3) / 2 * 20)))
    detail = (f"{rv.count_read} newest read · {rv.last_90d} in 90 days · "
              f"owner replies {round((rv.owner_reply_rate or 0) * 100)}%")
    if rv.themes:
        detail += " · " + "; ".join(rv.themes)
    return metric(min(100, s), "measured", "Google reviews", detail=detail)


def visibility_part(place_id: str, vis: Optional[Visibility]) -> dict:
    proxy = "local search rank × monthly searches (listing traffic is visible only to the owner)"
    if vis is None or (not vis.rank_by_place and vis.monthly_searches is None):
        return metric(None, "not_scanned", "Google map search", proxy=proxy, detail="search visibility could not be read")
    rank = vis.rank_by_place.get(place_id)
    s = 0 if rank is None else 100 if rank <= 3 else 75 if rank <= 10 else 50 if rank <= 20 else 25 if rank <= 50 else 10
    where = f"#{rank} for '{vis.keyword}'" if rank else f"not in the top 100 for '{vis.keyword}'"
    searches = f" · {vis.monthly_searches:,} searches a month" if vis.monthly_searches else ""
    return metric(s, "estimated", "Google map search", proxy=proxy, detail=where + searches)


def catalogue_part(c: Catalogue) -> dict:
    if not c.found:
        if c.reason == "no website on the listing":
            return metric(0, "measured", "store website", detail=c.reason)
        return metric(None, "not_scanned", "store website", detail=c.reason)
    s = (40 if c.items else 0) + (40 if c.price_for_product else 0) + (20 if c.offers else 0)
    bits = [f"{len(c.items)} products named" if c.items else "no products named",
            f"price ₹{c.price_for_product:,}" if c.price_for_product else "no price published"]
    if c.offers:
        bits.append(f"{len(c.offers)} offers")
    return metric(s, "measured", "store website", detail=" · ".join(bits))


def score_agent(place: Place, reviews: Optional[ReviewStats], vis: Optional[Visibility], catalogue: Catalogue) -> dict:
    parts = {
        "profile": profile_part(place),
        "trust": trust_part(reviews),
        "visibility": visibility_part(place.place_id, vis),
        "catalogue": catalogue_part(catalogue),
    }
    known = [k for k, m in parts.items() if m["value"] is not None]
    weight = sum(WEIGHTS[k] for k in known)
    total = round(sum(parts[k]["value"] * WEIGHTS[k] for k in known) / weight) if weight else None
    missing = 4 - len(known)
    basis = "all four parts" if missing == 0 else (
        f"{' + '.join(known)} only ({missing} part{'s' if missing > 1 else ''} not read)")
    return {"total": total, "parts": parts, "total_basis": basis}


def simulate_seller(place_id: str, start_price: int, total_score: Optional[int]) -> dict:
    """Stock and negotiating room no public source has. Deterministic per store; labelled simulated."""
    h = int(hashlib.sha256(place_id.encode()).hexdigest()[:8], 16)
    score = total_score or 0
    room_pct = max(1, min(5, 1 + round(4 * score / 100)))
    return {
        "stock_units": h % 9,
        "room_pct": room_pct,
        "floor_price": round(start_price * (1 - room_pct / 100)),
        "terms": simulate_terms(place_id, total_score),
        "state": "simulated",
        "source": "simulated from the store's public data (no public source has live stock or a floor price)",
    }


def draw_for_run(place_id: str, start_price: int, total_score: Optional[int], run_key: str) -> dict:
    """The shelf for one run: stock, lowest price and terms, which no public source has. Drawn fresh for each run
    (seeded by the run, so a run and its replay see the same shelf) and labelled simulated.
    Agent-ready shops (score 70+) always give a GST invoice and official warranty."""
    rnd = random.Random(int(hashlib.sha256(f"{place_id}|{run_key}".encode()).hexdigest()[:12], 16))
    score = total_score or 0
    strong = score >= 70
    room_pct = max(1, min(6, 1 + round(4 * score / 100) + rnd.choice((-1, 0, 0, 1))))
    stock = 0 if rnd.random() < (0.1 if strong else 0.2) else rnd.randint(1, 8)
    return {
        "stock_units": stock,
        "room_pct": room_pct,
        "floor_price": round(start_price * (1 - room_pct / 100)),
        "terms": {"sealed_box": True, "gst_invoice": strong or rnd.random() < 0.75,
                  "official_warranty": strong or rnd.random() < 0.8, "mandatory_addons": rnd.random() < 0.12, "state": "simulated"},
        "state": "simulated",
        "source": "simulated fresh for each run (no public source has live stock, a floor price or sales terms)",
    }


def simulate_terms(place_id: str, total_score: Optional[int] = 0) -> dict:
    """The shop's sales terms. No public source has them; simulated per store and labelled so.
    Strong, well-run listings (score 70+) always give a GST invoice and official warranty."""
    h = int(hashlib.sha256(("terms" + place_id).encode()).hexdigest()[:8], 16)
    strong = (total_score or 0) >= 70
    return {"sealed_box": True, "gst_invoice": strong or h % 4 != 0, "official_warranty": strong or h % 5 != 0,
            "mandatory_addons": h % 7 == 0, "state": "simulated"}
