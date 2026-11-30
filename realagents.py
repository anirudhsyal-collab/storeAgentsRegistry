"""Real agents on the open web: does each business publish an A2A agent card, and a real conversation with a live public agent.

Everything read here is outside data: shown, never obeyed. No model is called, so this costs nothing.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import time
from typing import Optional
from urllib.parse import urlparse

import httpx

from registry import UnsafeUrlError, _resolve_ips, assert_public_url

CARD_PATH = "/.well-known/agent-card.json"   # where the A2A standard says a business publishes its agent
MAX_BYTES = 128 * 1024
TIMEOUT = 5.0
TALK_BYTES = 1024 * 1024   # a business agent's answer (rooms with live offers) can run past 128 KB; still capped
# Live public agents listed in open A2A directories. Only ones that answer without a login are kept here.
PUBLIC_AGENTS = [{"card": "https://flightlogic.co.uk/.well-known/agent-card.json", "kind": "travel"}]


def card_url_for(site: str) -> Optional[str]:
    u = urlparse((site or "").strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        return None
    return f"https://{u.hostname}{CARD_PATH}"


async def pin(url: str) -> tuple:
    """Resolve once, refuse any non-public address, and connect to that same address (no second lookup to rebind)."""
    await assert_public_url(url)
    u = urlparse(url)
    ips = await asyncio.to_thread(_resolve_ips, u.hostname)
    for ip in ips:
        if not ipaddress.ip_address(ip.split("%")[0]).is_global:
            raise UnsafeUrlError("non-public address")
    ip = next((x for x in ips if ":" not in x), ips[0])   # IPv4 first: the hosted functions have no IPv6 route out
    host = f"[{ip}]" if ":" in ip else ip
    return (u._replace(netloc=host + (f":{u.port}" if u.port else "")).geturl(),
            {"Host": u.hostname}, {"sni_hostname": u.hostname})


async def _fetch(http: httpx.AsyncClient, method: str, url: str, extra_headers: Optional[dict] = None,
                 max_bytes: int = MAX_BYTES, total: float = TIMEOUT * 2.5, **kw) -> Optional[bytes]:
    """At most MAX_BYTES, within a total time limit, from the checked address only."""
    target, headers, ext = await pin(url)
    if extra_headers:
        headers = {**headers, **extra_headers}

    async def go():
        async with http.stream(method, target, headers=headers, extensions=ext, follow_redirects=False, **kw) as r:
            if r.status_code != 200 or int(r.headers.get("content-length") or 0) > max_bytes:
                return None
            got = bytearray()
            async for chunk in r.aiter_bytes():
                got += chunk
                if len(got) > max_bytes:
                    return None
            return bytes(got)
    return await asyncio.wait_for(go(), timeout=total)


async def _get_json(http: httpx.AsyncClient, url: str) -> Optional[dict]:
    raw = await _fetch(http, "GET", url, timeout=TIMEOUT)
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def read_card(card: dict) -> Optional[dict]:
    """The parts of a card we show, or None if it isn't an agent card."""
    if not isinstance(card.get("name"), str) or not isinstance(card.get("skills"), list):
        return None
    end = card.get("url") or next((i.get("url") for i in card.get("supportedInterfaces") or [] if isinstance(i, dict)), None)
    return {"name": card["name"][:80], "about": str(card.get("description") or "")[:240],
            "endpoint": end if isinstance(end, str) and end.startswith("https://") else None,
            "skills": [str(s.get("name") or s.get("id"))[:60] for s in card["skills"][:12] if isinstance(s, dict)],
            "login": bool(card.get("security"))}


async def check_site(http: httpx.AsyncClient, site: str) -> dict:
    url = card_url_for(site)
    if not url:
        return {"site": site, "checked": None, "found": False, "why": "no website"}
    try:
        card = await _get_json(http, url)
    except (UnsafeUrlError, httpx.HTTPError, OSError, asyncio.TimeoutError):
        return {"site": site, "checked": url, "found": False, "why": "no answer"}
    got = read_card(card) if card else None
    return {"site": site, "checked": url, "found": bool(got), "why": None if got else "no agent card", **({"card": got} if got else {})}


async def check_all(http: httpx.AsyncClient, sites: list) -> list:
    gate = asyncio.Semaphore(10)

    async def one(s):
        async with gate:
            return await check_site(http, s)
    return await asyncio.gather(*(one(s) for s in sites))


async def send(http: httpx.AsyncClient, endpoint: str, data: dict) -> dict:
    """One A2A message/send with a data part; returns the agent's answer as text or data."""
    rpc = {"jsonrpc": "2.0", "id": "1", "method": "message/send",
           "params": {"message": {"role": "user", "messageId": f"am-{int(time.time() * 1000)}", "kind": "message",
                                  "parts": [{"kind": "data", "data": data}]}}}
    raw = await _fetch(http, "POST", endpoint, json=rpc, timeout=12.0)
    body = json.loads(raw) if raw else {}
    if body.get("error"):
        return {"ok": False, "error": str(body["error"].get("message") or "error")[:200], "raw_sent": _tidy(rpc), "raw_got": _tidy(body)}
    res = body.get("result") or {}
    parts = [p for a in res.get("artifacts") or [] for p in a.get("parts") or []] or ((res.get("status") or {}).get("message") or {}).get("parts") or []
    out = []
    for p in parts:
        if p.get("kind") == "data" or "data" in p:
            out.append(p.get("data"))
        elif isinstance(p.get("text"), str):
            try:
                out.append(json.loads(p["text"]))
            except ValueError:
                out.append(p["text"][:600])
    return {"ok": True, "state": (res.get("status") or {}).get("state"), "answer": out[0] if len(out) == 1 else out,
            "raw_sent": _tidy(rpc), "raw_got": _tidy(body)}


def nearest_airports(answer) -> list:
    found = answer if isinstance(answer, dict) else next((x for x in answer or [] if isinstance(x, dict) and "results" in x), {})
    keep = []
    for a in (found.get("results") or found.get("airports") or [])[:3]:
        if isinstance(a, dict):
            km = a.get("distanceKm") if isinstance(a.get("distanceKm"), (int, float)) else (a["distanceMi"] * 1.609 if isinstance(a.get("distanceMi"), (int, float)) else None)
            keep.append({"name": str(a.get("name") or "")[:80], "iata": str(a.get("iata") or "")[:4], "km": round(km) if km is not None else None})
    return keep


async def talk_public(http: httpx.AsyncClient, lat: float, lon: float) -> dict:
    """A real conversation with a live public agent: your agent asks which airports are nearest the area it shopped."""
    a = PUBLIC_AGENTS[0]
    t0 = time.time()
    try:
        card = read_card(await _get_json(http, a["card"]) or {})
        if not card or not card["endpoint"]:
            return {"ok": False, "card": a["card"], "why": "its card did not load"}
        ask = {"skillId": "find_nearest_airports", "lat": round(lat, 4), "lon": round(lon, 4)}
        ans = await send(http, card["endpoint"], ask)
    except (UnsafeUrlError, httpx.HTTPError, OSError, ValueError, asyncio.TimeoutError) as exc:
        return {"ok": False, "card": a["card"], "why": f"it did not answer ({type(exc).__name__})"}
    return {"ok": ans.get("ok", False), "card": a["card"], "agent": card, "asked": ask,
            "airports": nearest_airports(ans.get("answer")) if ans.get("ok") else [], "error": ans.get("error"),
            "ms": round((time.time() - t0) * 1000)}


# ---------------------------------------------------------------- a full conversation with a live seller agent

HOTEL_CARD = "https://iquota.io/.well-known/agent-card.json"
TEST_GUEST = {"guest_name": "Test Guest", "guest_email": "test@example.com"}   # the demo property sends no email and books no stay


def _rpc(i: int, payload, as_data: bool = False) -> dict:
    """The A2A envelope: one JSON-RPC message/send. The request goes the way the agent's card asks: JSON text,
    a data part, or plain words (a str payload)."""
    part = ({"kind": "text", "text": payload} if isinstance(payload, str) else
            {"kind": "data", "data": payload} if as_data else {"kind": "text", "text": json.dumps(payload)})
    return {"jsonrpc": "2.0", "id": str(i), "method": "message/send",
            "params": {"message": {"role": "user", "kind": "message", "messageId": f"am-{int(time.time() * 1000)}-{i}",
                                   "parts": [part]}}}


def _short_key(v):
    return (v[:10] + "…") if isinstance(v, str) and len(v) > 14 else v


def _tidy(x, depth=0):
    """A readable copy of a raw message: one-time codes shortened, long lists cut, nothing reworded."""
    if isinstance(x, dict):
        return {k: (_short_key(v) if k in ("rate_key", "messageId") else _tidy(v, depth + 1)) for k, v in x.items()
                if k not in ("photos", "image", "demo_note")}
    if isinstance(x, list):
        return [_tidy(v, depth + 1) for v in x[:3]] + ([f"… {len(x) - 3} more"] if len(x) > 3 else [])
    if isinstance(x, str) and len(x) > 700:
        return x[:700] + f"… ({len(x) - 700} more characters)"
    return x


def _rpc_v1(i: int, payload, as_data: bool = False) -> dict:
    """The same message in A2A 1.0: SendMessage, ROLE_USER, parts without a kind."""
    part = {"text": payload} if isinstance(payload, str) else {"data": payload} if as_data else {"text": json.dumps(payload)}
    return {"jsonrpc": "2.0", "id": str(i), "method": "SendMessage",
            "params": {"message": {"role": "ROLE_USER", "messageId": f"am-{int(time.time() * 1000)}-{i}", "parts": [part]}}}


async def exchange(http: httpx.AsyncClient, endpoint: str, i: int, payload, as_data: bool = False, v1: bool = False) -> dict:
    """One message each way. v1: the agent speaks A2A 1.0 (its card lists protocolVersion 1.0 only, or 0.3 is refused)."""
    sent = _rpc_v1(i, payload, as_data) if v1 else _rpc(i, payload, as_data)
    raw = await _fetch(http, "POST", endpoint, extra_headers={"A2A-Version": "1.0"} if v1 else None, max_bytes=TALK_BYTES, total=25.0, json=sent, timeout=20.0)
    body = json.loads(raw) if raw else {}
    res = body.get("result") or {}
    res = res.get("message") or res.get("task") or res if isinstance(res, dict) else {}
    parts = res.get("parts") or ((res.get("status") or {}).get("message") or {}).get("parts") or [
        p for a in res.get("artifacts") or [] for p in a.get("parts") or []]
    text = " ".join(str(p.get("text"))[:600] for p in parts if isinstance(p.get("text"), str))
    data = next((p.get("data") for p in parts if isinstance(p.get("data"), dict)), {})
    return {"payload": payload, "text": text or str((body.get("error") or {}).get("message") or ""), "data": data,
            "raw_sent": _tidy(sent), "raw_got": _tidy(body)}


def _when(days: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + days * 86400))


async def talk_hotel(http: httpx.AsyncClient) -> dict:
    """Your agent and a real hotel agent: find it, search, confirm a rate, try to book without your yes. Test property only."""
    t0 = time.time()
    try:
        raw_card = await _get_json(http, HOTEL_CARD) or {}
        card = read_card(raw_card)
        if not card or not card["endpoint"]:
            return {"ok": False, "why": "its card did not load"}
        end, turns = card["endpoint"], []
        ask = {"skill": "search_hotels", "destination": "demo", "checkin": _when(90), "checkout": _when(92), "adults": 2}
        turns.append(await exchange(http, end, 1, ask))
        hotels = turns[0]["data"].get("results") or []
        opts = sorted((o for h in hotels[:1] for o in h.get("options") or []), key=lambda o: o.get("total_price") or 1e9)
        if opts:
            turns.append(await exchange(http, end, 2, {"skill": "check_rate", "rate_key": opts[0]["rate_key"]}))
            turns.append(await exchange(http, end, 3, {"skill": "book_hotel", "rate_key": opts[0]["rate_key"], **TEST_GUEST}))
    except (UnsafeUrlError, httpx.HTTPError, OSError, ValueError, asyncio.TimeoutError) as exc:
        return {"ok": False, "why": f"it did not answer ({type(exc).__name__})"}
    h = hotels[0] if hotels else {}
    for o in opts:   # outside values shown on the page: numbers as numbers, a currency as three letters
        o["total_price"] = float(o["total_price"]) if isinstance(o.get("total_price"), (int, float)) else None
        o["currency"] = o["currency"] if isinstance(o.get("currency"), str) and len(o["currency"]) == 3 and o["currency"].isalpha() else ""
    if not isinstance(h.get("stars"), int):
        h = {**h, "stars": None}
    return {"ok": bool(turns and turns[0]["text"]), "ms": round((time.time() - t0) * 1000),
            "card_url": HOTEL_CARD, "card": {**card, "pays": "at the property"} ,
            "hotel": {k: h.get(k) for k in ("name", "stars", "city", "country", "demo")},
            "options": [{k: o.get(k) for k in ("room", "board", "rate_plan", "total_price", "currency", "refundable", "free_cancellation_until", "rooms_left")} for o in opts[:5]],
            "turns": [{k: t[k] for k in ("payload", "text", "raw_sent", "raw_got")} | {"booked": t["data"].get("booked"),
                       "confirmation_required": t["data"].get("confirmation_required")} for t in turns],
            "checkin": ask["checkin"], "checkout": ask["checkout"]}
