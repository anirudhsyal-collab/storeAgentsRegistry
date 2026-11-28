import httpx
import pytest
import respx

import buyer
from llm import SpendMeter
from models import BuyerConfig, MerchantKnowledgeBase


def M(slug, lat=28.4950, lng=77.0895, score=80, price=70000, items=None):
    return MerchantKnowledgeBase(
        slug=slug, name=slug.title(), zone="Z", address="A", lat=lat, lng=lng,
        catalog_items=items or ["Pixel 9 Pro 256GB"], score={"total": score, "parts": {}},
        start_price=price, price_state="estimated", place_id=f"p-{slug}",
        sim={"stock_units": 3, "room_pct": 3, "floor_price": (price - 2000) if price else None, "state": "simulated"},
    )


def test_discover_drops_with_reason():
    cfg = BuyerConfig()
    far = M("far", lat=28.55)  # ~6 km north
    res = buyer.discover(cfg, [M("near"), far, M("thin", score=30), M("noprice", price=None)], "http://t")
    rows = {r["slug"]: r for r in res["rows"]}
    assert rows["near"]["passed"] is True
    assert rows["far"]["passed"] is False and "beyond 5 km" in rows["far"]["reasons"][0]
    assert rows["thin"]["passed"] is False and "score 30" in rows["thin"]["reasons"][0]
    assert rows["noprice"]["passed"] is False and "no price" in rows["noprice"]["reasons"][0]
    assert res["shortlist"] == ["near"]


FULL = ["sealed box", "GST invoice", "official warranty"]


def offer(price, must=True, breakers=False, terms=FULL):
    return {"slug": "a", "status": "offer", "best_quote": price, "must_haves_met": must, "deal_breaker_hit": breakers,
            "terms": list(terms)}


def test_guard_accepts_within_cap():
    assert buyer.guard(offer(71000), BuyerConfig())[0] == "accept"


def test_guard_over_cap_escalates():
    verdict, why = buyer.guard(offer(73000), BuyerConfig())
    assert verdict == "escalate" and "₹72,000" in why


def test_guard_missing_must_have_escalates():
    assert buyer.guard(offer(70000, must=False), BuyerConfig())[0] == "escalate"


def test_guard_over_budget_never_accepts():
    cfg = BuyerConfig(cap_inr=90000, budget_inr=75000)  # even a cap above budget can't make it accept
    verdict, why = buyer.guard(offer(80000), cfg)
    assert verdict == "escalate" and "budget" in why


def test_guard_no_offer_is_none():
    assert buyer.guard(None, BuyerConfig())[0] == "none"


@respx.mock
async def test_converse_timeout_thread_ends_no_answer(monkeypatch):
    async def turn(cfg, seller, history, meter):
        return {"text": "Do you have it?", "action": "ask", "offer_inr": None}
    monkeypatch.setattr(buyer, "buyer_turn", turn)
    respx.post("http://t/agents/a/a2a").mock(side_effect=httpx.ReadTimeout("slow"))
    agent = {"slug": "a", "name": "A", "endpoint": "http://t/agents/a/a2a"}
    async with httpx.AsyncClient() as http:
        events = [e async for e in buyer.converse(BuyerConfig(), agent, SpendMeter(), http, "ctx")]
    assert events[-1]["type"] == "thread_end" and events[-1]["status"] == "no_answer"


def seller_reply(quote, final=False, has_it=True):
    data = {"reply_text": f"₹{quote}", "has_it": has_it, "units": 2, "quote_inr": quote, "ready_by": "today",
            "terms": ["sealed box"], "final": final, "decline_reason": None, "price_state": "estimated"}
    return {"jsonrpc": "2.0", "id": "1", "result": {"task": {"id": "t", "contextId": "c",
            "status": {"state": "TASK_STATE_INPUT_REQUIRED"},
            "artifacts": [{"artifactId": "x", "name": "q", "parts": [{"data": data}]}]}}}


@respx.mock
async def test_converse_counter_offer_never_above_budget(monkeypatch):
    calls = []

    async def turn(cfg, seller, history, meter):
        calls.append(1)
        return {"text": "Can you do 90k?", "action": "counter", "offer_inr": 90000}  # model over budget
    monkeypatch.setattr(buyer, "buyer_turn", turn)
    route = respx.post("http://t/agents/a/a2a").mock(side_effect=[
        httpx.Response(200, json=seller_reply(74000)), httpx.Response(200, json=seller_reply(73000)),
        httpx.Response(200, json=seller_reply(72500, final=True))])
    agent = {"slug": "a", "name": "A", "endpoint": "http://t/agents/a/a2a"}
    async with httpx.AsyncClient() as http:
        events = [e async for e in buyer.converse(BuyerConfig(), agent, SpendMeter(), http, "ctx")]
    sent = [__import__("json").loads(c.request.content) for c in route.calls]
    offers = [p["data"].get("offer_inr") for s in sent for p in s["params"]["message"]["parts"] if "data" in p]
    assert all(o is None or o <= 75000 for o in offers)
    end = events[-1]
    assert end["status"] == "offer" and end["best_quote"] == 72500 and end["rounds"] == 3


async def test_parse_intent_keeps_unsaid_lists(monkeypatch):
    async def ask(system, prompt, schema, **kw):
        return {"product": "Pixel 9", "variants_ok": None, "deadline": None, "area": None, "pickup": None,
                "budget_inr": 80000, "cap_inr": 90000, "must_haves": [], "deal_breakers": None, "tone": None, "language": None}
    monkeypatch.setattr(buyer, "ask_json", ask)
    cfg = await buyer.parse_intent("Pixel 9 under 80k", BuyerConfig(), SpendMeter())
    assert cfg.must_haves == BuyerConfig().must_haves     # an empty list from the model doesn't wipe them
    assert cfg.product == "Pixel 9" and cfg.cap_inr == 80000  # cap never above budget


def MC(slug, items, found=True, reason=None):
    m = M(slug)
    m.catalogue = {"found": found, "items": items, "reason": reason}
    return m


def test_discover_drops_store_whose_website_lists_other_brands():
    cfg = BuyerConfig(product="Pixel 9 Pro 256GB")
    res = buyer.discover(cfg, [MC("samsung", ["Galaxy S Series", "Galaxy Buds4 Pro"]),
                               MC("spice", ["iPhone 17 Pro Max 256 GB"]), MC("pix", ["Google Pixel 9 Pro"]),
                               MC("nosite", [], found=False, reason="no website on the listing")], "http://t")
    rows = {r["slug"]: r for r in res["rows"]}
    assert rows["samsung"]["passed"] is False and "Pixel" in rows["samsung"]["reasons"][0]
    assert rows["spice"]["passed"] is False
    assert rows["pix"]["passed"] is True
    assert rows["nosite"]["passed"] is True      # unknown catalogue: ask, don't assume
    assert res["shortlist"][0] == "pix"          # a store that lists it ranks first


def test_discover_keeps_brand_store_for_its_model():
    cfg = BuyerConfig(product="Galaxy S24 128GB")
    res = buyer.discover(cfg, [MC("samsung", ["Galaxy S Series", "Galaxy A Series"])], "http://t")
    assert res["rows"][0]["passed"] is True


def test_no_winner_named_still_brings_best_offer_to_you():
    threads = [{"slug": "a", "name": "A", "status": "offer", "best_quote": 105999},
               {"slug": "b", "name": "B", "status": "declined", "best_quote": None}]
    dec = {"winner_slug": None, "must_haves_met": False, "missing_must_haves": ["GST invoice"], "deal_breaker_hit": False}
    w = buyer.pick_winner(dec, threads)
    assert w["slug"] == "a" and w["must_haves_met"] is False
    assert buyer.guard(w, BuyerConfig(budget_inr=110000, cap_inr=106000))[0] == "escalate"


@respx.mock
async def test_seller_model_failure_reads_plainly(monkeypatch):
    async def turn(cfg, seller, history, meter):
        return {"text": "Have it?", "action": "ask", "offer_inr": None}
    monkeypatch.setattr(buyer, "buyer_turn", turn)
    respx.post("http://t/agents/a/a2a").mock(return_value=httpx.Response(200, json={
        "jsonrpc": "2.0", "id": "1", "error": {"code": -32603, "message": "reply was not valid JSON (stop: max_tokens)"}}))
    agent = {"slug": "a", "name": "A", "endpoint": "http://t/agents/a/a2a"}
    async with httpx.AsyncClient() as http:
        events = [e async for e in buyer.converse(BuyerConfig(), agent, SpendMeter(), http, "ctx")]
    said = [e for e in events if e.get("from") == "seller"][0]["text"]
    assert "JSON" not in said and "usable answer" in said


# ---- final review fixes

def test_guard_checks_must_haves_in_code_not_model_word():
    # the model says all met, but the seller's own terms never include a GST invoice
    v, why = buyer.guard(offer(70000, must=True, terms=["sealed box", "official warranty"]), BuyerConfig())
    assert v == "escalate" and "GST invoice" in why


def test_guard_escalates_on_addon_term_even_if_model_missed_it():
    v, _ = buyer.guard(offer(70000, terms=FULL + ["mandatory add-ons"]), BuyerConfig())
    assert v == "escalate"


def test_guard_accepts_when_terms_cover_every_must_have():
    assert buyer.guard(offer(70000, terms=["Sealed box", "GST invoice", "Official warranty"]), BuyerConfig())[0] == "accept"


def waiting_run(best=72000):
    return {"id": "r", "status": "running", "config": BuyerConfig().model_dump(), "context_id": "ctx",
            "base_url": "http://t", "winner": {"slug": "a", "name": "A", "best_quote": best, "terms": FULL}}


@respx.mock
async def test_counter_unanswered_goes_back_to_waiting():
    respx.post("http://t/agents/a/a2a").mock(side_effect=httpx.ReadTimeout("slow"))
    run = waiting_run()
    async with httpx.AsyncClient() as http:
        evs = [e async for e in buyer.resolve(run, "counter", 70000, http, SpendMeter())]
    assert run["status"] == "waiting" and evs[-1]["type"] == "escalation"


@respx.mock
async def test_payment_unconfirmed_goes_back_to_waiting():
    respx.post("http://t/agents/a/a2a").mock(side_effect=httpx.ReadTimeout("slow"))
    run = waiting_run()
    async with httpx.AsyncClient() as http:
        evs = [e async for e in buyer.resolve(run, "approve", None, http, SpendMeter())]
    assert run["status"] == "waiting" and evs[-1]["type"] == "escalation"
    assert "did not confirm" in evs[-1]["why"]


@respx.mock
async def test_counter_above_last_quote_is_clamped_to_approval():
    route = respx.post("http://t/agents/a/a2a").mock(return_value=httpx.Response(200, json={
        "jsonrpc": "2.0", "id": "1", "result": {"task": {"id": "t", "contextId": "c", "status": {"state": "TASK_STATE_COMPLETED"},
        "artifacts": [{"artifactId": "x", "parts": [{"data": {"order_confirmed": True, "reply_text": "ok"}}]}]}}}))
    run = waiting_run(72000)
    async with httpx.AsyncClient() as http:
        evs = [e async for e in buyer.resolve(run, "counter", 80000, http, SpendMeter())]
    offers = [e.get("offer_inr") for e in evs if e.get("type") == "turn"]
    assert all(o is None or o <= 72000 for o in offers)
    assert any(e["type"] == "receipt" and e["amount_inr"] == 72000 for e in evs)


async def test_decision_model_failure_still_brings_offer_to_you(monkeypatch):
    from llm import ModelError

    async def boom(cfg, threads, meter):
        raise ModelError("reply was not valid JSON (stop: max_tokens)")
    monkeypatch.setattr(buyer, "decide", boom)
    threads = [{"slug": "a", "name": "A", "status": "offer", "best_quote": 71000, "terms": FULL}]
    evs = [e async for e in buyer.finish(waiting_run(), BuyerConfig(), threads, None, SpendMeter())]
    assert evs[-1]["type"] == "escalation" and evs[-1]["winner"]["slug"] == "a"


def test_website_showing_only_categories_is_asked_not_dropped():
    cfg = BuyerConfig(product="iPhone 16 128GB")
    res = buyer.discover(cfg, [MC("croma", ["Mobiles", "Tablets"]), MC("samsung", ["Galaxy S Series", "Galaxy A55"])], "http://t")
    rows = {r["slug"]: r for r in res["rows"]}
    assert rows["croma"]["passed"] is True and rows["croma"]["product_fit"] == "unknown"   # silence is not a no
    assert rows["samsung"]["passed"] is False                                           # another brand's models is a no


async def _until_discovered(cfg, merchants, **kw):
    run, out = {"id": "r"}, None
    async with httpx.AsyncClient() as http:
        async for ev in buyer.start(run, cfg, merchants, "http://t", http, SpendMeter(), **kw):
            if ev["type"] == "discovered":
                out = ev
                break
    return run, out


async def test_run_for_another_product_prices_every_shop_from_that_products_real_price():
    calls = []

    async def price_for(product, meter, context_id, lookup):
        calls.append((product, context_id, lookup))
        return 69900
    ms = [MC("croma", ["Mobiles"]), MC("rel", ["Mobiles"])]
    for m in ms:
        m.start_price, m.price_state = 74999, "measured"          # read for the scanned Galaxy, not this iPhone
    run, ev = await _until_discovered(BuyerConfig(product="iPhone 16 128GB", budget_inr=75000, cap_inr=72000), ms,
                                      scan_product="Galaxy S24 128GB", list_price_for=price_for)
    assert calls == [("iPhone 16 128GB", run["context_id"], True)]
    assert {r["start_price"] for r in ev["rows"]} == {69900} and {r["price_state"] for r in ev["rows"]} == {"estimated"}


async def test_run_for_the_scanned_product_keeps_each_shops_own_price():
    async def price_for(product, meter, ctx, lookup):
        assert lookup is False                     # pinned for the sellers, but no web read
        return None
    ms = [MC("croma", ["Mobiles"])]
    ms[0].start_price = 74999
    _, ev = await _until_discovered(BuyerConfig(product="Galaxy S24 128GB", budget_inr=80000, cap_inr=76000), ms,
                                    scan_product="Galaxy S24 128GB", list_price_for=price_for)
    assert ev["rows"][0]["start_price"] == 74999


async def test_your_sheet_price_leads_discovery_for_that_shop():
    async def price_for(product, meter, ctx, lookup):
        return 69900
    ms = [MC("croma", ["Mobiles"]), MC("rel", ["Mobiles"])]
    for m in ms:
        m.place_id, m.start_price = m.slug, 74999
    given = {"croma": {"product": "", "price_inr": 66000, "units_in_stock": 2}}
    _, ev = await _until_discovered(BuyerConfig(product="iPhone 16 128GB", budget_inr=75000, cap_inr=72000), ms,
                                    scan_product="Galaxy S24 128GB", list_price_for=price_for, given=given)
    rows = {r["slug"]: r for r in ev["rows"]}
    assert rows["croma"]["start_price"] == 66000 and rows["croma"]["price_state"] == "provided"
    assert rows["croma"]["product_fit"] == "lists" and rows["rel"]["start_price"] == 69900
