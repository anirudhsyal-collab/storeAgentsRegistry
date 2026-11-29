"""The live journey's rules that code holds, not the model."""
import journey

BOX = (12.97, 77.635, 12.98, 77.645)


def shop(pid, low=None, high=None, cur="INR", veg=None, rating=4.4, score=60, ptype="Indian Restaurant"):
    pr = {"currency": cur, "low": low, "high": high} if (low or high) else None
    return {"place": {"place_id": pid, "name": pid, "lat": 12.975, "lng": 77.64, "rating": rating, "review_count": 100,
                      "country": "IN", "price_range": pr, "primary_type": ptype, "attributes": {"serves_vegetarian": veg}},
            "reviews": {"themes": []}, "website": {"found": True}, "score": {"total": score}, "local_rank": 5}


def test_the_person_is_named_never_given_a_pronoun():
    out = journey.no_pronoun("You buy for Anirudh within his limits; he decides fast and she likes it", "Anirudh")
    assert " his " not in out and " he " not in out and " she " not in out and "Anirudh's limits" in out


def test_price_for_the_party_uses_the_middle_of_the_range():
    assert journey.per_party(shop("a", 1, 200)["place"]) == 200    # "INR 1–200" is about 100 a head, not 1
    assert journey.per_party(shop("b", 30, 40)["place"]) == 70
    assert journey.per_party(shop("b", 30, 40)["place"], 6) == 210
    assert journey.per_party(shop("c")["place"]) is None


def test_party_size_runs_through_the_passport_and_discovery():
    shops = [shop("Big Table", 100, 300)]
    pp, cur, _ = journey.build_passport({"party": 6, "budget_coins": 400}, "A", BOX, shops, "X")
    assert pp["party"] == 6 and pp["want"].startswith("Dinner for six") and "table for 6 at 8 pm Friday" in pp["must"]
    rows, _ = journey.discover(shops, pp, cur)
    assert rows[0]["signals"]["price_for_party"] == 1200               # 200 a head x 6
    assert journey.clean_passport({"party": 99})["party"] == 8 and journey.clean_passport({})["party"] == 2
    assert journey.party_words(1) == "for one" and journey.party_words(4) == "for four"


def test_passport_money_follows_the_place_scanned():
    pp, cur, rate = journey.build_passport({"budget_coins": 30, "limit_coins": 20, "loves": {"Food": ["Italian"]}},
                                           "Anirudh", BOX, [shop("a", 100, 300)], "Indiranagar")
    assert cur == "INR" and pp["budget"] == 30 * 84 and pp["auto_approve"] == 20 * 84
    assert not any("vegetarian" in m for m in pp["must"])         # no diet chosen, no diet must-have


def test_vegetarian_is_checked_only_when_the_passport_asks():
    shops = [shop("unstated", 100, 300, veg=None)]
    for food, dropped in ((["Vegetarian"], True), (["Indian"], False)):
        pp, cur, _ = journey.build_passport({"loves": {"Food": food}}, "A", BOX, shops, "X")
        rows, _ = journey.discover(shops, pp, cur)
        assert (not rows[0]["passed"]) == dropped


def test_a_passport_keeps_only_known_values():
    pp = journey.clean_passport({"time": "<img src=x onerror=alert(1)>", "day": "Friday", "persona": "<b>x</b>",
                                 "loves": {"Food": ["Indian", "<script>"], "Evil": ["x"]}, "style": {"price": "Cheapest", "talk": 5},
                                 "budget_coins": 1e9, "limit_coins": "40"})
    assert pp["time"] == "8 pm" and pp["day"] == "Friday" and pp["persona"] == "Founder & CEO"
    assert pp["loves"] == {"Food": ["Indian"]} and pp["style"]["price"] == "Cheapest" and pp["style"]["talk"] in journey.STYLE_OK["talk"]
    assert pp["budget_coins"] == 1200 and pp["limit_coins"] == 38
    assert journey.clean_passport("not a dict")["time"] == "8 pm"


def test_a_stopped_run_names_the_reason_without_internal_detail():
    import main
    class ReadTimeout(Exception): pass
    msg = main.journey_failure(ReadTimeout("https://api.example/v1?key=SECRET"))
    assert "took too long" in msg and "SECRET" not in msg and "http" not in msg
    assert "internal error" in main.journey_failure(KeyError("place_id"))


def test_a_cuisine_the_public_data_does_not_state_loses_the_diner():
    shops = [shop("Sushi Zen", 100, 300, ptype="Sushi Restaurant"), shop("Panini Bar", 100, 300, ptype="Sandwich Shop"),
             shop("Corner Kitchen", 100, 300, ptype="Restaurant")]
    pp, cur, _ = journey.build_passport({"loves": {"Food": ["Japanese"]}}, "A", BOX, shops, "X")
    rows, short = journey.discover(shops, pp, cur)
    why = {r["id"]: r["reasons"] for r in rows}
    assert short == ["Sushi Zen"]
    assert "not Japanese" in why["Panini Bar"][0]                       # states another cuisine: a fair loss
    assert "doesn't say it serves Japanese" in why["Corner Kitchen"][0]  # states none: lost on a missing fact
    shops[2]["reviews"] = {"themes": ["Fresh sushi and ramen"]}
    assert "Corner Kitchen" in journey.discover(shops, pp, cur)[1]       # its reviews say it: the agent confirms it
    pp, cur, _ = journey.build_passport({"loves": {"Food": ["South Indian", "Vegetarian"]}}, "A", BOX, shops, "X")
    assert pp["cuisine_must"] == ["south indian"]
    pp, cur, _ = journey.build_passport({}, "A", BOX, shops, "X")
    assert len(journey.discover(shops, pp, cur)[1]) == 3


def test_deal_breakers_are_the_persons_own():
    assert journey.clean_passport({})["breakers"] == ["cash only", "full prepayment"]
    assert journey.clean_passport({"breakers": ["cash only", "<x>"]})["breakers"] == ["cash only"]
    assert journey.clean_passport({"breakers": []})["breakers"] == []
    pp, _, _ = journey.build_passport(journey.clean_passport({"breakers": ["full prepayment"]}), "A", BOX, [shop("a", 1, 9)], "X")
    assert pp["breakers"] == ["full prepayment"]


def test_a_name_that_names_another_cuisine_is_dropped_too():
    burgers = shop("Backyard Burgers And Grill", 100, 300, ptype="Fast Food Restaurant")["place"]
    assert journey.other_cuisine(burgers, ["indian"]) == "burger"
    assert journey.other_cuisine(shop("Salad Bar", ptype="Restaurant")["place"], ["indian"]) is None   # "bar" is too common
    assert journey.other_cuisine(shop("Mani's Dum Biryani", ptype="Fast Food Restaurant")["place"], ["indian"]) is None
