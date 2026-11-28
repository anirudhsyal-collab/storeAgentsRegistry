import pytest

import agents
import mandates
from models import MerchantKnowledgeBase


@pytest.fixture(autouse=True)
def demo_key(monkeypatch, tmp_path):
    monkeypatch.setattr(mandates, "KEY_PATH", tmp_path / "k.key")


def merchant(stock=4):
    return MerchantKnowledgeBase(
        slug="s1", name="Store 1", zone="Z", address="A", place_id="pid1",
        start_price=72000, price_state="estimated",
        sim={"stock_units": stock, "room_pct": 4, "floor_price": 69120, "state": "simulated"},
        stock_units=stock, in_stock=stock > 0,
    )


def fake_model(reply):
    async def ask(system, prompt, schema, **kw):
        return dict(reply)
    return ask


BASE = {"reply_text": "ok", "has_it": True, "units": 99, "quote_inr": 60000, "ready_by": "today 6 pm",
        "terms": ["sealed box"], "final": False, "decline_reason": None}


async def test_counter_below_floor_is_clamped(monkeypatch):
    monkeypatch.setattr(agents, "ask_json", fake_model(BASE))
    out = await agents.run_merchant_agent_turn(merchant(), "can you do 60k?", {"ap2MandateType": "CounterOffer", "offer_inr": 60000})
    assert out["quote_inr"] == 69120          # never below the floor
    assert out["units"] == 4                  # never more than stock
    assert out["price_state"] == "estimated"


async def test_quote_never_above_start_price(monkeypatch):
    monkeypatch.setattr(agents, "ask_json", fake_model({**BASE, "quote_inr": 90000}))
    out = await agents.run_merchant_agent_turn(merchant(), "price?", {"ap2MandateType": "IntentMandate"})
    assert out["quote_inr"] == 72000


async def test_out_of_stock_declines(monkeypatch):
    monkeypatch.setattr(agents, "ask_json", fake_model(BASE))
    out = await agents.run_merchant_agent_turn(merchant(stock=0), "price?", {"ap2MandateType": "IntentMandate"})
    assert out["has_it"] is False and out["quote_inr"] is None
    assert "stock" in out["decline_reason"]
    assert "no units" in out["reply_text"]  # never "yes, we have it" next to a decline


async def test_payment_mandate_needs_valid_signature():
    bad = {"payload": {"kind": "PaymentMandate", "amount_inr": 70000}, "signature": "00"}
    out = await agents.run_merchant_agent_turn(merchant(), "pay", {"ap2MandateType": "PaymentMandate", "mandate": bad})
    assert out["task_state"] == "rejected" and out["order_confirmed"] is False


async def test_payment_mandate_signed_is_accepted():
    m = mandates.sign("PaymentMandate", {"merchant_slug": "s1", "amount_inr": 70000, "method": "Demo card"})
    out = await agents.run_merchant_agent_turn(merchant(), "pay", {"ap2MandateType": "PaymentMandate", "mandate": m})
    assert out["task_state"] == "completed" and out["order_confirmed"] is True
    assert out["remaining_stock_units"] == 3


async def test_payment_below_floor_rejected():
    m = mandates.sign("PaymentMandate", {"merchant_slug": "s1", "amount_inr": 50000, "method": "Demo card"})
    out = await agents.run_merchant_agent_turn(merchant(), "pay", {"ap2MandateType": "PaymentMandate", "mandate": m})
    assert out["task_state"] == "rejected"


def test_mandate_roundtrip_and_tamper():
    m = mandates.sign("PaymentMandate", {"amount_inr": 70000})
    assert mandates.verify(m)
    m["payload"]["amount_inr"] = 1
    assert not mandates.verify(m)


def test_mandate_survives_float_numbers():
    m = mandates.sign("PaymentMandate", {"amount_inr": 70000})
    m["payload"]["amount_inr"] = 70000.0
    assert mandates.verify(m)


async def test_quote_never_above_own_previous_quote(monkeypatch):
    monkeypatch.setattr(agents, "ask_json", fake_model({**BASE, "quote_inr": 71900}))
    out = await agents.run_merchant_agent_turn(merchant(), "can you do 70k?",
                                               {"ap2MandateType": "CounterOffer", "offer_inr": 70000, "previous_quote_inr": 70500})
    assert out["quote_inr"] == 70500   # a counter never makes the seller's price go up


# ---- final review fixes

def signed_payment(slug="s1", amount=70000, kind="PaymentMandate"):
    return {"ap2MandateType": "PaymentMandate",
            "mandate": mandates.sign(kind, {"merchant_slug": slug, "amount_inr": amount})}


def test_settle_rejects_wrong_kind_wrong_shop_and_reuse():
    m = merchant()
    assert agents._settle(m, signed_payment(kind="CartMandate"))["order_confirmed"] is False
    assert agents._settle(m, signed_payment(slug="other"))["order_confirmed"] is False
    pay = signed_payment()
    first = agents._settle(m, pay)
    assert first["order_confirmed"] is True
    assert agents._settle(m, pay)["order_confirmed"] is False   # the same mandate twice


async def test_seller_remembers_its_own_quote_per_conversation(monkeypatch):
    m = merchant()
    monkeypatch.setattr(agents, "draw_for_run", lambda *a: {"stock_units": 3, "floor_price": 68000, "state": "simulated"})
    monkeypatch.setattr(agents, "ask_json", fake_model({**BASE, "quote_inr": 70500}))
    await agents.run_merchant_agent_turn(m, "price?", {"ap2MandateType": "IntentMandate"}, context_id="c1")
    monkeypatch.setattr(agents, "ask_json", fake_model({**BASE, "quote_inr": 71900}))
    out = await agents.run_merchant_agent_turn(m, "again?", {"ap2MandateType": "CounterOffer"}, context_id="c1")
    assert out["quote_inr"] == 70500          # no previous_quote_inr sent, still never goes back up


async def test_seller_terms_come_from_its_own_record(monkeypatch):
    m = merchant()
    m.sim["terms"] = {"sealed_box": True, "gst_invoice": False, "official_warranty": True,
                      "mandatory_addons": True, "state": "simulated"}
    monkeypatch.setattr(agents, "ask_json", fake_model({**BASE, "terms": ["sealed box", "GST invoice"]}))
    out = await agents.run_merchant_agent_turn(m, "terms?", {"ap2MandateType": "IntentMandate"})
    assert "GST invoice" not in out["terms"] and "mandatory add-ons" in out["terms"]


def test_mandate_key_can_come_from_env(monkeypatch, tmp_path):
    monkeypatch.setattr(mandates, "KEY_PATH", tmp_path / "missing" / "k.key")
    monkeypatch.setenv("DEMO_MANDATE_KEY", "ab" * 32)
    m = mandates.sign("IntentMandate", {"x": 1})
    assert mandates.verify(m) and not (tmp_path / "missing").exists()


def test_simulated_shelf_is_drawn_fresh_per_run_and_held_within_it():
    from scoring import draw_for_run
    a = draw_for_run("place-1", 74999, 60, "ctx-a")
    assert a == draw_for_run("place-1", 74999, 60, "ctx-a")                     # one run sees one shelf
    runs = [draw_for_run("place-1", 74999, 60, f"ctx-{i}") for i in range(40)]
    assert len({r["stock_units"] for r in runs}) > 3                            # different runs, different shelves
    assert all(r["floor_price"] <= 74999 and r["state"] == "simulated" for r in runs)
    strong = [draw_for_run("place-2", 74999, 85, f"ctx-{i}")["terms"] for i in range(40)]
    assert all(t["gst_invoice"] and t["official_warranty"] for t in strong)      # agent-ready shops keep their promise


def test_seller_answers_from_this_runs_shelf():
    from scoring import draw_for_run
    m = MerchantKnowledgeBase(slug="s", name="S", zone="Z", address="A", place_id="p9", start_price=70000,
                              score={"total": 60}, sim={"stock_units": 0, "floor_price": 69000, "quotes": {"x": 1}})
    view = agents.run_view(m, "ctx-7")
    drawn = draw_for_run("p9", 70000, 60, "ctx-7")
    assert view.sim["stock_units"] == drawn["stock_units"] and view.sim["floor_price"] == drawn["floor_price"]
    assert view.sim["quotes"] == {"x": 1} and m.sim["stock_units"] == 0      # its memory carries over; the record is untouched
    assert agents.run_view(m, None).sim["stock_units"] == 0                  # no run, no draw


def test_seller_prices_from_this_runs_product():
    m = MerchantKnowledgeBase(slug="s", name="S", zone="Z", address="A", place_id="p9", start_price=74999,
                              price_state="measured", score={"total": 60}, sim={})
    view = agents.run_view(m, "ctx-7", {"product": "iPhone 16 128GB", "list_price_inr": 69900})
    assert view.start_price == 69900 and view.price_state == "estimated" and view.sim["floor_price"] <= 69900
    assert m.start_price == 74999


def test_seller_brief_names_the_runs_product_as_what_its_stock_is_for():
    m = MerchantKnowledgeBase(slug="s", name="S", zone="Z", address="A", place_id="p9", start_price=69900,
                              score={"total": 60}, catalog_items=["Mobiles", "Tablets"], sim={})
    view = agents.run_view(m, "ctx-7", {"product": "iPhone 16 128GB", "list_price_inr": None})
    brief = agents._private_brief(view)
    assert view.start_price == 69900                                   # no lookup: the shop's own price stands
    assert brief["product_asked_about"] == "iPhone 16 128GB" and "iPhone 16 128GB" in brief["what_we_sell"]
