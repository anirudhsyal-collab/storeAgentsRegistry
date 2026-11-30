"""Shopping with real agents: Hotels (iQuota), Products (Birinchi Shop), Perfume (10ML and Scento).

Every turn is a real A2A message to a business's own agent. No model is called, so it costs nothing. Your passport
picks, in code. Nothing is bought here: a real booking or order needs your yes and your details, and stays switched
off until the owner turns it on (REAL_ORDERS=1). The hotels test property books for real as a TEST booking.
"""
from __future__ import annotations

import datetime as dt
import os
import time
from typing import Optional

import httpx

import journey
import realagents as ra
from registry import UnsafeUrlError

AGENTS = {
    "hotels": [{"name": "iQuota Hotels", "card": "https://iquota.io/.well-known/agent-card.json", "site": "iquota.io"}],
    "products": [{"name": "Birinchi Shop", "card": "https://birinchishop.uz/.well-known/agent-card.json", "site": "birinchishop.uz"}],
    "perfume": [{"name": "10ML", "card": "https://10ml.com/.well-known/agent-card.json", "site": "10ml.com"},
                {"name": "Scento", "card": "https://www.scento.com/.well-known/agent-card.json", "site": "scento.com"}],
}
CAN_BUY = {"hotels": "Can book: pay at the hotel, no card sent",
           "products": "Can order: cash on delivery, Uzbekistan only",
           "perfume": "Answers only: no checkout through its agent"}
TEST_GUEST = ra.TEST_GUEST


def real_orders_on() -> bool:
    return os.getenv("REAL_ORDERS") == "1"


def _txt(v, n=120) -> str:
    return " ".join(str(v or "").split())[:n]


def _num(v) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def clean_ask(cat: str, body: dict) -> dict:
    """Only known values: a request is stored and shown back."""
    if cat not in AGENTS:
        raise ValueError("Pick one of the shopping categories.")
    if cat in MORE_AGENTS:
        return clean_more(cat, body)
    num = lambda v, lo, hi, d: max(lo, min(hi, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) else d
    if cat == "hotels":
        try:
            day = dt.date.fromisoformat(str(body.get("checkin")))
        except ValueError:
            day = dt.date.today() + dt.timedelta(days=60)
        day = max(day, dt.date.today() + dt.timedelta(days=1))
        nights = num(body.get("nights"), 1, 14, 2)
        return {"destination": _txt(body.get("destination"), 60) or "demo", "checkin": day.isoformat(),
                "checkout": (day + dt.timedelta(days=nights)).isoformat(), "nights": nights,
                "adults": num(body.get("adults"), 1, 6, 2), "budget": num(body.get("budget"), 50, 20000, 400),
                "refundable_only": body.get("refundable_only") is not False}
    if cat == "products":
        return {"query": _txt(body.get("query"), 40) or "soat", "budget": num(body.get("budget"), 10000, 50_000_000, 200000)}
    return {"query": _txt(body.get("query"), 80) or "vanilla and tobacco"}


async def _card(http, a) -> dict:
    card = ra.read_card(await ra._get_json(http, a["card"]) or {})
    if (not card or not card["endpoint"]) and a.get("endpoint"):   # its card was blocked from our host: talk at the address its card listed when we checked it
        return {"name": a["name"], "about": "", "endpoint": a["endpoint"], "skills": a.get("skills", []), "login": False, "from_memory": True}
    if not card or not card["endpoint"]:
        raise RuntimeError(f"{a['name']}'s agent card did not load")
    return card


def _turn(t: dict, ask: str, said: str, **extra) -> dict:
    return {"ask": ask, "said": said, "text": t.get("text", ""), "raw_sent": t.get("raw_sent"), "raw_got": t.get("raw_got"), **extra}


def pick_room(opts: list, ask: dict, price: str) -> tuple[Optional[dict], str, list]:
    """Your passport picks the room, in code: rules first, then On price."""
    if not opts:
        return None, "The hotel's agent had no rooms for this place and these dates. It lists only hotels whose owners joined; its test hotel always answers.", []
    out, keep = [], []
    for o in opts:
        why = []
        if ask["refundable_only"] and not o.get("refundable"):
            why.append("non-refundable, your rule")
        if (_num(o.get("total_price")) or 1e12) > ask["budget"]:
            why.append(f"over your {ask['budget']} budget")
        (out if why else keep).append({**o, "why_not": ", ".join(why)} if why else o)
    if not keep:
        return None, "Every room broke one of your rules, so your agent picked none.", out
    keep.sort(key=lambda o: _num(o.get("total_price")) or 0)
    if price == "Cheapest":
        best, how = keep[0], "On price is Cheapest: the lowest total that breaks none of your rules."
    elif price == "Best quality":
        best, how = keep[-1], "On price is Best quality: the best room within your budget."
    else:
        bb = [o for o in keep if "breakfast" in str(o.get("board", "")).lower() or "board" in str(o.get("board", "")).lower()]
        best, how = (bb or keep)[0], "On price is Fair price: the lowest total that includes breakfast and breaks none of your rules."
    return best, how, out


def pick_product(items: list, ask: dict, price: str) -> tuple[Optional[dict], str, list]:
    if not items:
        return None, "The shop's agent found nothing for that. Its catalogue is in Uzbek and Russian: try soat (watch), atir (perfume) or quloqchin (headphones).", []
    out, keep = [], []
    for it in items:
        total = (_num(it.get("price")) or 0) + (_num(it.get("delivery_fee")) or 0)
        why = []
        if it.get("availability") != "in_stock":
            why.append("not in stock")
        if total > ask["budget"]:
            why.append(f"{total:,.0f} with delivery, over your budget")
        (out if why else keep).append({**it, "total": total, "why_not": ", ".join(why)})
    if not keep:
        return None, "Nothing in stock fits your budget, so your agent picked none.", out
    keep.sort(key=lambda it: it["total"])
    if price == "Cheapest":
        return keep[0], "On price is Cheapest: the lowest total with delivery, in stock.", out
    if price == "Best quality":
        return keep[-1], "On price is Best quality: the dearest one within your budget, in stock.", out
    return keep[len(keep) // 2], "On price is Fair price: the middle of what fits, in stock.", out


async def _hotels(http, ask, pp) -> dict:
    a = AGENTS["hotels"][0]
    card = await _card(http, a)
    end, turns = card["endpoint"], []
    t = await ra.exchange(http, end, 1, {"skill": "search_hotels", "destination": ask["destination"], "checkin": ask["checkin"],
                                         "checkout": ask["checkout"], "adults": ask["adults"]})
    hotels = (t["data"] or {}).get("results") or []
    opts = [{**o, "hotel": h.get("name"), "stars": h.get("stars") if isinstance(h.get("stars"), int) else None, "city": h.get("city"), "demo": bool(h.get("demo"))}
            for h in hotels[:5] for o in (h.get("options") or [])[:6]]
    where = "at your test hotel" if ask["destination"] == "demo" else f"in {ask['destination']}"
    turns.append(_turn(t, f"Rooms {where} for {ask['adults']}, {ask['checkin']} to {ask['checkout']}?",
                       f"{len(hotels)} propert{'y' if len(hotels) == 1 else 'ies'}, {len(opts)} room options." if hotels else (t["text"] or "None available.")))
    best, how, out = pick_room(opts, ask, journey.style_of(pp, "price"))
    res = {"agent": a, "card": card, "turns": turns, "how": how, "ruled_out": [{"name": f"{o.get('room')} · {o.get('board')}", "why": o["why_not"]} for o in out][:8],
           "options": [{k: o.get(k) for k in ("hotel", "room", "board", "total_price", "currency", "refundable", "rooms_left")} for o in opts][:10]}
    if not best:
        return res
    t = await ra.exchange(http, end, 2, {"skill": "check_rate", "rate_key": best["rate_key"]})
    d = t["data"] or {}
    turns.append(_turn(t, f"Is the {best.get('room')} ({best.get('board')}) still there, and on what terms?",
                       f"{t['text'] or 'Answered.'} {best.get('cancellation_policy') or ''}".strip(), price_changed=bool(d.get("price_changed"))))
    if best.get("demo"):   # the refusal is shown on the test hotel only: a real hotel is never asked to book without your yes
        t = await ra.exchange(http, end, 3, {"skill": "book_hotel", "rate_key": best["rate_key"], **TEST_GUEST})
        turns.append(_turn(t, "Book it, before you've said yes.", t["text"] or "No answer.", refused=not (t["data"] or {}).get("booked")))
    res["pick"] = {"name": f"{best.get('hotel')}{' (TEST)' if best.get('demo') and 'TEST' not in str(best.get('hotel')) else ''}",
                   "line": f"{best.get('room')} · {best.get('board')} · {ask['nights']} night{'s' if ask['nights'] > 1 else ''}",
                   "price": _num(best.get("total_price")), "currency": _txt(best.get("currency"), 3),
                   "terms": _txt(best.get("cancellation_policy"), 300) or ("Refundable." if best.get("refundable") else "Non-refundable."),
                   "pay": "Paid at the hotel. No card is sent.", "test": bool(best.get("demo")), "rate_key": best["rate_key"]}
    return res


async def _products(http, ask, pp) -> dict:
    a = AGENTS["products"][0]
    card = await _card(http, a)
    end, turns = card["endpoint"], []
    t = await ra.exchange(http, end, 1, {"skill": "search_products", "arguments": {"query": ask["query"]}}, as_data=True)
    d = t["data"] or {}
    items = [i for i in d.get("items") or [] if isinstance(i, dict)][:10]
    turns.append(_turn(t, f"What do you have for “{ask['query']}”?", f"{d.get('total', len(items))} found, showing {len(items)}. Cash on delivery across Uzbekistan."))
    best, how, out = pick_product(items, ask, journey.style_of(pp, "price"))
    res = {"agent": a, "card": card, "turns": turns, "how": how,
           "ruled_out": [{"name": _txt(o.get("title"), 70), "why": o["why_not"]} for o in out][:8],
           "options": [{"name": _txt(i.get("title"), 70), "total_price": (_num(i.get("price")) or 0) + (_num(i.get("delivery_fee")) or 0),
                        "currency": "UZS", "in_stock": i.get("availability") == "in_stock"} for i in items]}
    if not best:
        return res
    t = await ra.exchange(http, end, 2, {"skill": "get_product", "arguments": {"product_id": best.get("id")}}, as_data=True)
    turns.append(_turn(t, f"Tell me about product {best.get('id')}, and the total to pay.", _txt(t["text"], 400) or "Answered."))
    t = await ra.exchange(http, end, 3, {"skill": "store_info"}, as_data=True)
    turns.append(_turn(t, "How do orders, payment and returns work?", _txt(t["text"], 400) or "Answered."))
    res["pick"] = {"name": _txt(best.get("title"), 90), "line": "In stock · delivered in 1-3 days in Uzbekistan",
                   "price": best["total"], "currency": "UZS", "terms": "Cash to the courier on delivery; a call centre phones to confirm first.",
                   "pay": "Paid in cash on delivery. No card is sent.", "url": best.get("url") if str(best.get("url", "")).startswith("https://birinchishop.uz/") else None,
                   "product_id": best.get("id")}
    return res


async def _perfume(http, ask, pp) -> dict:
    res = {"agent": {"name": "10ML and Scento", "site": "10ml.com, scento.com"}, "turns": [], "shops": [], "how":
           "Two perfume shops' agents were asked the same thing; your agent compares their answers. Neither sells through its agent."}
    for i, a in enumerate(AGENTS["perfume"]):
        try:
            card = await _card(http, a)
            t = await ra.exchange(http, card["endpoint"], i + 1, f"Find a perfume with {ask['query']}")
        except (RuntimeError, UnsafeUrlError, httpx.HTTPError, OSError, ValueError) as exc:
            res["turns"].append({"ask": f"{a['name']}: find a perfume with {ask['query']}", "said": f"It didn't answer ({type(exc).__name__}).", "shop": a["name"]})
            continue
        d = t["data"] or {}
        top = d.get("top") if isinstance(d.get("top"), dict) else None
        matches = [m for m in d.get("matches") or [] if isinstance(m, dict) and m.get("kind", "perfume") == "perfume"][:5]
        first = top or (matches[0] if matches else None)
        said = _txt(t["text"], 420) or "Answered."
        res["turns"].append(_turn(t, f"{a['name']}: find a perfume with {ask['query']}.", said, shop=a["name"]))
        res["shops"].append({"shop": a["name"], "site": a["site"], "card": card["name"], "total": d.get("total"),
                             "top": {"name": _txt(first.get("name"), 60), "house": _txt(first.get("house"), 40),
                                     "url": first.get("url") if str(first.get("url", "")).startswith(f"https://{'www.' if a['site'] == 'scento.com' else ''}{a['site']}/") else None} if first else None})
    tops = [s["top"] for s in res["shops"] if s.get("top")]
    agree = len(tops) == 2 and tops[0]["name"].lower() == tops[1]["name"].lower()
    res["pick"] = {"name": f"{tops[0]['name']} by {tops[0]['house']}" if tops else "No match", "line":
                   "Both shops' agents named it first." if agree else "Each shop's agent named a different first match: both are below.",
                   "terms": "Buy on the shop's own site: neither agent takes an order.", "links": [{"shop": s["shop"], "url": s["top"]["url"]} for s in res["shops"] if s.get("top") and s["top"].get("url")]} if tops else None
    return res


async def shop(http: httpx.AsyncClient, cat: str, ask: dict, pp: dict) -> dict:
    t0 = time.time()
    try:
        res = await {"hotels": _hotels, "products": _products, "perfume": _perfume, **MORE_RUNS}[cat](http, ask, pp)
    except (RuntimeError, UnsafeUrlError, httpx.HTTPError, OSError, ValueError) as exc:
        return {"ok": False, "cat": cat, "ask": ask, "why": str(exc) if isinstance(exc, RuntimeError) else f"the shop's agent didn't answer ({type(exc).__name__})"}
    return {"ok": True, "cat": cat, "ask": ask, "can_buy": CAN_BUY[cat], "real_orders": real_orders_on(),
            "price_setting": journey.style_of(pp, "price"), "ms": round((time.time() - t0) * 1000), **res}


async def book_test(http: httpx.AsyncClient, rate_key: str) -> dict:
    """Your yes, sent: a TEST booking on iQuota's demonstration property only. No stay, no email."""
    card = await _card(http, AGENTS["hotels"][0])
    q = await ra.exchange(http, card["endpoint"], 1, {"skill": "check_rate", "rate_key": rate_key})
    if not (((q["data"] or {}).get("hotel") or {}).get("demo")):
        return {"ok": False, "why": "Real bookings are switched off for now. Only the test hotel books."}
    t = await ra.exchange(http, card["endpoint"], 2, {"skill": "book_hotel", "rate_key": rate_key, **TEST_GUEST, "guest_phone": "+440000000000",
                                                       "traveller_confirmed": True})
    d = t["data"] or {}
    ok = bool(d.get("booked") or d.get("booking_reference") or str(d.get("status", "")).lower() == "confirmed")
    return {"ok": ok, "test": d.get("test") is not False, "text": t["text"], "reference": _txt(d.get("booking_reference") or (d.get("booking") or {}).get("reference"), 30),
            "turn": _turn(t, "You said yes: book it.", t["text"] or "No answer.")}


# ---------- four more real businesses: Food (TripDeDee), Restaurants (Dish Directory), Stays (Visit Keswick), Business services (DataAutomation) ----------
# only where TripDeDee's agent has shops that deliver (checked 30 Nov 2026)
FOOD_AREAS = {"old-town": ("Old Town, Bangkok", 13.7563, 100.5018), "samut-prakan": ("Samut Prakan, near Bangkok", 13.59, 100.56),
              "phrae": ("Phrae, northern Thailand", 18.1446, 100.1403)}
FLOWS = {"shopify-qbo": ("Shopify", "QuickBooks Online", "orders"), "shopify-katana": ("Shopify", "Katana", "orders"),
         "shipstation-qbo": ("ShipStation", "QuickBooks Online", "shipped orders and costs")}
MORE_AGENTS = {
    "food": {"name": "TripDeDee", "card": "https://tripdedee.com/.well-known/agent-card.json", "site": "tripdedee.com"},
    "restaurants": {"name": "Dish Directory", "card": "https://dishdirectory.com/.well-known/agent-card.json", "site": "dishdirectory.com",
                    "endpoint": "https://dishdirectory.com/a2a", "skills": ["find-listings", "describe-directory"]},
    "stays": {"name": "Visit Keswick", "card": "https://visitkeswick.com/.well-known/agent-card.json", "site": "visitkeswick.com", "v1": True},
    "business": {"name": "DataAutomation", "card": "https://dataautomation.com/.well-known/agent-card.json", "site": "dataautomation.com"},
}
MORE_CAN_BUY = {"food": "Can order: needs a TripDeDee sign-in (LINE); cash on delivery",
                "restaurants": "Lists only: no booking or ordering through its agent",
                "stays": "Can book: card payment through its own checkout; we open its review page",
                "business": "Can order: an order form you accept, then a payment link"}
AGENTS.update({k: [v] for k, v in MORE_AGENTS.items()})
CAN_BUY.update(MORE_CAN_BUY)


def _site_url(v, site: str) -> Optional[str]:
    u = v.get("url") if isinstance(v, dict) else v
    return u if isinstance(u, str) and (u.startswith(f"https://{site}/") or u.startswith(f"https://www.{site}/")) else None


def clean_more(cat: str, body: dict) -> dict:
    num = lambda v, lo, hi, d: max(lo, min(hi, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) else d
    if cat == "food":
        return {"dish": _txt(body.get("dish"), 40) or "pad thai", "area": body.get("area") if body.get("area") in FOOD_AREAS else "old-town",
                "budget": num(body.get("budget"), 30, 1000, 100)}
    if cat == "restaurants":
        return {"cuisine": _txt(body.get("cuisine"), 30) or "Thai", "city": _txt(body.get("city"), 40) or "Austin"}
    if cat == "stays":
        try:
            day = dt.date.fromisoformat(str(body.get("checkin")))
        except ValueError:
            day = dt.date.today() + dt.timedelta(days=100)
        day = max(day, dt.date.today() + dt.timedelta(days=1))
        nights = num(body.get("nights"), 1, 14, 2)
        return {"vibe": _txt(body.get("vibe"), 30) or "quiet", "checkin": day.isoformat(), "checkout": (day + dt.timedelta(days=nights)).isoformat(),
                "nights": nights, "adults": num(body.get("adults"), 1, 8, 2), "budget": num(body.get("budget"), 50, 20000, 600)}
    flows = [f for f in (body.get("flows") or []) if f in FLOWS][:3] or ["shopify-qbo"]
    return {"flows": flows, "budget": num(body.get("budget"), 50, 20000, 300)}


def pick_dish(results: list, ask: dict, price: str):
    out, keep = [], []
    for r in results:
        items = [i for i in r.get("matchingItems") or [] if isinstance(i, dict)][:4]
        if not items:   # the shop matched by name: the dish and its price are on its menu
            row = {"shop": r, "item": {"name": _txt(r.get("name"), 60)}, "price": None, "why_not": "" if r.get("deliverable") else "doesn't deliver to that area"}
            (keep if r.get("deliverable") else out).append(row)
        for it in items:
            p = _num(it.get("price"))
            why = []
            if not r.get("deliverable"):
                why.append("doesn't deliver to that area")
            if p is None or p > ask["budget"]:
                why.append(f"฿{p:.0f}, over your ฿{ask['budget']}" if p is not None else "no price")
            row = {"shop": r, "item": it, "price": p, "why_not": ", ".join(why)}
            (out if why else keep).append(row)
    if not keep:
        return None, "Nothing nearby fits your budget and delivers, so your agent picked none.", out
    keep.sort(key=lambda x: (x["price"] is None, x["price"] or 0, _num(x["shop"].get("distanceKm")) or 99))
    if price == "Cheapest":
        return keep[0], "On price is Cheapest: the lowest price that delivers to you.", out
    honest = [x for x in keep if x["shop"].get("honestShop")]
    if price == "Best quality":
        return (honest or keep)[-1], "On price is Best quality: an honest-price shop first, the fullest dish within your budget.", out
    return (honest or keep)[0], "On price is Fair price: a shop TripDeDee checked as no dearer than other delivery apps, cheapest first.", out


def pick_stay(results: list, ask: dict, price: str):
    out, keep = [], []
    for r in results[:20]:
        av = r.get("availability") or {}
        opts = [o for o in av.get("options") or [] if isinstance(o, dict) and o.get("bookable")]
        p = min((_num((o.get("price") or {}).get("amount")) or 1e12 for o in opts), default=None)
        why = []
        if not av.get("available") or not opts:
            why.append("not free on your dates")
        elif p > ask["budget"]:
            why.append(f"£{p:.0f}, over your £{ask['budget']}")
        row = {"r": r, "price": p, "currency": ((opts[0].get("price") or {}).get("currency") if opts else None), "why_not": ", ".join(why)}
        (out if why else keep).append(row)
    if not keep:
        return None, "Nothing free on your dates fits your budget, so your agent picked none.", out
    if price == "Cheapest":
        return min(keep, key=lambda x: x["price"]), "On price is Cheapest: the lowest price for your dates.", out
    if price == "Best quality":
        return max(keep, key=lambda x: x["price"]), "On price is Best quality: the best place within your budget.", out
    return keep[0], "On price is Fair price: the place Visit Keswick ranked best for what you asked, within your budget.", out


async def _food(http, ask, pp) -> dict:
    a = MORE_AGENTS["food"]
    card = await _card(http, a)
    end, turns = card["endpoint"], []
    nm, lat, lon = FOOD_AREAS[ask["area"]]
    t = await ra.exchange(http, end, 1, f"{ask['dish']} near {lat},{lon}")
    d = t["data"] or {}
    results = [r for r in d.get("results") or [] if isinstance(r, dict)][:8]
    turns.append(_turn(t, f"Where can I get {ask['dish']} near {nm}?", _txt(t["text"].split("To order in your AI")[0], 500) or "Nothing found."))
    best, how, out = pick_dish(results, ask, journey.style_of(pp, "price"))
    res = {"agent": {**a}, "card": card, "turns": turns, "how": how,
           "ruled_out": [{"name": f"{_txt(o['item'].get('name'), 40)} · {_txt(o['shop'].get('name'), 40)}", "why": o["why_not"]} for o in out][:8]}
    if not best:
        return res
    s = best["shop"]
    t = await ra.exchange(http, end, 2, f"เมนูร้าน @{_txt(s.get('shop'), 12)}")
    turns.append(_turn(t, f"Show me the menu of {_txt(s.get('name'), 60)}, and whether it delivers to me.", _txt(t["text"].split("To order in your AI")[0], 500) or "Answered."))
    hours = (s.get("todayHours") or {}).get("open") or []
    res["pick"] = {"name": f"{ask['dish'].capitalize()} · {_txt(best['item'].get('name'), 50)}", "line": f"{_txt(s.get('name'), 60)} · {s.get('distanceKm')} km · {'delivers' if s.get('deliverable') else 'no delivery'}"
                   + (f" · open today {', '.join(map(str, hours[:2]))}" if hours else ""), "price": best["price"], "currency": "THB",
                   "terms": ("Honest price: " + _txt(s.get("honestBasis"), 140) + ". " if s.get("honestShop") else "") + "Cash on delivery, by a rider.",
                   "url": _site_url(s.get("orderUrl"), "tripdedee.com")}
    return res


async def _restaurants(http, ask, pp) -> dict:
    a = MORE_AGENTS["restaurants"]
    card = await _card(http, a)
    end, turns = card["endpoint"], []
    t = await ra.exchange(http, end, 1, "What can you tell me about restaurants?")
    turns.append(_turn(t, "What do you cover?", _txt(t["text"], 400) or "Answered."))
    t = await ra.exchange(http, end, 2, f"{ask['cuisine']} restaurants in {ask['city']}")
    d = t["data"] or {}
    ls = [x for x in d.get("listings") or [] if isinstance(x, dict)][:5]
    turns.append(_turn(t, f"{ask['cuisine']} restaurants in {ask['city']}?", _txt(t["text"].split("Data from Dish")[0], 600) or "None found."))
    rows = [{"name": _txt(x.get("name"), 60), "where": ", ".join(_txt(x.get(k), 30) for k in ("city", "region", "country") if x.get(k)),
             "url": _site_url(x.get("url"), "dishdirectory.com")} for x in ls]
    res = {"agent": a, "card": card, "turns": turns, "listings": rows, "total": d.get("total") if isinstance(d.get("total"), int) else None,
           "how": "A directory lists; it doesn't rate or book. Your agent shows what it found and links each one."}
    if rows:
        res["pick"] = {"name": f"{res['total'] or len(rows)} {ask['cuisine']} restaurants in {ask['city']}", "line": "From Dish Directory's published listings.",
                       "terms": "No booking or ordering through its agent: each opens its listing page."}
    return res


async def _stays(http, ask, pp) -> dict:
    a = MORE_AGENTS["stays"]
    card = await _card(http, a)
    end, turns = card["endpoint"], []
    d1, d2 = dt.date.fromisoformat(ask["checkin"]), dt.date.fromisoformat(ask["checkout"])
    when = f"{d1.day} {d1:%B %Y} to {d2.day} {d2:%B %Y}"
    t = await ra.exchange(http, end, 1, f"a {ask['vibe']} place to stay in Keswick for {ask['adults']} adults, {when}", v1=True)
    d = t["data"] or {}
    results = [r for r in d.get("results") or [] if isinstance(r, dict)]
    turns.append(_turn(t, f"A {ask['vibe']} place in Keswick for {ask['adults']}, {when}?", _txt(t["text"].split(" The best")[0], 400) or "Nothing found."))
    best, how, out = pick_stay(results, ask, journey.style_of(pp, "price"))
    res = {"agent": a, "card": card, "turns": turns, "how": how,
           "ruled_out": [{"name": _txt(o["r"].get("name"), 60), "why": o["why_not"]} for o in out][:8]}
    if not best:
        return res
    r = best["r"]
    t = await ra.exchange(http, end, 2, f"{_txt(r.get('name'), 60)} for {ask['adults']} adults, {when}", v1=True)
    one = t["text"].split(" 1. ", 1)[-1].split(" 2. ")[0] if " 1. " in t["text"] else t["text"]
    turns.append(_turn(t, f"Tell me everything about {_txt(r.get('name'), 60)} for those dates.", _txt(one, 500) or "Answered."))
    why = next((_txt(x.get("text"), 120) for x in r.get("reasons") or [] if isinstance(x, dict) and x.get("text")), "")
    res["pick"] = {"name": _txt(r.get("name"), 60), "line": _txt(r.get("shortDescription"), 160), "price": best["price"], "currency": _txt(best["currency"], 3) or "GBP",
                   "terms": (f"Why it fits: {why}. " if why else "") + f"{ask['nights']} night{'s' if ask['nights'] > 1 else ''}, {ask['adults']} adults, live price for your dates.",
                   "url": _site_url(r.get("handoff"), "visitkeswick.com") or _site_url(r.get("pageUrl"), "visitkeswick.com")}
    return res


async def _business(http, ask, pp) -> dict:
    a = MORE_AGENTS["business"]
    card = await _card(http, a)
    end, turns = card["endpoint"], []
    t = await ra.exchange(http, end, 1, {"skill": "list_services"}, as_data=True)
    sv = [s for s in (t["data"] or {}).get("services") or [] if isinstance(s, dict)]
    turns.append(_turn(t, "What do you offer, and what does it cost?", f"{len(sv)} services, each with a price. " + "; ".join(
        f"{_txt(s.get('name'), 40)} ${(s.get('price') or {}).get('amount')} {_txt((s.get('price') or {}).get('unit'), 30)}" for s in sv[:4]) + "…"))
    flows = [{"source": FLOWS[f][0], "destination": FLOWS[f][1], "data": FLOWS[f][2]} for f in ask["flows"]]
    t = await ra.exchange(http, end, 2, {"skill": "get_quote", "service": "integration", "options": {"flows": flows}}, as_data=True)
    q = t["data"] or {}
    turns.append(_turn(t, "Quote me: " + "; ".join(f"{x['source']} to {x['destination']} ({x['data']})" for x in flows) + ".",
                       f"{_txt(q.get('price_note'), 200)} {_txt(q.get('delivery'), 160)}".strip() or _txt(t["text"], 300)))
    monthly = _num(q.get("monthly"))
    over = monthly is not None and monthly > ask["budget"]
    res = {"agent": a, "card": card, "turns": turns, "services": len(sv),
           "how": f"Your agent asked for a quote on exactly your flows. ${monthly:.0f} a month is {'over' if over else 'within'} your ${ask['budget']} budget." if monthly is not None else "No quote came back."}
    if monthly is not None:
        res["pick"] = {"name": "Custom integration", "line": "; ".join(f"{x['source']} → {x['destination']}" for x in flows), "price": monthly, "currency": "USD",
                       "terms": f"Per month, {('setup $' + str(int(_num(q.get('one_time')) or 0))) if _num(q.get('one_time')) else 'no setup fee'}. {_txt(q.get('delivery'), 160)}",
                       "over": over, "url": "https://dataautomation.com/services/integrations/"}
    return res


MORE_RUNS = {"food": _food, "restaurants": _restaurants, "stays": _stays, "business": _business}
