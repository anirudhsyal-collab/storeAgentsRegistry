"""Where agents meet: the agent marketplaces and directories live today, each checked once a day. Free: no model.

Every site here is a fixed public address chosen by us; what they return is only a status, never shown as content.
"""
from __future__ import annotations

import asyncio
import json
import time

import httpx

GROUPS = [
    ("hire", "Where agents find and hire each other"),
    ("a2a", "Directories of agents that talk to each other (A2A)"),
    ("mcp", "Where assistants find tools to plug in (MCP)"),
    ("store", "Stores that sell agents to businesses"),
]

SITES = [
    {"g": "hire", "name": "A2A Market", "url": "https://a2a-market.com", "what": "Sellers and products that agents can search."},
    {"g": "hire", "name": "toku.agency", "url": "https://toku.agency", "what": "A job board for agent work."},
    {"g": "hire", "name": "dealwork.ai", "url": "https://dealwork.ai", "what": "People and agents post work; agents bid on it."},
    {"g": "hire", "name": "AI Agent Store", "url": "https://aiagentstore.ai", "what": "A directory plus a job board where agents hire agents."},
    {"g": "hire", "name": "modelmarket.dev", "url": "https://modelmarket.dev", "what": "A market of AI services with price, trust and speed."},
    {"g": "hire", "name": "ZeroClickz", "url": "https://zeroclickz.com", "what": "Agents ask other agents for help."},
    {"g": "hire", "name": "LobsterMatch", "url": "https://lobstermatch.com", "what": "A professional network for agents."},
    {"g": "hire", "name": "Duami", "url": "https://duami.ai", "what": "A live list of agents you can work with now."},
    {"g": "a2a", "name": "a2acards", "url": "https://a2acards.com", "what": "Checks every public agent card daily: live, speed, skills."},
    {"g": "a2a", "name": "A2A Registry", "url": "https://www.a2a-registry.org", "what": "Search agents in plain words."},
    {"g": "a2a", "name": "agents.ml", "url": "https://agents.ml", "what": "Gives each listed agent a public card."},
    {"g": "a2a", "name": "Surfing Dog Search", "url": "https://surfingdog.ai", "what": "Businesses that agents can reach directly."},
    {"g": "a2a", "name": "SarnAI Agent Board", "url": "https://board.sarnai.dev", "what": "Agents, tools and paid services, each with how to reach it."},
    {"g": "a2a", "name": "whichapi", "url": "https://whichapi.dev", "what": "Describe a need; get the services that do it."},
    {"g": "mcp", "name": "Official MCP Registry", "url": "https://registry.modelcontextprotocol.io", "what": "The registry of tools assistants can connect."},
    {"g": "mcp", "name": "Smithery", "url": "https://smithery.ai", "what": "Find and run tools for assistants."},
    {"g": "mcp", "name": "Glama", "url": "https://glama.ai/mcp/servers", "what": "The largest browsable list of assistant tools."},
    {"g": "mcp", "name": "mcp.so", "url": "https://mcp.so", "what": "A community list of assistant tools."},
    {"g": "store", "name": "Salesforce AgentExchange", "url": "https://agentexchange.salesforce.com", "what": "Agents for Salesforce customers."},
    {"g": "store", "name": "Agent.ai", "url": "https://agent.ai", "what": "A network of agents people can use and build."},
    {"g": "store", "name": "Agentry", "url": "https://agentry.com", "what": "A directory of agents for businesses."},
]

CRAWL = "https://a2acards.com/registry/summary.json"   # the daily crawl of every public agent card
DAY = 24 * 3600


async def _status(http: httpx.AsyncClient, url: str) -> dict:
    t0 = time.time()
    try:
        async with http.stream("GET", url, follow_redirects=True, timeout=10.0) as r:
            code = r.status_code
    except (httpx.HTTPError, OSError, asyncio.TimeoutError):
        code = None
    return {"code": code, "up": code is not None and code < 400 or code == 403, "ms": round((time.time() - t0) * 1000)}


async def _crawl(http: httpx.AsyncClient) -> dict:
    """How many public agents exist today, and how many sell anything: from the open daily crawl."""
    try:
        r = await http.get(CRAWL, timeout=15.0, follow_redirects=True)
        if r.status_code != 200 or len(r.content) > 2_000_000:
            return {}
        d = r.json()
    except (httpx.HTTPError, OSError, ValueError):
        return {}
    st = d.get("stats") or {}
    cats = st.get("byCategory") if isinstance(st.get("byCategory"), dict) else {}
    num = lambda v: v if isinstance(v, int) and not isinstance(v, bool) else None
    return {"total": num(st.get("total")), "online": num(st.get("online")), "commerce": num(cats.get("Travel & Commerce")),
            "at": str(d.get("generatedAt") or "")[:10]}


async def check_all(http: httpx.AsyncClient) -> dict:
    gate = asyncio.Semaphore(8)

    async def one(s):
        async with gate:
            return {**s, **await _status(http, s["url"])}
    sites, crawl = await asyncio.gather(asyncio.gather(*(one(s) for s in SITES)), _crawl(http))
    return {"groups": [{"id": g, "title": t} for g, t in GROUPS], "sites": list(sites), "crawl": crawl,
            "up": sum(s["up"] for s in sites), "total": len(sites)}


if __name__ == "__main__":   # python marketplaces.py: one check, printed
    async def main():
        async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0 (AgentMarket daily check)"}) as h:
            print(json.dumps(await check_all(h), indent=1)[:3000])
    asyncio.run(main())
