"""The same store contract on both engines: SQLite always, Neon Postgres when STORE_PG_TEST=1 (a throwaway schema)."""
import os
import time
import uuid

import pytest
from dotenv import load_dotenv

from models import MerchantKnowledgeBase
from store import RegistryStore

load_dotenv()


def engines(tmp_path):
    out = [RegistryStore(str(tmp_path / "t.db"))]
    if os.getenv("STORE_PG_TEST") == "1":
        url = os.getenv("DATABASE_URL")
        out.append(RegistryStore(url=url, schema=f"t_{uuid.uuid4().hex[:8]}"))
    return out


def drop(st):
    if st.url:
        st._run(f'DROP SCHEMA "{st.schema}" CASCADE')


def test_store_contract(tmp_path):
    for st in engines(tmp_path):
        try:
            st.save_merchant(MerchantKnowledgeBase(slug="a", name="A", zone="Z", address="X"))
            st.save_merchant(MerchantKnowledgeBase(slug="a", name="A2", zone="Z", address="X"))  # upsert
            assert [m.name for m in st.list_merchants()] == ["A2"]
            st.put("k", {"x": 1}); st.put("k", {"x": 2})
            assert st.get("k") == {"x": 2}
            st.save_run("r1", "running", "2026-11-28T10:00:00Z", {"id": "r1", "events": [1]})
            st.save_run("r1", "waiting", "2026-11-28T10:00:00Z", {"id": "r1", "events": [1, 2]})
            r = st.get_run("r1")
            assert r["status"] == "waiting" and r["events"] == [1, 2] and r["updated_at"] > time.time() - 60
            assert [x["id"] for x in st.runs_with_status("waiting")] == ["r1"]
            assert st.last_run()["id"] == "r1"
            assert st.try_lock("scan", 300) is True
            assert st.try_lock("scan", 300) is False       # held
            assert st.locked("scan", 300) is True
            assert st.try_lock("scan", -1) is True          # stale lock can be taken over
            st.unlock("scan")
            assert st.locked("scan", 300) is False
            st.add_spend("2026-11-28", 0.25); st.add_spend("2026-11-28", 0.5)
            assert abs(st.spend_on("2026-11-28") - 0.75) < 1e-9 and st.spend_on("2026-11-29") == 0
            st.clear_merchants()
            assert st.list_merchants() == []
        finally:
            drop(st)
