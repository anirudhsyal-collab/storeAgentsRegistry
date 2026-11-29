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


def test_price_for_two_uses_the_middle_of_the_range():
    assert journey.per_two(shop("a", 1, 200)["place"]) == 200      # "INR 1–200" is about 100 a head, not 1
    assert journey.per_two(shop("b", 30, 40)["place"]) == 70
    assert journey.per_two(shop("c")["place"]) is None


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
    assert pp["budget_coins"] == 400 and pp["limit_coins"] == 38
    assert journey.clean_passport("not a dict")["time"] == "8 pm"


def test_a_stopped_run_names_the_reason_without_internal_detail():
    import main
    class ReadTimeout(Exception): pass
    msg = main.journey_failure(ReadTimeout("https://api.example/v1?key=SECRET"))
    assert "took too long" in msg and "SECRET" not in msg and "http" not in msg
    assert "internal error" in main.journey_failure(KeyError("place_id"))


def test_cuisines_the_person_picked_are_held_in_discovery():
    shops = [shop("Sushi Zen", 100, 300, ptype="Sushi Restaurant"), shop("Panini Bar", 100, 300, ptype="Sandwich Shop"),
             shop("Udupi Corner", 100, 300, ptype="Restaurant")]
    pp, cur, _ = journey.build_passport({"loves": {"Food": ["Japanese"]}}, "A", BOX, shops, "X")
    rows, short = journey.discover(shops, pp, cur)
    assert short == ["Sushi Zen", "Udupi Corner"]                   # a match ranks first; a plain "Restaurant" stays in
    assert "not Japanese" in next(r for r in rows if r["id"] == "Panini Bar")["reasons"][0]  # its own type names another
    steak = shop("Ox", 100, 300, ptype="Steak House")
    assert journey.other_cuisine(steak["place"], ["italian"]) == "steak"     # whole words: "steak" is not "tea"
    pp, cur, _ = journey.build_passport({"loves": {"Food": ["South Indian", "Vegetarian"]}}, "A", BOX, shops, "X")
    assert pp["cuisine_must"] == ["south indian"]                  # diets are must-haves of their own, not cuisines
    pp, cur, _ = journey.build_passport({}, "A", BOX, shops, "X")
    assert len(journey.discover(shops, pp, cur)[1]) == 3            # nothing picked, nothing dropped for cuisine


def test_deal_breakers_are_the_persons_own():
    assert journey.clean_passport({})["breakers"] == ["cash only", "full prepayment"]
    assert journey.clean_passport({"breakers": ["cash only", "<x>"]})["breakers"] == ["cash only"]
    assert journey.clean_passport({"breakers": []})["breakers"] == []
    pp, _, _ = journey.build_passport(journey.clean_passport({"breakers": ["full prepayment"]}), "A", BOX, [shop("a", 1, 9)], "X")
    assert pp["breakers"] == ["full prepayment"]


def test_no_place_of_the_cuisine_fits_so_the_agent_widens_and_says_so():
    shops = [shop("Salad Bar", 100, 300, ptype="Restaurant"), shop("Chianti", ptype="Italian Restaurant")]  # Chianti lists no price
    pp, cur, _ = journey.build_passport({"loves": {"Food": ["Italian"]}}, "A", BOX, shops, "X")
    rows, short = journey.discover(shops, pp, cur)
    assert short == ["Salad Bar"] and "Italian" in pp["cuisine_widened"] and "preference" in pp["cuisine"]
    shops2 = shops + [shop("Dhaba", 100, 300, ptype="North Indian Restaurant")]
    pp, cur, _ = journey.build_passport({"loves": {"Food": ["Italian"]}}, "A", BOX, shops2, "X")
    assert set(journey.discover(shops2, pp, cur)[1]) == {"Salad Bar", "Dhaba"}   # widened: other cuisines come back in
    assert journey.as_preference("Italian only", pp) == "Prefers Italian" and journey.as_preference("Within 1 km", pp) == "Within 1 km"
    pp, cur, _ = journey.build_passport({"loves": {"Food": ["Italian"]}}, "A", BOX, [shop("Pasta Co", 100, 300, ptype="Italian Restaurant")] + shops, "X")
    journey.discover([shop("Pasta Co", 100, 300, ptype="Italian Restaurant")] + shops, pp, cur)
    assert "cuisine_widened" not in pp                               # a fitting Italian place: nothing widened


def test_a_name_that_names_another_cuisine_is_dropped_too():
    burgers = shop("Backyard Burgers And Grill", 100, 300, ptype="Fast Food Restaurant")["place"]
    assert journey.other_cuisine(burgers, ["indian"]) == "burger"
    assert journey.other_cuisine(shop("Salad Bar", ptype="Restaurant")["place"], ["indian"]) is None   # "bar" is too common
    assert journey.other_cuisine(shop("Mani's Dum Biryani", ptype="Fast Food Restaurant")["place"], ["indian"]) is None
