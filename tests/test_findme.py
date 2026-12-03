"""Can a shopper's agent find this business: the reads are judged in code, and a wrong listing is never shown as theirs."""
import findme as f


def test_a_website_is_read_as_a_site_and_a_need_is_not():
    assert f.site_from("evasdesigns.in") == "evasdesigns.in"
    assert f.site_from("https://www.evasdesigns.in/a2a/") == "evasdesigns.in"
    assert f.site_from("A 3BHK interior in Gurgaon") is None
    assert f.site_from("track my parcel") is None and f.site_from("localhost") is None


def test_a_bot_challenge_is_not_a_welcome():
    assert f.verdict_of({"status": 200, "body": b"<html>real shop page" + b"x" * 30000}) == "let in"
    assert f.verdict_of({"status": 200, "body": b"<title>Just a moment...</title>"}) == "challenged"
    assert f.verdict_of({"status": 403, "body": b""}) == "turned away"
    assert f.verdict_of({"status": 429, "body": b""}) == "slowed down"
    assert f.verdict_of({"status": None, "body": b""}) == "no answer"


def test_robots_rules_name_who_is_shut_out():
    rules = f.robots_rules("User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nAllow: /\n", "https://x.in")
    assert {"who": "GPTBot", "allowed": False} in rules and {"who": "everyone else (*)", "allowed": True} in rules
    assert not any(r["who"] == "ClaudeBot" for r in rules)   # only names the file mentions


def test_a_listing_counts_only_when_it_is_theirs():
    assert f.is_theirs({"name": "Evas Designs", "website": "https://www.evasdesigns.in/"}, "evasdesigns.in") == "yours"
    assert f.is_theirs({"name": "Haldiram snacks private ltd", "website": ""}, "haldirams.com") == "likely"
    assert f.is_theirs({"name": "Rezo.AI", "website": "https://www.rezo.ai/"}, "iquota.io") == ""


def test_schema_facts_are_read_from_the_page():
    html = b'<title>Evas &amp; Co</title><script type="application/ld+json">{"@graph":[{"@type":"LocalBusiness"},{"@type":["Product","Thing"]}]}</script>'
    assert f.facts_on_page(html) == {"title": "Evas & Co", "types": ["LocalBusiness", "Product"]}


def web(verdicts, rules=(), types=("LocalBusiness",)):
    kinds = ["shopper agent"] * 4 + ["AI index", "claimed search crawler"]
    return {"visits": [{"who": f"v{i}", "kind": k, "verdict": v} for i, (k, v) in enumerate(zip(kinds, verdicts))],
            "robots": {"rules": list(rules)}, "facts": {"types": list(types)}, "host": "Hostinger"}


def test_doors_judge_each_way_in():
    listing = {"state": "found", "name": "Evas Designs", "address": "Gurugram", "website": "https://evasdesigns.in", "match": "yours"}
    agent = {"state": "found", "ok": True, "name": "Evas", "version": "0.3", "skills": [1], "checks": []}
    reg = {"sites": {"evasdesigns.in": {"added": "2026-12-01"}}}
    d = {x["door"]: x for x in f.doors(listing, web(["let in"] * 5 + ["turned away"]), agent, reg, "evasdesigns.in")}
    assert [d[k]["state"] for k in ("listing", "website", "agent")] == ["open", "open", "open"]   # a fake Googlebot refused is the host doing its job
    d = {x["door"]: x for x in f.doors({"state": "unsure", "closest": {"name": "Rezo.AI", "website": "https://www.rezo.ai/"}},
                                       web(["turned away"] * 4 + ["let in", "let in"]), {"state": "missing", "card": "https://x.in/.well-known/agent-card.json"}, reg, "x.in")}
    assert d["listing"]["state"] == "closed" and "Rezo.AI" in d["listing"]["said"]
    assert d["website"]["state"] == "closed" and "ChatGPT-User" in d["website"]["fix"]
    assert d["agent"]["state"] == "closed"
    d = {x["door"]: x for x in f.doors(listing, web(["let in"] * 6, rules=[{"who": "GPTBot", "allowed": False}], types=()), {**agent}, {"sites": {}}, "evasdesigns.in")}
    assert d["website"]["state"] == "partly" and "GPTBot" in d["website"]["fix"] and "schema.org" in d["website"]["fix"]
    assert d["agent"]["state"] == "partly" and "a2aregistry.org" in d["agent"]["fix"]


def test_routes_need_a_login_a_website_and_a_checked_agent(monkeypatch, tmp_path):
    import asyncio
    import httpx
    import main
    from store import RegistryStore
    monkeypatch.setattr(main, "store", RegistryStore(str(tmp_path / "t.db")))

    async def go(path, body):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as c:
            return (await c.post(path, json=body)).status_code
    assert asyncio.run(go("/api/findme", {"site": "evasdesigns.in"})) == 401
    monkeypatch.setattr(main, "session_name", lambda r: "Tester")
    assert asyncio.run(go("/api/findme", {"site": "A 3BHK interior"})) == 400
    assert asyncio.run(go("/api/findme/ask", {"site": "evasdesigns.in"})) == 409   # never read, so never asked
    main.store.put(main.findme_key("x.in", None), {"t": 9e12, "v": {"agent": {"ok": False, "endpoint": "https://x.in/a2a"}}})
    assert asyncio.run(go("/api/findme/ask", {"site": "x.in"})) == 409            # failed a check: never asked


def test_the_daily_cap_holds_when_requests_arrive_together(monkeypatch, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    import main
    from store import RegistryStore
    monkeypatch.setattr(main, "store", RegistryStore(str(tmp_path / "t.db")))
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda _: main.take_slot("findme:tester:2026-12-03", 5), range(12)))
    assert got.count(True) == 5


def test_the_listing_search_drops_marks_and_taglines_then_tries_the_brand():
    assert f.queries_for("Lenskart.com®", "lenskart.com") == ["lenskart.com", "lenskart"]
    assert f.queries_for("Interior Designer & Architect in Delhi | Evas Designs", "evasdesigns.in") == ["evas designs", "evasdesigns"]
    assert f.queries_for("", "bikanervala.com") == ["bikanervala"]


def test_a_missing_title_match_falls_back_to_the_brand(monkeypatch):
    import asyncio
    asked = []

    async def fake(http, q, site="", near=None):
        asked.append(q)
        return {"state": "found", "name": "Lenskart.com at Bhajanpura", "website": "", "match": "likely"} if q == "lenskart" else {"state": "missing", "query": q}
    monkeypatch.setattr(f, "read_listing", fake)
    got = asyncio.run(f.find_listing(None, "Lenskart.com®", "lenskart.com"))
    assert asked == ["lenskart.com", "lenskart"] and got["state"] == "found"


def test_the_listing_is_searched_near_the_person_and_named(monkeypatch):
    import asyncio
    import httpx
    import main
    sent = []

    def handler(req):
        import json as _j
        sent.append(_j.loads(req.content))
        return httpx.Response(200, json={"places": []})
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "k")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as h:
            return await f.find_listing(h, "Lenskart.com®", "lenskart.com", (28.6, 77.2), "New Delhi")
    got = asyncio.run(go())
    assert sent[0]["locationBias"]["circle"]["center"] == {"latitude": 28.6, "longitude": 77.2}
    assert got["near"] == "New Delhi"
    door = f.doors(got, {"visits": [], "robots": {"rules": []}, "facts": {"types": ["x"]}, "host": ""}, {"state": "missing", "card": "https://lenskart.com/x"}, {"sites": {}}, "lenskart.com")[0]
    assert "near New Delhi" in door["said"]

    class R:
        headers = {"x-vercel-ip-latitude": "28.61", "x-vercel-ip-longitude": "77.21", "x-vercel-ip-city": "New%20Delhi"}
    assert main.near_person(R()) == ((28.61, 77.21), "New Delhi")
    R.headers = {"x-vercel-ip-latitude": "nope"}
    assert main.near_person(R()) == (None, "")


def test_a_name_only_listing_far_from_the_person_is_not_theirs(monkeypatch):
    import asyncio
    import httpx
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "k")
    lagos = {"displayName": {"text": "Iquota Homes"}, "location": {"latitude": 6.6, "longitude": 3.35}, "formattedAddress": "Ikeja, Lagos"}

    async def go(near):
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"places": [lagos]}))) as h:
            return await f.read_listing(h, "iquota", "iquota.io", near)
    assert asyncio.run(go((28.46, 77.03)))["state"] == "unsure"     # from Gurugram: a namesake in Lagos
    assert asyncio.run(go((6.5, 3.4)))["state"] == "found"          # from Lagos: it may well be theirs
    assert asyncio.run(go(None))["state"] == "unsure"               # nowhere known: a name alone is never enough
