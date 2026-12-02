"""Approve the directory as it reads today: records each agent's card fingerprint in directory_approved.json.

Run it only after reading what changed (it prints each agent's checks and whether its card moved). A card that later
changes is paused in the app until this is run again and the change is committed. Free: no model.
    python scripts/directory_approve.py            # show, change nothing
    python scripts/directory_approve.py --write    # approve every agent that passes its checks
"""
import asyncio
import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import directory as d  # noqa: E402


async def main(write: bool) -> None:
    old = d.approved()
    async with httpx.AsyncClient(headers={"User-Agent": "AgentMarket/1.0 (directory check)"}) as h:
        rows = await d.check_all(h, old)
    new = dict(old)
    for r in rows:
        moved = "new" if r["slug"] not in old else ("changed" if old[r["slug"]] != r.get("fingerprint") else "same")
        bad = [c["said"] for c in r["checks"] if not c["ok"]]
        print(f"{r['slug']:18} {'passes' if r['ok'] else 'FAILS'} · card {moved}" + (f" · {'; '.join(bad)}" if bad else ""))
        if r["ok"]:
            new[r["slug"]] = r["fingerprint"]
    if write:
        d.APPROVED_PATH.write_text(json.dumps(dict(sorted(new.items())), indent=1) + "\n")
        print(f"approved {len(new)} agents into {d.APPROVED_PATH.name}")


asyncio.run(main("--write" in sys.argv))
