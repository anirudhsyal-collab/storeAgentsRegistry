# A2A Merchant Index — Google for Agents (Protocol-Real)

Full-stack FastAPI + SQLite + Gemini + A2A v1.0 / AP2 implementation where businesses self-build isolated A2A merchant endpoints from live Google listings and website data, and a personal Buyer Agent discovers, negotiates, enforces AP2 human escalation caps, and settles over real HTTP + JSON-RPC 2.0 + SSE.

## Quickstart (Local)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env and add your GEMINI_API_KEY (and optionally GOOGLE_PLACES_API_KEY)

uvicorn main:app --reload --port 8080
```

Open `http://localhost:8080` in your browser.

## Deploy to Google Cloud Run

```bash
gcloud run deploy a2a-merchant-index \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars GEMINI_API_KEY="your-key",GEMINI_MODEL="gemini-2.5-flash"
```

Then set `PUBLIC_BASE_URL` so every generated `/.well-known/agent-card.json` advertises your public HTTPS URL:

```bash
gcloud run services update a2a-merchant-index \
  --region asia-south1 \
  --update-env-vars PUBLIC_BASE_URL="https://YOUR-CLOUD-RUN-URL"
```

## Protocol notes

- Wire format is A2A v1.0 as used by the official `a2a-sdk` (1.3.1): parts are `{"text": ...}` or `{"data": ...}` with no type tag, roles are `ROLE_USER` / `ROLE_AGENT`, states are `TASK_STATE_*`, and `SendMessage` returns `{"task": ...}`. Older `type`/`kind` parts are still accepted on input.
- Only `SendMessage` is implemented. `GetTask`, `CancelTask` and streaming are not.
- The caller's `X-Gemini-Api-Key` is only sent to agents this server hosts, never to outside agents.
- For local testing of two servers on one machine, set `ALLOW_PRIVATE_AGENT_URLS=1`. Never set it in production.

## Key Endpoints

- `GET /` — Dark Command Center UI
- `POST /registry/onboard` — Self-builds a merchant agent from Google listing + website URL
- `POST /registry/seed` — Seeds 3 Gurgaon merchant archetypes for quick testing
- `GET /registry/agents` — Lists all indexed agents ranked by GBP Richness + Agent Reputation
- `GET /registry/search?q=&zone=&min_gbp=&limit=` — Finds the agents that can serve a request; product terms must match, zone re-orders
- `POST /registry/register` — An agent hosted anywhere registers by giving its public `agent_card_url`; private and internal addresses are refused
- `DELETE /registry/external/{slug}` — Removes a registered outside agent
- `GET /agents/{slug}/.well-known/agent-card.json` — Live A2A v1.0 Agent Card per business
- `POST /agents/{slug}/a2a` — Spec-aligned A2A JSON-RPC 2.0 endpoint per business
- `GET /agents/buyer/.well-known/agent-card.json` — Buyer Agent Card
- `POST /buyer/negotiate/stream` — Live HTTP A2A discovery & negotiation stream (SSE)
- `POST /buyer/mandates/{mandate_id}/resolve` — Resolves paused AP2 `input-required` escalations
