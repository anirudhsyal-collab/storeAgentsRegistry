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
