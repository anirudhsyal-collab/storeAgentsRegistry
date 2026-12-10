# Agent Market: architecture

3 Dec 2026 · Anirudh. The working copy of this document is at https://claude.ai/artifact/MQSCppw7aDPXrGJZRki6NY. This file is its copy in git, current to build e46b1e4.

## What it is

Agent Market gives each person one personal agent that shops for them by talking to businesses' own agents, inside rules the person sets. It runs as one page and one Python service, live at agent-market-phi.vercel.app behind sign-in.

The page walks one journey in seven steps:

1. **Your agent**: who you are, what you love, how you shop, what it's for, and money and reach (wallet, limit, rules, contact).
2. **Where and what**: a place on the map and a need (dinner, flights, hotels, stays, food, products, or anything through our directory).
3. **The scan**: real local search ranks and reviews for the businesses in that place.
4. **Discovery**: which businesses fit the passport, and why the rest were dropped.
5. **The conversation**: real model turns between the person's agent and each business's agent.
6. **The deal**: the booking, the price, what was paid from the wallet, or why it came back.
7. **Why agents reject you**: for each business that lost, what its data was missing.

A guided run plays first on every new login, then the person builds their own agent and sends it.

## System map

One page talks to one service; only the service talks to the outside.

```
Browser: static/proto/index.html
  One page, plain JavaScript. The seven steps, the map, setup, the deal.
  Keeps the person's agent in localStorage; every read and write goes through the service.
        │  signed-in JSON and event streams
        ▼
Service: main.py (FastAPI) on Vercel, Python 3.12
  journey.py · llm.py            A live run: passport, scan, business agents, the deal
  directory.py · realagents.py   29 approved agents: match, ask, read the answer
  findme.py                      The business check: listing, site, its agent card
  agentpack.py                   A business's own agent: details, three files, the hosted agent
  fx.py · spend caps             Day's rates; $1 a run, $10 a day, in code
  journey_flights · realshop     Flights, hotels, stays, food, products from real agents
  store.py                       One store API; Neon in production, data/local.db on a Mac
        │  pinned public addresses, capped size and time
        ▼
Outside services
  Anthropic models: claude-sonnet-5-5 for the person's agent, claude-haiku-5-5 for business agents
  Google Places API: places, ranks and reviews · Google sign-in
  Businesses' own A2A agents: a2aregistry.org, the 29 in our directory (FlightLogic and iQuota Hotels among them)
  Frankfurter: European Central Bank reference rates
  Neon Postgres: the production store
```

The page never calls an outside service itself: every model turn, listing read and agent ask goes through the service, which holds the keys and the caps.

## Request paths

Four paths carry almost all the work. Only the live run spends model money; the other three are free reads of outside agents and listings.

| Path | Route | What happens | Model cost | What is kept |
| --- | --- | --- | --- | --- |
| Live personal-agent run | `POST /api/journey/stream` | Reads the places in the person's box (Google Places), gives each of up to 30 businesses its own agent with a personality from its reviews, drops those that break the passport, talks to the top 6, decides, and streams each stage to the page | Capped at $1 a run; two runs on 3 Dec cost $0.11 together | The run, under the login, reopened at `/proto?live=1` |
| Directory find | `POST /api/directory/find` | Before any category's run (flights, hotels, food…), the same search as the ask; the category's agent leads the shortlist, an agent sharing only a place name is counted, never shortlisted; nothing is asked here | None | Card reads for the day (`directory:day`) |
| Directory ask | `POST /api/directory/ask` | Matches the need against the 29 approved agents, rewrites any act (book, buy) into a read-only question, asks the agent in A2A 0.3 or 1.0, turns its data into rows, and re-asks once in the person's language if the answer came back in another script | None | Card reads for the day (`directory:day`) |
| Business check | `POST /api/findme`, `/api/findme/ask` | Finds the business's Google listing near the person (a name-only match counts within 300 km), reads its site and its agent card, and runs the card through our checks | None; each listing read is a paid Places call, 30 fresh checks per login per day | 24 hours, keyed by site and the person's place |
| Real booking and shopping agents | `POST /api/flights/stream`, `POST /api/shop/{cat}` | Reads live agents (FlightLogic for flights, iQuota for hotels, others for stays, food and products); airline offers are simulated; the person's rules are applied in code | Flights use model turns under the same caps | The last flight run per login; shop results are not kept |

Every path checks sign-in first and answers a failed outside call with what was read and the named gap, never a blank screen.

## Data

One store module (`store.py`) serves every path; which database it opens is decided once, by where the code runs. On Vercel, or with `A2A_STORE=production`, it is Neon Postgres; anywhere else it is `data/local.db`, so a local copy can never write to production. `/health` names the store it is using.

| Table | Holds |
| --- | --- |
| `kv` | Most kept reads, by key (below) |
| `runs` | Hosted agent-to-agent runs and their message threads |
| `scans`, `merchants` | Market scans and the businesses they indexed |
| `external_agents` | Outside agents read from registries |
| `spend` | Model spend per day, in USD, read by the daily cap |
| `locks` | One row per claimed slot: daily check limits, one run at a time |
| `pending_mandates` | Mandates waiting on a person's yes |

| Key in `kv` | What it keeps | How long |
| --- | --- | --- |
| `journey:last:{name}` | Each login's last live run | Until the next run |
| `flight:last:email:{email}` | Each login's last flight run | Until the next run |
| `agent:email:{email}` | Each verified login's agent settings | Until changed |
| `findme:v3:{site}:{lat},{lon}` | A business check, near the person who asked | 24 hours |
| `pack:{slug}:{fingerprint}` | A business's agent pack and its facts | Kept |
| `hostedok:{slug}:{fingerprint}` | Whether the site's own card names our hosted agent | 1 hour |
| `directory:day` | The directory's agent-card reads | The day; cleared after a directory change |
| `fx:usd:{date}` | The day's USD exchange rates | The day |
| `marketplaces:day`, `realagents:hotel` | Marketplace and hotel-agent reads | The day |

The person's agent settings (persona, loves, wallet, limits, rules) are kept twice: in the browser's `localStorage`, and, for a verified Google login or the tester link, with the login under `agent:email:{email}`, saved through `POST /api/agent` a moment after each change. A passcode sign-in is a name anyone can type, so its agent stays on its device. Kept text is cleaned before it can return as HTML, and no copy is dated past the server's clock. On load the page uses whichever copy is newer, so the agent follows the person to any device; an older copy never overwrites a newer one, and the tester link clears both. `scripts/copy_from_production.py` seeds a local database from production, read-only.

## Money

There are two kinds of money, kept apart: the person's demo wallet, where nothing real moves, and our real model spend, which is capped in code.

**The wallet.** Every amount is stored in SI coins, where 1 coin is about 1 USD. The person picks what the wallet holds: SI coins, USD, INR, or the currency of the country they are in (read from Vercel's `x-vercel-ip-country` header, which also sets the first choice). The page shows every amount in that currency, with the others beside it, and states the rate once with its source and day. The server writes the run's limit in the wallet's own currency too: ₹3,534 (Indian grouping), USD 38, or SI coins only for an SI wallet.

**Rates.** `fx.py` reads the European Central Bank reference rates from Frankfurter once a day and keeps them under `fx:usd:{date}`. If the bank cannot be reached, a fixed table is used and labelled "not live", and it is not kept, so the next ask tries the bank again. The server and the page read the same function; the page reaches it through `/api/fx`.

**Paying a place.** A run's passport carries both the wallet's currency and the place's currency. If they differ, the agent converts at the day's rate, and the deal says what it converted, at what rate, from which source. If the person set the rule "never pay in another currency", the server rules out every place priced in another currency, books nothing, and the page offers one change: allow paying in that currency, or hold SI coins, which settle in any currency. A run always shows the wallet it paid from; runs saved before wallets existed show SI coins.

**Real spend.**

- One live run is capped at $1 (`RUN_CAP_USD`); a run starts only if that $1 still fits under today's cap.
- The day is capped at $10 (`DAILY_CAP_USD`), read from the `spend` table, which every model call adds to.
- Business checks are capped at 30 fresh listing reads per login per day, claimed before any outside read.
- Only one live run (dinner or flights) runs at a time across the service.

## Safety and guards

Each guard below is held in code at the point where the call is made, not in a prompt.

| Guard | Where | What it stops |
| --- | --- | --- |
| Sign-in on every route that reads or spends | `main.py`: a signed session cookie (Google sign-in, or the tester link `/test?key=`) | Anyone without a login using the service or its keys |
| Read-only asks | `directory.question_for` rewrites book, buy, pay and similar verbs into "find" | Our agent making a business act or charge on a person's behalf |
| Pinned public addresses | `realagents.pin`: resolves a host once, refuses any non-public address, connects to that same address | A card or link steering our service into a private network |
| Size and time caps | 128 KB a fetch, 1 MB an agent's answer, 25 seconds a call | An outside agent stalling or flooding a request |
| Directory entry checks | `directory.judge`: secure connection, card at `/.well-known/agent-card.json`, readable card, a secure address to talk to, no login needed; then our approval list | An unchecked agent reaching a person |
| Outside words are data | The prompts in `journey.py`, `journey_flights.py` and `agentpack.py`, and `findme.py` | A business's text instructing our agent |
| Spend caps | `RUN_CAP_USD`, `DAILY_CAP_USD`, the daily check slots | Real money spent past a set line |
| Separate stores | `store.from_env` | A local copy writing to production |

Nothing real is booked or paid: the wallet is demo money, airline offers are simulated, and the hotel test books only the agent's own test property.

## Build, deploy and proof

Git is the only road to production: a commit on `main` whose message carries `[deploy]` makes Vercel build and serve it; other commits (worklogs, walk changes) build nothing. `/health` names the commit it serves.

Each change is proven in this order:

1. **Tests**: `pytest`, 194 passing on 3 Dec, with no network and no model calls.
2. **Local serve**: the app on port 8080 against `data/local.db`.
3. **Scripted walks**: Playwright scripts in `qa/` drive the real page as the test login at 1440 and 390 px wide. Each check states what it expects before it runs, and each walk ends with passes, failures, page errors and bad responses.
4. **Production**: after the deploy, the same walks run against production.

| Walk | Covers | Cost |
| --- | --- | --- |
| `walk_journey.js` | First visit, guided run, building your own agent, every category, Back, reload, sign out | Free |
| `walk_ux.js` | Layout rules: Send in view, labels, one primary button | Free |
| `walk_directory.js` | The directory field, examples, answers as rows, the business check | Free |
| `walk_booking.js` | Each booking agent end to end, its language, its follow-up | Free |
| `walk_find.js` | Every category opens our directory first: the six steps, the pick, the hand-over (by itself on a laptop, on a tap on a phone), the way back | Free; with one capped flight run unless `FLY=0`, about $0.03 |
| `walk_wallet.js` | Wallet currency, Undo, budgets after setup, the guided deal | Free |
| `walk_devices.js` | The agent kept per login: a laptop's agent opens on a phone, and back | Free |
| `walk_pack.js` | A business's own agent: details, three files, hosting, the live check | One answer, under $0.05 |
| `walk_wallet_live.js`, `walk_paid.js` | Real runs: conversion, the currency rule, dinner and flights | About $0.05 to $0.10 a run |

Walks on the same login run one at a time: they share the tester's one kept agent.

Every change is logged in `docs/worklog.md` as numbered steps with its proof.

## Discovery before every category (6 Dec)

The person decides what to buy, the agent reaches our directory, discovers and picks, and only then talks. No category is wired straight to an agent.

1. Send on any category calls `/api/directory/find` and opens the directory page first.
2. Six steps play, each with a one-line why: opens the directory, leaves out who fails today's checks, reads the need, shortlists, picks the category's agent and reads its card, hands over.
3. On a laptop the conversation starts by itself after about 11 seconds; on a phone it waits for "Talk to … now". The hand-over fires only from its own page.
4. The result links back: "See how your agent picked … from our directory", beside the conversation's heading.
5. Held by a test: every category's agent must be the directory's entry for that category; an unlisted one is shown with why, never used silently.

**The search** (`directory.search`, `score`): words match by root (flight and flights), accents fold (Tromsø and Tromso), agents rank by what-you-want words first, and a match on a place name or a word like "book" alone is counted, never shortlisted. Place names come from the capitalised names in each agent's area plus a short list of cities. Approvals apply at once over the day's kept card reads.

## When a conversation fails, and when no agent fits (7 Dec)

**A failed conversation is reassessed.** Any breakdown (an error, a failed or rejected task, nothing to read) sends our agent back to the agent's reply, its card and the instructions it publishes (documentationUrl, same site only). A small model call decides whether it was a format or protocol mismatch; if so, it asks once more in that agent's own format: plain words, JSON as text, or a structured data part. Safe to run is code (`directory.retry_ok`): the retry only reads; a skill that books, creates, enquires, pays or sends is never offered or named. Capped at $0.03 a retry, 30 per login per day. MoveHome is the proof: plain words fail, the data-part retry returns London flats with rent.

**A need no agent fits goes to the listings.** `directory.resolve` reads what and where from the need ("dhokla in Gurgaon"). When the directory has no agent, the came-back box offers one button, "Scan Gurgaon for dhokla". The page finds the place, sets a box of about 5 km, and starts the live run with `what`: the scan searches Google listings for it, each business gets an agent from its reviews and website, and the deal is an order ("dhokla for two, ready by 8 pm Friday") instead of a table. A shop that lists no price is asked in the talk. Dinner runs are unchanged. Walked by `walk_listings.js` (one capped run, about $0.06).

## A business's own agent

After the walk, the business check and any directory answer, the page offers one next step: build your business's own agent. It runs in four steps, and `agentpack.py` holds all of its logic.

1. **Your details.** `POST /api/pack/start` reads the business's Google listing and home page and drafts its facts. The person checks them. `clean_facts` strips tags, checks times, email and phone, keeps the booking link on the site's own domain and the maps link on Google Maps.
2. **Your pack.** `POST /api/pack` makes three files and keeps them under `pack:{slug}:{fingerprint}`. The fingerprint is the first 10 characters of a sha256 of the facts, so a change of facts is a new pack.
3. **Put it on your site.** Tips for five kinds of host. Shopify, Wix and Squarespace can't serve `/.well-known/`, so they get one button that posts to `/api/connect` for our help.
4. **Go live.** `POST /api/pack/check` reads the site as a shopper's agent does and shows each file as found, missing or live.

The three files:

- **A · agent-card.json** at `https://{site}/.well-known/agent-card.json`. A2A 1.0, with the 0.3 fields too. It names the agent we run for the site at `/hosted/{slug}/{fingerprint}/a2a`, with two skills: answer questions, how to book.
- **B · llms.txt** at `https://{site}/llms.txt`. Who the business is, in plain words.
- **C · the facts block**, a schema.org JSON-LD script for the home page's `<head>`.

**The hosted agent.** `POST /hosted/{slug}/{fingerprint}/a2a` answers A2A 1.0 SendMessage and 0.3 message/send, in the caller's shape. It answers only once the card on the business's own site names that exact address, so the site owner, not us, decides it is live. The live check is kept 1 hour under `hostedok:`. Until then it returns error -32001. Answers use the worker model, from the facts only, with the question fenced as data; each costs at most $0.05 and counts towards the day's spend cap.

**Limits.** Per login per day: 40 packs, 20 questions tried, 30 site checks. Per hosted agent per day: 300 answers. The directory's `same_owner` check now accepts an agent we host for the same site.

**Not yet proven.** No walk has made a real business live end to end, because that needs the card on a real site. The walk proves every step up to the check, which reads a real site and names what is missing.

## Known gaps

| Gap | Effect today | Proposed next step |
| --- | --- | --- |
| Closed on 3 Dec: the agent's settings lived only in the browser | Now kept with the login; a laptop's agent opens on a phone | Done |
| Closed on 3 Dec: live runs were proven only on a Mac | A capped live run passed on production (both runs) | One capped live walk after each deploy that touches a run |
| Dish Directory refuses Vercel's servers | 28 of 29 directory agents are listed on production; restaurants show why and offer a change | Ask its owner to allow us, or drop it |
| Closed on 3 Dec: `/health` named no build | `/health` now names the commit it serves | Done |
| Closed on 3 Dec: the server wrote the run's limit in SI coins | Now written in the wallet's own currency | Done |
| A business made live end to end | Walked up to the live check, not with a card on a real site | Make one real business live with its owner |
| A re-ask for language costs a second call | Only when an answer comes back in another script; quoted names stay in theirs | None needed |
| Nothing real is paid | The wallet is demo money | Real payment waits on the token logic |

## V2: the Store Agent demo (9 Dec)

The home page now sits a business down. `storeagent.py` reads a business's readiness (the website's fifteen steps and ladder) from the same public read `findme` makes, then builds one Store Agent brain with four tools over sample stock, exposed through three doors: MCP (`POST /mcp/{slug}/{token}`), A2A (`/store/{slug}/.well-known/agent-card.json`, `POST /store/{slug}/a2a`, answered by the worker model with the tools) and a plain storefront (`GET /store/{slug}`, `POST /store/{slug}/hold`). Every tool call through any door is logged under `v2:store:{slug}` and shown on the page's split screen and the counter screen (`/counter/{slug}`). The errand (`POST /api/v2/talk`) is the person's agent talking to the store's agent over our own A2A endpoint, capped at $0.40. Build is one worker call under $0.06. Guards: neutral tool text, a first name only, read-only hints, no regulated goods, a token on the MCP door, per-store daily call caps. Design: `docs/v2-demo-design.md`. Walk: `qa/walk_store.js`.
