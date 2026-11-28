"""The one Claude wrapper. Every agent's model call goes through ask_json, metered and capped."""
from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any, Optional

import anthropic

# Anirudh, 28 Nov: "Don't use Opus... slightly cheaper model".
BUYER_MODEL = "claude-sonnet-5-5"   # the person's agent: intent, turns, decision
WORKER_MODEL = "claude-haiku-5-5"   # business agents, website reading, list-price lookup

# $ per 1M tokens (input, output). Haiku 5.5 price holds for prompts up to 100K tokens; ours are far smaller.
PRICES: dict[str, tuple[float, float]] = {
    BUYER_MODEL: (2.0, 10.0),
    WORKER_MODEL: (0.10, 0.50),
}

DEFAULT_CAP_USD = 5.0  # per scan or run; the day's cap across everything is DAILY_CAP_USD in main.py
WEB_SEARCH_USD = 0.01  # $10 per 1,000 searches
WEB_SEARCH_TOOL = {"type": "web_search_20260209", "name": "web_search", "max_uses": 3}


class SpendCapReached(RuntimeError):
    pass


class ModelError(RuntimeError):
    pass


class SpendMeter:
    """Model spend for one scan or one run, read from each call's usage record."""

    def __init__(self) -> None:
        self.dollars = 0.0
        self.calls = 0

    def add(self, model: str, usage: Any) -> None:
        p_in, p_out = PRICES[model]
        tokens_in = (
            (getattr(usage, "input_tokens", 0) or 0)
            + (getattr(usage, "cache_read_input_tokens", 0) or 0)
            + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
        )
        tokens_out = getattr(usage, "output_tokens", 0) or 0
        stu = getattr(usage, "server_tool_use", None)
        searches = (getattr(stu, "web_search_requests", 0) or 0) if stu is not None else 0
        self.dollars += tokens_in / 1e6 * p_in + tokens_out / 1e6 * p_out + searches * WEB_SEARCH_USD
        self.calls += 1

    def over_cap(self, cap: float = DEFAULT_CAP_USD) -> bool:
        return self.dollars > cap


_client: Optional[Any] = None


def client() -> Any:
    global _client
    if _client is None:
        # A call that hangs must fail in bounded time: a run lives inside one request with a hard time limit.
        _client = anthropic.AsyncAnthropic(timeout=75.0, max_retries=1)  # reads ANTHROPIC_API_KEY from the environment
    return _client


async def ask_json(
    system: str,
    prompt: str,
    schema: dict,
    *,
    model: str,
    meter: SpendMeter,
    effort: str = "low",
    max_tokens: int = 4000,
    cap: float = DEFAULT_CAP_USD,
    tools: Optional[list] = None,
) -> dict:
    """One structured-output call. Retries once on unreadable JSON; refusals raise ModelError."""
    if os.getenv("DEMO_FAKE_LLM") == "1":
        await asyncio.sleep(float(os.getenv("DEMO_FAKE_DELAY", "0")))  # test-only: lets a walk see the in-between
        return fake_reply(system, prompt, schema)
    last_reason = ""
    for _ in range(2):
        if meter.over_cap(cap):
            raise SpendCapReached(f"Spend cap of ${cap:.2f} reached (${meter.dollars:.2f} used).")
        kwargs = {}
        if tools:
            kwargs["tools"] = tools
        resp = await client().messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            **kwargs,
        )
        meter.add(model, resp.usage)
        if resp.stop_reason == "refusal":
            raise ModelError("The model declined this request.")
        texts = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
        text = texts[-1] if texts else ""  # with tools, the JSON answer is the last text block
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                return data
            last_reason = "reply was not a JSON object"
        except json.JSONDecodeError:
            last_reason = f"reply was not valid JSON (stop: {resp.stop_reason})"
    raise ModelError(last_reason)


# ---------------------------------------------------------------- test switch (DEMO_FAKE_LLM=1), never for the demo

def _num(pattern: str, text: str) -> Optional[int]:
    m = re.search(pattern, text)
    return int(m.group(1)) if m else None


def _blank(schema: dict) -> Any:
    t = schema.get("type")
    t = [x for x in t if x != "null"][0] if isinstance(t, list) else t
    if "null" in (schema.get("type") or []) and t != "array":
        return None
    return {"string": "", "integer": 0, "number": 0, "boolean": False, "array": [],
            "object": {k: _blank(v) for k, v in schema.get("properties", {}).items()}}.get(t)


def fake_reply(system: str, prompt: str, schema: dict) -> dict:
    props = schema.get("properties", {})
    if "reply_text" in props:  # a business agent
        start = _num(r'"starting_price_inr": (\d+)', system) or 74999
        floor = _num(r'"lowest_price_we_accept_inr": (\d+)', system) or start
        offer = _num(r'"offer_inr": (\d+)', prompt)
        rnd = _num(r'"round": (\d+)', prompt) or 1
        quote = start if not offer else max(floor, offer, start - 900 * rnd)
        return {"reply_text": f"Yes, we have it sealed with GST invoice. Best I can do is ₹{quote:,}, ready today 6 pm.",
                "has_it": True, "units": 1, "quote_inr": quote, "ready_by": "today 6 pm",
                "terms": ["sealed box", "GST invoice", "official warranty"], "final": rnd >= 3, "decline_reason": None}
    if "action" in props:  # the buyer's turn
        cap = _num(r"Aim at or below ₹(\d+)", system.replace(",", "")) or 72000
        if '"conversation_so_far": []' in prompt:
            return {"text": "Hi, do you have the phone in stock? What's your best price, and can it be ready by Saturday?",
                    "action": "ask", "offer_inr": None}
        return {"text": f"Could you do ₹{cap - 1000:,}? I can pick it up today.", "action": "counter", "offer_inr": cap - 1000}
    if "winner_slug" in props:  # the decision
        convs = json.loads(prompt).get("conversations", [])
        offers = [c for c in convs if c.get("status") == "offer" and c.get("best_quote")]
        best = min(offers, key=lambda c: c["best_quote"]) if offers else None
        return {"winner_slug": best["slug"] if best else None,
                "why": f"{best['name']} gave the lowest price, ₹{best['best_quote']:,}, sealed with GST invoice." if best else "No offers.",
                "others": [{"slug": c["slug"], "why_not": "Higher final price." if c.get("best_quote") else "No offer."}
                           for c in convs if not best or c["slug"] != best["slug"]],
                "must_haves_met": True, "missing_must_haves": [], "deal_breaker_hit": False,
                "recommendation": "Approve this price, or counter a little lower."}
    if "list_price_inr" in props:
        return {"product": "Pixel 9 Pro 256GB", "list_price_inr": 74999, "source_url": "https://example.test", "as_of": "2026-11-28"}
    return _blank(schema)
