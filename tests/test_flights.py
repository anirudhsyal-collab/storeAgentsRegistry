"""Flights: the trip keeps only known values, settings move the ranking, rules and the pay limit are held in code."""
import asyncio
import pytest

import journey
import journey_flights as jf

READS = {"from": {"name": "Indira Gandhi International Airport", "iata": "DEL", "lat": 28.56, "lon": 77.1},
         "to": {"name": "Singapore Changi Airport", "iata": "SIN", "lat": 1.36, "lon": 103.99},
         "airlines": [{"iata": "SQ", "name": "Singapore Airlines", "overall": "8.9", "safetyScore": "9.7", "punctuality": "9", "value": "7.8"},
                      {"iata": "XX", "name": "Budget Air", "overall": "7.2", "safetyScore": "8.6", "punctuality": "7", "value": "9.5"},
                      {"iata": "LO", "name": "Low Rated", "overall": "5.9", "safetyScore": "8", "punctuality": "6", "value": "6"}]}
TRIP = {"from": {"name": "Delhi", "lat": 28.6, "lon": 77.2}, "to": {"name": "Singapore", "lat": 1.29, "lon": 103.85},
        "day": "Friday", "travellers": 1, "budget_coins": 2000, "breakers": ["non-refundable", "overnight layover"]}


def test_a_trip_keeps_only_known_values():
    t = jf.clean_trip({"from": {"name": "Delhi", "lat": 28.6, "lon": 77.2}, "to": {"name": "Singapore", "lat": 1.29, "lon": 103.85},
                       "day": "Someday", "travellers": 99, "breakers": ["non-refundable", "free champagne"]})
    assert t["day"] == "Friday" and t["travellers"] == 6 and t["breakers"] == ["non-refundable"]
    with pytest.raises(ValueError):
        jf.clean_trip({"from": {"lat": 28.6, "lon": 77.2}, "to": {"lat": 28.61, "lon": 77.21}})   # too close to fly
    with pytest.raises(ValueError):
        jf.clean_trip({"from": {"lat": "x"}, "to": {}})


def test_a_low_rated_airline_is_dropped_and_on_price_reorders_the_rest():
    first = {}
    for price in ("Cheapest", "Best quality"):
        pp = {**journey.clean_passport({"style": {"price": price}}), "name": "A"}
        rows = jf.discover(["SQ", "XX", "LO"], READS, TRIP, pp)
        assert next(r for r in rows if r["id"] == "LO")["passed"] is False
        first[price] = rows[0]["id"]
    assert first["Best quality"] == "SQ"
    assert jf.draw_offer("SQ", TRIP, 4150, READS["airlines"][0]) == jf.draw_offer("SQ", TRIP, 4150, READS["airlines"][0])  # an airline keeps its offer


def test_rules_and_the_pay_limit_are_held_in_code(monkeypatch):
    async def model_picks_the_rule_breaker(*a, **k):
        return {"winner": "Budget Air", "why": "cheapest", "others": []}
    monkeypatch.setattr(jf, "ask_json", model_picks_the_rule_breaker)
    pp = {**journey.clean_passport({}), "name": "A", "limit_coins": 300}
    talks = [{"id": "XX", "name": "Budget Air", "offer": {**jf.draw_offer("XX", TRIP, 4150, READS["airlines"][1]), "refundable": False, "overnight_layover": False}, "fare": 250},
             {"id": "SQ", "name": "Singapore Airlines", "offer": {**jf.draw_offer("SQ", TRIP, 4150, READS["airlines"][0]), "refundable": True, "overnight_layover": False}, "fare": 420}]
    rows = {"XX": {"fit": 80, "ratings": {}}, "SQ": {"fit": 60, "ratings": {}}}
    dec = asyncio.run(jf.settle(pp, TRIP, talks, rows, None))
    assert dec["winner"] == "Singapore Airlines"                     # the model named a rule-breaker it was never offered
    assert any(o["name"] == "Budget Air" and "non-refundable" in o["why_not"] for o in dec["others"])
    assert dec["needs_you"] is True and "USD 420" in dec["ask_you"] and dec["held"]["over_limit"] is True


def test_no_login_keeps_and_returns_no_flight_run():
    from starlette.requests import Request
    import main
    req = Request({"type": "http", "headers": [], "method": "GET", "path": "/"})
    assert main.flight_key(req) is None


def test_a_failed_route_question_falls_back_to_the_best_rated(monkeypatch):
    async def cut_off(*a, **k):
        raise jf.ModelError("reply was not valid JSON (stop: max_tokens)")
    monkeypatch.setattr(jf, "ask_json", cut_off)
    codes, how = asyncio.run(jf.carriers(READS, None))
    assert codes[0] == "SQ" and "best-rated" in how


def test_flights_carry_their_own_pay_limit():
    base = {"from": {"lat": 28.6, "lon": 77.2}, "to": {"lat": 1.29, "lon": 103.85}}
    assert jf.clean_trip(base)["limit_coins"] == 800
    assert jf.clean_trip({**base, "limit_coins": 1500})["limit_coins"] == 1500
    assert jf.clean_trip({**base, "limit_coins": 99999})["limit_coins"] == 5000


def test_singapore_means_changi_not_batam():
    rows = [{"name": "Seletar Airport", "iata": "XSP", "city": "Seletar", "country": "SG"},
            {"name": "Singapore Changi Airport", "iata": "SIN", "city": "Singapore", "country": "SG"},
            {"name": "Hang Nadim International Airport", "iata": "BTH", "city": "Batam", "country": "ID"}]
    assert jf.main_airport(rows, "Singapore")["iata"] == "SIN"
    delhi = [{"name": "Indira Gandhi International Airport", "iata": "DEL", "city": "New Delhi", "country": "IN"},
             {"name": "Hindon Airport", "iata": "HDO", "city": "Ghaziabad", "country": "IN"}]
    assert jf.main_airport(delhi, "Gurugram, India")["iata"] == "DEL"


def test_a_free_test_model_never_writes_to_the_production_database(monkeypatch):
    import store
    monkeypatch.delenv("A2A_DB_PATH", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://example.invalid/db")
    monkeypatch.setenv("DEMO_FAKE_LLM", "1")
    picked = []
    monkeypatch.setattr(store.RegistryStore, "__init__", lambda self, *a, **k: picked.append(a[0] if a else None) or None)
    store.RegistryStore.from_env()
    assert picked == ["a2a_test.db"]
