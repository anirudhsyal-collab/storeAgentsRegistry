"""Real agent checks: a card is found only where one is published, private addresses are never called, answers are data."""
import asyncio
import httpx
import pytest

import realagents as ra

CARD = {"name": "Corner Bistro agent", "description": "Books tables", "url": "https://bistro.example/a2a",
        "skills": [{"id": "book", "name": "Book a table"}]}


def client(routes):
    def handler(req):
        fn = routes.get(str(req.url))
        return fn(req) if fn else httpx.Response(404)
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def public(monkeypatch):
    async def ok(url):  # the network check is tested on its own below
        if "10.0.0.1" in url:
            raise ra.UnsafeUrlError("private")
        return url
    monkeypatch.setattr(ra, "assert_public_url", ok)

    async def same(url):  # the mock network has no DNS; pinning is tested on its own below
        await ok(url)
        return url, {}, {}
    monkeypatch.setattr(ra, "pin", same)


def test_a_published_card_is_found_and_a_missing_one_is_not():
    async def go():
        async with client({"https://bistro.example/.well-known/agent-card.json": lambda r: httpx.Response(200, json=CARD)}) as h:
            return await ra.check_all(h, ["https://bistro.example/menu?x=1", "https://plain.example/", "", "http://10.0.0.1/"])
    got = asyncio.run(go())
    assert got[0]["found"] and got[0]["card"]["name"] == "Corner Bistro agent" and got[0]["checked"] == "https://bistro.example/.well-known/agent-card.json"
    assert [g["why"] for g in got[1:]] == ["no agent card", "no website", "no answer"]


def test_a_page_that_is_not_a_card_does_not_count():
    async def go():
        async with client({"https://shop.example/.well-known/agent-card.json": lambda r: httpx.Response(200, json={"hello": "world"})}) as h:
            return await ra.check_site(h, "https://shop.example")
    assert asyncio.run(go())["found"] is False


def test_the_public_agent_answer_is_read_as_data():
    answer = {"jsonrpc": "2.0", "id": "1", "result": {"status": {"state": "completed"}, "artifacts": [{"parts": [
        {"kind": "text", "text": '{"ok": true, "results": [{"name": "Singapore Changi Airport", "iata": "SIN", "distanceMi": 11.2}]}'}]}]}}
    pub = ra.PUBLIC_AGENTS[0]["card"]
    async def go():
        async with client({pub: lambda r: httpx.Response(200, json={**CARD, "name": "FlightLogic", "url": "https://flights.example/a2a"}),
                           "https://flights.example/a2a": lambda r: httpx.Response(200, json=answer)}) as h:
            return await ra.talk_public(h, 1.28, 103.84)
    got = asyncio.run(go())
    assert got["ok"] and got["airports"] == [{"name": "Singapore Changi Airport", "iata": "SIN", "km": 18}]
    assert got["asked"]["skillId"] == "find_nearest_airports"


def test_pinning_refuses_a_private_address_and_keeps_the_name_for_tls(monkeypatch):
    monkeypatch.undo()
    async def ok(url):
        return url
    monkeypatch.setattr(ra, "assert_public_url", ok)
    monkeypatch.setattr(ra, "_resolve_ips", lambda h: ["93.184.216.34"] if h == "good.example" else ["10.0.0.5"])
    url, headers, ext = asyncio.run(ra.pin("https://good.example/.well-known/agent-card.json"))
    assert url == "https://93.184.216.34/.well-known/agent-card.json" and headers == {"Host": "good.example"} and ext == {"sni_hostname": "good.example"}
    with pytest.raises(ra.UnsafeUrlError):
        asyncio.run(ra.pin("https://rebound.example/x"))


def test_an_oversized_answer_is_cut_off_not_read_whole():
    big = b"{" + b" " * (ra.MAX_BYTES + 10) + b"}"
    async def go():
        async with client({"https://huge.example/.well-known/agent-card.json": lambda r: httpx.Response(200, content=big)}) as h:
            return await ra.check_site(h, "https://huge.example")
    assert asyncio.run(go())["found"] is False


def test_raw_messages_shown_are_tidied_not_reworded():
    raw = {"result": {"parts": [{"kind": "data", "data": {"results": [{"options": [{"rate_key": "x" * 40, "room": "DBL"}] * 5}]}}]}}
    t = ra._tidy(raw)
    opts = t["result"]["parts"][0]["data"]["results"][0]["options"]
    assert opts[0]["rate_key"].endswith("…") and opts[0]["room"] == "DBL" and opts[-1] == "… 2 more"


def test_a_long_raw_answer_is_cut_and_says_so():
    t = ra._tidy({"text": "x" * 2000})
    assert t["text"].startswith("x" * 700) and t["text"].endswith("(1300 more characters)")


def test_pin_prefers_an_ipv4_address(monkeypatch):
    monkeypatch.undo()
    import asyncio
    async def ok(url):
        return None
    monkeypatch.setattr(ra, "assert_public_url", ok)
    monkeypatch.setattr(ra, "_resolve_ips", lambda h: ["2606:4700:3030::ac43:cbce", "104.21.14.157"])
    target, headers, ext = asyncio.run(ra.pin("https://dishdirectory.com/a2a"))
    assert target == "https://104.21.14.157/a2a" and headers["Host"] == "dishdirectory.com"
