"""Place search is asked by the server: typos fixed, real places before shops, near the map first, a fallback when nothing is found."""
import asyncio

import places_search as ps


def hit(i, name, kind="suburb", cls="place", imp=0.3, cc="in"):
    return {"place_id": i, "name": name, "display_name": name, "lat": "1", "lon": "2", "addresstype": kind, "class": cls, "importance": imp,
            "boundingbox": ["1", "2", "3", "4"], "address": {"country_code": cc, "city": "X"}}


def run(table, typed, **kw):
    asked = []

    async def fetch(path, params):
        asked.append(params)
        key = params["q"] + ("|near" if params.get("viewbox") or params.get("countrycodes") else "")
        return table.get(key, [])
    return asyncio.run(ps.find(fetch, typed, **kw)), asked


def test_a_misspelt_city_is_fixed_before_searching():
    out, asked = run({"gurgaon sector 54": [hit(1, "Sector 54")]}, "gurgoan sector 54")
    assert out["hits"][0]["name"] == "Sector 54" and out["used"] == "gurgaon sector 54" and asked[0]["q"] == "gurgaon sector 54"


def test_a_real_place_beats_a_shop_that_shares_the_name():
    table = {"soho london": [hit(1, "Soho London", "shop", "shop", 0.1, "au")], "soho, london": [hit(2, "Soho", "suburb", "place", 0.5, "gb")]}
    out, _ = run(table, "soho london")
    assert [h["place_id"] for h in out["hits"]] == [2, 1]


def test_near_the_map_comes_first_and_a_country_named_exactly_leads():
    table = {"golf course road|near": [hit(1, "Golf Course Road")], "golf course road": [hit(2, "Golf Course Road", "road", "highway", 0.9, "us")]}
    out, asked = run(table, "golf course road", lat=28.4, lon=77.0)
    assert [h["place_id"] for h in out["hits"]] == [1, 2] and asked[0].get("bounded") == 1
    table = {"Singapore|near": [hit(3, "Singapore Crescent", "road")], "Singapore": [hit(4, "Singapore", "country", "boundary", 0.9, "sg")]}
    out, _ = run(table, "Singapore", lat=-26.1, lon=28.0)
    assert out["hits"][0]["place_id"] == 4
    _, asked = run({}, "sandton", cc="za")
    assert asked[0]["countrycodes"] == "za"


def test_nothing_found_tries_again_without_the_odd_word_and_says_so():
    out, _ = run({"sector 54": [hit(1, "Sector 54")]}, "xyzzy sector 54")
    assert out["hits"][0]["place_id"] == 1 and out["used"] == "sector 54"
    out, _ = run({}, "zzqqxx")
    assert out == {"hits": [], "used": ""}


def test_answers_carry_only_what_the_page_draws_and_the_cache_key_is_stable():
    s = ps.slim({**hit(1, "A"), "licence": "x", "extratags": {"a": 1}, "address": {"country_code": "in", "suburb": "S", "postcode": "1"}})
    assert set(s) == {"place_id", "name", "display_name", "lat", "lon", "addresstype", "boundingbox", "address"} and s["address"] == {"suburb": "S", "country_code": "in"}
    assert ps.cache_key("Gurgoan  Sector 54", 28.44, 77.04, "") == ps.cache_key("gurgaon sector 54", 28.41, 77.02, "")
    assert ps.cache_key("a b c", None, None, "za") != ps.cache_key("a b c", None, None, "")


def test_the_city_people_call_gurugram_is_osm_gurgaon():
    import places_search
    assert places_search.fix_words("Gurugram") == "gurgaon"   # OSM's only "Gurugram" is a village in Uttarakhand; the city is Gurgaon
