from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import anyio
from pathlib import Path
from typing import AsyncGenerator, Optional
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from agents import run_merchant_agent_turn
import buyer
import journey
import google_auth
import secrets
import scan as scanner
import sheet
from llm import SpendMeter, SpendCapReached
from models import (
    A2AArtifact,
    A2AMessage,
    A2APart,
    A2ATask,
    A2ATaskStatus,
    AgentCard,
    AgentSkill,
    JsonRpcRequest,
    BuyerConfig,
    MerchantKnowledgeBase,
    ResolveRequest,
    OnboardMerchantRequest,
    SupportedInterface,
    to_task_state,
)
from registry import (
    UnsafeUrlError,
    assert_public_url,
    card_endpoint,
    is_own_endpoint,
    part_data,
    part_text,
    quote_from_task,
    search_registry,
    task_from_rpc,
)
from store import RegistryStore

load_dotenv()
log = logging.getLogger("agent-market")

app = FastAPI(title="A2A Merchant Index — Google for Agents (Protocol-Real)")

store = RegistryStore.from_env()
STATIC_DIR = Path(__file__).parent / "static"


LOCAL_HOSTS = {"localhost", "127.0.0.1", "test", "testserver"}


def get_base_url(request: Request) -> str:
    """Where our own agents live. Set PUBLIC_BASE_URL when hosted; the Host header is trusted only on this machine,
    so a crafted request can never send a negotiation or a signed mandate to an outside host."""
    env_url = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if env_url:
        return env_url
    prod = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "").strip()
    if prod:  # on Vercel: our agents live at the production domain
        return f"https://{prod}"
    host = request.headers.get("host") or request.url.netloc
    if host.split(":")[0] not in LOCAL_HOSTS:
        raise HTTPException(status_code=503, detail="PUBLIC_BASE_URL is not set on this server.")
    return f"{request.url.scheme}://{host}".rstrip("/")


def public_merchant(m: MerchantKnowledgeBase) -> dict:
    """A shop as the outside world may see it: never its lowest price or its private quote memory."""
    d = m.model_dump()
    d["sim"] = {k: v for k, v in (d.get("sim") or {}).items() if k not in ("floor_price", "quotes", "used_mandates")}
    return d


def build_agent_card(merchant: MerchantKnowledgeBase, base_url: str) -> AgentCard:
    return AgentCard(
        name=merchant.name,
        description=(
            f"Autonomous A2A Merchant Agent for {merchant.name} ({merchant.zone}). "
            f"GBP Richness: {merchant.gbp_richness_score}/100 · Rating: {merchant.rating:.1f}★ "
            f"({merchant.review_count} reviews) · Agent Rep: {merchant.agent_reputation_score:.1f}/5.0."
        ),
        version="1.0.0",
        supportedInterfaces=[
            SupportedInterface(
                url=f"{base_url}/agents/{merchant.slug}/a2a",
                protocolBinding="JSONRPC",
                protocolVersion="1.0",
            )
        ],
        capabilities={"streaming": False, "pushNotifications": False},
        skills=[
            AgentSkill(
                id="quote-and-inventory",
                name="Live Stock, Verified Offers & Quote",
                description="Returns grounded inventory, transparent pricing, active offers, ETA, and warranty.",
                tags=["commerce", "gbp-grounded", "offers", "inventory"],
            ),
            AgentSkill(
                id="ap2-mandate-settlement",
                name="AP2 PaymentMandate Settlement",
                description="Accepts signed AP2 PaymentMandate and locks stock reservation.",
                tags=["ap2", "payment", "reservation"],
            ),
        ],
        metadata={
            "slug": merchant.slug,
            "zone": merchant.zone,
            "address": merchant.address,
            "data_source": merchant.data_source,
            "gbp_richness_score": merchant.gbp_richness_score,
            "gbp_tier": merchant.gbp_tier,
            "rating": merchant.rating,
            "review_count": merchant.review_count,
            "agent_reputation_score": merchant.agent_reputation_score,
            "maps_url": merchant.maps_url,
            "website_url": merchant.website_url,
        },
    )


def sse_event(event_type: str, payload: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


# ==============================================================================
# 0. SERVE COMMAND CENTER UI & HEALTH CHECK
# ==============================================================================

@app.get("/app.js")
async def serve_js():
    return FileResponse(STATIC_DIR / "app.js", media_type="application/javascript")


@app.get("/si-design.css")
async def serve_css():
    return FileResponse(STATIC_DIR / "si-design.css", media_type="text/css")


PROTO_FILES = {"scan.json": "application/json", "talk.json": "application/json"}


@app.get("/proto")
async def serve_proto():
    """The UX prototype: a real scan and real agent conversations, laid out scene by scene. Behind sign-in."""
    return FileResponse(STATIC_DIR / "proto" / "index.html")


@app.get("/proto/{name}")
async def serve_proto_file(name: str):
    if name not in PROTO_FILES:
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(STATIC_DIR / "proto" / name, media_type=PROTO_FILES[name])


@app.get("/")
async def serve_home():
    """Home is the personal-agent experience (the former /proto)."""
    return FileResponse(STATIC_DIR / "proto" / "index.html")


@app.get("/classic")
async def serve_ui():
    """The first Agent Market screen, kept reachable while its parts move into the new home."""
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="static/index.html not found.")
    return FileResponse(index_file)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "indexed_merchants": len(store.list_merchants()),
        "model_key_configured": bool(os.getenv("ANTHROPIC_API_KEY")),
        "places_api_configured": bool(os.getenv("GOOGLE_PLACES_API_KEY")),
    }


# ==============================================================================
# 1. REGISTRY / INDEX ENDPOINTS ("Google for Agents")
# ==============================================================================

@app.post("/registry/seed")
async def seed_demo_agents(request: Request):
    """Seeds 3 Gurgaon merchant archetypes for quick testing."""
    merchants = store.seed_gurgaon_demo_merchants()
    base_url = get_base_url(request)
    return {
        "seeded": len(merchants),
        "agents": [
            {
                "slug": m.slug,
                "agent_card_url": f"{base_url}/agents/{m.slug}/.well-known/agent-card.json",
                "merchant": public_merchant(m),
            }
            for m in merchants
        ],
    }


@app.get("/registry/agents")
async def list_indexed_agents(request: Request):
    base_url = get_base_url(request)
    merchants = store.list_merchants()
    return {
        "count": len(merchants),
        "agents": [
            {
                "slug": m.slug,
                "agent_card_url": f"{base_url}/agents/{m.slug}/.well-known/agent-card.json",
                "a2a_endpoint": f"{base_url}/agents/{m.slug}/a2a",
                "merchant": public_merchant(m),
                "agent_card": build_agent_card(m, base_url).model_dump(),
            }
            for m in merchants
        ],
        "external_agents": store.list_external_agents(),
    }


@app.get("/registry/search")
async def search_agents(
    request: Request,
    q: str = Query(default="", description="What the buyer wants, e.g. 'Pixel 256GB'"),
    zone: str = Query(default="", description="Area to prefer, e.g. 'CyberHub Gurgaon'"),
    min_gbp: int = Query(default=0, ge=0, le=100),
    limit: int = Query(default=10, ge=1, le=50),
):
    """Finds the agents that can serve a request, ranked. Product terms must match; zone re-orders."""
    return search_registry(
        store.list_merchants(),
        store.list_external_agents(),
        get_base_url(request),
        q=q,
        zone=zone,
        min_gbp=min_gbp,
        limit=limit,
    )


@app.delete("/registry/agents/{slug}")
async def remove_indexed_agent(slug: str):
    removed = store.delete_merchant(slug)
    if not removed:
        raise HTTPException(status_code=404, detail="Merchant not found.")
    return {"deleted": slug}


# ==============================================================================
# 2. DYNAMIC MERCHANT A2A v1.0 SERVER ENDPOINTS (Isolated per Business)
# ==============================================================================

@app.get("/agents/{slug}/.well-known/agent-card.json")
async def get_merchant_agent_card(slug: str, request: Request):
    merchant = store.get_merchant(slug)
    if not merchant:
        raise HTTPException(status_code=404, detail=f"Merchant agent '{slug}' not found.")
    return build_agent_card(merchant, get_base_url(request)).model_dump()


@app.post("/agents/{slug}/a2a")
async def merchant_a2a_rpc(
    slug: str,
    rpc: JsonRpcRequest,
):
    """Spec-aligned A2A JSON-RPC 2.0 endpoint for an individual Merchant Agent."""
    merchant = store.get_merchant(slug)
    if not merchant:
        raise HTTPException(status_code=404, detail=f"Merchant agent '{slug}' not found.")

    if rpc.method not in ("SendMessage", "message/send"):
        # Only send is implemented; GetTask, CancelTask and streaming are not.
        return {
            "jsonrpc": "2.0",
            "id": rpc.id,
            "error": {"code": -32601, "message": f"Unsupported A2A method: {rpc.method}"},
        }

    message_obj = rpc.params.get("message") or {}
    parts = message_obj.get("parts") or []
    incoming_text = " ".join(
        t for t in (part_text(p) for p in parts if isinstance(p, dict)) if t
    ).strip()
    incoming_data: dict = {}
    for part in parts:
        data = part_data(part) if isinstance(part, dict) else None
        if data is not None:
            incoming_data.update(data)

    if store.spend_on(today()) >= DAILY_CAP_USD:  # sellers spend too; the day's cap covers them
        return {"jsonrpc": "2.0", "id": rpc.id,
                "error": {"code": -32000, "message": "Today's spend limit is used up; this shop's agent is resting."}}
    t0 = time.perf_counter()
    seller_meter = SpendMeter()
    try:
        ctx = message_obj.get("contextId")
        run_price = store.get(f"ctxprice:{ctx}") if ctx else None
        row = sheet.row_for(sheet_rows(), merchant, (run_price or {}).get("product") or "")
        llm_result = await run_merchant_agent_turn(merchant, incoming_text, incoming_data, seller_meter,
                                                   context_id=ctx, run_price=run_price, given=row)
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": rpc.id,
            "error": {"code": -32000, "message": str(exc)},
        }
    finally:  # what the seller spent counts, whether its turn worked or not
        store.add_spend(today(), seller_meter.dollars)

    latency_ms = int((time.perf_counter() - t0) * 1000)
    merchant.avg_latency_ms = latency_ms

    # If a PaymentMandate succeeded, decrement the (simulated) stock in SQLite
    if llm_result.get("order_confirmed") and "remaining_stock_units" in llm_result:
        merchant.stock_units = int(llm_result["remaining_stock_units"])
        merchant.sim = {**merchant.sim, "stock_units": merchant.stock_units}
        merchant.in_stock = merchant.stock_units > 0
    store.save_merchant(merchant)

    task_id = rpc.params.get("id") or f"task-{slug}-{uuid.uuid4().hex[:8]}"
    context_id = message_obj.get("contextId") or f"ctx-{uuid.uuid4().hex[:8]}"

    artifact_data = {
        "slug": merchant.slug,
        "merchant_name": merchant.name,
        "zone": merchant.zone,
        "gbp_richness_score": merchant.gbp_richness_score,
        "rating": merchant.rating,
        "review_count": merchant.review_count,
        "latency_ms": latency_ms,
        **llm_result,
    }

    artifact = A2AArtifact(
        artifactId=f"art-{uuid.uuid4().hex[:8]}",
        name=(
            "ap2-settlement-receipt.json"
            if llm_result.get("order_confirmed")
            else "merchant-quote.json"
        ),
        parts=[A2APart(data=artifact_data, mediaType="application/json")],
    )

    task = A2ATask(
        id=task_id,
        contextId=context_id,
        status=A2ATaskStatus(
            state=to_task_state(llm_result.get("task_state")),
            message=A2AMessage(
                messageId=f"msg-{uuid.uuid4().hex[:8]}",
                role="ROLE_AGENT",
                taskId=task_id,
                contextId=context_id,
                parts=[A2APart(text=llm_result.get("reply_text", ""))],
            ),
        ),
        artifacts=[artifact],
    )

    # A2A v1.0 SendMessageResponse: {"task": Task}
    return {"jsonrpc": "2.0", "id": rpc.id, "result": {"task": task.model_dump(exclude_none=True)}}


# ==============================================================================
# 3. BUYER AGENT — REAL HTTP A2A DISCOVERY, SSE NEGOTIATION & AP2 ESCALATION
# ==============================================================================

@app.get("/agents/buyer/.well-known/agent-card.json")
async def get_buyer_agent_card(request: Request):
    base_url = get_base_url(request)
    return AgentCard(
        name="Anirudh's Personal Buyer Agent",
        description="Discovers A2A merchants, audits GBP richness & offers, enforces AP2 caps, and negotiates.",
        supportedInterfaces=[
            SupportedInterface(
                url=f"{base_url}/api/run/stream",
                protocolBinding="HTTP+SSE",
                protocolVersion="1.0",
            )
        ],
        capabilities={"streaming": True, "pushNotifications": False},
        skills=[
            AgentSkill(
                id="autonomous-procurement",
                name="Multi-Merchant Negotiation & AP2 Guardrail",
                description="Negotiates across discovered A2A merchants with human sign-off on cap breaches.",
                tags=["buyer", "ap2", "negotiation"],
            )
        ],
    ).model_dump()


# ==============================================================================
# 4. AGENT MARKET DEMO — your agent, the market, the run
# ==============================================================================

RUNS: dict[str, dict] = {}   # runs this instance knows; every event is also kept in the database
STALE_S = 120        # a running run with no heartbeat for this long has nobody driving it
POLL_S = 1.0         # how often a page re-attached on another instance reads the run
SCAN_TTL_S = 300     # a scan lock older than this belongs to a scan that died
WAIT_HOLD_S = 1800   # a deal waiting on the person holds re-scans for this long
DAILY_CAP_USD = float(os.getenv("DAILY_CAP_USD", "10"))
IST = timezone(timedelta(hours=5, minutes=30))


def today() -> str:
    return datetime.now(IST).date().isoformat()


def scanning() -> bool:
    return store.locked("scan", SCAN_TTL_S)


def check_daily_cap() -> None:
    used = store.spend_on(today())
    if used >= DAILY_CAP_USD:
        raise HTTPException(status_code=429, detail=f"Today's spend limit of ${DAILY_CAP_USD:.0f} is used up "
                                                    f"(${used:.2f}). It resets at midnight India time.")


def fresh(run: dict) -> bool:
    return time.time() - float(run.get("updated_at") or 0) < STALE_S


def driven_here(run: dict) -> bool:
    task = run.get("_task")
    return bool(task) and not task.done()


def busy_run() -> Optional[dict]:
    mine = next((r for r in RUNS.values() if r.get("status") == "running"), None)
    if mine:
        return mine
    return next((r for r in store.runs_with_status("running") if fresh(r)), None)


def waiting_deal() -> Optional[dict]:
    mine = next((r for r in RUNS.values() if r.get("status") == "waiting"), None)
    if mine:
        return mine
    last = store.last_run()
    if last and last.get("status") == "waiting" and time.time() - float(last.get("updated_at") or 0) < WAIT_HOLD_S:
        return last
    return None


# ---------------------------------------------------------------- sign-in gate

MIN_SECRET_CHARS = 22  # 128 random bits as URL-safe base64


def secret_is_strong(s: str) -> bool:
    """A hosted secret must look machine-made (secrets.token_urlsafe(16) or longer), never a human phrase:
    URL-safe characters, both letter cases, and many distinct characters."""
    import re as _re
    return (len(s) >= MIN_SECRET_CHARS and bool(_re.fullmatch(r"[A-Za-z0-9_-]+", s))
            and any(c.isupper() for c in s) and any(c.islower() for c in s) and len(set(s)) >= 14)
LOGIN_PER_IP, LOGIN_WINDOW_S, LOGIN_PER_HOUR = 8, 900, 60  # wrong passcodes: block per address / slow down overall


def network_block(ip: str) -> str:
    """Guesses are counted per /24 (IPv4) or /64 (IPv6), so hopping addresses buys nothing."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    return str(ipaddress.ip_network(f"{ip}/{24 if addr.version == 4 else 64}", strict=False))


def client_ip(request: Request) -> str:
    """The caller's address. On Vercel, its own header (which callers can't set); locally, the socket."""
    if os.getenv("VERCEL"):
        for h in ("x-vercel-forwarded-for", "x-real-ip", "x-forwarded-for"):
            if request.headers.get(h):
                return request.headers[h].split(",")[0].strip()
    return request.client.host if request.client else "?"
PUBLIC_PATHS = {"/health", "/api/login", "/si-design.css", "/favicon.ico", "/api/auth-options", "/auth/google", "/auth/google/callback", "/test"}


def _secret() -> bytes:
    s = os.getenv("SESSION_SECRET") or ("derived:" + os.getenv("DEMO_PASSCODE", ""))
    return hashlib.sha256(s.encode()).digest()


def agent_key() -> str:
    """What our own buyer carries to our own sellers, so the A2A endpoints stay closed to strangers."""
    return hmac.new(_secret(), b"agents", hashlib.sha256).hexdigest() if os.getenv("DEMO_PASSCODE") else ""


def tester_mark() -> str:
    """Tied to the current TEST_KEY: replacing the key ends every tester session made with the old one."""
    return hmac.new(_secret(), b"tester|" + os.getenv("TEST_KEY", "").encode(), hashlib.sha256).hexdigest()[:24]


def make_cookie(name: str, days: int = 7, email: str = "", tester: bool = False) -> str:
    data = {"n": name, "e": int(time.time()) + days * 86400, **({"m": email} if email else {}), **({"t": tester_mark()} if tester else {})}
    body = base64.urlsafe_b64encode(json.dumps(data).encode()).decode()
    sig = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def session_name(request: Request) -> Optional[str]:
    return (session_data(request) or {}).get("n")


def session_email(request: Request) -> str:
    """The verified Google address, present only for a Google sign-in; a passcode sign-in has none."""
    return (session_data(request) or {}).get("m") or ""


def team_member(request: Request) -> bool:
    """Signed in with a verified Singleinterface Google account (and on LEADS_VIEWERS, when that is set)."""
    if not os.getenv("SESSION_SECRET"):  # without it the cookie key derives from the shared passcode, so a guest could forge an email
        return False
    email = session_email(request).lower()
    allowed = {e.strip().lower() for e in os.getenv("LEADS_VIEWERS", "").split(",") if e.strip()}
    return email.endswith("@" + google_auth.DOMAIN) and (not allowed or email in allowed)


def session_data(request: Request) -> Optional[dict]:
    raw = request.cookies.get("a2a_session") or ""
    body, _, sig = raw.partition(".")
    if not body or not hmac.compare_digest(sig, hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body.encode()))
    except Exception:
        return None
    return data if data.get("e", 0) > time.time() else None


@app.middleware("http")
async def gate(request: Request, call_next):
    if os.getenv("VERCEL") and os.getenv("DEMO_PASSCODE") and (not os.getenv("SESSION_SECRET") or not secret_is_strong(os.getenv("DEMO_PASSCODE", ""))):
        return JSONResponse({"detail": "This demo is not configured yet."}, status_code=503)  # never a guessable cookie key
    if not os.getenv("DEMO_PASSCODE"):
        if os.getenv("VERCEL"):  # hosted without a passcode: fail closed, never an open paid demo
            if request.url.path == "/health":
                return await call_next(request)
            return JSONResponse({"detail": "This demo is not configured yet."}, status_code=503)
        return await call_next(request)
    path = request.url.path
    if path in PUBLIC_PATHS or (request.method == "GET" and path.endswith("/.well-known/agent-card.json")):
        return await call_next(request)
    if path.startswith("/agents/") and hmac.compare_digest(request.headers.get("x-agent-key", ""), agent_key()):
        return await call_next(request)
    pages = ("/", "/proto", "/classic", "/leads")
    if session_name(request):
        res = await call_next(request)
        if path in pages:  # the same address shows sign-in or the page: never let a browser reuse the other one
            res.headers["Cache-Control"] = "no-store"
        return res
    if request.method == "GET" and path in pages:  # a page link signs in, then opens that page
        return FileResponse(STATIC_DIR / "login.html", headers={"Cache-Control": "no-store"})
    return JSONResponse({"detail": "Sign in first."}, status_code=401)


@app.post("/api/login")
async def login(body: dict, request: Request):
    passcode = os.getenv("DEMO_PASSCODE", "")
    name = " ".join(str(body.get("name") or "").split())[:40]
    # The secret is 128 random bits (enforced when hosted), so guessing it is hopeless however many networks try.
    # That is the bound; the right secret therefore always works, and the counters below only quiet noisy guessers.
    if not passcode or not hmac.compare_digest(str(body.get("passcode") or ""), passcode):
        net = network_block(client_ip(request))
        now = time.time()
        tries = {k: [t for t in (store.get(k) or []) if t > now - w] for k, w in
                 ((f"login_fail:{net}", LOGIN_WINDOW_S), ("login_fail:all", 3600))}
        for k, ts in tries.items():
            store.put(k, (ts + [now])[-200:])
        if len(tries["login_fail:all"]) >= LOGIN_PER_HOUR:
            log.warning("sign-in flood: %d wrong passcodes in the last hour", len(tries["login_fail:all"]))
        if len(tries[f"login_fail:{net}"]) >= LOGIN_PER_IP:
            raise HTTPException(status_code=429, detail="Too many wrong passcodes. Try again in 15 minutes.")
        raise HTTPException(status_code=401, detail="That passcode doesn't match.")
    if not name:
        raise HTTPException(status_code=400, detail="Tell us your name.")
    record(request, name, "login", via="passcode")
    res = JSONResponse({"name": name})
    res.set_cookie("a2a_session", make_cookie(name), max_age=7 * 86400, httponly=True, samesite="lax",
                   secure=request.url.scheme == "https" or bool(os.getenv("VERCEL")))
    return res


def set_session(res: Response, request: Request, name: str, email: str = "") -> Response:
    res.set_cookie("a2a_session", make_cookie(name, email=email), max_age=7 * 86400, httponly=True, samesite="lax",
                   secure=request.url.scheme == "https" or bool(os.getenv("VERCEL")))
    return res


@app.get("/api/auth-options")
async def auth_options():
    return {"google": google_auth.enabled(), "domain": google_auth.DOMAIN}


def google_callback_url(request: Request) -> str:
    host = request.headers.get("host") or request.url.netloc
    scheme = "https" if os.getenv("VERCEL") else request.url.scheme
    return f"{scheme}://{host}/auth/google/callback"


SAFE_NEXT = {"/", "/proto", "/classic", "/leads"}


@app.get("/auth/google")
async def google_start(request: Request, next: str = "/"):
    if not google_auth.enabled():
        return RedirectResponse("/?signin_error=failed", status_code=303)
    state = secrets.token_urlsafe(24)
    res = RedirectResponse(google_auth.start_url(google_callback_url(request), state), status_code=303)
    secure = request.url.scheme == "https" or bool(os.getenv("VERCEL"))
    res.set_cookie("g_state", state + "|" + (next if next in SAFE_NEXT else "/"), max_age=600, httponly=True, samesite="lax", secure=secure)
    return res


@app.get("/auth/google/callback")
async def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    kept, _, nxt = (request.cookies.get("g_state") or "").partition("|")
    nxt = nxt if nxt in SAFE_NEXT else "/"
    def refuse(why: str) -> Response:
        r = RedirectResponse(f"{nxt}?signin_error={why}", status_code=303); r.delete_cookie("g_state"); return r
    if error:
        return refuse("cancelled")
    if not kept or not state or not hmac.compare_digest(kept, state):
        return refuse("expired")
    try:
        c = await google_auth.exchange(code, google_callback_url(request))
        name, email = google_auth.identity(c), str(c.get("email") or "").lower()
    except ValueError as exc:
        return refuse(str(exc) if str(exc) in google_auth.REFUSALS else "failed")
    except Exception:
        log.exception("google sign-in failed")
        return refuse("failed")
    res = RedirectResponse(nxt, status_code=303); res.delete_cookie("g_state")
    record(request, name, "login", via="google")
    return set_session(res, request, name, email)


# ---- activity log: who signed in, on what, and what they did; read only by the owner (LOG_VIEWERS) ----
TEST_IDS = {"qa walker", "tester"}  # our own test logins stay out of the log
ACT_KINDS = {"agent"}               # what a page may report itself; sign-ins and runs are recorded by the server


def person_key(name: str) -> str:
    return " ".join((name or "").lower().split())[:60]


def device_of(request: Request) -> str:
    ua = request.headers.get("user-agent", "")
    return "mobile" if any(k in ua for k in ("Mobi", "iPhone", "Android", "iPad")) else "desktop"


def record(request: Request, name: str, kind: str, **extra) -> None:
    if not name or person_key(name) in TEST_IDS:
        return
    try:
        store.put("act:" + now_iso() + ":" + secrets.token_hex(3),
                  {"name": " ".join(name.split())[:60], "kind": kind, "device": device_of(request), "at": now_iso(), **extra})
    except Exception:  # the log never breaks a sign-in or a run
        log.exception("activity record failed")


def log_viewer(request: Request) -> bool:
    """Only the owner's verified Google login: on LOG_VIEWERS. Unset means nobody, never everybody."""
    allowed = {e.strip().lower() for e in os.getenv("LOG_VIEWERS", "").split(",") if e.strip()}
    mark = str((session_data(request) or {}).get("t") or "")
    if mark and len(os.getenv("TEST_KEY", "")) >= 24 and os.getenv("SESSION_SECRET") and hmac.compare_digest(mark, tester_mark()):
        return True  # the standing test login (signed in only by the secret tester link) checks everything the owner sees
    return team_member(request) and session_email(request).lower() in allowed


@app.post("/api/activity")
async def activity_add(request: Request, body: dict):
    name = session_name(request)
    if not name:
        raise HTTPException(status_code=401, detail="Sign in first.")
    if body.get("kind") not in ACT_KINDS:
        raise HTTPException(status_code=400, detail="Unknown activity.")
    record(request, name, "agent", persona=" ".join(str(body.get("persona") or "").split())[:30])
    return {"ok": True}


@app.get("/api/activity")
async def activity_log(request: Request):
    if not log_viewer(request):
        raise HTTPException(status_code=403, detail="Only the owner sees the activity log.")
    people: dict = {}
    def who(name: str) -> dict:
        k = person_key(name)
        if k in people and people[k]["name"].islower() and not name.islower():  # show the name as they wrote it
            people[k]["name"] = " ".join(name.split())
        return people.setdefault(k, {"name": " ".join(name.split()), "logins": 0, "mobile": 0, "desktop": 0, "agents": 0,
                                     "personas": set(), "shops": {}, "walked": None, "last_run": None, "last": "", "events": []})
    for _, e in store.list_prefix("act:", limit=5000):
        if person_key(e.get("name", "")) in TEST_IDS:
            continue
        p = who(e["name"]); p["last"] = max(p["last"], e.get("at", "")); p["events"].append(e)
        if e["kind"] == "login":
            p["logins"] += 1; p[e.get("device", "desktop")] += 1
        elif e["kind"] == "agent":
            p["agents"] += 1; p["personas"].add(e.get("persona") or "")
        elif e["kind"] == "shop":
            cat = e.get("category") or "restaurant"; p["shops"][cat] = p["shops"].get(cat, 0) + 1
    for k, v in store.list_prefix("walked:", limit=1000):  # history kept before the log began
        n = k.split(":", 1)[1]
        if n in TEST_IDS:
            continue
        p = who(people.get(n, {}).get("name") or n.title()); p["walked"] = v.get("at"); p["last"] = max(p["last"], v.get("at") or "")
    for k, v in store.list_prefix("journey:last:", limit=300):
        n = k.split(":", 2)[2]
        if n in TEST_IDS:
            continue
        p = who(people.get(n, {}).get("name") or n.title())
        p["last_run"] = {"at": v.get("at"), "area": (v.get("scan") or {}).get("area")}; p["last"] = max(p["last"], v.get("at") or "")
        if not p["shops"].get("restaurant"):
            p["shops"]["restaurant"] = 1
    out = []
    for p in people.values():
        p["personas"] = len({x for x in p["personas"] if x}); p["types"] = len(p["shops"]); p["shoppings"] = p.pop("shops")
        p["events"] = sorted(p["events"], key=lambda e: e.get("at", ""), reverse=True)[:12]
        out.append(p)
    out.sort(key=lambda p: p["last"], reverse=True)
    return {"people": out, "since": min((e["at"] for p in out for e in p["events"]), default=None)}


def walk_key(name: str) -> str:
    return "walked:" + " ".join(name.lower().split())[:60]


@app.get("/api/me")
async def me(request: Request):
    name = session_name(request)
    email = session_email(request)
    if email and name and not store.get("who:" + person_key(name)):  # a Google login's address, kept once, to name the log's owner
        store.put("who:" + person_key(name), {"email": email, "at": now_iso()})
    return {"name": name, "gate": bool(os.getenv("DEMO_PASSCODE")), "walked": bool(name and store.get(walk_key(name))),
            "team": team_member(request), "log": log_viewer(request)}


@app.get("/leads")
async def leads_page():
    return FileResponse(STATIC_DIR / "leads.html")


@app.get("/api/leads")
async def leads(request: Request):
    """Businesses that asked us to fix what agents reject them for: Singleinterface Google sign-ins only."""
    if not team_member(request):
        raise HTTPException(status_code=403, detail="Sign in with your Singleinterface Google account to see this.")
    return {"leads": [{"id": k, **v} for k, v in store.list_prefix("connect:")]}


@app.post("/api/connect")
async def connect(request: Request, body: dict):
    """A business asks Singleinterface to fix what agents reject it for. Kept for the team; nothing is sent."""
    name = session_name(request)
    if not name:
        raise HTTPException(status_code=401, detail="Sign in first.")
    clip = lambda k, n: " ".join(str(body.get(k) or "").split())[:n]
    lead = {"business": clip("business", 120), "person": clip("person", 80), "reach": clip("reach", 120),
            "lacks": clip("lacks", 300), "area": clip("area", 80), "by": name, "at": now_iso()}
    if not lead["business"] or not lead["reach"]:
        raise HTTPException(status_code=400, detail="Add your business and an email or phone number.")
    store.put("connect:" + now_iso() + ":" + secrets.token_hex(3), lead)
    return {"ok": True}


TESTER = "Tester"


@app.get("/test")
async def tester_entry(request: Request, key: str = ""):
    """The standing test identity: one secret link signs in as Tester with no form and no Google, and every
    visit starts as a first visit (walk forgotten here, saved setup cleared by the page on ?fresh=1)."""
    want = os.getenv("TEST_KEY", "")
    if len(want) < 24 or not hmac.compare_digest(key, want):
        raise HTTPException(status_code=404)
    store.delete(walk_key(TESTER))
    res = RedirectResponse("/?fresh=1", status_code=303)
    res.headers["Cache-Control"] = "no-store"
    res.set_cookie("a2a_session", make_cookie(TESTER, tester=True), max_age=7 * 86400, httponly=True, samesite="lax",
                   secure=request.url.scheme == "https" or bool(os.getenv("VERCEL")))
    return res


@app.post("/api/walked")
async def walked(request: Request):
    """The guided run is done for this login: setting up an own agent opens, now and on every later sign-in."""
    name = session_name(request)
    if not name:
        raise HTTPException(status_code=401, detail="Sign in first.")
    store.put(walk_key(name), {"at": now_iso()})
    return {"walked": True}


@app.post("/api/logout")
async def logout():
    res = JSONResponse({"ok": True})
    res.delete_cookie("a2a_session")
    return res
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def make_http() -> httpx.AsyncClient:
    key = agent_key()
    return httpx.AsyncClient(timeout=45.0, headers={"X-Agent-Key": key} if key else None)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_config() -> BuyerConfig:
    saved = store.get("agent_config")
    return BuyerConfig(**saved) if saved else BuyerConfig()


def agent_payload(cfg: BuyerConfig) -> dict:
    return {"config": cfg.model_dump(), "authority": buyer.authority(cfg), "saved": store.get("agent_config") is not None}


@app.get("/api/agent")
async def get_agent():
    return agent_payload(load_config())


@app.put("/api/agent")
async def put_agent(cfg: BuyerConfig):
    if cfg.cap_inr > cfg.budget_inr:
        cfg = cfg.model_copy(update={"cap_inr": cfg.budget_inr})
    store.put("agent_config", cfg.model_dump())
    return agent_payload(cfg)


@app.post("/api/agent/parse")
async def parse_agent(body: dict):
    sentence = str(body.get("sentence") or "").strip()
    if not sentence:
        raise HTTPException(status_code=400, detail="Say what you want to buy.")
    check_daily_cap()
    meter = SpendMeter()
    try:
        cfg = await buyer.parse_intent(sentence, load_config(), meter)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not read that: {exc}")
    finally:
        store.add_spend(today(), meter.dollars)
    store.put("agent_config", cfg.model_dump())
    return {**agent_payload(cfg), "spend_usd": round(meter.dollars, 4)}


def age_minutes(iso: Optional[str]) -> Optional[int]:
    if not iso:
        return None
    try:
        return int((datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() // 60)
    except ValueError:
        return None


@app.get("/api/market")
async def get_market(request: Request):
    scan = store.latest_scan()
    merchants = [m for m in store.list_merchants() if m.place_id]
    views = sorted((scanner.merchant_view(m) for m in merchants),
                   key=lambda v: -((v.get("score") or {}).get("total") or 0))
    base = get_base_url(request)
    given = sheet_rows()
    for v in views:
        v["agent_card_url"] = f"{base}/agents/{v['slug']}/.well-known/agent-card.json"
        v["sheet"] = given.get(v["place_id"])
    return {"scan": scan, "age_minutes": age_minutes(scan["created_at"]) if scan else None,
            "agents": views, "count": len(views)}


# ---------------------------------------------------------------- your sheet of stock and prices

def sheet_rows() -> dict:
    """Each shop's row from your sheet, with when it was added."""
    saved = store.get("sheet") or {}
    return {pid: {**r, "at": saved.get("at")} for pid, r in (saved.get("rows") or {}).items()}


def sheet_summary(saved: Optional[dict]) -> dict:
    saved = saved or {}
    rows = saved.get("rows") or {}
    return {"shops": len(rows), "at": saved.get("at"), "by": saved.get("by"), "file": saved.get("file"),
            "names": sorted(r.get("name", "") for r in rows.values())}


@app.get("/api/sheet")
async def get_sheet():
    return sheet_summary(store.get("sheet"))


@app.get("/api/sheet/template.{kind}")
async def sheet_template(kind: str):
    if kind not in ("xlsx", "csv"):
        raise HTTPException(status_code=404, detail="Download the sheet as xlsx or csv.")
    merchants = [m for m in store.list_merchants() if m.place_id]
    rows = sheet.template_rows(merchants, (store.get("sheet") or {}).get("rows") or {}, load_config().product)
    data = sheet.to_xlsx(rows) if kind == "xlsx" else sheet.to_csv(rows)
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if kind == "xlsx" else "text/csv; charset=utf-8"
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="shop-stock-and-prices.{kind}"'})


async def read_sheet_upload(request: Request) -> tuple[dict, str]:
    data = await request.body()
    name = (request.headers.get("x-filename") or "sheet.csv")[:120]
    try:
        return sheet.parse(data, name, [m for m in store.list_merchants() if m.place_id]), name
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc) or "This file could not be read.")


@app.post("/api/sheet/preview")
async def sheet_preview(request: Request):
    res, _ = await read_sheet_upload(request)
    return {"shops": len(res["rows"]), "names": sorted(r["name"] for r in res["rows"].values()),
            "counts": res["counts"], "skipped": res["skipped"], "blank": res["blank"]}


@app.post("/api/sheet/apply")
async def sheet_apply(request: Request):
    res, name = await read_sheet_upload(request)
    if not res["rows"]:
        raise HTTPException(status_code=400, detail="No row in this sheet has a figure to use.")
    store.put("sheet:prev", store.get("sheet") or {})
    store.put("sheet", {"rows": res["rows"], "at": sheet.stamp(), "by": session_name(request) or "you", "file": name})
    return {**sheet_summary(store.get("sheet")), "skipped": res["skipped"]}


@app.post("/api/sheet/undo")
async def sheet_undo():
    store.put("sheet", store.get("sheet:prev") or {})
    store.put("sheet:prev", {})
    return sheet_summary(store.get("sheet"))


@app.post("/api/scan/stream")
async def scan_stream(body: dict):
    check_daily_cap()
    if scanning():
        raise HTTPException(status_code=409, detail="A scan is already running.")
    if busy_run():
        raise HTTPException(status_code=409, detail="Your agent is shopping; scan after it finishes.")
    if waiting_deal():
        raise HTTPException(status_code=409, detail="Your agent is waiting for you on a deal; approve or reject it first.")
    try:
        box = tuple(float(x) for x in body["box"])
        assert len(box) == 4 and box[0] < box[2] and box[1] < box[3]
    except Exception:
        raise HTTPException(status_code=400, detail="Draw an area on the map first.")
    category = str(body.get("category") or "").strip() or "smartphone store"
    area = str(body.get("area") or "").strip() or "the selected area"
    product = load_config().product
    if not store.try_lock("scan", SCAN_TTL_S):  # claimed before we answer, on every instance at once
        raise HTTPException(status_code=409, detail="A scan is already running.")

    async def gen():
        meter = SpendMeter()
        try:
            async for ev in scanner.run_scan(category, area, box, product, meter, store):
                yield sse_event(ev["type"], ev)
        except SpendCapReached as exc:
            yield sse_event("error", {"type": "error", "message": str(exc)})
        except Exception as exc:
            yield sse_event("error", {"type": "error", "message": f"The scan stopped: {exc}"})
        finally:
            store.add_spend(today(), meter.dollars)
            store.unlock("scan")

    return StreamingResponse(gen(), media_type="text/event-stream", headers=SSE_HEADERS)


@app.post("/api/journey/stream")
async def journey_stream(request: Request, body: dict):
    """A live run of the personal-agent journey in any box: real reads and model turns, simulated terms."""
    check_daily_cap()
    if store.spend_on(today()) + journey.RUN_CAP_USD > DAILY_CAP_USD:  # a run starts only if its own cap still fits today
        raise HTTPException(status_code=429, detail="Today's spend limit is nearly used up. It resets at midnight India time.")
    try:
        box = tuple(float(x) for x in body["box"])
        assert len(box) == 4 and box[0] < box[2] and box[1] < box[3]
        assert box[2] - box[0] <= 0.06 and box[3] - box[1] <= 0.06
    except Exception:
        raise HTTPException(status_code=400, detail="Draw a box of a few streets, up to about 6 km across.")
    area = " ".join(str(body.get("area") or "").split())[:80] or "the area you drew"
    given = journey.clean_passport(body.get("passport"))
    first = ((session_name(request) or "you").split() or ["you"])[0]
    name = first[:1].upper() + first[1:]
    owner_key = last_key(session_name(request) or "")
    if not store.try_lock("journey", SCAN_TTL_S):
        raise HTTPException(status_code=409, detail="Another live run is going. Try again in about two minutes.")
    record(request, session_name(request) or "", "shop", category="restaurant", area=area)

    async def gen():
        meter = SpendMeter()
        try:
            async for ev in journey.run(box, area, given, name, meter):
                if ev["type"] == "result":
                    store.put(owner_key, {"scan": ev["scan"], "talk": ev["talk"], "by": name, "at": now_iso()})
                yield sse_event(ev["type"], ev)
        except SpendCapReached as exc:
            yield sse_event("error", {"type": "error", "message": f"{exc} Your agent stopped; nothing was paid."})
        except Exception as exc:  # the detail stays in the server log; the person gets the plain reason
            log.exception("live journey failed")
            yield sse_event("error", {"type": "error", "message": journey_failure(exc)})
        finally:
            store.add_spend(today(), meter.dollars)
            store.unlock("journey")

    return StreamingResponse(gen(), media_type="text/event-stream", headers=SSE_HEADERS)


def journey_failure(exc: Exception) -> str:
    """A plain reason for a stopped live run, without internal detail."""
    name = type(exc).__name__.lower()
    if "timeout" in name:
        why = "a model call took too long to answer"
    elif "ratelimit" in name or "overloaded" in name:
        why = "the model service was busy"
    elif "http" in name or "connect" in name:
        why = "a listing or review source didn't answer"
    else:
        why = "of an internal error"
    return f"Your agent stopped because {why}. Nothing was paid. Try again in a minute."


def last_key(name: str) -> str:
    """Each login's own latest live run: one viewer never opens another's."""
    return "journey:last:" + " ".join(name.lower().split())[:60]


@app.get("/api/journey/last")
async def journey_last(request: Request):
    return store.get(last_key(session_name(request) or "")) or {}


# ---------------------------------------------------------------- runs

def persist(run: dict) -> None:
    store.save_run(run["id"], run["status"], run["created_at"],
                   {k: v for k, v in run.items() if not k.startswith("_")})


def emit(run: dict, ev: dict) -> None:
    ev = {**ev, "seq": len(run["events"]), "t": round(time.time(), 2)}  # the finale reads real timings
    run["events"].append(ev)
    persist(run)
    old = run["_changed"]
    run["_changed"] = asyncio.Event()
    old.set()


async def drive(run: dict, source) -> None:
    """Runs a journey in the background, so a closed tab or a reload never kills it."""
    try:
        async for ev in source:
            emit(run, ev)
            run["spend_usd"] = round(run["_meter"].dollars, 4)
    except SpendCapReached as exc:
        run["status"] = "error"
        emit(run, {"type": "error", "message": f"{exc} Your agent stopped; nothing was paid."})
    except Exception as exc:
        run["status"] = "error"
        emit(run, {"type": "error", "message": f"Your agent stopped: {exc}"})
    finally:
        if run["status"] == "running":
            run["status"] = "done"
        await run["_http"].aclose()
        store.add_spend(today(), run["_meter"].dollars - run.get("_meter_start", 0.0))
        emit(run, {"type": "status", "status": run["status"], "spend_usd": round(run["_meter"].dollars, 4)})


async def tail(run: dict, start: int):
    """Streams a run's events from `start`. Ends on the run's closing status event, or at once for a run
    with no journey in flight (a kept run after a restart)."""
    i = start
    while True:
        changed = run["_changed"]
        if i < len(run["events"]):
            ev = run["events"][i]
            i += 1
            yield sse_event(ev["type"], ev)
            if ev["type"] == "status" and ev.get("status") != "running" and i == len(run["events"]):
                return
            continue
        task = run.get("_task")
        if (task is None or task.done()) and run["status"] != "running":
            return
        await changed.wait()


async def tail_db(run_id: str, start: int):
    """Follows a run another instance is driving, by reading its kept events."""
    i = start
    while True:
        saved = store.get_run(run_id)
        if not saved:
            return
        evs = saved.get("events", [])
        while i < len(evs):
            ev = evs[i]
            i += 1
            yield sse_event(ev["type"], ev)
            if ev["type"] == "status" and ev.get("status") != "running" and i == len(evs):
                return
        if saved["status"] != "running":
            return
        if not fresh(saved):  # its driver died: close it here, then show the closing events
            run = live_run(run_id)
            async for out in tail(run, i):
                yield out
            return
        await asyncio.sleep(POLL_S)


def follow(run: dict, start: int):
    return tail(run, start) if driven_here(run) or run.get("status") != "running" else tail_db(run["id"], start)


async def hold(stream, run: dict):
    """Keeps this request open until the journey ends, even if the page goes away: on Vercel the work lives
    only as long as a request does."""
    try:
        async for out in stream:
            yield out
    finally:
        task = run.get("_task")
        if task and not task.done():
            with anyio.CancelScope(shield=True):
                await task


def live_run(run_id: str) -> Optional[dict]:
    run = RUNS.get(run_id)
    if run and (driven_here(run) or "_task" not in run and not store.get_run(run_id)):
        return run
    saved = store.get_run(run_id)
    if not saved:
        return run
    saved.setdefault("events", [])
    saved["_changed"] = asyncio.Event()
    RUNS[run_id] = saved
    if saved.get("status") == "running" and not fresh(saved):  # nothing is driving it: its server stopped mid-run
        saved["status"] = "error"
        emit(saved, {"type": "error", "message": "The server restarted while your agent was shopping. Nothing was paid; send it again."})
        emit(saved, {"type": "status", "status": "error", "spend_usd": saved.get("spend_usd", 0)})
    return saved


def start_background(run: dict, source_factory) -> None:
    run["_http"] = make_http()
    run["_meter"] = run.get("_meter") or SpendMeter()
    run["_meter"].dollars = max(run["_meter"].dollars, float(run.get("spend_usd") or 0))
    run["_meter_start"] = run["_meter"].dollars
    run["status"] = "running"
    persist(run)
    run["_task"] = asyncio.create_task(drive(run, source_factory(run["_http"], run["_meter"])))


async def list_price_for(product: str, meter: SpendMeter, context_id: str, lookup: bool = True) -> Optional[int]:
    """Pins the run's product for its sellers; with lookup, also today's price of it, read once a day (one web read)."""
    if not lookup:
        store.put(f"ctxprice:{context_id}", {"product": product, "list_price_inr": None})
        return None
    key = f"listprice:{today()}:{' '.join(buyer._toks(product))}"
    hit = store.get(key)
    if not hit:
        res = await scanner.lookup_list_price(product, meter)
        hit = {"product": product, "list_price_inr": res.get("list_price_inr"), "source_url": res.get("source_url"),
               "as_of": res.get("as_of"), "fresh": bool(res.get("fresh"))}
        if hit["list_price_inr"] and hit["fresh"]:  # a stale price is used once, never kept
            store.put(key, hit)
    store.put(f"ctxprice:{context_id}", hit)
    return hit["list_price_inr"]


@app.post("/api/run/stream")
async def run_stream(request: Request):
    busy = busy_run()
    if busy:
        raise HTTPException(status_code=409, detail={"running": busy["id"], "by": busy.get("by")})
    check_daily_cap()
    if scanning():
        raise HTTPException(status_code=409, detail="The market is still being built; send your agent when the scan finishes.")
    merchants = [m for m in store.list_merchants() if m.place_id]
    if not merchants:
        raise HTTPException(status_code=400, detail="Build the market first.")
    cfg = load_config()
    run = {"id": f"run-{uuid.uuid4().hex[:8]}", "status": "running", "created_at": now_iso(), "events": [],
           "by": session_name(request) or "Someone", "_changed": asyncio.Event()}
    RUNS[run["id"]] = run
    base = get_base_url(request)
    scan_product = (store.latest_scan() or {}).get("product")
    given = sheet_rows()
    start_background(run, lambda http, meter: buyer.start(run, cfg, merchants, base, http, meter,
                                                         scan_product=scan_product, list_price_for=list_price_for,
                                                         given=given))
    emit(run, {"type": "run", "id": run["id"]})
    return StreamingResponse(hold(tail(run, 0), run), media_type="text/event-stream", headers=SSE_HEADERS)


@app.post("/api/run/{run_id}/resolve")
async def resolve_run(run_id: str, req: ResolveRequest):
    run = live_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    if run.get("status") != "waiting":
        raise HTTPException(status_code=409, detail="This run is not waiting for you.")
    if req.action != "reject":
        check_daily_cap()
    run["status"] = "running"
    start = len(run["events"])
    start_background(run, lambda http, meter: buyer.resolve(run, req.action, req.counter_inr, http, meter))
    return StreamingResponse(hold(tail(run, start), run), media_type="text/event-stream", headers=SSE_HEADERS)


@app.get("/api/run/{run_id}/live")
async def follow_run(run_id: str, since: int = 0):
    """Re-attach to a run after a reload: replays from `since`, then follows live."""
    run = live_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    return StreamingResponse(follow(run, since), media_type="text/event-stream", headers=SSE_HEADERS)


@app.get("/api/run/{run_id}/events")
async def replay_run(run_id: str):
    run = RUNS.get(run_id) or store.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    return {"id": run_id, "status": run["status"], "created_at": run.get("created_at"), "config": run.get("config"),
            "events": [{**e, "replay": True} for e in run.get("events", [])]}


@app.get("/api/runs/last")
async def last_run():
    saved = store.last_run()
    live = sorted(RUNS.values(), key=lambda r: r.get("created_at", ""), reverse=True)
    run = max([x for x in (live[0] if live else None, saved) if x], key=lambda r: r.get("created_at", ""), default=None)
    if not run:
        return {"id": None}
    run = live_run(run["id"]) or run  # closes a run the last server left running
    return {"id": run["id"], "status": run["status"], "created_at": run.get("created_at"),
            "events": len(run.get("events", [])), "by": run.get("by")}
