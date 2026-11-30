import asyncio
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
    monkeypatch.setattr(main, "RUNS", {})
    monkeypatch.delenv("DEMO_PASSCODE", raising=False)
    class SlowClose(httpx.AsyncClient):
        async def aclose(self):  # a real connection pool can take a moment to close
            await asyncio.sleep(0.05)
            await super().aclose()

    monkeypatch.setattr(main, "make_http",
                        lambda: SlowClose(transport=httpx.ASGITransport(app=main.app), base_url="http://test"))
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


async def test_second_run_409(app_env):
    app_env.RUNS["r1"] = {"id": "r1", "status": "running", "events": []}
    async with client() as c:
        r = await c.post("/api/run/stream")
    assert r.status_code == 409 and r.json()["detail"]["running"] == "r1"


async def test_replay_marks_events(app_env):
    app_env.store.save_run("r9", "done", "2026-11-28T10:00:00Z",
                           {"id": "r9", "events": [{"type": "step", "text": "a"}, {"type": "decision", "guard": "none"}]})
    async with client() as c:
        r = await c.get("/api/run/r9/events")
    evs = r.json()["events"]
    assert len(evs) == 2 and all(e["replay"] is True for e in evs)
    async with client() as c:
        last = (await c.get("/api/runs/last")).json()
    assert last["id"] == "r9"


async def test_resolve_counter_continues_thread(app_env, monkeypatch):
    m = MerchantKnowledgeBase(slug="s1", name="Store 1", zone="Z", address="A", start_price=74000,
                              price_state="estimated", sim={"stock_units": 2, "room_pct": 4, "floor_price": 71040,
                                                            "state": "simulated"}, stock_units=2)
    app_env.store.save_merchant(m)
    real = agents.run_merchant_agent_turn

    async def seller(merchant, text, data, meter=None, **kw):
        if data.get("ap2MandateType") == "PaymentMandate":
            return await real(merchant, text, data, meter)
        return {"reply_text": "Done at 71,500.", "has_it": True, "units": 1, "quote_inr": 71500, "ready_by": "today",
                "terms": ["sealed box"], "final": True, "decline_reason": None, "price_state": "estimated",
                "task_state": "completed", "spend_usd": 0.0001}
    monkeypatch.setattr(app_env, "run_merchant_agent_turn", seller)

    run = {"id": "r2", "status": "waiting", "events": [{"type": "escalation"}], "base_url": "http://test",
           "context_id": "ctx", "config": app_env.BuyerConfig().model_dump(),
           "winner": {"slug": "s1", "name": "Store 1", "best_quote": 74000, "ready_by": "today", "terms": []}}
    app_env.store.save_run("r2", "waiting", "2026-11-28T10:00:00Z", run)
    async with client() as c:
        r = await c.post("/api/run/r2/resolve", json={"action": "counter", "counter_inr": 72000})
    evs = sse(r.text)
    types = [e["type"] for e in evs]
    assert "turn" in types and types.count("mandate") == 3
    receipt = next(e for e in evs if e["type"] == "receipt")
    assert receipt["confirmed"] is True and receipt["amount_inr"] == 71500 and receipt["human_approved"] is True
    assert app_env.store.get_run("r2")["status"] == "done"
    assert evs[-1]["type"] == "status" and evs[-1]["status"] == "done"  # the page learns the run ended


async def test_counter_refused_waits_again(app_env, monkeypatch):
    m = MerchantKnowledgeBase(slug="s1", name="Store 1", zone="Z", address="A", start_price=74000,
                              price_state="estimated", sim={"stock_units": 2, "room_pct": 4, "floor_price": 71040,
                                                            "state": "simulated"}, stock_units=2)
    app_env.store.save_merchant(m)

    async def seller(merchant, text, data, meter=None, **kw):
        return {"reply_text": "Best I can do is 73,000.", "has_it": True, "units": 1, "quote_inr": 73000,
                "ready_by": "today", "terms": [], "final": True, "decline_reason": None, "task_state": "completed"}
    monkeypatch.setattr(app_env, "run_merchant_agent_turn", seller)
    run = {"id": "r3", "status": "waiting", "events": [], "base_url": "http://test", "context_id": "ctx",
           "config": app_env.BuyerConfig().model_dump(),
           "winner": {"slug": "s1", "name": "Store 1", "best_quote": 74000}}
    app_env.store.save_run("r3", "waiting", "2026-11-28T10:00:00Z", run)
    async with client() as c:
        r = await c.post("/api/run/r3/resolve", json={"action": "counter", "counter_inr": 70000})
    assert sse(r.text)[-2]["type"] == "escalation"
    assert app_env.store.get_run("r3")["status"] == "waiting"


# ---- final review fixes

async def test_orphaned_running_run_is_closed_after_restart(app_env, monkeypatch):
    monkeypatch.setattr(app_env, "STALE_S", -1)  # no heartbeat counts as fresh: nobody is driving it
    app_env.store.save_run("r7", "running", "2026-11-28T10:00:00Z", {"id": "r7", "status": "running", "events": []})
    async with client() as c:
        live = await asyncio.wait_for(c.get("/api/run/r7/live?since=0"), 3)
        last = (await c.get("/api/runs/last")).json()
    assert sse(live.text)[-1]["status"] == "error"
    assert last["status"] == "error"


async def test_scan_refused_while_run_waits_and_run_refused_while_scanning(app_env):
    app_env.RUNS["r1"] = {"id": "r1", "status": "waiting", "events": []}
    async with client() as c:
        r = await c.post("/api/scan/stream", json={"box": [28.48, 77.07, 28.51, 77.11]})
    assert r.status_code == 409
    app_env.RUNS.clear()
    assert app_env.store.try_lock("scan", 300)
    try:
        async with client() as c:
            r = await c.post("/api/run/stream")
        assert r.status_code == 409
    finally:
        app_env.store.unlock("scan")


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
        run = await c.post("/api/run/stream")
        scan = await c.post("/api/scan/stream", json={"box": [28.48, 77.07, 28.51, 77.11]})
    assert run.status_code == 429 and scan.status_code == 429
    assert "$10" in run.json()["detail"]


async def test_run_driven_by_another_instance_blocks_a_second_run(app_env):
    app_env.store.save_run("rx", "running", "2026-11-28T10:00:00Z", {"id": "rx", "status": "running", "events": []})
    app_env.store.save_merchant(MerchantKnowledgeBase(slug="s1", name="S", zone="Z", address="A", place_id="p"))
    async with client() as c:
        r = await c.post("/api/run/stream")
    assert r.status_code == 409 and r.json()["detail"]["running"] == "rx"


async def test_reattach_follows_a_run_driven_elsewhere(app_env, monkeypatch):
    monkeypatch.setattr(app_env, "POLL_S", 0.05)
    st = app_env.store
    st.save_run("ry", "running", "2026-11-28T10:00:00Z",
                {"id": "ry", "status": "running", "events": [{"type": "step", "text": "a", "seq": 0}]})

    async def finish_elsewhere():
        await asyncio.sleep(0.3)
        st.save_run("ry", "done", "2026-11-28T10:00:00Z", {"id": "ry", "status": "done", "events": [
            {"type": "step", "text": "a", "seq": 0}, {"type": "step", "text": "b", "seq": 1},
            {"type": "status", "status": "done", "seq": 2}]})
    other = asyncio.create_task(finish_elsewhere())
    async with client() as c:
        r = await asyncio.wait_for(c.get("/api/run/ry/live?since=0"), 5)
    await other
    assert [e["type"] for e in sse(r.text)] == ["step", "step", "status"]


async def test_gate_requires_sign_in(app_env, monkeypatch):
    monkeypatch.setenv("DEMO_PASSCODE", "open-sesame")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    async with client() as c:
        assert (await c.get("/api/agent")).status_code == 401
        assert (await c.post("/agents/s1/a2a", json={})).status_code == 401
        assert (await c.get("/health")).status_code == 200
        assert (await c.get("/agents/s1/.well-known/agent-card.json")).status_code == 404  # public, just unknown
        assert (await c.post("/api/login", json={"name": "Anirudh", "passcode": "nope"})).status_code == 401
        ok = await c.post("/api/login", json={"name": "Anirudh", "passcode": "open-sesame"})
        assert ok.status_code == 200 and ok.json()["name"] == "Anirudh"
        assert (await c.get("/api/agent")).status_code == 200      # the cookie now rides along
        me = (await c.get("/api/me")).json()
        assert me["name"] == "Anirudh"
    async with client() as c:  # our own buyer reaching our own sellers carries the agent key, not a cookie
        r = await c.post("/agents/s1/a2a", json={}, headers={"X-Agent-Key": app_env.agent_key()})
        assert r.status_code != 401


async def test_zero_budget_is_refused(app_env):
    async with client() as c:
        r = await c.put("/api/agent", json={"budget_inr": 0})
    assert r.status_code == 422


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


async def test_daily_cap_covers_parse_and_seller_turns(app_env):
    app_env.store.add_spend(app_env.today(), 10.0)
    app_env.store.save_merchant(MerchantKnowledgeBase(slug="s1", name="S", zone="Z", address="A", place_id="p",
                                                      start_price=70000, sim={"stock_units": 2, "floor_price": 68000}))
    rpc = {"jsonrpc": "2.0", "id": "1", "method": "SendMessage",
           "params": {"message": {"messageId": "m", "role": "ROLE_USER", "parts": [{"text": "price?"}]}}}
    async with client() as c:
        parse = await c.post("/api/agent/parse", json={"sentence": "Pixel 9 under 80k"})
        seller = await c.post("/agents/s1/a2a", json=rpc)
    assert parse.status_code == 429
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


async def test_replay_carries_the_runs_own_passport(app_env):
    app_env.store.save_run("r8", "done", "2026-11-28T10:00:00Z",
                           {"id": "r8", "config": {"product": "Galaxy S24 128GB", "cap_inr": 72500}, "events": []})
    async with client() as c:
        r = (await c.get("/api/run/r8/events")).json()
    assert r["config"]["product"] == "Galaxy S24 128GB" and r["created_at"] == "2026-11-28T10:00:00Z"


def test_every_event_carries_its_time(app_env):
    import asyncio, time
    run = {"id": "r7", "status": "running", "created_at": "2026-11-28T10:00:00Z", "events": [], "_changed": asyncio.Event()}
    before = time.time()
    app_env.emit(run, {"type": "step", "text": "a"})
    assert before - 1 <= run["events"][0]["t"] <= time.time() + 1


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


async def test_sheet_previews_then_applies_then_undoes(app_env):
    for pid, name in (("p1", "Croma"), ("p2", "Unicorn")):
        app_env.store.save_merchant(MerchantKnowledgeBase(slug=pid, name=name, zone="Z", address="A", place_id=pid,
                                                          start_price=69900, sim={}))
    async with client() as c:
        t = await c.get("/api/sheet/template.xlsx")
        assert t.status_code == 200 and t.content[:2] == b"PK"
        body = "shop_id,shop_name,address,product,price_inr,lowest_price_inr,units_in_stock\np1,Croma,A,,68000,66000,3\n"
        pre = (await c.post("/api/sheet/preview", content=body, headers={"x-filename": "s.csv"})).json()
        assert pre["shops"] == 1 and (await c.get("/api/sheet")).json()["shops"] == 0   # a preview saves nothing
        done = (await c.post("/api/sheet/apply", content=body, headers={"x-filename": "s.csv"})).json()
        assert done["shops"] == 1 and app_env.store.get("sheet")["rows"]["p1"]["price_inr"] == 68000
        assert (await c.post("/api/sheet/undo")).json()["shops"] == 0
        bad = await c.post("/api/sheet/preview", content=b"a,b\n1,2\n", headers={"x-filename": "s.csv"})
        assert bad.status_code == 400 and "shop_id" in bad.json()["detail"]


async def test_a_busy_run_names_who_started_it_so_others_can_watch(app_env):
    app_env.store.save_run("rz", "running", "2026-11-28T10:00:00Z",
                           {"id": "rz", "status": "running", "by": "Anirudh", "events": []})
    app_env.store.save_merchant(MerchantKnowledgeBase(slug="s1", name="S", zone="Z", address="A", place_id="p"))
    async with client() as c:
        r = await c.post("/api/run/stream")
        last = (await c.get("/api/runs/last")).json()
    assert r.status_code == 409 and r.json()["detail"] == {"running": "rz", "by": "Anirudh"}
    assert last["id"] == "rz" and last["by"] == "Anirudh"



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
