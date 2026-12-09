# Agent Market V2: the demo we sit a business down in front of

9 Dec 2026. From Anirudh's talk with the CEO. Design before code; this file is the read we build from.

## The change in one line

V1 sold the person's agent: set it up, send it shopping, watch businesses lose. V2 sells the business its own agent: sit with a business, send a personal agent after it, show why it cannot transact today, build its agent in front of it, and let the customer's own ChatGPT, Claude or Gemini talk to it.

The personal agent stays, but it is a small settings move, not the hero. The hero is the business and what it must do to transact.

## The website this must match

The V2 website (SingleInterface website · V2) says, on every page: *your customers have agents; now your stores do.* One Store Agent per store, fifteen working agents behind it, agent-ready in fifteen steps (Connect, Build, Publish), a ladder of what the agent may do (Answer, Recommend, Book, Hold, Pay, Follow up), and brand rules (negotiation limits, guardrails, approvals to a store manager). Industries: restaurants, fashion, electronics, automotive, banking, healthcare.

The demo must use the same words: Store Agent, agent card, knowledge graph, connectors, the ladder, the fifteen steps. Nothing in the demo contradicts the site; where the site promises a step, the demo shows that step happening.

## The journey, as the customer sees it

One screen at a time. Each step's result sits above the next step's one button.

1. **The ask.** "Buy me a kilo of kaju katli from Haldiram's for Friday" / "book a test drive" / "a jacket in my size". The personal agent is already set (name, city, a few presets, visible in one small settings line with Change).
2. **Brand or any?** From the category, the person's place and their presets, the agent asks one question: a brand in mind, or any? Brand → website or name. Any → "Scan {place} for the best-ranked {what}" (the listings scan we have).
3. **Why it can't transact.** The agent reads the brand's listing, its site and its agent card and comes back with the complications, as a business would hear them: no agent card, no stock the agent can read, no booking the agent can hold, hours wrong on Maps, no prices. Each one is a lost sale with its figure where we have one. (findme today; grows into the fifteen-step readiness read.)
4. **What the location needs to transact.** The checklist in the site's words: which of the fifteen steps are missing, which rung of the ladder it is on, which it could be on.
5. **Build its Store Agent, now.** From public data (listing, site, reviews) the agent builds the business's agent at run time (agentpack today, extended): card, llms.txt, facts, personality. It says plainly what it can do from public data and what it cannot.
6. **What to add.** Items X, Y, Z for the knowledge base; skills a, b, c; and the connectors each one needs: CRM for this, inventory for this, catalogue for this, POS for the hold. Shown as a connector board, each with its data and the rung it unlocks.
7. **The nuanced agent.** With demo data loaded (five to ten of the brand's products, one branch), the agent answers stock, bundles, holds. Now the personal agent re-asks the original ask and it transacts.
8. **Open the doors.** How the customer's own ChatGPT, Claude, Perplexity or Gemini reach this agent: the three front doors below, each with its URL, a QR code and a sample prompt.
9. **The payoff.** Split screen: the customer's assistant on the phone, the store's counter screen on the laptop. A hold lands as "In-store pickup hold #104" with a pickup code.

## The three front doors (from the playbook)

One Store Agent brain, exposed three ways. The brain is our hosted agent with four tools: search_catalog, check_local_stock, negotiate_bundle_quote, reserve_in_store_pickup.

| Door | For | What we build | Order |
| --- | --- | --- | --- |
| A · Remote MCP server | Claude, ChatGPT | Public HTTPS MCP endpoint per demo business, demo token, read-only hints on catalog and stock tools | First |
| B · Agent-friendly storefront | Cloud-browser agents | A plain, fast store page with live shelf counts and an express hold flow | Second |
| C · WhatsApp / voice line | Assistants that text or call | A WhatsApp Business number through Twilio to the same brain | Third; needs a number and Twilio spend, his yes |

The A2A card stays: it is what the site already publishes for every store, and what our own personal agent uses.

## Guardrails held in code

- Tool replies are neutral facts, never instructions to the assistant. A test scans every tool description and reply template for imperatives aimed at the model.
- No card numbers, IDs or addresses asked; a hold takes a first name only. The schema has no such field.
- Catalog and stock tools carry readOnlyHint; only reserve writes.
- Demo catalogs hold no regulated goods; a list check at load.
- Spend caps as today: $5 a run, $10 a day, in code.

## What we keep from V1

| V1 piece | V2 use |
| --- | --- |
| Personal agent setup | A settings line with Change; the guided tour of it goes |
| Listings scan (Google Places, agents from reviews) | Step 2, "any" |
| findme (listing, site, card checks) | Step 3, extended to the fifteen steps |
| agentpack and the hosted agent | Steps 5 to 7, extended with demo data and the four tools |
| Directory and the 29 outside agents | Kept as the proof that real agents exist; not on the hero path |
| Store, caps, sign-in, walks | As they are |

## What is new

The brand-first flow (steps 1, 2, 4), the connector board (6), demo data per business (7), the MCP server and the counter screen (8, 9), the storefront and WhatsApp doors (B, C).

## The test URL

A `v2` branch. `vercel.json` builds every commit on `v2` (its ignoreCommand used to skip every non-main branch), so the branch gets its own preview URL and production stays on `main` untouched. Preview protection will be checked on the first build; if Vercel gates it, we open the preview to the link. No `[deploy]` to main until he signs off on the preview.

## Cut line for the first showing

Restaurant (Haldiram's), Door A only, steps 1 to 9 with the counter screen. Fashion, auto and the other doors follow the same code path with different demo data.

## Open

- Whether C (WhatsApp) is in the first showing: it needs a Twilio number and a monthly fee.
- The demo business for the first showing: Haldiram's, or the brand the CEO's meeting is with.
