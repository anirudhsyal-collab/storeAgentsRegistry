"""Can a shopper's agent find this business? Three doors, read live, each with its evidence and the one fix.

1. Its listing: what a shopper's assistant reads first (Google's listing: name, address, rating, the website it points to).
2. Its website: who gets in (shopper agents, AI indexes, a crawler that claims to be Googlebot), what robots.txt allows,
   and what the page tells a machine (schema.org facts, llms.txt).
3. Its agent: a card at the standard address, our entry checks, and whether the public A2A registry lists it.

Everything is a read. Website text is data, never instructions. Every fetch goes to a checked public address only.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

import directory
from realagents import pin
from registry import UnsafeUrlError

MAX_BYTES = 600_000
TIMEOUT = 8.0

# Who knocks on the website. Each is how that visitor really names itself; the Googlebot one says plainly it isn't Google's.
VISITORS = [
    {"key": "ours", "who": "Our shopper agent", "kind": "shopper agent",
     "ua": "AgentMarket/1.0 (shopping agent; +https://agent-market-phi.vercel.app)"},
    {"key": "chatgpt", "who": "ChatGPT, browsing for a shopper", "kind": "shopper agent", "robots": "ChatGPT-User",
     "ua": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot"},
    {"key": "claude", "who": "Claude, browsing for a shopper", "kind": "shopper agent", "robots": "Claude-User",
     "ua": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-User/1.0; +Claude-User@anthropic.com)"},
    {"key": "perplexity", "who": "Perplexity, browsing for a shopper", "kind": "shopper agent", "robots": "Perplexity-User",
     "ua": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Perplexity-User/1.0; +https://perplexity.ai/perplexity-user)"},
    {"key": "gptbot", "who": "GPTBot, building ChatGPT's index", "kind": "AI index", "robots": "GPTBot",
     "ua": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)"},
    {"key": "googlebot", "who": "A crawler calling itself Googlebot", "kind": "claimed search crawler", "robots": "Googlebot",
     "ua": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
     "note": "Sent from our address, not Google's. Hosts that check refuse it; readiness scanners like Lumar send this."},
]
ROBOT_NAMES = ["GPTBot", "ChatGPT-User", "OAI-SearchBot", "ClaudeBot", "Claude-User", "PerplexityBot", "Perplexity-User", "Google-Extended", "Googlebot"]
BUSINESS_TYPES = re.compile(r"(LocalBusiness|Organization|Store|Restaurant|Product|Offer|Service|HomeAndConstructionBusiness|ProfessionalService|"
                            r"Hotel|LodgingBusiness|FoodEstablishment|Corporation|WebSite|FAQPage|AggregateRating|Review|PostalAddress)$")

HOSTS = [("hcdn", "Hostinger"), ("cloudflare", "Cloudflare"), ("akamai", "Akamai"), ("vercel", "Vercel"), ("netlify", "Netlify"),
         ("cloudfront", "Amazon CloudFront"), ("gws", "Google"), ("shopify", "Shopify"), ("wix", "Wix"), ("squarespace", "Squarespace"), ("litespeed", "LiteSpeed")]
PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
PLACES_MASK = "places.location,places.id,places.displayName,places.formattedAddress,places.websiteUri,places.googleMapsUri,places.rating,places.userRatingCount,places.businessStatus,places.primaryTypeDisplayName"
REGISTRY_URL = "https://a2aregistry.org/api/agents"


def site_from(typed: str) -> Optional[str]:
    """A typed website (evasdesigns.in, https://www.evasdesigns.in/a2a/) as its host, or None if it isn't one."""
    t = (typed or "").strip().lower()
    if not t or " " in t:
        return None
    if not t.startswith(("http://", "https://")):
        t = "https://" + t
    host = urlparse(t).hostname or ""
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}", host):
        return None
    return host[4:] if host.startswith("www.") else host


async def knock(http: httpx.AsyncClient, url: str, ua: str, hops: int = 3) -> dict:
    """One visit as one visitor: status, where it ended, and the body (capped). Redirects are followed by hand, each re-checked."""
    for _ in range(hops + 1):
        try:
            target, headers, ext = await pin(url)
        except (UnsafeUrlError, OSError, ValueError) as e:
            return {"status": None, "url": url, "said": f"not a public address ({e})"[:120], "body": b""}
        headers = {**headers, "User-Agent": ua, "Accept": "text/html,application/json;q=0.9,*/*;q=0.5"}
        try:
            async def go():
                async with http.stream("GET", target, headers=headers, extensions=ext, follow_redirects=False) as r:
                    got = bytearray()
                    if r.status_code < 300:
                        async for chunk in r.aiter_bytes():
                            got += chunk
                            if len(got) > MAX_BYTES:
                                break
                    return r.status_code, r.headers, bytes(got[:MAX_BYTES])
            code, hdrs, body = await asyncio.wait_for(go(), timeout=TIMEOUT)
        except (httpx.HTTPError, asyncio.TimeoutError, OSError) as e:
            return {"status": None, "url": url, "said": "no answer" if isinstance(e, asyncio.TimeoutError) else type(e).__name__, "body": b""}
        if code in (301, 302, 303, 307, 308) and hdrs.get("location"):
            url = urljoin(url, hdrs["location"])
            continue
        return {"status": code, "url": url, "server": hdrs.get("server", ""), "type": hdrs.get("content-type", ""), "body": body}
    return {"status": None, "url": url, "said": "too many redirects", "body": b""}


CHALLENGE = re.compile(rb"(Just a moment|Checking your browser|cf-chl|captcha|Attention Required|Access denied)", re.I)


def verdict_of(k: dict) -> str:
    """let in / turned away / challenged / no answer, from what came back (a 200 that is a bot challenge is not a welcome)."""
    s = k.get("status")
    if s is None:
        return "no answer"
    if s == 200:
        return "challenged" if CHALLENGE.search(k["body"][:4000]) and len(k["body"]) < 20000 else "let in"
    if s == 429:
        return "slowed down"
    return "turned away"


def facts_on_page(html: bytes) -> dict:
    """What the home page tells a machine: its title, schema.org types, and whether it names a phone and an address."""
    text = html.decode("utf-8", "replace")
    title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    types: list = []

    def walk(x):
        if isinstance(x, dict):
            t = x.get("@type")
            for one in (t if isinstance(t, list) else [t]):
                if isinstance(one, str) and BUSINESS_TYPES.search(one) and one not in types:
                    types.append(one)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for block in re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", text, re.I | re.S)[:20]:
        try:
            walk(json.loads(block.strip()))
        except ValueError:
            continue
    clean = re.sub(r"\s+", " ", (title.group(1) if title else "")).strip()
    return {"title": re.sub(r"&amp;", "&", clean)[:120], "types": types[:12]}


def robots_rules(txt: str, base: str) -> list:
    """For each AI visitor, whether robots.txt lets it read the home page. Only names the file actually mentions, plus everyone (*)."""
    rp = RobotFileParser()
    rp.parse(txt.splitlines())
    low = txt.lower()
    out = []
    for name in ROBOT_NAMES:
        if name.lower() in low:
            out.append({"who": name, "allowed": rp.can_fetch(name, base + "/")})
    out.append({"who": "everyone else (*)", "allowed": rp.can_fetch("SomeOtherAgent", base + "/")})
    return out


def brand_of(site: str) -> str:
    """The brand word in a site: evasdesigns.in -> evasdesigns."""
    return re.sub(r"[^a-z0-9]", "", directory.site_of(site).split(".")[0])


def is_theirs(p: dict, site: str) -> str:
    """'yours' when the listing points to the site, 'likely' when its name carries the brand word, else ''."""
    if directory.site_of(urlparse(p.get("website") or "").hostname or "") == directory.site_of(site):
        return "yours"
    name = re.sub(r"[^a-z0-9]", "", (p.get("name") or "").lower())
    b = brand_of(site)
    return "likely" if len(b) >= 4 and (b in name or (len(name) >= 5 and name in b)) else ""


async def read_listing(http: httpx.AsyncClient, query: str, site: str = "", near: Optional[tuple] = None) -> dict:
    """Google's listing for the business: one text search, the first match. Paid per call; the caller keeps the answer."""
    key = os.getenv("GOOGLE_PLACES_API_KEY")
    if not key:
        return {"state": "unread", "why": "our listing reader isn't switched on here"}
    try:
        body = {"textQuery": query[:120], "pageSize": 5}
        if near:   # Google ranks by where the search comes from: search near the person, never near our server
            body["locationBias"] = {"circle": {"center": {"latitude": near[0], "longitude": near[1]}, "radius": 50000.0}}
        r = await http.post(PLACES_URL, json=body,
                            headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": PLACES_MASK}, timeout=12)
        r.raise_for_status()
        got = r.json().get("places") or []
    except (httpx.HTTPError, ValueError):
        return {"state": "unread", "why": "Google's listings didn't answer"}
    if not got:
        return {"state": "missing", "query": query}
    rows = [_row(p) for p in got]
    # a name-only match counts only near the person: "Iquota Homes" in Lagos is not iQuota for someone in Gurugram
    close = lambda r: bool(near) and r.get("lat") is not None and km(near, (r["lat"], r["lon"])) <= LIKELY_KM   # unknown place: never sure
    best = next((r for r in rows if is_theirs(r, site) == "yours"), None) or next((r for r in rows if is_theirs(r, site) and close(r)), None)
    if not best:
        return {"state": "unsure", "query": query, "closest": rows[0], "rows": rows}
    return {"state": "found", "query": query, "match": is_theirs(best, site), "rows": rows, **best}


def queries_for(title: str, site: str) -> list:
    """What to search Google's listings for: the part of the title that is the brand's name (else the whole title), then the brand word."""
    t = " ".join(re.sub(r"[®™©]", "", title or "").split())
    b = brand_of(site)
    named = next((x.strip() for x in re.split(r"\s[|·–—-]\s|,\s", t) if len(b) >= 4 and re.sub(r"[^a-z0-9]", "", x.lower()).startswith(b)), "")
    out = [x for x in (named or t, b) if x and len(x) > 2]   # the part of the title that is the brand's own name is the best search
    return list(dict.fromkeys(x.lower() for x in out))[:2]


async def find_listing(http: httpx.AsyncClient, title: str, site: str, near: Optional[tuple] = None, place: str = "") -> dict:
    """Tries the title, then the brand word; stops at the first listing that is theirs. At most two paid searches."""
    last = {"state": "missing", "query": site}
    for q in queries_for(title, site):
        got = await read_listing(http, q, site, near)
        if got["state"] in ("found", "unread"):
            return {**got, "near": place}
        last = got if got["state"] == "unsure" or last["state"] == "missing" else last
    return {**last, "near": place}


LIKELY_KM = 300
VERSION = "3"   # in the kept key: a change in how a business is read discards older reads


def km(a: tuple, b: tuple) -> float:
    import math
    r = math.pi / 180
    h = math.sin((b[0] - a[0]) * r / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin((b[1] - a[1]) * r / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def _row(p: dict) -> dict:
    loc = p.get("location") or {}
    return {"id": p.get("id") or "", "lat": loc.get("latitude"), "lon": loc.get("longitude"), "name": (p.get("displayName") or {}).get("text", ""), "address": p.get("formattedAddress", ""),
            "website": p.get("websiteUri") or "", "maps": p.get("googleMapsUri") or "", "rating": p.get("rating"),
            "reviews": p.get("userRatingCount"), "type": (p.get("primaryTypeDisplayName") or {}).get("text", ""),
            "open": p.get("businessStatus", "")}


async def registry_sites(http: httpx.AsyncClient) -> dict:
    """Every agent the public A2A registry lists, by site. Read in pages of 100."""
    out, offset, total = {}, 0, None
    while total is None or offset < total:
        r = await http.get(REGISTRY_URL, params={"limit": 100, "offset": offset}, timeout=15)
        r.raise_for_status()
        d = r.json()
        total = int(d.get("total") or 0)
        rows = d.get("agents") or []
        if not rows:
            break
        for a in rows:
            for u in (a.get("url"), a.get("wellKnownURI"), a.get("homepage")):
                h = urlparse(u or "").hostname
                if h:
                    out.setdefault(directory.site_of(h), {"name": a.get("name"), "added": (a.get("created_at") or "")[:10]})
        offset += len(rows)
    return {"total": total or 0, "sites": out}


async def read_website(http: httpx.AsyncClient, site: str) -> dict:
    base = f"https://{site}"
    visits = []
    for v in VISITORS:   # one after another: a burst would trip the very limits we are measuring
        k = await knock(http, base + "/", v["ua"])
        visits.append({**{x: v[x] for x in ("key", "who", "kind")}, "note": v.get("note"), "status": k.get("status"),
                       "verdict": verdict_of(k), "said": k.get("said"), "server": k.get("server", ""), "_body": k["body"]})
    home = next((x["_body"] for x in visits if x["verdict"] == "let in"), b"")
    robots = await knock(http, base + "/robots.txt", VISITORS[0]["ua"])
    llms = await knock(http, base + "/llms.txt", VISITORS[0]["ua"])
    rules = robots_rules(robots["body"].decode("utf-8", "replace"), base) if robots.get("status") == 200 and b"<html" not in robots["body"][:400].lower() else []
    has_llms = llms.get("status") == 200 and b"<html" not in llms["body"][:400].lower() and len(llms["body"]) > 20
    for x in visits:
        x.pop("_body")
    raw = next((x["server"] for x in visits if x["server"]), "").lower()
    host = next((name for key, name in HOSTS if key in raw), "")
    return {"site": site, "visits": visits, "facts": facts_on_page(home) if home else {"title": "", "types": []},
            "robots": {"found": bool(rules), "rules": rules}, "llms_txt": has_llms, "host": host}


async def read_agent(http: httpx.AsyncClient, site: str) -> dict:
    """The agent card at the standard address (or the older name), judged by the same entry checks as our directory."""
    for path in directory.CARD_PATHS:
        url = f"https://{site}{path}"
        k = await knock(http, url, VISITORS[0]["ua"])
        if k.get("status") == 200:
            try:
                card = json.loads(k["body"])
            except ValueError:
                continue
            if isinstance(card, dict):
                j = directory.judge(url, card)
                return {"state": "found", "card": url, **{x: j.get(x) for x in ("ok", "checks", "name", "about", "version", "endpoint", "skills", "org")}}
    return {"state": "missing", "card": f"https://{site}{directory.CARD_PATHS[0]}"}


def doors(listing: dict, web: dict, agent: dict, reg: Optional[dict], site: str) -> list:
    """Each door: found / partly / closed, the evidence in one line, and the one fix in the business's words."""
    out = []
    # 1. listing
    if listing.get("state") == "found":
        points = directory.site_of(urlparse(listing.get("website") or "").hostname or "") == directory.site_of(site)
        out.append({"door": "listing", "state": "open" if points else "partly",
                    "said": f"{listing['name']}, {listing['address']}" + (f" · {listing['rating']}★ from {listing['reviews']} reviews" if listing.get("rating") else ""),
                    "fix": None if points else ("Add your website to your Google listing, so an assistant can go from the listing to you."
                                                if not listing.get("website") else f"Your listing points to {listing['website']}, not {site}. Make them the same.")})
    elif listing.get("state") == "unsure":
        c = listing["closest"]
        out.append({"door": "listing", "state": "closed", "said": f"No Google listing{' near ' + listing['near'] if listing.get('near') else ''} we can be sure is yours. The closest, {c['name']}, points to {c['website'] or 'no website'}.",
                    "fix": "Make your Google listing's name and website match this site, so an assistant links the two."})
    elif listing.get("state") == "missing":
        out.append({"door": "listing", "state": "closed", "said": f"No Google listing{' near ' + listing['near'] if listing.get('near') else ''} matched “{listing.get('query', '')}”.",
                    "fix": "Claim your Google Business Profile with the same name your website uses."})
    else:
        out.append({"door": "listing", "state": "unread", "said": listing.get("why", "not read"), "fix": None})
    # 2. website
    shoppers = [v for v in web["visits"] if v["kind"] == "shopper agent"]
    real = [v for v in web["visits"] if v["kind"] != "claimed search crawler"]   # a fake Googlebot refused is the host doing its job
    shut = [v for v in real if v["verdict"] != "let in"]
    shut_shoppers = [v for v in shoppers if v["verdict"] != "let in"]
    blocked_by_rules = [r["who"] for r in web["robots"]["rules"] if not r["allowed"]]
    if len(shut_shoppers) == len(shoppers):
        st, fix = "closed", "Your host turns shopper agents away. Ask it to allow AI assistants that browse for a person (ChatGPT-User, Claude-User, Perplexity-User)."
    elif shut or blocked_by_rules:
        st = "partly"
        names = ", ".join(v["who"].split(",")[0] for v in shut)
        fix = (f"Some visitors are turned away ({names})." if shut else "") + (f" Your robots.txt shuts out {', '.join(blocked_by_rules)}." if blocked_by_rules else "")
        fix = fix.strip() + " Decide who you want in, then set your host and robots.txt to match."
    else:
        st, fix = "open", None
    if st != "closed" and not web["facts"]["types"]:
        fix = ((fix + " ") if fix else "") + "Add schema.org business facts (name, address, phone, hours) to your home page, so an agent reads them without guessing."
        st = "partly" if st == "open" else st
    out.append({"door": "website", "state": st,
                "said": f"{len(real) - len(shut)} of {len(real)} AI visitors let in" + (f" · hosted on {web['host']}" if web["host"] else ""),
                "fix": fix})
    # 3. agent
    if agent["state"] == "found":
        listed = bool(reg and directory.site_of(site) in reg["sites"])
        failed = [c for c in agent.get("checks") or [] if not c["ok"]]
        if agent.get("ok") and listed:
            st, fix = "open", None
        elif agent.get("ok"):
            st, fix = "partly", "List your agent at a2aregistry.org, so shopper agents that search registries find it."
        else:
            st, fix = "partly", f"Your agent card fails a check: {failed[0]['said'] if failed else 'unreadable'}."
        out.append({"door": "agent", "state": st, "said": f"{agent.get('name')} · A2A {agent.get('version') or '?'} · {len(agent.get('skills') or [])} skills"
                    + (f" · listed in the A2A registry since {reg['sites'][directory.site_of(site)]['added']}" if listed else " · not in the A2A registry"), "fix": fix})
    else:
        out.append({"door": "agent", "state": "closed", "said": f"Nothing at {agent['card'].replace('https://', '')}.",
                    "fix": "Publish an agent card at /.well-known/agent-card.json, so another agent can talk to your business directly."})
    return out
