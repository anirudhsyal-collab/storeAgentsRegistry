"""Seed the local file (data/local.db) with a read-only copy of production's data, so local runs and walks see
the same market, agents and kept reads. Production is only read; nothing is written back.

    .venv/bin/python scripts/copy_from_production.py            # refuses if data/local.db already has data
    .venv/bin/python scripts/copy_from_production.py --replace  # start the local file again from production
"""
import os
import sys

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from store import LOCAL_PATH, TABLES, RegistryStore  # noqa: E402

url = os.getenv("DATABASE_URL_POOLED") or os.getenv("DATABASE_URL")
assert url, "DATABASE_URL is not set"
src = RegistryStore(url=url)
if os.path.exists(LOCAL_PATH):
    if "--replace" not in sys.argv and RegistryStore(LOCAL_PATH)._run("SELECT count(*) AS n FROM kv", fetch="one")["n"]:
        sys.exit(f"{LOCAL_PATH} already has data. Pass --replace to start it again from production.")
    os.remove(LOCAL_PATH)
os.makedirs(os.path.dirname(LOCAL_PATH), exist_ok=True)
dst = RegistryStore(LOCAL_PATH)
n = {}
for sql in TABLES:
    table = sql.split("EXISTS ")[1].split(" ")[0]
    if table == "locks":   # a lock or a daily slot belongs to the place that took it
        continue
    rows = src._run(f"SELECT * FROM {table}", fetch="all")
    for r in rows:
        cols = list(r.keys())
        dst._run(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) ON CONFLICT DO NOTHING", tuple(r.values()))
    n[table] = len(rows)
print(f"copied into {LOCAL_PATH}: {n}")
