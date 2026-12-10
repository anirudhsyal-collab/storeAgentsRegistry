import json

import httpx
import pytest

import agents
import main
import mandates
from models import MerchantKnowledgeBase
from store import RegistryStore


@pytest.fixture
def app_env(monkeypatch, tmp_path):
    monkeypatch.setattr(mandates, "KEY_PATH", tmp_path / "k.key")
    monkeypatch.setattr(main, "store", RegistryStore(str(tmp_path / "t.db")))
    monkeypatch.delenv("DEMO_PASSCODE", raising=False)
    return main


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test")


def sse(text):
    out = []
    for block in text.strip().split("\n\n"):
        lines = dict(l.split(": ", 1) for l in block.splitlines() if ": " in l)
        if "data" in lines:
            out.append({"event": lines.get("event"), **json.loads(lines["data"])})
    return out


# ---- final review fixes


async def test_registry_never_shows_floor_price(app_env):
    m = MerchantKnowledgeBase(slug="s1", name="S", zone="Z", address="A", place_id="p",
                              sim={"stock_units": 2, "floor_price": 69000, "state": "simulated"})
    app_env.store.save_merchant(m)
    async with client() as c:
        body = (await c.get("/registry/agents")).text + (await c.get("/registry")).text
    assert "69000" not in body and "floor_price" not in body


def test_base_url_ignores_a_foreign_host(monkeypatch):
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)

    class R:
        headers = {"host": "evil.example"}
        class url:
            scheme = "http"; netloc = "evil.example"
    with pytest.raises(Exception):
        main.get_base_url(R())


# ---- launch: shared state across server instances, daily cap, sign-in gate

async def test_daily_cap_refuses_new_paid_work(app_env):
    app_env.store.add_spend(app_env.today(), 10.0)
    app_env.store.save_merchant(MerchantKnowledgeBase(slug="s1", name="S", zone="Z", address="A", place_id="p"))
    async with client() as c:
        run = await c.post("/api/journey/stream", json={"box": [1.27, 103.84, 1.29, 103.86], "area": "Tanjong Pagar"})
    assert run.status_code == 429
    assert "$10" in run.json()["detail"]


async def test_gate_requires_sign_in(app_env, monkeypatch):
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    async with client() as c:
        assert (await c.get("/api/journey/last")).status_code == 401
        assert (await c.post("/agents/s1/a2a", json={})).status_code == 401
        assert (await c.get("/health")).status_code == 200
        assert (await c.get("/agents/s1/.well-known/agent-card.json")).status_code == 404  # public, just unknown
        assert (await c.post("/api/login", json={"name": "Anirudh", "passcode": "nope"})).status_code == 401
        ok = await c.post("/api/login", json={"name": "Anirudh", "passcode": "open-sesame"})
        assert ok.status_code == 200 and ok.json()["name"] == "Anirudh"
        assert (await c.get("/api/journey/last")).status_code == 200      # the cookie now rides along
        me = (await c.get("/api/me")).json()
        assert me["name"] == "Anirudh"
    async with client() as c:  # our own buyer reaching our own sellers carries the agent key, not a cookie
        r = await c.post("/agents/s1/a2a", json={}, headers={"X-Agent-Key": app_env.agent_key()})
        assert r.status_code != 401


# ---- security review of the pushed commit

async def test_login_guessing_is_rate_limited(app_env, monkeypatch):
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    async with client() as c:
        for _ in range(8):
            assert (await c.post("/api/login", json={"name": "X", "passcode": "guess"})).status_code == 401
        wrong = await c.post("/api/login", json={"name": "X", "passcode": "guess"})
        right = await c.post("/api/login", json={"name": "X", "passcode": "open-sesame"})
    assert wrong.status_code == 429 and right.status_code == 200   # the right secret is never locked out


async def test_no_cross_site_access(app_env):
    async with client() as c:
        r = await c.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


async def test_daily_cap_covers_seller_turns(app_env):
    app_env.store.add_spend(app_env.today(), 10.0)
    app_env.store.save_merchant(MerchantKnowledgeBase(slug="s1", name="S", zone="Z", address="A", place_id="p",
                                                      start_price=70000, sim={"stock_units": 2, "floor_price": 68000}))
    rpc = {"jsonrpc": "2.0", "id": "1", "method": "SendMessage",
           "params": {"message": {"messageId": "m", "role": "ROLE_USER", "parts": [{"text": "price?"}]}}}
    async with client() as c:
        seller = await c.post("/agents/s1/a2a", json=rpc)
    assert "error" in seller.json() and "spend limit" in seller.json()["error"]["message"]


async def test_hosted_without_session_secret_refuses(app_env, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    async with client() as c:
        assert (await c.get("/api/agent")).status_code == 503


async def test_outside_agent_registration_is_gone(app_env):
    async with client() as c:
        r = await c.post("/registry/register", json={"agent_card_url": "https://x.example/card.json"})
    assert r.status_code in (404, 405)


async def test_strangers_guessing_never_lock_out_the_right_passcode(app_env, monkeypatch):
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    import time as _t
    app_env.store.put("login_fail:all", [_t.time()] * 500)   # a flood of wrong tries from many addresses
    async with client() as c:
        r = await c.post("/api/login", json={"name": "Anirudh", "passcode": "open-sesame"})
    assert r.status_code == 200


async def test_seller_spend_is_counted_even_when_its_turn_fails(app_env, monkeypatch):
    app_env.store.save_merchant(MerchantKnowledgeBase(slug="s1", name="S", zone="Z", address="A", place_id="p",
                                                      start_price=70000, sim={"stock_units": 2, "floor_price": 68000}))

    async def spends_then_fails(m, text, data, meter, **kw):
        meter.dollars += 0.02
        raise RuntimeError("reply was not valid JSON")
    monkeypatch.setattr(app_env, "run_merchant_agent_turn", spends_then_fails)
    rpc = {"jsonrpc": "2.0", "id": "1", "method": "SendMessage",
           "params": {"message": {"messageId": "m", "role": "ROLE_USER", "parts": [{"text": "price?"}]}}}
    async with client() as c:
        r = await c.post("/agents/s1/a2a", json=rpc)
    assert "error" in r.json() and abs(app_env.store.spend_on(app_env.today()) - 0.02) < 1e-9


SECRET = "Zm9vYmFyLWJhei1xdXV4LTEyMw"   # 26 characters, stands in for a 128-bit invite secret


def hosted(monkeypatch, passcode=SECRET):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DEMO_PASSCODE", passcode)
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)


async def test_guessing_from_one_network_block_is_blocked_together(app_env, monkeypatch):
    hosted(monkeypatch)
    async with client() as c:
        for i in range(8):
            await c.post("/api/login", json={"name": "X", "passcode": "guess"}, headers={"x-vercel-forwarded-for": f"203.0.113.{i}"})
        r = await c.post("/api/login", json={"name": "X", "passcode": "guess"}, headers={"x-vercel-forwarded-for": "203.0.113.99"})
        other = await c.post("/api/login", json={"name": "A", "passcode": SECRET},
                             headers={"x-vercel-forwarded-for": "198.51.100.7"})
    assert r.status_code == 429 and other.status_code == 200


async def test_flood_never_blocks_the_right_passcode_and_raises_an_alert(app_env, monkeypatch, caplog):
    hosted(monkeypatch)
    import time as _t
    app_env.store.put("login_fail:all", [_t.time()] * 500)   # a flood of wrong tries from many networks
    async with client() as c:
        ok = await c.post("/api/login", json={"name": "A", "passcode": SECRET},
                          headers={"x-vercel-forwarded-for": "198.51.100.7"})
        bad = await c.post("/api/login", json={"name": "B", "passcode": "guess"},
                           headers={"x-vercel-forwarded-for": "192.0.2.9"})
    assert ok.status_code == 200 and bad.status_code == 401
    assert any("sign-in flood" in r.message for r in caplog.records)


def test_ipv6_guesses_count_per_64():
    import main
    assert main.network_block("2001:db8:1:2::5") == main.network_block("2001:db8:1:2::9")
    assert main.network_block("2001:db8:1:2::5") != main.network_block("2001:db8:1:3::5")


async def test_hosted_short_passcode_refuses(app_env, monkeypatch):
    hosted(monkeypatch, passcode="short")
    async with client() as c:
        assert (await c.get("/api/agent")).status_code == 503


async def test_right_secret_works_even_from_a_blocked_network(app_env, monkeypatch):
    hosted(monkeypatch)
    h = {"x-vercel-forwarded-for": "203.0.113.5"}
    async with client() as c:
        for _ in range(9):
            await c.post("/api/login", json={"name": "X", "passcode": "guess"}, headers=h)
        r = await c.post("/api/login", json={"name": "Anirudh", "passcode": SECRET}, headers=h)
    assert r.status_code == 200


async def test_hosted_secret_must_be_128_bits(app_env, monkeypatch):
    hosted(monkeypatch, passcode="sixteen-chars-xx-21")   # 19 characters: too short to be unguessable
    async with client() as c:
        assert (await c.get("/api/agent")).status_code == 503


def test_hosted_secret_must_look_machine_made():
    import main
    assert main.secret_is_strong("Zm9vYmFyLWJhei1xdXV4LTEyMw")
    assert not main.secret_is_strong("aaaaaaaaaaaaaaaaaaaaaaaaaa")             # long but one letter
    assert not main.secret_is_strong("amber-anchor-apricot-aspen")             # human words, no capitals
    assert not main.secret_is_strong("short-Secret-1")


async def test_seller_hears_the_runs_price(app_env, monkeypatch):
    app_env.store.save_merchant(MerchantKnowledgeBase(slug="s2", name="S", zone="Z", address="A", place_id="p",
                                                      start_price=74999, sim={}))
    app_env.store.put("ctxprice:c9", {"product": "iPhone 16 128GB", "list_price_inr": 69900})
    seen = {}

    async def capture(m, text, data, meter, **kw):
        seen.update(kw)
        raise RuntimeError("stop here")
    monkeypatch.setattr(app_env, "run_merchant_agent_turn", capture)
    rpc = {"jsonrpc": "2.0", "id": "1", "method": "SendMessage",
           "params": {"message": {"messageId": "m", "role": "ROLE_USER", "contextId": "c9", "parts": [{"text": "price?"}]}}}
    async with client() as c:
        await c.post("/agents/s2/a2a", json=rpc)
    assert seen["run_price"]["list_price_inr"] == 69900


async def test_the_guided_run_is_remembered_for_the_login(app_env, monkeypatch):
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    async with client() as c:
        assert (await c.post("/api/walked")).status_code == 401
        await c.post("/api/login", json={"name": "Bibi", "passcode": "open-sesame"})
        assert (await c.get("/api/me")).json()["walked"] is False
        assert (await c.post("/api/walked")).json() == {"walked": True}
    async with client() as c:                              # a later sign-in with the same name
        await c.post("/api/login", json={"name": "bibi ", "passcode": "open-sesame"})
        assert (await c.get("/api/me")).json()["walked"] is True
        await c.post("/api/login", json={"name": "Tarun", "passcode": "open-sesame"})
        assert (await c.get("/api/me")).json()["walked"] is False


async def test_each_login_opens_only_its_own_live_run(app_env, monkeypatch):
    from main import store
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    store.put("journey:last:bibi", {"by": "Bibi", "scan": {"area": "Bandra"}})
    async with client() as c:
        await c.post("/api/login", json={"name": "Bibi", "passcode": "open-sesame"})
        assert (await c.get("/api/journey/last")).json()["by"] == "Bibi"
        await c.post("/api/login", json={"name": "Tarun", "passcode": "open-sesame"})
        assert (await c.get("/api/journey/last")).json() == {}


async def test_a_business_can_ask_us_to_fix_it(app_env, monkeypatch):
    from main import store
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    async with client() as c:
        assert (await c.post("/api/connect", json={"business": "Chianti", "reach": "a@b.c"})).status_code == 401
        await c.post("/api/login", json={"name": "Bibi", "passcode": "open-sesame"})
        assert (await c.post("/api/connect", json={"business": "Chianti"})).status_code == 400
        r = await c.post("/api/connect", json={"business": "Chianti", "reach": "a@b.c", "lacks": "x" * 999})
        assert r.json() == {"ok": True}


async def test_only_a_singleinterface_google_sign_in_sees_the_businesses_that_asked(app_env, monkeypatch):
    import main
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    async with client() as c:
        assert (await c.get("/api/leads")).status_code == 401                      # signed out
        await c.post("/api/login", json={"name": "Guest", "passcode": "open-sesame"})
        await c.post("/api/connect", json={"business": "Chianti", "reach": "a@b.c", "lacks": "cuisine not stated"})
        assert (await c.get("/api/leads")).status_code == 403                      # a passcode guest never sees them
        assert (await c.get("/api/me")).json()["team"] is False
        c.cookies.set("a2a_session", main.make_cookie("Outsider", email="x@gmail.com"))
        assert (await c.get("/api/leads")).status_code == 403                      # a Google address outside the team
        c.cookies.set("a2a_session", main.make_cookie("Anirudh", email="anirudh@singleinterface.com"))
        got = (await c.get("/api/leads")).json()["leads"]
        assert any(l["business"] == "Chianti" and l["lacks"] == "cuisine not stated" and l["by"] == "Guest" for l in got)
        monkeypatch.setenv("LEADS_VIEWERS", "someone.else@singleinterface.com")
        assert (await c.get("/api/leads")).status_code == 403                      # the viewer list narrows it when set


async def test_a_page_address_is_never_cached_so_sign_in_never_shows_after_signing_in(app_env, monkeypatch):
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    async with client() as c:
        assert (await c.get("/leads")).headers.get("cache-control") == "no-store"   # the sign-in page served at /leads
        await c.post("/api/login", json={"name": "Bibi", "passcode": "open-sesame"})
        for page in ("/", "/leads"):
            assert (await c.get(page)).headers.get("cache-control") == "no-store"


async def test_team_access_needs_a_server_only_session_key(app_env, monkeypatch):
    import main
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.delenv("SESSION_SECRET", raising=False)       # key derived from the passcode a guest knows
    async with client() as c:
        c.cookies.set("a2a_session", main.make_cookie("Forger", email="x@singleinterface.com"))
        assert (await c.get("/api/leads")).status_code == 403


async def test_the_tester_link_signs_in_fresh_without_a_form(app_env, monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    monkeypatch.setenv("TEST_KEY", "k" * 32)
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")                     # the sign-in gate is on, as when hosted
    async with client() as c:
        assert (await c.get("/test?key=wrong")).status_code == 404          # a wrong key shows nothing
        r = await c.get("/test?key=" + "k" * 32)
        assert r.status_code == 303 and r.headers["location"] == "/?fresh=1"
        me = (await c.get("/api/me")).json()
        assert me["name"] == "Tester" and me["walked"] is False
        assert me["log"] is True and (await c.get("/api/activity")).status_code == 200   # the test login checks the owner's log too
        monkeypatch.setenv("TEST_KEY", "n" * 32)                                      # a replaced key ends the old tester session
        assert (await c.get("/api/activity")).status_code == 403
        monkeypatch.setenv("TEST_KEY", "k" * 32)
        assert (await c.post("/api/walked")).json() == {"walked": True}
        await c.get("/test?key=" + "k" * 32)                                  # every visit is a first visit
        assert (await c.get("/api/me")).json()["walked"] is False
    monkeypatch.setenv("TEST_KEY", "short")                                   # a weak key is no key
    async with client() as c:
        assert (await c.get("/test?key=short")).status_code == 404


async def test_the_activity_log_counts_each_person_and_shows_only_to_the_owner(app_env, monkeypatch):
    import main as m
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    monkeypatch.setenv("LOG_VIEWERS", "boss@singleinterface.com")
    phone = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile/15E148"}
    async with client() as c:
        await c.post("/api/login", json={"name": "Bibi Rao", "passcode": "open-sesame"}, headers=phone)
        await c.post("/api/login", json={"name": "bibi rao", "passcode": "open-sesame"})
        assert (await c.post("/api/activity", json={"kind": "agent", "persona": "Student"})).status_code == 200
        assert (await c.post("/api/activity", json={"kind": "agent", "persona": "Founder"})).status_code == 200
        assert (await c.post("/api/activity", json={"kind": "hack"})).status_code == 400
        assert (await c.get("/api/activity")).status_code == 403                     # a guest never sees the log
        await c.post("/api/login", json={"name": "QA Walker", "passcode": "open-sesame"})  # our test ids stay out
        await c.post("/api/login", json={"name": "Tester", "passcode": "open-sesame"})     # the name alone grants nothing
        assert (await c.get("/api/activity")).status_code == 403
    m.store.put("journey:last:bibi rao", {"by": "Bibi", "at": "2026-11-29T10:00:00+00:00", "scan": {"area": "Indiranagar"}, "talk": {}})
    async with client() as c:
        c.cookies.set("a2a_session", m.make_cookie("Boss", email="boss@singleinterface.com"))
        people = (await c.get("/api/activity")).json()["people"]
    assert [p["name"] for p in people] == ["Bibi Rao"]
    b = people[0]
    assert (b["logins"], b["mobile"], b["desktop"]) == (2, 1, 1)
    assert (b["agents"], b["personas"], b["types"], b["shoppings"]) == (2, 2, 1, {"restaurant": 1})
    async with client() as c:                                                        # a team login not on the list: no
        c.cookies.set("a2a_session", m.make_cookie("Other", email="other@singleinterface.com"))
        assert (await c.get("/api/activity")).status_code == 403
    monkeypatch.delenv("LOG_VIEWERS")                                                # unset: nobody, never everybody
    async with client() as c:
        c.cookies.set("a2a_session", m.make_cookie("Boss", email="boss@singleinterface.com"))
        assert (await c.get("/api/activity")).status_code == 403


async def test_the_old_screen_is_gone(app_env, monkeypatch):
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    async with client() as c:
        await c.post("/api/login", json={"name": "Bibi", "passcode": "open-sesame"})
        assert (await c.get("/classic")).status_code == 404
        assert (await c.get("/app.js")).status_code == 404
        assert (await c.get("/")).status_code == 200


async def test_your_agent_follows_you_to_any_device_and_the_newer_copy_wins(app_env, monkeypatch):
    agent = {"me": {"persona": "Founder", "cur": "USD", "limit": 60, "breakers": ["another currency"]}, "plan": {"cat": "dinner"}, "sstep": 5, "t": 2000}
    async with client() as c:
        assert (await c.post("/api/agent", json=agent)).status_code == 401                    # signed out: nothing kept
        c.cookies.set("a2a_session", main.make_cookie("Asha", email="asha@gmail.com"))
        assert (await c.get("/api/me")).json()["agent"] is None                               # nothing kept yet
        assert (await c.post("/api/agent", json=agent)).json() == {"kept": True, "t": 2000}
    async with client() as phone:                                                             # another device, same login
        phone.cookies.set("a2a_session", main.make_cookie("Asha", email="asha@gmail.com"))
        got = (await phone.get("/api/me")).json()["agent"]
        assert got["me"]["cur"] == "USD" and got["me"]["limit"] == 60 and got["sstep"] == 5
        older = {**agent, "me": {**agent["me"], "cur": "INR"}, "t": 1000}
        assert (await phone.post("/api/agent", json=older)).json() == {"kept": False, "t": 2000}  # an older copy never overwrites
        assert (await phone.get("/api/me")).json()["agent"]["me"]["cur"] == "USD"
        assert (await phone.post("/api/agent", json={"me": "x", "plan": {}, "t": 3})).status_code == 400
        assert (await phone.post("/api/agent", json={**agent, "t": 2500, "plan": {"x": "y" * 40000}})).json()["kept"] is True
        assert len((await phone.get("/api/me")).json()["agent"]["plan"]["x"]) == 300   # long text is cut, never kept whole
    async with client() as other:                                                             # someone else never sees it
        other.cookies.set("a2a_session", main.make_cookie("Ravi", email="ravi@gmail.com"))
        assert (await other.get("/api/me")).json()["agent"] is None


async def test_the_tester_link_starts_with_no_kept_agent(app_env, monkeypatch):
    monkeypatch.setenv("TEST_KEY", "k" * 30)
    app_env.store.put(main.passport_key(main.TESTER), {"me": {"cur": "USD"}, "plan": {}, "sstep": 5, "t": 1})
    async with client() as c:
        assert (await c.get("/test", params={"key": "k" * 30})).status_code == 303
        assert app_env.store.get(main.passport_key(main.TESTER)) is None


async def test_a_passcode_name_never_reaches_someone_elses_kept_agent(app_env, monkeypatch):
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    app_env.store.put(main.passport_key("", "asha@gmail.com"), {"me": {"cur": "USD"}, "plan": {}, "sstep": 5, "t": 1})
    async with client() as c:
        await c.post("/api/login", json={"name": "asha@gmail.com", "passcode": "open-sesame"})   # a name anyone can type
        got = (await c.get("/api/me")).json()
        assert got["keeps"] is False and got["agent"] is None
        r = await c.post("/api/agent", json={"me": {"cur": "INR"}, "plan": {}, "sstep": 1, "t": 5})
        assert r.status_code == 403
    assert app_env.store.get(main.passport_key("", "asha@gmail.com"))["me"]["cur"] == "USD"


async def test_a_kept_agent_is_cleaned_and_never_dated_ahead(app_env):
    async with client() as c:
        c.cookies.set("a2a_session", main.make_cookie("Asha", email="asha@gmail.com"))
        bad = {"me": {"persona": '<img src=x onerror=alert(1)>"Founder\'', "limit": 60}, "plan": {"area": "Sagar's <b>"}, "sstep": 2, "t": 9e15}
        assert (await c.post("/api/agent", json=bad)).json()["kept"] is True
        got = (await c.get("/api/me")).json()["agent"]
        assert "<" not in got["me"]["persona"] and '"' not in got["me"]["persona"] and "'" not in got["plan"]["area"]
        assert got["plan"]["area"] == "Sagar’s b" and got["t"] < 9e15
        r = await c.post("/api/agent", content='{"me": {}, "plan": {}, "t": NaN}', headers={"Content-Type": "application/json"})
        assert r.status_code in (400, 422)


async def test_health_names_the_build_it_serves(app_env, monkeypatch):
    async with client() as c:
        assert (await c.get("/health")).json()["build"] == "local"
        monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "1567789abcdef")
        assert (await c.get("/health")).json()["build"] == "1567789"



async def test_google_sign_in_only_on_its_registered_host(app_env, monkeypatch):
    """Google knows one callback address; a preview host never sends it one it will refuse, and the page says where it works."""
    monkeypatch.setenv("VERCEL", "1"); monkeypatch.setenv("DEMO_PASSCODE", "aB3dE5fG7hJ9kL1mN2pQ4rS6tU8vW0xYz_-" * 2); monkeypatch.setenv("SESSION_SECRET", "zY9xW7vU5tS3rQ1pN0mL8kJ6hG4fE2dC_-" * 2)
    monkeypatch.setattr(main.google_auth, "enabled", lambda: True)
    async with client() as c:
        r0 = await c.get("/api/auth-options", headers={"host": main.GOOGLE_HOST}); assert r0.status_code == 200, r0.text[:200]
        here = r0.json()
        assert here["google"] is True and here["google_at"] is None
        there = (await c.get("/api/auth-options", headers={"host": "agent-market-git-v2-x.vercel.app"})).json()
        assert there["google"] is False and there["google_at"] == f"https://{main.GOOGLE_HOST}/"
        r = await c.get("/auth/google", headers={"host": "agent-market-git-v2-x.vercel.app"}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/?signin_error=host"
