"""The passport never says two opposite things, its rules are the person's settings, and a run is named from its box."""
import journey
import main


def test_what_it_is_for_sets_the_price_style():
    pp = journey.clean_passport({"objective": "Best price", "style": {"price": "Best quality", "talk": "Polite, firm"}})
    assert pp["style"]["price"] == "Cheapest"
    assert journey.clean_passport({"objective": "Best quality", "style": {"price": "Cheapest"}})["style"]["price"] == "Best quality"
    assert journey.clean_passport({"objective": "Save my time", "style": {"price": "Fair price"}})["style"]["price"] == "Fair price"
    assert journey.clean_passport({"objective": {"x": 1}})["objective"] == "Save my time"


def test_rules_are_the_settings_never_model_words():
    pp = {"objective": "Best price", "style": {"price": "Cheapest", "talk": "Polite, firm"}, "limit_coins": 150}
    assert journey.code_rules(pp) == ["Best price", "Cheapest", "Polite, firm", "Pays alone up to 150 SI coins"]
    same = {"objective": "Best quality", "style": {"price": "Best quality", "talk": "Never haggles"}, "limit_coins": 40}
    assert journey.code_rules(same) == ["Best quality", "Never haggles", "Pays alone up to 40 SI coins"]


def test_an_area_is_named_from_its_own_address():
    assert main.area_name({"suburb": "Sector 66", "city": "Gurugram", "state": "Haryana", "country": "India"}) == "Sector 66, Gurugram, India"
    assert main.area_name({"city": "Singapore", "country": "Singapore"}) == "Singapore"
    assert main.area_name({}) == ""


def test_a_picked_place_name_stands_only_in_the_same_city_and_country():
    box = "Sector 25A, Gurugram, India"
    assert main.trusted_area("DLF Cyber Hub, Gurugram, India", box) == "DLF Cyber Hub, Gurugram, India"
    assert main.trusted_area("Kloof, South Africa", "Downtown Core, Singapore") == "Downtown Core, Singapore"
    assert main.trusted_area("South Africa", box) == box and main.trusted_area("", "") == "the area you drew"


def test_an_airline_is_nonstop_only_where_it_is_known_to_be_and_flights_hear_nothing_of_dinner():
    import journey_flights as jf
    trip = {"from": {"name": "Delhi"}, "to": {"name": "Singapore"}, "travellers": 2}
    row = {"ratings": {"overall": 8, "valueForMoney": 7}}
    hub = [jf.draw_offer(c, trip, 4150, row, {"nonstop": False, "via": "Dubai"}) for c in ("EK", "KL", "LH", "QR")]
    assert all(not o["nonstop"] and o["via"] == "Dubai" and o["layover_hours"] > 0 for o in hub)
    assert all(not jf.draw_offer(c, trip, 4150, row)["nonstop"] for c in ("EK", "KL"))            # unknown routing is never sold as nonstop
    assert any(jf.draw_offer(c, trip, 4150, row, {"nonstop": True, "via": None})["nonstop"] for c in ("SQ", "AI", "6E", "UK"))
    pp = {"name": "T", "persona": "Founder", "objective": "Best price", "style": {}, "time": "8 pm", "day": "Friday", "party": 2, "loves": {}, "limit_coins": 800}
    assert set(jf.travel_passport(pp)) == {"name", "persona", "objective", "style", "limit_coins"}


def test_the_runs_limit_is_said_in_the_wallets_own_currency():
    rule = lambda cur, rate: journey.code_rules({"limit_coins": 38, "wallet_currency": cur, "wallet_rate": rate})[-1]
    assert rule("INR", 92.99) == "Pays alone up to ₹3,534"
    assert rule("USD", 1.0) == "Pays alone up to USD 38"
    assert rule("SI", 1.0) == "Pays alone up to 38 SI coins"
    assert rule("EUR", None) == "Pays alone up to 38 SI coins"   # no rate: said in coins, never a made-up figure
    assert journey.indian(100000) == "1,00,000" and journey.indian(46495) == "46,495"
    pp, cur, _ = journey.build_passport({"wallet_currency": "INR", "limit_coins": 38}, "Asha", (28.4, 77.0, 28.5, 77.1), [], "Gurugram",
                                        {"INR": 92.99, "USD": 1.0})
    assert pp["wallet_rate"] == 92.99 and pp["wallet_currency"] == "INR"
