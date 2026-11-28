"""Registry helpers: outside-URL guard, agent card checks, search, and A2A v1.0 wire helpers."""
from __future__ import annotations

import asyncio
import ipaddress
import os
import re
import socket
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from ingestor import make_slug
from models import MerchantKnowledgeBase


# ==============================================================================
# 1. OUTSIDE-URL GUARD (stops the server being used to reach private addresses)
# ==============================================================================

class UnsafeUrlError(ValueError):
    pass


def _private_urls_allowed() -> bool:
    # Local testing only: lets two agents on one laptop register each other.
    return os.getenv("ALLOW_PRIVATE_AGENT_URLS", "").strip() == "1"


def _resolve_ips(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({info[4][0] for info in infos})


async def assert_public_url(url: str) -> str:
    """Raises UnsafeUrlError unless url is http(s) and every resolved address is public."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise UnsafeUrlError(f"Not an http(s) URL: {url!r}")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("URLs with credentials are not allowed.")
    if _private_urls_allowed():
        return url.strip()
    try:
        ips = await asyncio.to_thread(_resolve_ips, parsed.hostname)
    except OSError as exc:
        raise UnsafeUrlError(f"Cannot resolve host {parsed.hostname!r}: {exc}") from exc
    for ip in ips:
        addr = ipaddress.ip_address(ip.split("%")[0])
        if not addr.is_global:
            raise UnsafeUrlError(f"Host {parsed.hostname!r} resolves to non-public address {ip}.")
    return url.strip()


MAX_CARD_BYTES = 256 * 1024


async def fetch_external_card(http: httpx.AsyncClient, card_url: str) -> dict[str, Any]:
    """Fetches and checks an outside agent card. No redirects, size-capped, guarded."""
    await assert_public_url(card_url)
    resp = await http.get(card_url, follow_redirects=False)
    if resp.status_code != 200:
        raise ValueError(f"Agent card fetch returned HTTP {resp.status_code}.")
    if len(resp.content) > MAX_CARD_BYTES:
        raise ValueError("Agent card is larger than 256 KB.")
    card = resp.json()
    if not isinstance(card, dict):
        raise ValueError("Agent card is not a JSON object.")
    endpoint = card_endpoint(card)
    if not card.get("name") or not endpoint:
        raise ValueError("Agent card needs a name and a JSONRPC supportedInterfaces[].url.")
    await assert_public_url(endpoint)
    return card


def card_endpoint(card: dict[str, Any]) -> Optional[str]:
    """JSONRPC endpoint from a v1.0 card, falling back to the v0.3 top-level url."""
    for iface in card.get("supportedInterfaces") or []:
        if isinstance(iface, dict) and iface.get("url"):
            binding = (iface.get("protocolBinding") or "JSONRPC").upper()
            if binding == "JSONRPC":
                return iface["url"]
    url = card.get("url")
    return url if isinstance(url, str) and url else None


def external_slug(card: dict[str, Any], card_url: str) -> str:
    return "ext-" + make_slug(str(card.get("name") or "agent"), urlparse(card_url).hostname or "")


# ==============================================================================
# 2. REGISTRY SEARCH
# ==============================================================================

_STOPWORDS = {
    "a", "an", "and", "the", "or", "of", "for", "in", "on", "at", "to", "near",
    "with", "by", "is", "me", "my", "i", "buy", "want", "need", "looking",
}


def _tokens(text: str) -> list[str]:
    seen: list[str] = []
    for t in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if len(t) >= 2 and t not in _STOPWORDS and t not in seen:
            seen.append(t)
    return seen


def _hits(tokens: list[str], haystack: str) -> list[str]:
    words = set(re.findall(r"[a-z0-9]+", haystack.lower()))
    return [t for t in tokens if t in words]


def _rank_score(m: MerchantKnowledgeBase) -> float:
    # Same ranking the registry listing uses (store.list_merchants).
    return (m.gbp_richness_score * 0.65) + (m.agent_reputation_score * 7.0)


def search_registry(
    merchants: list[MerchantKnowledgeBase],
    externals: list[dict[str, Any]],
    base_url: str,
    q: str = "",
    zone: str = "",
    min_gbp: int = 0,
    limit: int = 10,
) -> dict[str, Any]:
    """
    Ranks hosted and registered agents for a query.
    Product terms must match at least once when given; zone only re-orders.
    Hosted agents are matched on their grounded knowledge base, outside agents on their card.
    """
    q_tokens = _tokens(q)
    zone_tokens = _tokens(zone)
    results: list[dict[str, Any]] = []

    for m in merchants:
        if m.gbp_richness_score < min_gbp:
            continue
        product_text = " ".join([m.name, *m.catalog_items, m.website_summary])
        place_text = " ".join([m.zone, m.address])
        matched = _hits(q_tokens, product_text + " " + place_text)
        if q_tokens and not matched:
            continue
        zone_matched = _hits(zone_tokens, place_text)
        results.append(
            {
                "slug": m.slug,
                "name": m.name,
                "hosted": True,
                "zone": m.zone,
                "agent_card_url": f"{base_url}/agents/{m.slug}/.well-known/agent-card.json",
                "a2a_endpoint": f"{base_url}/agents/{m.slug}/a2a",
                "gbp_richness_score": m.gbp_richness_score,
                "agent_reputation_score": m.agent_reputation_score,
                "matched_terms": matched,
                "zone_terms": zone_matched,
                "score": round(len(matched) * 10 + len(zone_matched) * 5 + _rank_score(m) / 10, 2),
            }
        )

    for ext in externals:
        card = ext.get("card") or {}
        skills = card.get("skills") or []
        text = " ".join(
            [str(card.get("name") or ""), str(card.get("description") or "")]
            + [
                " ".join([str(s.get("name") or ""), str(s.get("description") or ""), " ".join(s.get("tags") or [])])
                for s in skills
                if isinstance(s, dict)
            ]
        )
        matched = _hits(q_tokens, text)
        if q_tokens and not matched:
            continue
        zone_matched = _hits(zone_tokens, text)
        results.append(
            {
                "slug": ext["slug"],
                "name": card.get("name"),
                "hosted": False,
                "zone": None,
                "agent_card_url": ext["card_url"],
                "a2a_endpoint": card_endpoint(card),
                "gbp_richness_score": None,
                "agent_reputation_score": None,
                "matched_terms": matched,
                "zone_terms": zone_matched,
                "score": round(len(matched) * 10 + len(zone_matched) * 5, 2),
            }
        )

    results.sort(key=lambda r: r["score"], reverse=True)
    total = len(merchants) + len(externals)
    return {
        "query": q,
        "zone": zone,
        "terms": q_tokens,
        "searched": total,
        "matched": len(results),
        "results": results[: max(1, min(limit, 50))],
    }


# ==============================================================================
# 3. A2A v1.0 WIRE HELPERS (also read v0.3 / legacy shapes from outside agents)
# ==============================================================================

def part_text(part: dict[str, Any]) -> Optional[str]:
    if isinstance(part.get("text"), str):
        return part["text"]
    return None


def part_data(part: dict[str, Any]) -> Optional[dict[str, Any]]:
    data = part.get("data")
    if isinstance(data, dict):
        # v0.3 wraps as {"kind": "data", "data": {...}}; v1.0 is {"data": {...}}
        return data
    return None


def task_from_rpc(rpc_resp: dict[str, Any]) -> dict[str, Any]:
    """v1.0 result is {"task": {...}}; v0.3 result is the task itself."""
    result = rpc_resp.get("result") or {}
    if isinstance(result.get("task"), dict):
        return result["task"]
    return result


def quote_from_task(task: dict[str, Any]) -> dict[str, Any]:
    """First data part of the first artifact; falls back to the legacy artifact.data shape."""
    for artifact in task.get("artifacts") or []:
        if not isinstance(artifact, dict):
            continue
        for part in artifact.get("parts") or []:
            data = part_data(part) if isinstance(part, dict) else None
            if data is not None:
                return dict(data)
        if isinstance(artifact.get("data"), dict):
            return dict(artifact["data"])
    return {}


def is_own_endpoint(url: str, base_url: str) -> bool:
    """True only for endpoints this server hosts. Keys are never sent anywhere else."""
    return (url or "").startswith(f"{base_url}/agents/")
