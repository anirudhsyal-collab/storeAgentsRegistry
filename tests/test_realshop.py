"""Real-agent shopping: requests keep known values; your passport picks in code; real orders stay off."""
import realshop as rs

ROOMS = [{"room": "A", "board": "Room only", "total_price": 90.0, "refundable": True, "rate_key": "a"},
         {"room": "B", "board": "Bed & breakfast", "total_price": 120.0, "refundable": True, "rate_key": "b"},
         {"room": "C", "board": "Bed & breakfast", "total_price": 80.0, "refundable": False, "rate_key": "c"},
         {"room": "D", "board": "Half board", "total_price": 900.0, "refundable": True, "rate_key": "d"}]


def test_requests_keep_only_known_values():
    a = rs.clean_ask("hotels", {"destination": "  Goa  ", "checkin": "1999-01-01", "nights": 99, "adults": 0})
    assert a["destination"] == "Goa" and a["nights"] == 14 and a["adults"] == 1 and a["checkin"] > "2026"
    assert rs.clean_ask("products", {})["query"] == "soat"
    try:
        rs.clean_ask("cars", {})
        assert False
    except ValueError:
        pass


def test_rules_first_then_on_price_picks_the_room():
    ask = {"refundable_only": True, "budget": 400}
    best, _, out = rs.pick_room(ROOMS, ask, "Cheapest")
    assert best["room"] == "A" and {o["room"] for o in out} == {"C", "D"}
    assert rs.pick_room(ROOMS, ask, "Fair price")[0]["room"] == "B"          # cheapest with breakfast
    assert rs.pick_room(ROOMS, ask, "Best quality")[0]["room"] == "B"        # best within budget
    assert rs.pick_room([], ask, "Cheapest")[0] is None


def test_products_need_stock_and_budget():
    items = [{"title": "x", "price": 99000, "delivery_fee": 30000, "availability": "in_stock"},
             {"title": "y", "price": 10000, "delivery_fee": 30000, "availability": "out_of_stock"},
             {"title": "z", "price": 500000, "delivery_fee": 30000, "availability": "in_stock"}]
    best, _, out = rs.pick_product(items, {"budget": 200000}, "Cheapest")
    assert best["title"] == "x" and best["total"] == 129000 and len(out) == 2


def test_real_orders_are_off_unless_the_owner_turns_them_on(monkeypatch):
    monkeypatch.delenv("REAL_ORDERS", raising=False)
    assert rs.real_orders_on() is False


def test_a_real_hotel_is_never_asked_to_book_during_a_search(monkeypatch):
    import asyncio
    sent = []

    async def card(http, a):
        return {"endpoint": "https://iquota.io/a2a", "name": "iQuota", "skills": []}

    async def exchange(http, end, i, payload, as_data=False):
        sent.append(payload["skill"])
        if payload["skill"] == "search_hotels":
            return {"data": {"results": [{"name": "Real Hotel", "demo": False, "options": [ROOMS[1]]}]}, "text": "1", "raw_sent": {}, "raw_got": {}}
        return {"data": {}, "text": "ok", "raw_sent": {}, "raw_got": {}}
    monkeypatch.setattr(rs, "_card", card)
    monkeypatch.setattr(rs.ra, "exchange", exchange)
    import journey
    asyncio.run(rs._hotels(None, rs.clean_ask("hotels", {"destination": "Sevilla"}), journey.clean_passport({})))
    assert "book_hotel" not in sent and "check_rate" in sent


def test_a_shop_matched_by_name_still_counts_when_it_delivers():
    shops = [{"name": "Som tam shop", "deliverable": True, "matchingItems": []}, {"name": "Far", "deliverable": False, "matchingItems": []}]
    best, _, out = rs.pick_dish(shops, {"budget": 100}, "Cheapest")
    assert best["shop"]["name"] == "Som tam shop" and best["price"] is None and len(out) == 1
