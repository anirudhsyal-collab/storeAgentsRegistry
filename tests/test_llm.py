import json
from types import SimpleNamespace as NS

import pytest

import llm
from llm import BUYER_MODEL, WORKER_MODEL, SpendCapReached, SpendMeter, ask_json


def usage(i, o):
    return NS(input_tokens=i, output_tokens=o, cache_read_input_tokens=0, cache_creation_input_tokens=0)


class FakeMessages:
    def __init__(self, text, stop_reason="end_turn"):
        self.text, self.stop_reason, self.calls = text, stop_reason, []

    async def create(self, **kw):
        self.calls.append(kw)
        return NS(content=[NS(type="text", text=self.text)], stop_reason=self.stop_reason, usage=usage(100, 10))


def fake_client(text, stop_reason="end_turn"):
    return NS(messages=FakeMessages(text, stop_reason))


def test_meter_prices_by_model():
    m = SpendMeter()
    m.add(BUYER_MODEL, usage(1_000_000, 100_000))
    assert m.dollars == pytest.approx(3.0)
    h = SpendMeter()
    h.add(WORKER_MODEL, usage(1_000_000, 100_000))
    assert h.dollars == pytest.approx(0.15)


async def test_ask_json_refuses_past_cap(monkeypatch):
    c = fake_client("{}")
    monkeypatch.setattr(llm, "_client", c)
    m = SpendMeter()
    m.dollars = llm.DEFAULT_CAP_USD + 0.01  # $5 per scan or run since 28 Nov
    with pytest.raises(SpendCapReached):
        await ask_json("s", "p", {"type": "object"}, model=WORKER_MODEL, meter=m)
    assert c.messages.calls == []


async def test_ask_json_parses_structured_output(monkeypatch):
    c = fake_client(json.dumps({"ok": True}))
    monkeypatch.setattr(llm, "_client", c)
    m = SpendMeter()
    out = await ask_json("s", "p", {"type": "object"}, model=WORKER_MODEL, meter=m)
    assert out == {"ok": True}
    assert m.dollars > 0
    kw = c.messages.calls[0]
    assert kw["model"] == WORKER_MODEL
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["output_config"]["effort"] == "low"
    assert "temperature" not in kw and "thinking" not in kw


async def test_ask_json_refusal_raises_model_error(monkeypatch):
    monkeypatch.setattr(llm, "_client", fake_client("", stop_reason="refusal"))
    with pytest.raises(llm.ModelError):
        await ask_json("s", "p", {"type": "object"}, model=WORKER_MODEL, meter=SpendMeter())
