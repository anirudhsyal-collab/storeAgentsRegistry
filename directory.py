"""Our directory: the business agents we list, the checks each must pass to be listed, and your agent's search of it.

Every agent here was chosen by us and is re-checked once a day. An agent is listed only while it passes every check;
a card that changed since we approved it is paused until we look again. What an agent says is data: shown, never obeyed.
No model is called anywhere here, so searching and talking cost nothing.
"""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import os
import re
import unicodedata
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import httpx

import realagents as ra
from registry import UnsafeUrlError

CARD_PATHS = ("/.well-known/agent-card.json", "/.well-known/agent.json")   # the A2A standard place, and its older name
REPLY_CHARS = 8000          # a reply is shown whole up to this; past it, the page says how much more there was
CHECK_TTL = 24 * 3600

# Two-part endings where the business's own name is the third part from the right (shop.co.uk).
TWO_PART = {"co.uk", "org.uk", "ac.uk", "gov.uk", "co.in", "net.in", "org.in", "com.au", "net.au", "org.au", "com.br", "co.jp",
            "co.nz", "com.sg", "co.za", "com.cn", "com.mx", "co.kr", "com.tr", "co.id", "com.my"}
# Hosts that rent names to anyone: a tenant there is its own site, but the host itself vouches for nobody.
SHARED = {"workers.dev", "vercel.app", "herokuapp.com", "supabase.co", "netlify.app", "pages.dev", "github.io", "onrender.com",
          "fly.dev", "railway.app", "web.app", "firebaseapp.com", "azurewebsites.net", "chatgpt.site", "replit.app", "glitch.me"}
# Names that point at any address you like: never listed.
WILDCARD = {"nip.io", "sslip.io", "xip.io", "traefik.me", "localtest.me"}

# The agents we list. kind and area are ours, checked by hand against each agent's own answers; the rest comes from its card.
# shop: the category in the app that already shops with this agent end to end.
ENTRIES = [
    {"slug": "evas-designs", "card": "https://evasdesigns.in/.well-known/agent-card.json", "kind": "Home design and building",
     "area": "Gurugram, South Delhi and Delhi NCR, India", "can_buy": "Answers only: prices are guide bands; a free site visit comes first",
     "words": "interior interiors designer design architect architecture construction build builder house home renovation renovate kitchen wardrobe flat apartment villa bhk 2bhk 3bhk 4bhk gurgaon gurugram delhi ncr noida india"},
    {"slug": "movehome", "card": "https://movehome.org/.well-known/agent-card.json", "kind": "Homes to rent and buy",
     "area": "United Kingdom", "can_buy": "Answers and enquiries: an enquiry needs your yes and your details",
     "words": "property properties flat flats apartment house home rent rental let buy sale bedroom london manchester uk england"},
    {"slug": "plumber-pros", "card": "https://plumberpros.fyi/.well-known/agent-card.json", "kind": "Plumbers",
     "area": "United States", "can_buy": "Answers only: it names plumbers; you contact them",
     "words": "plumber plumbing leak pipe drain toilet tap faucet water heater repair"},
    {"slug": "electrician-pros", "card": "https://electricianpros.fyi/.well-known/agent-card.json", "kind": "Electricians",
     "area": "United States", "can_buy": "Answers only: it names electricians; you contact them",
     "words": "electrician electrical wiring socket outlet light lighting fuse panel repair"},
    {"slug": "heat-pump-pros", "card": "https://heatpumppros.fyi/.well-known/agent-card.json", "kind": "Heat pump installers",
     "area": "United States", "can_buy": "Answers only: it names installers; you contact them",
     "words": "heat pump heating cooling hvac air conditioning conditioner ac aircon installer install boiler"},
    {"slug": "arborists", "card": "https://arborists.fyi/.well-known/agent-card.json", "kind": "Tree care",
     "area": "United States", "can_buy": "Answers only: it names tree care firms; you contact them",
     "words": "tree trees arborist removal pruning stump garden yard"},
    {"slug": "frameanyphoto", "card": "https://frameanyphoto.com/.well-known/agent-card.json", "kind": "Framed art prints",
     "area": "Online, ships from the United States", "can_buy": "Prices prints; you order on its site",
     "words": "frame framed print prints art poster painting wall gift museum public domain picture"},
    {"slug": "outfame", "card": "https://www.outfame.com/.well-known/agent-card.json", "kind": "Instagram growth service",
     "area": "Online", "can_buy": "Answers plans and prices; you sign up on its site",
     "words": "instagram followers growth social media marketing hashtags reels influencer"},
    {"slug": "synergy-studio", "card": "https://agent.suite.synergytech.cloud/.well-known/agent-card.json", "kind": "Software builds for small businesses",
     "area": "Online", "can_buy": "Non-binding quotes: a person confirms every sale",
     "words": "software app website build developer development quote small business studio consulting"},
    {"slug": "lastscanned", "card": "https://lastscanned.com/.well-known/agent-card.json", "kind": "Parcel tracking",
     "area": "Worldwide, 549 carriers", "can_buy": "Answers only: tracking, nothing to buy",
     "words": "parcel package tracking track courier delivery shipment carrier ups fedex dhl usps where"},
    {"slug": "worklittle", "card": "https://api.worklittle.com/.well-known/agent-card.json", "kind": "Job search",
     "area": "Mostly United States", "can_buy": "Answers only here: applying needs your yes and your details",
     "words": "job jobs work hiring career vacancy part time barista remote resume cv apply"},
    {"slug": "lin-says", "card": "https://linsays.com/.well-known/agent-card.json", "kind": "Spoken English practice",
     "area": "Online", "can_buy": "Answers only: practice, nothing to buy",
     "words": "english language speak speaking practice phrase word meaning learn tutor say politely"},
    {"slug": "money-youre-owed", "card": "https://agent.moneyyoureowed.com/.well-known/agent-card.json", "kind": "Getting money back",
     "area": "United States", "can_buy": "Answers only, from public sources",
     "words": "refund deposit money owed landlord frozen account claim recover chargeback unclaimed"},
    {"slug": "podz", "card": "https://www.podzorganizer.com/.well-known/agent-card.json", "kind": "Family organiser app",
     "area": "Online", "can_buy": "Answers about the app; you sign up on its site",
     "words": "family organiser organizer calendar planner schedule group app kids chores"},
    {"slug": "indiainsurances", "card": "https://indiainsurances.com/.well-known/agent-card.json", "kind": "Insurance policies, read clause by clause",
     "area": "India", "can_buy": "Answers only: every policy on IRDAI's registers, with its own clauses; you buy from the insurer",
     "words": "insurance insure insurer policy policies health mediclaim life term motor car bike two wheeler travel family cover premium claim claims waiting copay india indian irdai"},
    {"slug": "finn-tannlege", "card": "https://finn-tannlege.com/.well-known/agent-card.json", "kind": "Dentists",
     "area": "Norway", "can_buy": "Finds clinics, their treatments and Helfo agreement; you book with the clinic",
     "words": "dentist dentists dental tannlege teeth tooth toothache clinic clinics implant braces invisalign emergency helfo oslo bergen trondheim stavanger norway"},
    {"slug": "pickyourmatch", "card": "https://pickyourmatch.com/.well-known/agent-card.json", "kind": "Rooms and holiday homes to book",
     "area": "Its partner hotels in Spain, Germany and Austria", "can_buy": "Finds the exact room with live prices; you book on its checkout link",
     "words": "hotel hotels room rooms stay stays apartment chalet holiday park accommodation book booking view valencia spain germany austria schladming ski alps night nights"},
    {"slug": "surfingdog", "card": "https://surfingdog.ai/.well-known/agent-card.json", "kind": "Places you can book or order from",
     "area": "Worldwide, by city", "can_buy": "Finds businesses that take bookings; you book on their own page",
     "words": "book booking table restaurant restaurants reservation reserve salon appointment order near city london"},
    {"slug": "vedar-kamchatka", "card": "https://vedarai.ru/.well-known/agent-card.json", "kind": "Volcano and wildlife tours",
     "area": "Kamchatka, Russia", "can_buy": "Answers with live tours and seats; you book with the operator",
     "words": "tour tours volcano volcanoes kamchatka russia trek trekking hike wildlife bears travel guide trip"},
    {"slug": "opplevagent", "card": "https://opplevagent.no/.well-known/agent-card.json", "kind": "Activities and experiences",
     "area": "Norway", "can_buy": "Finds activities by place, season and price; you book with the host",
     "words": "activity activities experience experiences tour tours course courses norway oslo bergen tromso trondheim stavanger family weekend kids outdoor fun winter summer"},
    # Already shopped end to end in the app: the directory finds them, and their own category carries the rest.
    {"slug": "flightlogic", "card": "https://flightlogic.co.uk/.well-known/agent-card.json", "kind": "Flights and airports", "shop": "flights",
     "area": "Worldwide", "can_buy": "Answers only: airports, airline ratings and disruptions; no airline lets it sell a seat yet",
     "words": "flight flights fly flying airport airports airline airlines plane travel trip route delay disruption", "via": "A2A Registry"},
    {"slug": "iquota", "card": "https://iquota.io/.well-known/agent-card.json", "kind": "Hotels", "shop": "hotels",
     "area": "Cádiz coast, Spain", "can_buy": "Can book: pay at the hotel, no card sent",
     "words": "hotel hotels room rooms stay holiday villa pool spain cadiz atlanterra zahara"},
    {"slug": "visit-keswick", "card": "https://visitkeswick.com/.well-known/agent-card.json", "kind": "Stays", "shop": "stays",
     "area": "Keswick and the Lake District, England", "can_buy": "Can book: card payment through its own checkout",
     "words": "stay stays cottage inn b&b holiday lake district keswick england uk"},
    {"slug": "tripdedee", "card": "https://tripdedee.com/.well-known/agent-card.json", "kind": "Food delivery", "shop": "food",
     "area": "Thailand", "can_buy": "Can order: needs a TripDeDee sign-in (LINE); cash on delivery",
     "words": "food delivery dish restaurant thai bangkok thailand pad noodles order"},
    {"slug": "dish-directory", "card": "https://dishdirectory.com/.well-known/agent-card.json", "kind": "Restaurants", "shop": "restaurants",
     "area": "Mostly US cities", "can_buy": "Lists only: no booking or ordering",
     "words": "restaurant restaurants dinner lunch eat cuisine menu austin seattle chicago"},
    {"slug": "birinchi", "card": "https://birinchishop.uz/.well-known/agent-card.json", "kind": "Products", "shop": "products",
     "area": "Uzbekistan", "can_buy": "Can order: cash on delivery",
     "words": "product shop store watch watches headphones bags uzbekistan tashkent"},
    {"slug": "10ml", "card": "https://10ml.com/.well-known/agent-card.json", "kind": "Perfume", "shop": "perfume",
     "area": "Online", "can_buy": "Answers only: you buy on its site",
     "words": "perfume perfumes fragrance scent cologne vanilla oud"},
    {"slug": "scento", "card": "https://www.scento.com/.well-known/agent-card.json", "kind": "Perfume", "shop": "perfume",
     "area": "Online", "can_buy": "Answers only: you buy on its site",
     "words": "perfume perfumes fragrance scent cologne vanilla oud"},
    {"slug": "dataautomation", "card": "https://dataautomation.com/.well-known/agent-card.json", "kind": "Business automation", "shop": "business",
     "area": "Online, based in the United States", "can_buy": "Can order: an order form you accept, then a payment link",
     "words": "automation integration shopify quickbooks katana business software workflow data"},
]
for _e in ENTRIES:
    _e.setdefault("via", "our first shops, 30 Nov" if _e.get("shop") else "A2A Registry")
BY_SLUG = {e["slug"]: e for e in ENTRIES}
SOURCES = [{"name": "A2A Registry", "url": "https://a2aregistry.org", "said": "a public list of A2A agents"},
           {"name": "a2acards", "url": "https://a2acards.com", "said": "a daily crawl of public agent cards"},
           {"name": "A business's own site", "url": "", "said": "the standard address /.well-known/agent-card.json"}]
APPROVED_PATH = Path(__file__).resolve().parent / "directory_approved.json"   # each card as we approved it; changed only by a commit


def approved() -> dict:
    try:
        got = json.loads(APPROVED_PATH.read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def site_of(host: str) -> str:
    """The business's own name on the web: example.com for shop.example.com, shop.co.uk for www.shop.co.uk."""
    parts = (host or "").lower().rstrip(".").split(".")
    if len(parts) < 2:
        return host or ""
    last2 = ".".join(parts[-2:])
    n = 3 if (last2 in TWO_PART or last2 in SHARED) else 2
    return ".".join(parts[-n:])


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address((host or "").strip("[]"))
        return True
    except ValueError:
        return False


def protocol(card: dict) -> tuple[Optional[str], Optional[str]]:
    """(endpoint, version) for talking JSON-RPC: version "1.0" or "0.3"; endpoint None if the card offers no JSON-RPC address."""
    ifaces = [i for i in card.get("supportedInterfaces") or card.get("additionalInterfaces") or [] if isinstance(i, dict)]
    rpc = [i for i in ifaces if str(i.get("protocolBinding") or i.get("transport") or "").upper().replace("-", "") in ("JSONRPC", "")]
    top_v = str(card.get("protocolVersion") or "")
    pref = str(card.get("preferredTransport") or "JSONRPC").upper().replace("-", "")
    if isinstance(card.get("url"), str) and pref == "JSONRPC":
        return card["url"], ("1.0" if top_v.startswith("1") else "0.3")
    for i in rpc:
        if isinstance(i.get("url"), str):
            v = str(i.get("protocolVersion") or top_v)
            return i["url"], ("1.0" if v.startswith("1") else "0.3")
    return None, None


def fingerprint(card: dict) -> str:
    """What we approved: the agent's name, address, login rules and skills. A change to any of these pauses it."""
    end, _ = protocol(card)
    keep = {"name": card.get("name"), "end": end, "security": card.get("security"), "schemes": sorted((card.get("securitySchemes") or {}).keys()),
            "skills": sorted(str(s.get("id") or s.get("name")) for s in card.get("skills") or [] if isinstance(s, dict))}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _skills(card: dict) -> list:
    out = []
    for s in (card.get("skills") or [])[:12]:
        if not isinstance(s, dict):
            continue
        exs = [x.strip()[:140] for x in s.get("examples") or [] if isinstance(x, str) and x.strip() and not x.strip().startswith(("{", "["))][:4]
        out.append({"name": ra._tidy(str(s.get("name") or s.get("id") or ""))[:70], "about": str(s.get("description") or "")[:220],
                    "example": exs[0] if exs else "", "examples": exs,   # every language the card gives; the page shows the person's
                    "tags": [str(t)[:40] for t in (s.get("tags") or [])[:10]]})
    return out


def our_hosts() -> set:
    """Where we host businesses' agents: our public address, wherever we run."""
    out = {"agent-market-phi.vercel.app"}
    for v in (os.getenv("PUBLIC_BASE_URL", ""), os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "")):
        h = urlparse(v if "://" in v else "https://" + v).hostname if v.strip() else None
        if h:
            out.add(h.lower())
    return out


def hosted_for(end, card_host: str) -> bool:
    """A card on a business's own site may name the agent we host for that same site, and only that one."""
    site = (card_host or "").lower()
    site = site[4:] if site.startswith("www.") else site
    slug = re.sub(r"[^a-z0-9-]", "-", site)[:80]
    return (end.hostname or "").lower() in our_hosts() and end.path.startswith(f"/hosted/{slug}/") and end.path.endswith("/a2a")


def judge(card_url: str, card: Optional[dict]) -> dict:
    """The entry checks, read from the card alone (the network checks are done when it is fetched). Each check: ok, what it means."""
    u = urlparse(card_url)
    host = u.hostname or ""
    checks = []

    def add(key, ok, said):
        checks.append({"key": key, "ok": bool(ok), "said": said})

    add("https", u.scheme == "https", "Served over a secure connection")
    add("named", bool(host) and not _is_ip(host) and site_of(host) not in WILDCARD and ".".join(host.split(".")[-2:]) not in WILDCARD,
        "Lives on a real web name, not a bare address")
    add("standard_place", u.path in CARD_PATHS, "Its card sits where the standard says: /.well-known/agent-card.json")
    if not card:
        add("card", False, "Its card loads and reads as an agent card")
        return {"ok": False, "checks": checks}
    good = isinstance(card.get("name"), str) and isinstance(card.get("skills"), list) and len(card["skills"]) > 0
    add("card", good, "Its card loads and reads as an agent card")
    end, version = protocol(card)
    eu = urlparse(end or "")
    add("talks", bool(end) and eu.scheme == "https", "It gives a secure address to talk to")
    add("same_owner", bool(end) and (site_of(eu.hostname or "") == site_of(host) or hosted_for(eu, host)),
        f"It talks from its own site ({site_of(host)}), or from the agent we host for it, not someone else's")
    add("no_login", not card.get("security"), "Anyone's agent may ask it, with no login")
    shared = ".".join(host.split(".")[-2:]) in SHARED
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "shared_host": shared, "version": version, "endpoint": end,
            "name": str(card.get("name") or "")[:80], "about": str(card.get("description") or "")[:1500],
            "org": str(((card.get("provider") or {}).get("organization")) or "")[:80],
            "site": str(((card.get("provider") or {}).get("url")) or f"https://{host}/")[:120],
            "skills": _skills(card), "fingerprint": fingerprint(card), "logins_offered": sorted((card.get("securitySchemes") or {}).keys())[:4]}


async def check(http: httpx.AsyncClient, entry: dict) -> dict:
    """Fetch one card through the pinned, capped path and judge it. Never raises."""
    t0 = time.time()
    try:
        card = await ra._get_json(http, entry["card"])
        why = None if card else "its card did not load"
    except UnsafeUrlError:
        card, why = None, "its address is not a public one"
    except (httpx.HTTPError, OSError, asyncio.TimeoutError, ValueError):
        card, why = None, "it did not answer"
    got = judge(entry["card"], card)
    got.update({"slug": entry["slug"], "ms": round((time.time() - t0) * 1000), "why": why or next((c["said"] for c in got["checks"] if not c["ok"]), None)})
    return got


def listed(entry: dict, got: dict, approved: dict) -> dict:
    """The state the directory shows: listed, paused (card changed since we approved it) or off (a check failed)."""
    fp = approved.get(entry["slug"])
    if not got.get("ok"):
        return {"state": "off", "why": got.get("why") or "a check failed"}
    if not fp:
        return {"state": "paused", "why": "it passes its checks; we haven't approved it yet"}
    if fp != got.get("fingerprint"):
        return {"state": "paused", "why": "its card changed since we approved it; we look again before listing it"}
    return {"state": "listed", "why": None}


async def check_all(http: httpx.AsyncClient, approved: dict) -> list:
    gate = asyncio.Semaphore(8)

    async def one(e):
        async with gate:
            got = await check(http, e)
        return {**got, **listed(e, got, approved)}
    return await asyncio.gather(*(one(e) for e in ENTRIES))


# ---------- your agent's search of the directory: words matched in code, the same need gives the same order ----------
STOP = set("a an the and or for to of in on at by with my me i we our you your is are be can do does what which who where how "
           "need want looking look find get some any this that from near me please would like show tell about it its "
           "someone something anyone best good great cheap under over nearby around help just really very one two three".split())
# words that say how or where, never what: a match on these alone never puts an agent on the shortlist
GENERIC = set("book booking order buy reserve reservation city cities place places worldwide online local".split())
EXTRA_PLACES = set("london paris delhi mumbai bangalore gurgaon noida india spain norway oslo bergen tromso perth dubai singapore new york "
                   "united states kingdom uk usa europe russia kamchatka lake district keswick austin".split())
SAME = {"flat": "apartment", "flats": "apartment", "apartments": "apartment", "homes": "home", "houses": "house", "interiors": "interior",
        "parcel": "package", "parcels": "package", "jobs": "job", "plumbing": "plumber", "trees": "tree", "hotels": "hotel",
        "perfumes": "perfume", "fragrances": "fragrance", "restaurants": "restaurant", "gurugram": "gurgaon", "prints": "print"}


def words(text: str, cap: int | None = 20) -> list:
    """Searchable words: lower case, our synonyms, small words dropped. A need is capped at 20; an agent's own text never is."""
    out = []
    for w in re.findall(r"[a-z0-9&]+", fold(text)):
        w = SAME.get(w, w)
        if len(w) > 1 and w not in STOP and w not in out:
            out.append(w)
    return out[:cap] if cap else out


WHERE_AT = re.compile(r"\b(?:in|near|around|at)\s+([^?.!;]{2,60}?)\s*[?.!]*\s*$", re.I)
ASKING = set("get me a an the find want need some please i id like order buy book can you could would to for us my".split())


def resolve(need: str) -> dict:
    """The query read in code: what is wanted, and where when a place is named ("dhokla in Gurgaon" -> dhokla, Gurgaon).
    Used when no agent in the directory fits, to send the same need to the place's listings."""
    q = " ".join((need or "").split())[:300]
    m = WHERE_AT.search(q)
    where = m.group(1).strip() if m else ""
    head = q[: m.start()] if m else q
    what = " ".join(w for w in re.findall(r"[^\W_][\w'&-]*", head) if w.lower().replace("'", "") not in ASKING)
    return {"what": what[:60], "where": where[:60]}


def fold(text: str) -> str:
    """Lower case with accents folded, so "Tromsø" and "Tromso", "Cádiz" and "Cadiz" are one word."""
    t = (text or "").lower().translate(str.maketrans({"ø": "o", "æ": "ae", "å": "a", "ß": "ss", "œ": "oe", "ł": "l", "đ": "d"}))
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def stem(w: str) -> str:
    """One root for a word's forms, so "flight" finds "flights", "surf" finds "surfing", "automate" finds "automation"."""
    for suf, to in (("ations", "at"), ("ation", "at"), ("ies", "y"), ("ings", ""), ("ing", ""), ("es", ""), ("ed", ""), ("s", ""), ("e", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: len(w) - len(suf)] + to
    return w


def places() -> set:
    """Place words: every agent's area, and the cities people name. A match on a place alone says where, not what."""
    names = {w for e in ENTRIES for n in re.findall(r"\b[A-ZÀ-Þ][^\s,()]*", e["area"]) for w in words(n, None)}   # the names in it, not "hotels"
    return {stem(w) for w in names | EXTRA_PLACES} - {stem(g) for g in GENERIC}


def is_what(w: str) -> bool:
    """A word that says what you want, not where or how."""
    return stem(w) not in places() and w not in GENERIC and stem(w) not in {stem(g) for g in GENERIC}


def score(need_words: list, entry: dict, got: dict) -> tuple[int, list, list]:
    """Points per word the need shares with the agent, compared by root: our words for it and its kind count most, then its
    skills, then its card. Each match says whether it is a "what" word or only a place or a how."""
    roots = lambda t: {stem(w) for w in words(t, None)}
    ours = roots(entry["words"] + " " + entry["kind"] + " " + entry["area"])
    skills = roots(" ".join(s["name"] + " " + " ".join(s["tags"]) for s in got.get("skills") or []))
    card = roots(got.get("name", "") + " " + got.get("about", "") + " " + " ".join(s["about"] for s in got.get("skills") or []))
    pts, hit, where = 0, [], []
    for w in need_words:
        r = stem(w)
        p = 3 if r in ours else 2 if r in skills else 1 if r in card else 0
        if p:
            pts += p
            hit.append(w)
            where.append({"w": w, "in": {3: "what it is for", 2: "its skills", 1: "its card"}[p], "pts": p, "what": is_what(w)})
    return pts, hit, where


def search(need: str, rows: list) -> dict:
    """Rank the listed agents for a need. Returns the ranked matches and those not listed today, with why."""
    nw = words(need)
    by = {r["slug"]: r for r in rows}
    ranked, place_only = [], []
    for e in ENTRIES:
        r = by.get(e["slug"])
        if not r or r.get("state") != "listed":
            continue
        pts, hit, where = score(nw, e, r)
        what = sum(x["pts"] for x in where if x["what"])
        if any(x["pts"] >= 2 and x["what"] for x in where):   # it shares what you want, in its own words or skills
            ranked.append({"slug": e["slug"], "points": pts, "what": what, "matched": hit, "where": where})
        elif any(x["pts"] >= 2 for x in where):   # it shares only a place or a "book": counted, never shortlisted
            place_only.append({"slug": e["slug"], "matched": hit})
    ranked.sort(key=lambda x: (-x["what"], -x["points"], ENTRIES.index(BY_SLUG[x["slug"]])))
    left_out = [{"slug": e["slug"], "name": (by.get(e["slug"]) or {}).get("name") or e["slug"].replace("-", " ").title(), "state": (by.get(e["slug"]) or {}).get("state") or "off",
                 "why": (by.get(e["slug"]) or {}).get("why") or "not checked today"}
                for e in ENTRIES if (by.get(e["slug"]) or {}).get("state") != "listed"]
    return {"words": nw, "ranked": ranked, "place_only": place_only, "left_out": left_out}


# ---------- talking: one plain question, in the version the card speaks, falling back once to the other ----------
ACTS = re.compile(r"\b(apply|book|reserve|order|buy|purchase|pay|enquire|enquiry|post|send|commission|hire|subscribe|checkout|cancel|sign\s*up|register)\b", re.I)
BOOKS = re.compile(r"\b(book|reserve)\b", re.I)


def question_for(need: str) -> tuple[str, bool]:
    """What your agent sends: the need, read-only. A verb that would make a business act becomes a question."""
    q = " ".join((need or "").split())[:300]
    acted = bool(ACTS.search(q))
    if acted:
        wants_booking = bool(BOOKS.search(q)) and not re.search(r"\bbook(ing|able)s?\b|\breservations?\b", q, re.I)
        q = ACTS.sub("find", q)
        if wants_booking:   # "book a table" asks for places that take bookings, never for the word "table"
            q += " that takes bookings"
    return q, acted


TITLE_KEYS = ("title", "name", "label", "headline", "navn")   # navn: Norwegian registers
LINK_KEYS = ("booking_url", "url", "website", "link", "listing_url", "hjemmeside")


def _first_list(x, depth: int = 0):
    """The first list of records inside an agent's data: what it found, when it put that in data instead of words."""
    if isinstance(x, list) and x and all(isinstance(i, dict) for i in x[:3]) and any(k in x[0] for k in TITLE_KEYS):
        return x
    if depth < 3 and isinstance(x, dict):
        for v in x.values():
            got = _first_list(v, depth + 1)
            if got:
                return got
    return None


def items_of(data: list, cap: int = 50) -> dict:
    """Readable rows from an agent's data part: name, one line about it, place, price and where to book. Values only, never layout."""
    rows = next((r for r in (_first_list(d) for d in data or []) if r), None) or []
    out = []
    for r in rows[:cap]:
        title = next((str(r[k]) for k in TITLE_KEYS if isinstance(r.get(k), str) and r[k].strip()), "")
        if not title:
            continue
        price, unit = (r.get("price_from"), str(r.get("price_unit") or "")) if isinstance(r.get("price_from"), (int, float)) else (None, "")
        pr = r.get("price") if isinstance(r.get("price"), dict) else {}   # a price one level down: {"rent_pcm": 2271, "currency": "GBP"}
        if price is None and isinstance(r.get("price"), (int, float)):
            price = r["price"]
        if price is None:
            k = next((k for k, v in pr.items() if isinstance(v, (int, float)) and not isinstance(v, bool)), "")
            if k:
                price, unit = pr[k], " ".join(x for x in (str(pr.get("currency") or ""), "a month" if "pcm" in k or "month" in k else "") if x)
        key = next((k for k in LINK_KEYS if isinstance(r.get(k), str) and r[k].startswith("https://")), "")
        link = r[key] if key else ""
        place = next((str(r[k]).title() if k == "poststed" else str(r[k]) for k in ("kommune", "city", "place", "area", "poststed") if isinstance(r.get(k), str) and r[k]), "")
        loc = r.get("location") if isinstance(r.get("location"), dict) else {}
        place = place or next((str(loc[k]) for k in ("city", "area", "postcode_district", "postcode") if isinstance(loc.get(k), str) and loc[k]), "")
        km = r.get("distance_km") if isinstance(r.get("distance_km"), (int, float)) else None
        about = next((str(r[k]) for k in ("description", "insurer", "category") if isinstance(r.get(k), str) and r[k].strip()), "")
        out.append({"title": title[:120], "about": " ".join(about.split())[:200],
                    "place": place[:60], "km": km, "price_from": price, "price_unit": unit[:20],
                    "host": (urlparse(link).hostname or "") if link else "", "books": key == "booking_url"})   # only a booking link is called one
    return {"items": out, "count": len(rows)}


def _reply(body: dict) -> dict:
    res = body.get("result") if isinstance(body.get("result"), dict) else {}
    res = res.get("task") or res.get("message") or res
    status = res.get("status") or {}
    parts = [p for a in res.get("artifacts") or [] if isinstance(a, dict) for p in a.get("parts") or []]
    if not parts:
        parts = (status.get("message") or {}).get("parts") or res.get("parts") or []
    texts, data = [], []
    for p in parts:
        if not isinstance(p, dict):
            continue
        if isinstance(p.get("text"), str):
            texts.append(p["text"])
        elif isinstance(p.get("data"), (dict, list)):
            data.append(p["data"])
    text = "\n\n".join(texts)
    state = str(status.get("state") or ("completed" if text or data else "")).lower().replace("task_state_", "")
    return {"text": text[:REPLY_CHARS], "more": max(0, len(text) - REPLY_CHARS), "data": data[:2], "state": state,
            "error": str((body.get("error") or {}).get("message") or "")[:200] if isinstance(body.get("error"), dict) else ""}


LANGS = {"en": "English", "hi": "Hindi", "ru": "Russian", "no": "Norwegian", "nb": "Norwegian", "nn": "Norwegian", "es": "Spanish",
         "de": "German", "fr": "French", "it": "Italian", "pt": "Portuguese", "nl": "Dutch", "sv": "Swedish", "da": "Danish",
         "fi": "Finnish", "pl": "Polish", "tr": "Turkish", "ar": "Arabic", "ja": "Japanese", "ko": "Korean", "zh": "Chinese",
         "th": "Thai", "id": "Indonesian", "vi": "Vietnamese", "uk": "Ukrainian", "ta": "Tamil", "bn": "Bengali", "mr": "Marathi"}


def language_of(accept_language: str) -> tuple[str, str]:
    """The person's language, from their browser's first choice: (code, name). Unknown or absent: English."""
    first = (accept_language or "").split(",")[0].split(";")[0].strip().lower()
    code = first.split("-")[0] if first else "en"
    return (code, LANGS[code]) if code in LANGS else ("en", "English")


SCRIPTS = {"ru": "Cyrillic", "uk": "Cyrillic", "hi": "Devanagari", "mr": "Devanagari", "ar": "Arabic", "ja": "Han", "zh": "Han",
           "ko": "Hangul", "th": "Thai", "ta": "Tamil", "bn": "Bengali"}   # every other language we name writes in Latin letters
RANGES = [("Latin", 0x41, 0x24F), ("Cyrillic", 0x400, 0x4FF), ("Arabic", 0x600, 0x6FF), ("Devanagari", 0x900, 0x97F), ("Bengali", 0x980, 0x9FF),
          ("Tamil", 0xB80, 0xBFF), ("Thai", 0xE00, 0xE7F), ("Hangul", 0xAC00, 0xD7AF), ("Han", 0x3040, 0x9FFF)]


def script_of(text: str) -> str:
    """The script most of an answer's first 80 letters are in: how we tell a reply came back in another language."""
    count: dict = {}
    for ch in [c for c in (text or "") if c.isalpha()][:80]:
        name = next((n for n, lo, hi in RANGES if lo <= ord(ch) <= hi), "other")
        count[name] = count.get(name, 0) + 1
    return max(count, key=count.get) if count else ""


def lead_of(text: str) -> str:
    """An answer's own opening words: before the first colon, bullet or line break, quoted names left out."""
    bare = re.sub(r'"[^"]*"|“[^”]*”|«[^»]*»', " ", text or "")
    lead = re.split(r"[:•\n]", bare.strip(), maxsplit=1)[0]
    return lead if sum(c.isalpha() for c in lead) >= 10 else bare


def in_other_language(text: str, lang: tuple[str, str]) -> bool:
    got = script_of(lead_of(text))
    return bool(got) and got != SCRIPTS.get(lang[0], "Latin")


async def talk(http: httpx.AsyncClient, endpoint: str, version: str, text: str, lang: tuple[str, str] = ("en", "English")) -> dict:
    """The question as asked; if the answer comes back in another script than the person's, the same question once more,
    asking for their language. Sent only then: some agents search on every word they get, and one refuses anything extra."""
    got = await _talk(http, endpoint, version, text)
    if got.get("text") and in_other_language(got["text"], lang):
        again = await _talk(http, endpoint, got.get("version") or version, f"{text}\n\nPlease answer in {lang[1]}.")
        if again.get("text") and not in_other_language(again["text"], lang):
            return {**again, "asked_again_in": lang[1], "first_in": script_of(lead_of(got["text"]))}
    return got


async def _talk(http: httpx.AsyncClient, endpoint: str, version: str, text, as_data: bool = False) -> dict:
    """One message each way: plain words, or (as_data) the data part an agent asked for. If the agent refuses the version its
    card named, try the other one once."""
    tried = []
    for v in ([version, "0.3" if version == "1.0" else "1.0"]):
        v1 = v == "1.0"
        sent = ra._rpc_v1(1, text, as_data) if v1 else ra._rpc(1, text, as_data)
        t0 = time.time()
        try:
            raw = await ra._fetch(http, "POST", endpoint, extra_headers={"A2A-Version": "1.0"} if v1 else None,
                                  max_bytes=ra.TALK_BYTES, total=25.0, json=sent, timeout=20.0)
            body = json.loads(raw) if raw else {}
        except (httpx.HTTPError, OSError, asyncio.TimeoutError, ValueError, UnsafeUrlError) as exc:
            body = {"error": {"message": f"no answer ({type(exc).__name__})"}}
        got = _reply(body if isinstance(body, dict) else {})
        got.update({"version": v, "ms": round((time.time() - t0) * 1000), "raw_sent": ra._tidy(sent), "raw_got": ra._tidy(body),
                    "found": items_of(got["data"])})
        tried.append(v)
        if got["text"] or got["data"]:
            got["tried"] = tried
            return got
        if not got["error"]:
            got["error"] = "it answered with nothing to read"
    got["tried"] = tried
    return got


# ---------- when an agent says how it must be asked: read what it said, and its own docs, and ask again in its format ----------
WRITES = re.compile(r"create|enquir|book|reserve|order|buy|purchase|pay|send|post|apply|cancel|subscribe|register|update|delete|submit", re.I)


def failed(got: dict) -> bool:
    """The conversation broke down: an error, a failed or rejected task, or nothing to read. Whatever the agent's wording,
    our agent then assesses why (a format or protocol mismatch, or a real "no") before it gives up."""
    return not got.get("data") and (bool(got.get("error")) or got.get("state") in ("failed", "rejected", "input-required", "")
                                    or not (got.get("text") or "").strip())


def read_skills(card: dict) -> list:
    """The skills our agent may call on its own: those that read. Any that would make the business act need the person's yes."""
    out = []
    for s in (card.get("skills") or [])[:12]:
        if isinstance(s, dict) and isinstance(s.get("id"), str) and not WRITES.search(f'{s["id"]} {s.get("name") or ""}'):
            out.append({"id": s["id"][:60], "name": str(s.get("name") or "")[:80], "about": str(s.get("description") or "")[:600],
                        "examples": [str(x)[:200] for x in (s.get("examples") or [])[:4]]})
    return out


async def read_docs(http: httpx.AsyncClient, card_url: str) -> tuple[dict, str, str]:
    """Its card again, and the instructions it publishes for agents (documentationUrl), only from its own site."""
    card = await ra._get_json(http, card_url) or {}
    doc = card.get("documentationUrl") if isinstance(card.get("documentationUrl"), str) else ""
    if not doc.startswith("https://") or site_of(urlparse(doc).hostname or "") != site_of(urlparse(card_url).hostname or ""):
        return card, "", ""
    try:
        raw = await ra._fetch(http, "GET", doc, max_bytes=80_000, total=15.0, timeout=10.0)
        text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw or "")
    except (httpx.HTTPError, OSError, asyncio.TimeoutError, ValueError, UnsafeUrlError):
        return card, doc, ""
    return card, doc, text[:24_000]


SHAPES = ("text", "json_text", "data")   # plain words, JSON written as text, or a structured data part


def retry_ok(shape: str, payload, skill: str, skills: list, card: dict) -> bool:
    """Held in code, whatever the model wrote: one of three message shapes, small, and safe to run. Safe means it can only read:
    any skill it names is a read skill from the card, and no skill of the card that acts (book, create, enquire, pay…) is named."""
    if shape not in SHAPES or (shape == "text" and not isinstance(payload, str)) or (shape != "text" and not isinstance(payload, (dict, list))):
        return False
    body = payload if isinstance(payload, str) else json.dumps(payload)
    if len(body) > 2000:
        return False
    acts = [s["id"] for s in card.get("skills") or [] if isinstance(s, dict) and isinstance(s.get("id"), str) and WRITES.search(f'{s["id"]} {s.get("name") or ""}')]
    if any(a in body for a in acts):
        return False
    return not skill or (skill in {s["id"] for s in skills} and not WRITES.search(skill))


def links_on_site(text: str, site: str) -> list:
    """Links in a reply that stay on the business's own site: only these become buttons."""
    out = []
    for u in re.findall(r"https://[^\s)\]>\"']+", text or ""):
        u = u.rstrip(".,;:")
        h = urlparse(u).hostname or ""
        if site_of(h) == site and u not in out:
            out.append(u)
    return out[:4]
