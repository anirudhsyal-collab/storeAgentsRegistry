# Agent Market Demo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One page where a person configures a buying agent, scans ~30 real businesses in an area into A2A agents, and watches their agent discover, shortlist, negotiate, decide (or come back to them) and settle a dummy signed payment, live.

**Architecture:** Extend the existing FastAPI app. Outside reads (Places, RapidAPI reviews, DataForSEO, websites) enter through one `sources/` package; one scoring module turns them into metric objects; Claude (one wrapper) runs every agent. Two SSE streams drive the page: `/api/scan/stream` and `/api/run/stream`. Business agents keep their real A2A v1.0 endpoints; the buyer talks to them over HTTP.

**Tech Stack:** Python 3.12, FastAPI, httpx, SQLite, `anthropic` SDK (`claude-sonnet-5-5` for the buyer, `claude-haiku-5-5` for business agents and website reading), pytest + respx; front end: one HTML page + `app.js`, si-design kit CSS, Leaflet (CARTO dark tiles).

**Spec:** `docs/design/2026-11-28-agent-market-demo-design.md`

## Global Constraints

- Run with Python 3.12 venv: `/private/tmp/claude-501/-Users-anirudh-syal-Downloads-a2a-merchant-index/28045b79-74d8-49c6-931c-97bb36c2c2dc/scratchpad/venv312` (system Python is 3.9; do not use it).
- Keys come only from `.env` (mode 0600): `ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY`, `RAPIDAPI_KEY`, `RAPIDAPI_REVIEWS_HOST=local-business-search.p.rapidapi.com`, `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD`. Never print, log or return a key; tests never read `.env`.
- Gemini is removed: no `google-genai` import anywhere; `requirements.txt` drops it and adds `anthropic`.
- Models (Anirudh, 28 Nov: "Don't use Opus… slightly cheaper"): `claude-sonnet-5-5` ($2 / $10 per 1M) for the buyer's agent (intent, conversation turns, decision); `claude-haiku-5-5` ($0.10 / $0.50 per 1M) for business agents, website reading and the list-price lookup. Never Opus. Set `effort` explicitly (`low` for Haiku, `medium` for the buyer's decision, `low` for its turns); no `thinking: disabled` (400 on both), no `temperature`, no `budget_tokens`, no prefill; JSON via structured outputs (`output_config.format`) — confirm the exact Python call in the claude-api skill's `python/claude-api/tool-use.md` before writing it.
- Every figure sent to the page is a metric object `{value, unit, state: measured|estimated|simulated|not_scanned, source, proxy?}`. Unknown is `null` + `not_scanned`, never 0.
- Money: rupees, Indian grouping, zero decimals (`₹74,999`). Screen copy: no vendor, API or model names; no emoji; buttons are verb + object (+ count).
- Defaults (spec §7): category "smartphone store", area 122002 Gurgaon (DLF Phase 2 / CyberHub; centre 28.4950, 77.0895), ask "Pixel 9 Pro 256GB", budget ₹75,000, auto-approve cap ₹72,000, deadline Saturday, shortlist 5, radius 5 km, agent score ≥ 50, ≤ 3 rounds per seller, score weights Profile 30 / Trust 30 / Visibility 20 / Catalogue 20.
- Spend cap: a run or scan stops starting new model calls past $1 of model spend (tokens × each model's price), and says so on the stream. Expected: scan ≈ $1.2 (Places ≈ $1, model ≈ $0.05); run ≈ $0.25.
- No step may be silent > 2 s: every long operation emits an SSE `step` event before it starts.
- One outside failure never stops a scan or run: the store or thread is marked failed with the reason; the rest continue.
- Keep `registry.py`'s URL guard, search and key scoping; keep A2A v1.0 wire format (official `a2a-sdk` must still pass).
- Not a git repo: no commits until Anirudh says so. Each task ends with its tests passing instead.

## Review Focus

1. A store with no website, or a website that times out or blocks → agent still built; Catalogue = `not_scanned`, reason shown; scan continues. (Task 3 test)
2. The buyer model proposes accepting above the cap, above budget, or without a must-have → code turns it into an escalation, never a payment. (Task 6 test)
3. A sparse area returns fewer than 30 places (or zero) → scan says "found 12 in this area" (or "none found, widen the box"), never an error. (Task 2 test)
4. A business agent times out or returns a JSON-RPC error mid-conversation → that thread ends "no answer", others finish, decision uses the rest. (Task 6 test)
5. Pressing Send twice, or reloading mid-run → one run at a time (409 with the running run's id); reload reattaches to the kept run's events. (Task 7 test)

---

### Task 1: Claude wrapper and spend meter

**Files:**
- Create: `llm.py`, `tests/test_llm.py`, `requirements-dev.txt` (`pytest`, `respx`, `pytest-asyncio`)
- Modify: `requirements.txt` (remove `google-genai`, add `anthropic>=1.0`)

**Interfaces:**
- Produces: `BUYER_MODEL = "claude-sonnet-5-5"`, `WORKER_MODEL = "claude-haiku-5-5"`, `PRICES = {BUYER_MODEL: (2.0, 10.0), WORKER_MODEL: (0.10, 0.50)}` ($ per 1M in, out).
- Produces: `class SpendMeter: add(model: str, usage) -> None; dollars: float; over_cap(cap: float = 1.0) -> bool`
- Produces: `async def ask_json(system: str, prompt: str, schema: dict, *, model: str, meter: SpendMeter, effort: str = "low") -> dict` — raises `SpendCapReached` if `meter.over_cap()` before calling; raises `ModelError(reason)` on refusal / bad JSON after one retry.

- [ ] **Step 1: Write failing tests** — `test_meter_prices_by_model` (Sonnet 1,000,000 in + 100,000 out → `3.0`; Haiku same usage → `0.15`); `test_ask_json_refuses_past_cap` (meter at 1.01 → `SpendCapReached`, no HTTP call made, asserted with respx); `test_ask_json_parses_structured_output` (respx-mocked `/v1/messages` returning a text block with `{"ok": true}` → `{"ok": True}`, meter increased).
- [ ] **Step 2: Run** `pytest tests/test_llm.py -v` → FAIL (module missing).
- [ ] **Step 3: Implement** with `anthropic.AsyncAnthropic()`, `output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}}`; check `stop_reason == "refusal"` before reading content.
- [ ] **Step 4: Run** tests → PASS. Then one live call per model with a 10-token prompt and a tiny JSON schema, to prove the key, structured outputs on both models and the call shape (cost < $0.01); print only `ok` and the token counts.

### Task 2: Area scan from Places

**Files:**
- Create: `sources/__init__.py`, `sources/places.py`, `tests/test_places.py`

**Interfaces:**
- Produces: `@dataclass Place(place_id, name, address, lat, lng, rating, review_count, photo_count, website, maps_url, phone: bool, hours: bool, open_status)`
- Produces: `async def scan_places(category: str, box: tuple[float,float,float,float], limit: int = 30) -> list[Place]` — box is (south, west, north, east).

- [ ] **Step 1: Failing tests** — `test_scan_paginates_to_limit` (respx: page 1 with 20 + `nextPageToken`, page 2 with 20 → 30 returned, 2 calls); `test_scan_sparse_area` (12 results, no token → 12); `test_scan_none` (empty → `[]`); `test_place_photo_count_from_photos_len`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** with Places API (New) `places:searchText`, `textQuery=category`, `locationRestriction.rectangle` from the box, `pageSize=20`, field mask `places.id,places.displayName,places.formattedAddress,places.location,places.rating,places.userRatingCount,places.websiteUri,places.googleMapsUri,places.businessStatus,places.nationalPhoneNumber,places.regularOpeningHours,places.photos,nextPageToken`.
- [ ] **Step 4: Run** → PASS.

### Task 3: Reviews, visibility, website readers

**Files:**
- Create: `sources/reviews.py`, `sources/visibility.py`, `sources/website.py`, `tests/test_sources.py`
- Modify: `ingestor.py` — delete Gemini code; keep `make_slug`, `extract_json_object`; move `scrape_website_snippet` into `sources/website.py` behind `registry.assert_public_url`.

**Interfaces:**
- Produces: `async def read_reviews(place: Place, limit: int = 40) -> ReviewStats` with `ReviewStats(count_read, newest_days, last_90d, owner_reply_rate, themes: list[str] | None, sample: list[str])`. RapidAPI `GET /business-reviews-v2?business_id=…&limit=…&region=in&language=en`; `business_id` is the Google id (`0x…:0x…`) — get it from `GET /search` (name + address, limit 1) if Places' id is not accepted; verify which with one live call and record it in the docstring.
- Produces: `async def read_visibility(category: str, area: str, centre: tuple[float,float]) -> Visibility` with `Visibility(monthly_searches: int | None, rank_by_place: dict[str, int])` — ONE DataForSEO Google Maps SERP call per scan (`/v3/serp/google/maps/live/advanced`, keyword `f"{category} near {area}"`, `location_coordinate=f"{lat},{lng},14z"`, depth 100), matched to stores by `place_id`, and ONE search-volume call (`/v3/keywords_data/google_ads/search_volume/live`, location India). Verify both endpoints with one live call each (< $0.10) and record request/response shape in the docstring.
- Produces: `async def read_website(place: Place, product: str, meter: SpendMeter) -> Catalogue` with `Catalogue(found: bool, reason: str | None, items: list[str], price_for_product: int | None, offers: list[dict])` — fetch text (guarded, 10 s, 5,000 chars), then `ask_json` to extract.

- [ ] **Step 1: Failing tests** — `test_reviews_stats` (fixture of 5 reviews with dates/owner replies → `owner_reply_rate == 0.4`, `newest_days` correct); `test_visibility_matches_by_place_id`; `test_visibility_service_down_returns_none` (500 → `Visibility(None, {})`, no raise); `test_website_missing_is_not_scanned` (no URL → `found=False, reason="no website on the listing"`); `test_website_blocked` (403 → `found=False, reason="website refused the read"`).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.

### Task 4: Agent score and the market build

**Files:**
- Create: `scoring.py`, `scan.py`, `tests/test_scoring.py`, `tests/test_scan.py`
- Modify: `models.py` (`MerchantKnowledgeBase` gains `place_id, lat, lng, score: dict, sim: dict`), `store.py` (table `scans(id, created_at, payload)`; `latest_scan()`)

**Interfaces:**
- Produces: `def score_agent(place, reviews, visibility, catalogue) -> dict` → `{"total": int, "parts": {"profile": Metric, "trust": Metric, "visibility": Metric, "catalogue": Metric}}`; weights 30/30/20/20; Visibility state `estimated`, proxy `"local search rank × monthly searches"`.
- Produces: `def simulate_seller(place_id: str, list_price: int, total_score: int) -> dict` → `{"stock_units", "floor_price", "room_pct"}`; deterministic from `hash(place_id)`; `room_pct` between 1 and 5, higher for higher scores; state `simulated`.
- Produces: `async def run_scan(category, area, box, product, meter) -> AsyncIterator[dict]` yielding SSE payloads `{"type": "found"|"step"|"agent_live"|"store_failed"|"done", ...}`; up to 6 stores built concurrently; saves each merchant and the scan.

- [ ] **Step 1: Failing tests** — `test_score_full_profile_is_high` / `test_score_unknown_parts_not_zero` (missing visibility → part `not_scanned`, total re-weighted over known parts, `total_basis` says so); `test_simulate_is_deterministic`; `test_scan_one_store_failing_continues` (reviews raises for store 2 → events contain `store_failed` for 2 and `agent_live` for 1 and 3).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** Starting price per spec §4: website price (measured) else official list price via one `ask_json` per scan for the product (estimated). **Step 4: Run** → PASS.

### Task 5: Business agent on Claude

**Files:**
- Modify: `agents.py` (`run_merchant_agent_turn` → async, Claude, negotiation-aware), `main.py` (A2A route awaits it), `tests/test_merchant_agent.py`

**Interfaces:**
- Consumes: merchant `sim` from Task 4.
- Produces: merchant reply data part: `{"has_it": bool, "units": int, "quote_inr": int|null, "price_state": "measured"|"estimated", "ready_by": str, "terms": [str], "final": bool, "decline_reason": str|null}`. Message data in: `{"ap2MandateType": "IntentMandate"|"CounterOffer"|"PaymentMandate", ...}`.
- Rule in code after the model: a quote below `floor_price` is raised to `floor_price`; `units` never above `stock_units`.

- [ ] **Step 1: Failing tests** — `test_counter_below_floor_is_clamped`; `test_payment_mandate_needs_valid_signature` (unsigned → task `TASK_STATE_REJECTED`); keep the existing official-SDK check passing (`tests/test_a2a_sdk.py`, moved from the scratchpad script).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.

### Task 6: The buyer's agent: harness, discovery, talks, decision, mandates

**Files:**
- Create: `buyer.py`, `mandates.py`, `tests/test_buyer.py`, `tests/test_mandates.py`
- Modify: `models.py` (`BuyerConfig` replaces `BuyerNegotiationRequest`)

**Interfaces:**
- Produces: `BuyerConfig(name, product, variants_ok: list[str], deadline: str, area, pickup: bool, budget_inr, cap_inr, payment: str, must_haves: list[str], deal_breakers: list[str], tone: Literal["firm","friendly","brief"], language: Literal["en","hinglish"])`
- Produces: `async def parse_intent(sentence: str, current: BuyerConfig, meter) -> BuyerConfig` (fills only what the sentence says).
- Produces: `def discover(config, merchants) -> list[dict]` — starts from `registry.search_registry(q=config.product, zone=config.area)` (so the stream can say "matched N of M"), then deterministic; each merchant → `{"slug", "passed": bool, "reasons": [str], "fit": int}`; rules: product match, ≤ 5 km from area centre, score ≥ 50, ready by deadline (if known), has a starting price. Shortlist = top 5 passed by `fit`.
- Produces: `async def converse(config, agent, meter) -> AsyncIterator[dict]` — ≤ 3 rounds over real A2A HTTP; events `turn` with `{"slug","round","from","text","wire"}`.
- Produces: `def guard(decision, config, offers) -> Literal["accept","escalate","none"]` plus `why: str` — accept only if price + add-ons ≤ cap, ≤ budget, all must-haves met; else escalate; no offers → none.
- Produces: `mandates.sign(kind, body) -> dict` / `mandates.verify(m) -> bool` (HMAC-SHA256, key `DEMO_MANDATE_KEY` generated into `data/demo_mandate.key` on first use, labelled demo key); kinds `IntentMandate`, `CartMandate`, `PaymentMandate`.

- [ ] **Step 1: Failing tests** — `test_discover_drops_with_reason` (far store → "6.2 km away, beyond 5 km"); `test_guard_over_cap_escalates` (model said accept at ₹73,000 with cap ₹72,000 → `escalate`); `test_guard_missing_must_have_escalates`; `test_guard_over_budget_never_accepts`; `test_converse_timeout_thread_ends_no_answer` (respx timeout → final event `{"status":"no_answer"}`); `test_mandate_roundtrip_and_tamper` (edit amount → `verify` False).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement**; the decision prompt returns `{"winner_slug","why","others":[{"slug","why_not"}],"recommendation"}` and the guard has the last word. **Step 4: Run** → PASS.

### Task 7: API routes, run state, replay

**Files:**
- Modify: `main.py` (replace old buyer routes; keep registry and A2A routes), `store.py` (tables `agent_config`, `runs(id, status, created_at, events)`)
- Create: `tests/test_api.py`

**Interfaces:**
- Routes: `GET/PUT /api/agent` (BuyerConfig); `POST /api/agent/parse {sentence}`; `GET /api/market` (latest scan with metrics, age); `POST /api/scan/stream {category, area, box}` (SSE); `POST /api/run/stream` (SSE: `step`, `discovered`, `shortlist`, `turn`, `decision`, `escalation`, `mandate`, `receipt`, `error`); `POST /api/run/{id}/resolve {action: approve|counter|reject, counter_inr?}` (SSE continues that run); `GET /api/run/{id}/events` (replay, each event marked `replay: true`); `GET /api/runs/last`.
- One run at a time: second `POST /api/run/stream` while one is `running` → 409 `{"running": id}`.

- [ ] **Step 1: Failing tests** — `test_second_run_409`; `test_replay_marks_events`; `test_resolve_counter_continues_thread` (fake merchants via respx).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS; full suite `pytest -q` → all pass.

### Task 8: The page

**Files:**
- Create: `static/si-design.css` (copy of `~/.claude/skills/si-design/kit/si-design.css`, unmodified), `static/app.js`
- Rewrite: `static/index.html`

**Interfaces:**
- Consumes: Task 7 routes and SSE event names exactly as listed there.

Layout (spec §3): left rail = seven-step stepper (`01 Your agent … 07 Payment`), each step `.done` / `.now` / later; one `.btn.primary` at a time; centre/right = the stage for the current step. Step 01: one sentence field + the editable configuration card with the three authority lists (Does alone / Asks you first / Never). Step 02: Leaflet map with a drag-box, pins drop on `found`, fill on `agent_live`; legend with counts; each pin opens its record (score parts with state chips, "Open on Google"). Step 03: narrated `step` lines (working dots + seconds counter) and pins recolouring pass/drop. Step 04: shortlist rows (rank, score chips, why) + "See all N dropped". Step 05: five threads side by side, turns streaming, "Show the wire" per turn. Step 06: decision card; escalation card with Approve / Counter / Reject. Step 07: mandate chain (Intent → Cart → Payment, each "signed") with travelling dots, receipt card, "No real money moved". Bold dark, Stage intensity; motion off under reduced motion; replay shows a "Replay of the run from <time>" pill on every step.

- [ ] **Step 1:** Build steps 01–02 against the kept market; run the server; drive it with Playwright (click Save my agent, see market). 
- [ ] **Step 2:** Build 03–07; drive one full run with faked merchants (a `DEMO_FAKE_LLM=1` switch in `llm.py` that returns fixtures; test-only, off by default).
- [ ] **Step 3:** Sweep: `NODE_PATH=<playwright dir> THEMES=dark FPS=1 node ~/.claude/skills/si-design/scripts/sweep.js <out> http://127.0.0.1:8080/` at 1440, 1280, 390; read every screenshot; fix every clip, wrap, overlap, console error; re-run until clean.

### Task 9: Real scan and one real run (paid, ~$1.5)

- [ ] **Step 1:** State the spend to Anirudh and get his yes before the first paid scan.
- [ ] **Step 2:** Real scan of the default area; check every agent's four score parts against its Google listing for 3 stores (open on Google).
- [ ] **Step 3:** One real run with defaults; expect the escalation card (cap ₹72,000); Approve → signed mandate → receipt. Then Counter path once.
- [ ] **Step 4:** Walk every control at 1440 and 390 and write the walk (control → what it did) into `docs/worklog.md`.
