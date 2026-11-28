# Agent Market demo — design

Date: 28 Nov 2026 · Owner: Anirudh · Builder: Claude
Status: draft for Anirudh's approval

## 1. Intent and the why

Anirudh shows his CEO, live on one screen, how buying works once both sides have agents.
A person configures their own buying agent; real businesses in a real area get agents built
from their public data; the person's agent discovers them, talks to them, decides, comes back
to the person when it must, and triggers a (dummy) payment.

What the CEO should walk away believing:
- Every business will be represented by an agent, and **how good that agent is depends on the
  business's public data** (listing completeness, reviews, visibility, website).
- Buyers' agents will choose among them by explicit parameters, not by ads.
- There is a real protocol for this (A2A for agents talking, AP2-style mandates for paying),
  and humans stay in charge of the money.

Audience: Anirudh and his CEO, in a room, one laptop. Bold dark, Stage intensity
(si-design §0): flights, travelling dots, count-ups allowed.

## 2. Goals, non-goals, anti-goals

Goals
- Real businesses, real public data, real model calls, real A2A HTTP between agents.
- The whole journey on one page in seven numbered steps, each watched as it happens.
- Every number on screen carries its source and whether it is measured, estimated or simulated.

Non-goals
- No real money, no real orders, no messages sent to real businesses.
- No multi-user product, sign-in, or production hardening beyond what is already in place.
- No mobile-first layout (checked at 390 px so nothing breaks, but the room is a laptop).

Anti-goals (a failure even if it works)
- A stalled screen in the room (any silent wait over ~2 s).
- A made-up number shown as real (a store's price or stock presented as measured).
- A dashboard of equal cards; a rainbow of agent colours; vendor or model names on screen.

## 3. The journey (what is on screen)

One page, a numbered stepper on the left rail (Fix the List Lab pattern), the live stage on
the right. One primary button at a time; a finished step becomes "✓ done". Back works.

```
01 Your agent  →  02 The market  →  03 Discovery  →  04 Shortlist  →  05 Conversations  →  06 Decision  →  07 Payment
```

**01 · Your agent (the harness).** The person says what they want in one sentence
("A Pixel 9 Pro 256GB under ₹75,000, by Saturday, pickup near CyberHub, don't upsell me").
The agent reads it into a configuration card the person can edit:
- what (product, variants accepted), when (by date/time), where (area, pickup or delivery),
- money: budget, the auto-approve cap, the payment method (dummy),
- must-haves (sealed box, GST invoice, official warranty) and deal-breakers,
- tone (how it speaks to sellers: firm / friendly / brief; English / Hinglish),
- authority, shown as three lists: **does alone** (search, ask, compare, counter within budget),
  **asks you first** (anything over the cap, any must-have it can't meet, any add-on),
  **never** (share card details, accept a bait offer, go over budget).
The three authority lists are enforced in code, not only told to the model.
Button: "Save my agent".

**02 · The market.** Pick a category and drag a box on the map (default: smartphone stores,
DLF Phase 2 / CyberHub, 122002). "Scan this area" finds up to 30 real businesses. Pins drop
in as each is found; each pin then fills as its agent is built: listing read → reviews read →
visibility read → website read → agent live. Each agent gets an **agent score** (0–100) from
four parts, each shown with its source and state:
- Profile (measured): listing completeness — rating, review count, photos, hours, phone, website, open status.
- Trust (measured from reviews): recency, owner replies, complaint themes (price changes at pickup, stock, warranty).
- Visibility (estimated): local search rank for "<category> near <area>" × monthly searches; labelled as the stand-in for listing traffic, which only the owner can see.
- Catalogue (measured or not found): what the website shows — products, prices, offers.
Kept after the first scan; the page opens on the kept market with its age
("Scanned yesterday · 28 stores · Re-scan"). Button: "Scan this area" / "✓ 28 agents live".

**03 · Discovery (live).** "Send my agent." The stage narrates, step by step, with the map
reacting: it asks the registry who sells the product in the area; every agent is scored on
the discovery parameters — product match, distance, agent score, open by the deadline — and
pins recolour as they pass or drop out, each with the reason ("dropped · no price published").

**04 · Shortlist and rationale.** The top agents (default 5) as rows: rank, score parts as
chips, and one line of why. The dropped ones are one tap away ("See all 23 dropped") with the
rule that dropped each.

**05 · Conversations (live A2A).** The person's agent talks to each shortlisted agent at once.
Each conversation is a thread with turns as they happen: ask (have it? when? price? terms?),
quote, counter-offer, final offer or decline. Every turn shows its plain-language text and,
one tap away, the real A2A message on the wire. Threads run in parallel; the stage shows all
five progressing.

**06 · Decision.** The person's agent picks a winner and says why the others lost, against the
person's own configuration. Then one of three:
- within budget and cap, all must-haves met → it accepts on its own;
- a conflict (over the cap, a must-have not met, an add-on) → **it comes back to the person**
  with one card: what it found, what it recommends, buttons Approve / Counter / Reject;
- nothing qualifies → it says so and why, and what would change it (a wider area, a later date, a higher budget).
Counter sends the person's number back into the conversation and the thread continues.

**07 · Payment (dummy).** A signed mandate (AP2-style: intent → cart → payment) is shown being
signed and sent to the winning agent; the agent confirms and reserves. A receipt card closes the
journey: what, from whom, price, when, pickup, and "No real money moved".

## 4. Constraints

- Data sources (keys supplied by Anirudh, kept in `.env`, file mode 0600, never printed):
  - Google Places: finding businesses in the area, listing facts.
  - A reviews service via RapidAPI: full review text, dates, owner replies.
  - DataForSEO: local search rank and monthly search volume.
  - Anthropic (Claude): every agent's reasoning, and reading websites.
  Gemini is removed.
- **What no public source has:** a store's live stock and its real negotiable price. Most phone
  shops publish no price, so dropping them would leave nothing to talk to. Each business agent's
  starting price is, in order: the price on its own website (**measured**); else the product's
  official list price from the brand's site (**estimated**, "this store hasn't published a
  price"). Stock and the seller's negotiating room are **simulated**, seeded per store from its
  data (a richer profile gets a sharper agent), and labelled "simulated" wherever they appear.
  This is the honest line between today's public data and what a store's own agent would know tomorrow.
- Runs on Anirudh's laptop for the meeting (local server; public addresses not needed). The kept
  market and runs live in the local database.
- If an outside service fails mid-run, the run carries on with the stores that answered and names
  the gap. The page never switches to a replay on its own; it offers "Show the last real run
  (from <time>)", and a replay is labelled as one on every screen it shows.
- Each business agent sees only its own data (already true in the code).
- The person's agent: budget, cap and authority lists are checked in code after every model
  decision; the model can't override them.
- Spend: a 30-store scan ≈ $1.2 (Places ≈ $1, the rest small); one full run ≈ $0.25.
  A spend cap in code stops any scan or run past $1 of model spend.
- In the room: no step may wait silently more than ~2 s; every outside failure answers with what
  failed and carries on with the rest (one store failing never stops the run).

## 5. Approaches considered

1. Everything live in the room, including the scan. Most convincing, but a 30-store scan takes
   minutes and five outside services must all hold.
2. **Chosen:** the scan runs before the meeting and is kept; the journey from "Send my agent"
   runs live in the room (about a minute). The Scan step stays on screen with "Re-scan", so one
   live scan can be shown on demand. The last real run is kept as a fallback if a service fails mid-demo.
3. A recorded walkthrough. Safe, but it is a replay, not real agents; it defeats the point.

Build on the existing FastAPI app (its A2A endpoints already pass the official A2A SDK);
the page is rebuilt with the si-design kit, not a new framework.

## 6. Decided by Anirudh

- The flow and its order (§3), in his words: configure the agent beautifully, pick a business
  type and an area, scan ~30, build their agents, start, watch discovery, see the shortlist and
  rationale, see the conversations, see accept / reject or the agent coming back for
  negotiation and approval, see a dummy payment.
- The data sources (§4).
- Audience: him and his CEO.

## 7. Left to the builder (Claude's calls, open to correction)

- Default area and category: smartphone stores, 122002 Gurgaon; default ask: Pixel 9 Pro 256GB.
- Agent score weights: Profile 30, Trust 30, Visibility 20, Catalogue 20.
- Discovery parameters and thresholds: product match required; within 5 km; agent score ≥ 50;
  open by the deadline; shortlist of 5.
- Conversation shape: up to 3 rounds per seller (ask → quote → counter → final).
- Default configuration so the room sees the agent come back to the person: budget ₹75,000,
  auto-approve cap ₹72,000. Anirudh can change both live in step 01; with a higher cap the agent
  accepts on its own.
- Models (Anirudh: not Opus, cheaper): Claude Sonnet 5.5 for the person's agent; Claude Haiku 5.5 for business agents and website reading.
- Map: Leaflet with a dark basemap. Fonts and kit from si-design.
- Payment signing: a demo key on the server signs each mandate so the signature is real and
  checkable; it is labelled a demo key.
- The person's agent card and every business agent card stay served at their A2A addresses.
