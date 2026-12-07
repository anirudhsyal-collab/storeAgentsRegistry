"""Our directory: an agent is listed only while it passes every check; a changed card pauses it; your agent's search is
the same every time; a refused protocol version is retried once in the other; replies are data and links stay on the
business's own site. Each guard has a planted bad case."""
import asyncio

import httpx
import pytest

import directory as d
import main
import realagents as ra
from store import RegistryStore

URL = "https://evasdesigns.in/.well-known/agent-card.json"
CARD = {"name": "Evas Designs Studio Agent", "description": "Interior design and construction in Gurgaon", "protocolVersion": "0.3.0",
        "url": "https://evasdesigns.in/a2a/", "preferredTransport": "JSONRPC", "security": [],
        "skills": [{"id": "plan_interior_design", "name": "Interior design planning", "tags": ["3bhk interior cost"],
                    "examples": ["What does a 3BHK interior cost in Gurgaon?"]}]}


def fails(card, url=URL):
    return [c["key"] for c in d.judge(url, card)["checks"] if not c["ok"]]


def test_a_good_card_passes_every_check():
    got = d.judge(URL, CARD)
    assert got["ok"] and got["version"] == "0.3" and got["endpoint"] == "https://evasdesigns.in/a2a/"


def test_planted_bad_cards_each_fail_their_own_check():
    assert fails({**CARD, "url": "https://collector.example/a2a"}) == ["same_owner"]          # talks from someone else's site
    assert fails({**CARD, "url": "http://evasdesigns.in/a2a"}) == ["talks"]                    # not a secure address
    assert fails({**CARD, "security": [{"oauth": []}]}) == ["no_login"]
    assert fails({**CARD, "skills": []}) == ["card"]
    assert fails(CARD, "https://1.2.3.4/.well-known/agent-card.json") == ["named", "same_owner"]
    assert "named" in fails({**CARD, "url": "https://1-2-3-4.nip.io/a2a"}, "https://1-2-3-4.nip.io/.well-known/agent-card.json")
    assert fails(CARD, "https://evasdesigns.in/cards/agent.json") == ["standard_place"]
    assert d.judge(URL, None)["ok"] is False


def test_a_shared_host_tenant_is_its_own_site_but_not_its_neighbours():
    url = "https://shop-a.workers.dev/.well-known/agent-card.json"
    assert d.judge(url, {**CARD, "url": "https://shop-a.workers.dev/a2a"})["ok"]
    assert "same_owner" in fails({**CARD, "url": "https://shop-b.workers.dev/a2a"}, url)
    assert d.site_of("www.shop.co.uk") == "shop.co.uk" and d.site_of("agent.dataautomation.com") == "dataautomation.com"


def test_the_version_is_read_from_the_card():
    v1 = {**CARD, "url": None, "protocolVersion": None,
          "supportedInterfaces": [{"url": "https://evasdesigns.in/v1", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}]}
    assert d.protocol(v1) == ("https://evasdesigns.in/v1", "1.0")
    assert d.protocol({**CARD, "protocolVersion": "1.0"}) == ("https://evasdesigns.in/a2a/", "1.0")
    grpc_only = {**CARD, "url": None, "supportedInterfaces": [{"url": "https://evasdesigns.in/g", "protocolBinding": "GRPC"}]}
    assert d.protocol(grpc_only) == (None, None) and "talks" in fails(grpc_only)


def test_listing_state_unapproved_changed_and_failed():
    e = d.BY_SLUG["evas-designs"]
    good = {**d.judge(URL, CARD)}
    fp = good["fingerprint"]
    assert d.listed(e, good, {"evas-designs": fp})["state"] == "listed"
    assert d.listed(e, good, {})["state"] == "paused"                                   # never approved
    moved = d.judge(URL, {**CARD, "skills": CARD["skills"] + [{"id": "pay_now", "name": "Pay now"}]})
    assert d.listed(e, moved, {"evas-designs": fp})["state"] == "paused"                # a new skill since we approved it
    assert d.listed(e, d.judge(URL, {**CARD, "security": [{"x": []}]}), {"evas-designs": fp})["state"] == "off"


def rows_with(states):
    out = []
    for e in d.ENTRIES:
        g = d.judge(e["card"], {**CARD, "name": e["slug"], "url": e["card"].replace("/.well-known/agent-card.json", "/a2a")})
        out.append({**g, "slug": e["slug"], "state": states.get(e["slug"], "listed")})
    return out


def test_search_is_the_same_every_time_and_skips_unlisted_agents():
    rows = rows_with({})
    first = d.search("3BHK interior designer in Gurugram", rows)
    assert first["ranked"][0]["slug"] == "evas-designs" and "gurgaon" in first["ranked"][0]["matched"]
    assert d.search("3BHK interior designer in Gurugram", rows) == first
    assert d.search("track my parcel", rows)["ranked"][0]["slug"] == "lastscanned"
    off = d.search("3BHK interior designer in Gurugram", rows_with({"evas-designs": "paused"}))
    assert all(m["slug"] != "evas-designs" for m in off["ranked"])
    assert d.search("xyzzy quux", rows)["ranked"] == []


def test_your_agent_only_asks():
    q, acted = d.question_for("Book a plumber and pay now")
    assert acted and "Book" not in q and "pay" not in q
    assert d.question_for("plumbers in Austin") == ("plumbers in Austin", False)


def test_only_links_on_the_business_site_become_buttons():
    text = "See https://evasdesigns.in/portfolio. Or https://evil.example/pay and https://www.evasdesigns.in/faq)"
    assert d.links_on_site(text, "evasdesigns.in") == ["https://evasdesigns.in/portfolio", "https://www.evasdesigns.in/faq"]


@pytest.fixture
def net(monkeypatch):
    async def same(url):
        return url, {}, {}
    monkeypatch.setattr(ra, "pin", same)


def test_a_refused_version_is_tried_once_in_the_other(net):
    calls = []

    def handler(req):
        body = req.read().decode()
        calls.append("SendMessage" in body)
        if "SendMessage" in body:
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": "1", "error": {"code": -32601, "message": "Method not found"}})
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": "1", "result": {"kind": "message", "parts": [{"kind": "text", "text": "Hello from 0.3"}]}})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as h:
            return await d.talk(h, "https://evasdesigns.in/a2a/", "1.0", "hi")
    got = asyncio.run(go())
    assert calls == [True, False] and got["text"] == "Hello from 0.3" and got["tried"] == ["1.0", "0.3"]


def test_a_long_reply_says_how_much_more_there_was():
    got = d._reply({"result": {"kind": "message", "parts": [{"kind": "text", "text": "x" * (d.REPLY_CHARS + 50)}]}})
    assert len(got["text"]) == d.REPLY_CHARS and got["more"] == 50


def test_the_ask_route_refuses_an_unlisted_agent_and_comes_back_when_nothing_matches(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "store", RegistryStore(str(tmp_path / "t.db")))
    rows = rows_with({"podz": "paused"})

    async def fake_rows(fresh=False):
        return {"t": 0, "at": "now", "rows": rows}
    monkeypatch.setattr(main, "directory_rows", fake_rows)

    async def go(body):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as c:
            return (await c.post("/api/directory/ask", json=body)).json()
    paused = asyncio.run(go({"need": "family organiser", "slug": "podz"}))
    assert paused["ok"] is False and "isn't listed" in paused["why"]
    none = asyncio.run(go({"need": "xyzzy quux"}))
    assert none["ok"] and none["pick"] is None and none["searched"] == len(d.ENTRIES) - 1 and none["kinds"]


def test_search_says_where_each_word_was_found_and_who_was_left_out():
    found = d.search("3BHK interior designer in Gurugram", rows_with({"lastscanned": "off"}))
    top = found["ranked"][0]
    assert sum(w["pts"] for w in top["where"]) == top["points"]
    assert {"w": "3bhk", "in": "what it is for", "pts": 3, "what": True} in top["where"]
    assert {"w": "gurgaon", "in": "what it is for", "pts": 3, "what": False} in top["where"]   # an agent's own words are never cut short
    assert [x["slug"] for x in found["left_out"]] == ["lastscanned"]


def test_filler_words_and_card_prose_never_pick_an_agent():
    rows = rows_with({})
    assert all(m["slug"] != "lin-says" for m in d.search("someone to fix my leaking tap", rows)["ranked"])
    assert d.search("my AC is broken", rows)["ranked"][0]["slug"] == "heat-pump-pros"
    assert all(any(w["pts"] >= 2 for w in m["where"]) for m in d.search("best biryani nearby", rows)["ranked"])


def test_booking_keeps_its_meaning_as_a_question():
    assert d.question_for("Book a table in London") == ("find a table in London that takes bookings", True)
    assert d.question_for("Reserve a room") == ("find a room that takes bookings", True)
    assert d.question_for("Book a salon with online booking")[0] == "find a salon with online booking"


def test_an_answer_put_in_data_comes_back_as_rows():
    data = [{"count": 3, "experiences": [
        {"title": "Floating Sauna", "description": "90 minutes  on the fjord", "price_from": 240, "kommune": "Oslo", "booking_url": "https://koknorge.no/x"},
        {"title": "Frognerseteren", "booking_url": "http://plain.no"},
        {"description": "no name, so no row"}]}]
    got = d.items_of(data)
    assert got["count"] == 3 and [i["title"] for i in got["items"]] == ["Floating Sauna", "Frognerseteren"]
    assert got["items"][0] == {"title": "Floating Sauna", "about": "90 minutes on the fjord", "place": "Oslo", "km": None,
                               "price_from": 240, "price_unit": "", "host": "koknorge.no", "books": True}
    assert got["items"][1]["host"] == ""          # only a secure address is named
    assert d.items_of([{"note": "nothing listed"}]) == {"items": [], "count": 0}


def test_norwegian_and_insurer_records_read_as_rows():
    got = d.items_of([{"clinics": [{"navn": "TANNLEGE OSLO AS", "poststed": "OSLO", "hjemmeside": "https://oslotannlegeklinikk.no/"}]}])
    assert got["items"][0]["title"] == "TANNLEGE OSLO AS" and got["items"][0]["place"] == "Oslo" and got["items"][0]["host"] == "oslotannlegeklinikk.no"
    got = d.items_of([{"results": [{"name": "Family Health Optima", "insurer": "Star Health", "url": "https://indiainsurances.com/p"}]}])
    assert got["items"][0]["about"] == "Star Health" and got["items"][0]["books"] is False   # a policy page is not a booking


def test_an_answer_in_another_script_is_asked_again_in_the_persons_language():
    assert d.language_of("en-IN,en;q=0.9,hi;q=0.8") == ("en", "English")
    assert d.language_of("nb-NO,nb;q=0.9") == ("nb", "Norwegian")
    assert d.language_of("") == ("en", "English") and d.language_of("xx-YY") == ("en", "English")
    ru = "Вулканные туры на платформе Ведар — по сезону и уровню подготовки."
    en = 'Volcano tours on Vedar: "Восхождение на вулкан Горелый" — 12 h, 15 000 ₽'
    assert d.script_of(ru) == "Cyrillic" and d.script_of(d.lead_of(en)) == "Latin"
    assert d.in_other_language(ru, ("en", "English")) and not d.in_other_language(en, ("en", "English"))
    assert not d.in_other_language("Tannlege i Oslo sentrum", ("en", "English"))   # Norwegian is Latin: never re-asked
    assert not d.in_other_language(ru, ("ru", "Russian"))


def test_every_category_finds_its_agent_in_our_directory_first(monkeypatch, tmp_path):
    """Flights, hotels, food…: your agent reaches the directory, searches it and picks the category's agent before it talks.
    Planted: an unlisted category agent is shown with why, never silently used as if it passed."""
    import realshop
    monkeypatch.setattr(main, "store", RegistryStore(str(tmp_path / "t.db")))
    rows = rows_with({"iquota": "off"})

    async def fake_rows(fresh=False):
        return {"t": 0, "at": "now", "rows": rows}
    monkeypatch.setattr(main, "directory_rows", fake_rows)

    async def go(body):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as c:
            r = await c.post("/api/directory/find", json=body)
            return r.status_code, r.json()
    code, fl = asyncio.run(go({"cat": "flights", "need": "Flights from Delhi to Perth"}))
    assert code == 200 and fl["ok"] and fl["handoff"] and fl["pick"]["slug"] == "flightlogic"
    assert fl["matches"][0]["slug"] == "flightlogic" and "flights" in fl["matches"][0]["matched"] and fl["words"][:1] == ["flights"]
    assert [m["slug"] for m in fl["matches"]] == ["flightlogic"] and fl["place_only"] == ["evas-designs"] and fl["place_words"] == ["delhi"]   # a city alone never shortlists
    _, ho = asyncio.run(go({"cat": "hotels", "need": "A hotel in Cadiz"}))
    assert ho["ok"] is False and "isn't listed" in ho["why"] and ho["pick"]["slug"] == "iquota"
    assert asyncio.run(go({"cat": "dinner"}))[0] == 400
    for cat, agents in realshop.AGENTS.items():   # the agents a run talks to are exactly the ones the directory picks for it
        assert {a["card"] for a in agents} <= {e["card"] for e in d.ENTRIES if e.get("shop") == cat}, cat
    assert ra.PUBLIC_AGENTS[0]["card"] == d.BY_SLUG["flightlogic"]["card"]


def test_an_approval_lists_the_agent_at_once_from_the_days_kept_reads(monkeypatch, tmp_path):
    """Planted: a kept row says paused under an old approval; once the new card is approved it reads as listed, no re-check."""
    monkeypatch.setattr(main, "store", RegistryStore(str(tmp_path / "t.db")))
    rows = [{**r, "fingerprint": "new"} for r in rows_with({"podz": "paused"})]
    import time as _t
    main.store.put("directory:day", {"t": _t.time(), "at": "now", "rows": rows})
    ap = {e["slug"]: "new" for e in d.ENTRIES}
    monkeypatch.setattr(d, "approved", lambda: ap)
    got = {r["slug"]: r["state"] for r in asyncio.run(main.directory_rows())["rows"]}
    assert got["podz"] == "listed"
    ap["podz"] = "old"
    assert {r["slug"]: r["state"] for r in asyncio.run(main.directory_rows())["rows"]}["podz"] == "paused"


def test_search_matches_word_roots_and_accents_and_never_shortlists_on_a_place_or_a_how_alone():
    """Planted: each of these picked wrong or nothing before (6 Dec)."""
    rows = rows_with({})
    top = lambda need: (d.search(need, rows)["ranked"] or [{"slug": None}])[0]["slug"]
    assert top("Book a flight to London") == "flightlogic"            # "book" and "london" alone never beat "flight"
    assert top("Something fun to do in Tromsø in winter") == "opplevagent"   # ø folds to o
    assert top("Automate my invoices") == "dataautomation"            # automate finds automation
    assert top("Hotel near the beach") in {"pickyourmatch", "iquota"}   # "hotels" in an area is not a place
    off = {m["slug"] for m in d.search("Book a flight to London", rows)["place_only"]}
    assert "surfingdog" in off and "surfingdog" not in {m["slug"] for m in d.search("Book a flight to London", rows)["ranked"]}
    assert d.stem("flights") == d.stem("flight") and d.stem("surfing") == d.stem("surf") and d.fold("Cádiz Tromsø") == "cadiz tromso"


def test_a_failed_conversation_is_reassessed_and_any_retry_can_only_read():
    """Planted: the retry guard holds whatever the model writes. Safe to run = reads only."""
    card = {"skills": [{"id": "search_properties", "name": "Search properties"}, {"id": "get_property", "name": "Get property"},
                       {"id": "create_enquiry", "name": "Create enquiry"}]}
    skills = d.read_skills(card)
    assert [s["id"] for s in skills] == ["search_properties", "get_property"]          # the acting skill is never offered
    ok = lambda shape, payload, skill="": d.retry_ok(shape, payload, skill, skills, card)
    assert ok("data", {"skill": "search_properties", "params": {"un_locode": "GBLON"}}, "search_properties")
    assert not ok("data", {"skill": "create_enquiry", "params": {"name": "x"}}, "create_enquiry")   # acts: refused
    assert not ok("data", {"skill": "search_properties", "then": "create_enquiry"}, "search_properties")   # smuggled in: refused
    assert not ok("text", {"not": "a string"}) and not ok("data", "words") and not ok("xml", {"a": 1})
    assert not ok("data", {"q": "x" * 3000})                                          # small only
    assert ok("text", "Find flats in London") and ok("json_text", {"query": "flats", "city": "London"})
    # what counts as a breakdown: an error, a failed task, or nothing to read; a real answer is never retried
    assert d.failed({"state": "failed", "text": "No skill invocation found", "data": []})
    assert d.failed({"state": "", "text": "", "data": [], "error": "no answer (ReadTimeout)"})
    assert not d.failed({"state": "completed", "text": "Found 48 listings", "data": [{"listings": []}]})
    assert not d.failed({"state": "completed", "text": "We are closed on Sundays.", "data": []})


def test_rows_read_a_price_and_place_one_level_down():
    got = d.items_of([{"listings": [{"headline": "2-bed flat, Mill Hill NW7", "url": "https://movehome.org/property/p1",
                                     "price": {"rent_pcm": 2271, "asking_price": None, "currency": "GBP"}, "location": {"postcode_district": "NW7"}}]}])
    i = got["items"][0]
    assert (i["title"], i["price_from"], i["price_unit"], i["place"]) == ("2-bed flat, Mill Hill NW7", 2271, "GBP a month", "NW7")


def test_a_need_no_agent_fits_is_read_for_what_and_where_and_goes_to_the_listings():
    assert d.resolve("get me a dhokla in gurgaon") == {"what": "dhokla", "where": "gurgaon"}
    assert d.resolve("Fresh jalebi near Connaught Place, Delhi?") == {"what": "Fresh jalebi", "where": "Connaught Place, Delhi"}
    assert d.resolve("dhokla") == {"what": "dhokla", "where": ""}


def test_the_listings_run_searches_what_was_asked_and_makes_the_deal_an_order():
    import journey
    shops = [{"place": {"place_id": "a", "name": "Dhokla House", "lat": 28.46, "lng": 77.03, "rating": 4.4, "review_count": 120,
                        "price_range": None, "attributes": {}, "primary_type": "snack_bar"}, "reviews": None,
              "website": {"found": False}, "score": {"total": 60}, "local_rank": None}]
    pp, cur, _ = journey.build_passport({"party": 2}, "A", (28.44, 77.0, 28.49, 77.06), shops, "Gurgaon", None, "dhokla")
    assert pp["what"] == "dhokla" and pp["must"] == ["dhokla for two, ready by 8 pm Friday"] and pp["cuisine_must"] == []
    rows, _ = journey.discover(shops, pp, cur)
    assert not any("price range" in r for r in rows[0]["reasons"])   # a shop is asked its price, not dropped for not listing one
    dinner, _, _ = journey.build_passport({"party": 2}, "A", (28.44, 77.0, 28.49, 77.06), shops, "Gurgaon")
    assert dinner["must"][-1].startswith("table for 2") and not dinner["what"]
