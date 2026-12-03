"""Exchange rates for the agent's wallet: live European Central Bank reference rates, read once a day, with their source.

A wallet holds SI coins, US dollars or a local currency. A place prices in its own currency. When the two differ, the
agent converts at these rates, and the screen says which rate, from where and of which day. A currency the bank does not
publish falls back to our fixed reference table, labelled as such; nothing is ever shown as live that isn't.
"""
from __future__ import annotations

import time
from typing import Optional

import httpx

FX_URL = "https://api.frankfurter.dev/v1/latest?base=USD"
SOURCE_LIVE = "European Central Bank reference rate"
SOURCE_FIXED = "our fixed reference rate, not live"
FIXED = {"USD": 1, "SGD": 1.33, "INR": 84, "EUR": 0.92, "GBP": 0.79, "AED": 3.67, "AUD": 1.52, "CAD": 1.38, "JPY": 150,
         "HKD": 7.8, "MYR": 4.6, "THB": 35, "IDR": 15800, "CNY": 7.2, "CHF": 0.88, "NZD": 1.66, "SAR": 3.75, "PHP": 57,
         "VND": 25000, "KRW": 1350, "ZAR": 18, "BRL": 5.6, "MXN": 18, "UZS": 12700}


def fixed() -> dict:
    return {"base": "USD", "rates": dict(FIXED), "live": {}, "date": None, "source": SOURCE_FIXED, "fixed_source": SOURCE_FIXED}


async def usd_rates(http: httpx.AsyncClient, store, today: Optional[str] = None) -> dict:
    """1 USD in each currency. Live rates are kept for the day; a currency without one keeps its fixed rate, flagged."""
    today = today or time.strftime("%Y-%m-%d")
    key = f"fx:usd:{today}"
    kept = store.get(key)
    if kept:
        return kept
    out = fixed()
    try:
        r = await http.get(FX_URL, timeout=8.0)
        body = r.json() if r.status_code == 200 else {}
        live = {k: float(v) for k, v in (body.get("rates") or {}).items() if isinstance(v, (int, float)) and v > 0}
    except (httpx.HTTPError, ValueError):
        live = {}
    if not live:
        return out   # not kept: the next ask tries the bank again
    live["USD"] = 1.0
    out = {"base": "USD", "rates": {**FIXED, **live}, "live": {k: True for k in live}, "date": body.get("date"),
           "source": SOURCE_LIVE, "fixed_source": SOURCE_FIXED, "read_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    store.put(key, out)
    return out
