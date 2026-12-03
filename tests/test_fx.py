"""The wallet's currency: live rates with their source, and the rule that stops a payment in a currency it doesn't hold."""
import asyncio

import httpx

import fx
import journey
from store import RegistryStore


def test_live_rates_are_kept_for_the_day_and_named(tmp_path):
    st = RegistryStore(str(tmp_path / "s.db"))
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(200, json={"base": "USD", "date": "2026-12-02", "rates": {"INR": 92.99, "SGD": 1.2947}})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as h:
            a = await fx.usd_rates(h, st, "2026-12-03")
            b = await fx.usd_rates(h, st, "2026-12-03")
            return a, b
    a, b = asyncio.run(go())
    assert a["rates"]["INR"] == 92.99 and a["rates"]["USD"] == 1.0 and a["live"]["INR"] and "UZS" not in a["live"]
    assert a["rates"]["UZS"] == fx.FIXED["UZS"]        # unpublished: the fixed table, flagged as not live
    assert a["source"] == fx.SOURCE_LIVE and a["date"] == "2026-12-02" and b == a and len(calls) == 1


def test_a_failed_read_says_fixed_and_is_not_kept(tmp_path):
    st = RegistryStore(str(tmp_path / "s.db"))

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))) as h:
            return await fx.usd_rates(h, st, "2026-12-03")
    got = asyncio.run(go())
    assert got["source"] == fx.SOURCE_FIXED and got["live"] == {} and st.get("fx:usd:2026-12-03") is None


def test_paying_in_another_currency_is_a_rule_only_when_set():
    tk = {"last": {"payment": ["card", "SI wallet"]}}
    pp = {"breakers": ["cash only", "another currency"], "wallet_currency": "USD", "currency": "INR"}
    assert journey.broken_rules(tk, pp) == ["another currency"]
    assert journey.broken_rules(tk, {**pp, "wallet_currency": "INR"}) == []         # holds the place's currency
    assert journey.broken_rules(tk, {**pp, "wallet_currency": "SI"}) == []          # SI coins settle in any currency
    assert journey.broken_rules(tk, {**pp, "breakers": ["cash only"]}) == []        # converting is allowed by default
    assert journey.clean_passport({})["breakers"] == ["cash only", "full prepayment"]
    assert journey.clean_passport({"wallet_currency": "INR"})["wallet_currency"] == "INR"
    assert journey.clean_passport({"wallet_currency": "XYZ"})["wallet_currency"] == "SI"
    assert journey.rule_words(["another currency"]) == "pay in a currency your wallet doesn't hold"
