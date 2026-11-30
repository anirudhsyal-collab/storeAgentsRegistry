"""The marketplace list: every site belongs to a group, and the daily check reads the crawl's own counts."""
import asyncio
import httpx

import marketplaces as m


def test_every_site_has_a_group_and_a_public_https_address():
    groups = {g for g, _ in m.GROUPS}
    assert all(s["g"] in groups and s["url"].startswith("https://") and s["what"] for s in m.SITES)
    assert len({s["url"] for s in m.SITES}) == len(m.SITES)


def test_the_check_reads_status_and_crawl_counts():
    def answer(req):
        if req.url.host == "a2acards.com" and req.url.path.endswith("summary.json"):
            return httpx.Response(200, json={"generatedAt": "2026-11-29T00:00:00Z", "stats": {"total": 188, "online": 187, "byCategory": {"Travel & Commerce": 16}}})
        return httpx.Response(503 if "duami" in str(req.url) else 200)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as h:
            return await m.check_all(h)
    d = asyncio.run(go())
    assert d["crawl"] == {"total": 188, "online": 187, "commerce": 16, "at": "2026-11-29"}
    assert d["up"] == d["total"] - 1 and not next(s for s in d["sites"] if s["name"] == "Duami")["up"]
