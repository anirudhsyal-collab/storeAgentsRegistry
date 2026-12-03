"""One-off: copy the kept market, agent setup and past runs from a local SQLite file into the hosted database."""
import json
import sqlite3
import sys

from dotenv import load_dotenv

load_dotenv()
import os  # noqa: E402
os.environ["A2A_STORE"] = "production"   # this script exists to write into production: said here, on purpose
from models import MerchantKnowledgeBase  # noqa: E402
from store import RegistryStore  # noqa: E402

src = sqlite3.connect(sys.argv[1])
src.row_factory = sqlite3.Row
dst = RegistryStore.from_env()
assert dst.url, "DATABASE_URL is not set"
n = {"merchants": 0, "scans": 0, "runs": 0, "kv": 0}
for r in src.execute("SELECT payload FROM merchants"):
    dst.save_merchant(MerchantKnowledgeBase.model_validate_json(r["payload"])); n["merchants"] += 1
for r in src.execute("SELECT id, created_at, payload FROM scans"):
    dst.save_scan(r["id"], r["created_at"], json.loads(r["payload"])); n["scans"] += 1
for r in src.execute("SELECT key, payload FROM kv"):
    dst.put(r["key"], json.loads(r["payload"])); n["kv"] += 1
for r in src.execute("SELECT id, status, created_at, payload FROM runs"):
    d = json.loads(r["payload"])
    status = "done" if r["status"] in ("running", "waiting") else r["status"]  # old live states don't carry over
    dst.save_run(r["id"], status, r["created_at"], {**d, "status": status}); n["runs"] += 1
print(n)
