from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Any, Optional

from models import MerchantKnowledgeBase, OfferItem

DB_PATH = os.getenv("A2A_DB_PATH", "a2a_registry.db")
LOCAL_PATH = "data/local.db"   # where a laptop's runs live (data/ is never committed)
HOSTED = lambda: any(os.getenv(k) for k in ("VERCEL", "VERCEL_ENV", "VERCEL_URL"))

TABLES = [
    "CREATE TABLE IF NOT EXISTS merchants (slug TEXT PRIMARY KEY, payload TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS pending_mandates (mandate_id TEXT PRIMARY KEY, payload TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS scans (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, payload TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS external_agents (slug TEXT PRIMARY KEY, payload TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS locks (name TEXT PRIMARY KEY, since DOUBLE PRECISION NOT NULL)",
    "CREATE TABLE IF NOT EXISTS spend (day TEXT PRIMARY KEY, usd DOUBLE PRECISION NOT NULL)",
]


class RegistryStore:
    """One store, two engines: Neon Postgres when a database URL is given (hosted), SQLite otherwise (tests, local).
    Every statement is written once, in the SQL both understand (ON CONFLICT upserts); only placeholders differ."""

    def __init__(self, db_path: str = DB_PATH, url: Optional[str] = None, schema: Optional[str] = None) -> None:
        self.db_path = db_path
        self.url = url
        self.schema = schema
        self._pg = None
        self._lock = threading.Lock()
        for sql in TABLES:
            self._run(sql)

    @classmethod
    def from_env(cls) -> "RegistryStore":
        """The production database only where production runs (Vercel), or when a command says so on purpose
        (A2A_STORE=production). Anywhere else, a local file: a run on a laptop can never write into what production shows."""
        if os.getenv("A2A_DB_PATH"):  # an explicit local file wins (test servers, walks)
            return cls(os.environ["A2A_DB_PATH"])
        if os.getenv("DEMO_FAKE_LLM") == "1":  # a free test model never writes to the production database
            return cls("a2a_test.db")
        url = os.getenv("DATABASE_URL_POOLED") or os.getenv("DATABASE_URL")
        if HOSTED():
            if not url:
                raise RuntimeError("Production has no DATABASE_URL: refusing to start on a throwaway file.")
            return cls(url=url)
        if os.getenv("A2A_STORE") == "production":
            if not url:
                raise RuntimeError("A2A_STORE=production, but DATABASE_URL is not set.")
            return cls(url=url)
        os.makedirs(os.path.dirname(LOCAL_PATH), exist_ok=True)
        return cls(LOCAL_PATH)

    @property
    def kind(self) -> str:
        return "production database" if self.url else "local file"

    # --- the one place SQL runs

    def _pg_conn(self):
        import psycopg
        from psycopg.rows import dict_row
        if self._pg is None or self._pg.closed:
            self._pg = psycopg.connect(self.url, autocommit=True, row_factory=dict_row, prepare_threshold=None)
            if self.schema:
                self._pg.execute(f'CREATE SCHEMA IF NOT EXISTS "{self.schema}"')
                self._pg.execute(f'SET search_path TO "{self.schema}"')
        return self._pg

    def _run(self, sql: str, params: tuple = (), fetch: str = "") -> Any:
        if self.url:
            with self._lock:
                for attempt in (1, 2):  # a pooled connection can drop between requests; reconnect once
                    try:
                        cur = self._pg_conn().execute(sql.replace("?", "%s"), params)
                        break
                    except Exception as exc:
                        import psycopg
                        if attempt == 2 or not isinstance(exc, psycopg.OperationalError):
                            raise
                        self._pg = None
                if fetch == "one":
                    return cur.fetchone()
                if fetch == "all":
                    return cur.fetchall()
                return cur.rowcount
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.execute(sql, params)
            out = cur.fetchone() if fetch == "one" else cur.fetchall() if fetch == "all" else cur.rowcount
            conn.commit()
            return out
        finally:
            conn.close()

    def _put(self, table: str, key_col: str, cols: dict[str, Any]) -> None:
        names = list(cols)
        sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in names if c != key_col)
        self._run(f"INSERT INTO {table} ({', '.join(names)}) VALUES ({', '.join('?' * len(names))}) "
                  f"ON CONFLICT ({key_col}) DO UPDATE SET {sets}", tuple(cols.values()))

    # --- Scans (the kept market), key-value settings, runs

    def save_scan(self, scan_id: str, created_at: str, data: dict[str, Any]) -> None:
        self._put("scans", "id", {"id": scan_id, "created_at": created_at, "payload": json.dumps(data, ensure_ascii=False)})

    def latest_scan(self) -> Optional[dict[str, Any]]:
        row = self._run("SELECT payload FROM scans ORDER BY created_at DESC LIMIT 1", fetch="one")
        return json.loads(row["payload"]) if row else None

    def put(self, key: str, data: Any) -> None:
        self._put("kv", "key", {"key": key, "payload": json.dumps(data, ensure_ascii=False)})

    def list_prefix(self, prefix: str, limit: int = 500) -> list[tuple[str, Any]]:
        """Every key-value row whose key starts with prefix, newest key first."""
        rows = self._run("SELECT key, payload FROM kv WHERE key LIKE ? ORDER BY key DESC LIMIT ?",
                         (prefix.replace("%", "") + "%", limit), fetch="all")
        return [(r["key"], json.loads(r["payload"])) for r in rows]

    def delete(self, key: str) -> None:
        self._run("DELETE FROM kv WHERE key = ?", (key,))

    def get(self, key: str) -> Any:
        row = self._run("SELECT payload FROM kv WHERE key = ?", (key,), fetch="one")
        return json.loads(row["payload"]) if row else None

    def save_run(self, run_id: str, status: str, created_at: str, data: dict[str, Any]) -> None:
        data = {**data, "updated_at": time.time()}  # the heartbeat other instances read
        self._put("runs", "id", {"id": run_id, "status": status, "created_at": created_at,
                                 "payload": json.dumps(data, ensure_ascii=False)})

    def get_run(self, run_id: str) -> Optional[dict[str, Any]]:
        row = self._run("SELECT status, created_at, payload FROM runs WHERE id = ?", (run_id,), fetch="one")
        if not row:
            return None
        return {**json.loads(row["payload"]), "status": row["status"], "created_at": row["created_at"]}

    def last_run(self, status: Optional[str] = None) -> Optional[dict[str, Any]]:
        q = "SELECT id FROM runs" + (" WHERE status = ?" if status else "") + " ORDER BY created_at DESC LIMIT 1"
        row = self._run(q, (status,) if status else (), fetch="one")
        return self.get_run(row["id"]) if row else None

    def runs_with_status(self, status: str) -> list[dict[str, Any]]:
        rows = self._run("SELECT id FROM runs WHERE status = ?", (status,), fetch="all")
        return [r for r in (self.get_run(x["id"]) for x in rows) if r]

    # --- locks and spend shared by every server instance

    def try_lock(self, name: str, ttl_s: float) -> bool:
        now = time.time()
        row = self._run("INSERT INTO locks (name, since) VALUES (?, ?) ON CONFLICT (name) DO UPDATE SET since = EXCLUDED.since "
                        "WHERE locks.since < ? RETURNING name", (name, now, now - ttl_s), fetch="one")
        return row is not None

    def locked(self, name: str, ttl_s: float) -> bool:
        row = self._run("SELECT since FROM locks WHERE name = ?", (name,), fetch="one")
        return bool(row) and row["since"] > time.time() - ttl_s

    def unlock(self, name: str) -> None:
        self._run("DELETE FROM locks WHERE name = ?", (name,))

    def add_spend(self, day: str, usd: float) -> None:
        if usd > 0:
            self._run("INSERT INTO spend (day, usd) VALUES (?, ?) ON CONFLICT (day) DO UPDATE SET usd = spend.usd + EXCLUDED.usd",
                      (day, float(usd)))

    def spend_on(self, day: str) -> float:
        row = self._run("SELECT usd FROM spend WHERE day = ?", (day,), fetch="one")
        return float(row["usd"]) if row else 0.0

    def clear_merchants(self) -> None:
        self._run("DELETE FROM merchants")

    # --- Agents hosted elsewhere that registered their own card with the Index

    def save_external_agent(self, slug: str, data: dict[str, Any]) -> None:
        self._put("external_agents", "slug", {"slug": slug, "payload": json.dumps(data, ensure_ascii=False)})

    def list_external_agents(self) -> list[dict[str, Any]]:
        return [json.loads(r["payload"]) for r in self._run("SELECT payload FROM external_agents", fetch="all")]

    def delete_external_agent(self, slug: str) -> bool:
        return self._run("DELETE FROM external_agents WHERE slug = ?", (slug,)) > 0

    def save_merchant(self, merchant: MerchantKnowledgeBase) -> None:
        self._put("merchants", "slug", {"slug": merchant.slug, "payload": merchant.model_dump_json()})

    def get_merchant(self, slug: str) -> Optional[MerchantKnowledgeBase]:
        row = self._run("SELECT payload FROM merchants WHERE slug = ?", (slug,), fetch="one")
        return MerchantKnowledgeBase.model_validate_json(row["payload"]) if row else None

    def list_merchants(self) -> list[MerchantKnowledgeBase]:
        rows = self._run("SELECT payload FROM merchants", fetch="all")
        merchants = [MerchantKnowledgeBase.model_validate_json(r["payload"]) for r in rows]
        merchants.sort(key=lambda m: (m.gbp_richness_score * 0.65) + (m.agent_reputation_score * 7.0), reverse=True)
        return merchants

    def delete_merchant(self, slug: str) -> bool:
        return self._run("DELETE FROM merchants WHERE slug = ?", (slug,)) > 0

    def save_pending_mandate(self, mandate_id: str, data: dict[str, Any]) -> None:
        self._put("pending_mandates", "mandate_id", {"mandate_id": mandate_id, "payload": json.dumps(data, ensure_ascii=False)})

    def get_pending_mandate(self, mandate_id: str) -> Optional[dict[str, Any]]:
        row = self._run("SELECT payload FROM pending_mandates WHERE mandate_id = ?", (mandate_id,), fetch="one")
        return json.loads(row["payload"]) if row else None

    def delete_pending_mandate(self, mandate_id: str) -> None:
        self._run("DELETE FROM pending_mandates WHERE mandate_id = ?", (mandate_id,))

    def seed_gurgaon_demo_merchants(self) -> list[MerchantKnowledgeBase]:
        """Seeds 3 contrasting Gurgaon archetypes for instant testing alongside live onboarding."""
        seeds = [
            MerchantKnowledgeBase(
                slug="apex-mobile-cyberhub",
                name="Apex Mobile CyberHub",
                zone="CyberHub & DLF Phase 2, Gurgaon",
                address="Ground Floor, DLF CyberHub, Phase 2, Gurugram",
                website_url="https://apexmobile.example/cyberhub",
                maps_url="https://maps.google.com/?q=DLF+CyberHub+Gurgaon",
                data_source="seeded_demo_archetype",
                rating=4.7,
                review_count=682,
                photos_count=148,
                gbp_richness_score=94,
                gbp_tier="RICH VERIFIED PROFILE",
                gbp_attributes=[
                    "High Rating (4.7★)",
                    "High Review Velocity",
                    "148+ Storefront Photos",
                    "Verified Phone",
                    "Live Hours",
                    "Crawlable Web Catalog",
                ],
                reviews_summary=(
                    "4.7★ across 682 Gurgaon shoppers. Praised for sealed-box stock confirmation, "
                    "transparent instant bank card discounts, GST invoice clarity, and fast pickup."
                ),
                website_summary=(
                    "Authorized multi-brand flagship showroom with transparent MRP, live stock counts, "
                    "instant HDFC/ICICI card offers, and 1-year official OEM + store screen care."
                ),
                catalog_items=["Pixel 9 Pro 256GB", "Galaxy S25+ 256GB", "OnePlus 13 256GB"],
                estimated_price_inr=73500,
                transparent_pricing=True,
                in_stock=True,
                stock_units=14,
                warranty_terms="1-Yr Official OEM + 1-Yr Store Screen Care",
                delivery_eta="45 mins pickup / 2.5 hrs Gurgaon courier",
                offers=[
                    OfferItem(
                        label="Instant Bank Card Discount (HDFC/ICICI)",
                        savings_inr=3500,
                        status="ACTIVE_VERIFIED",
                        terms="Verified instant discount + 6M No-Cost EMI on eligible credit cards.",
                    ),
                    OfferItem(
                        label="Exchange / Loyalty Top-Up",
                        savings_inr=1500,
                        status="ACTIVE_VERIFIED",
                        terms="Applied at billing with valid IMEI check.",
                    ),
                ],
            ),
            MerchantKnowledgeBase(
                slug="voguetech-mg-road",
                name="VogueTech MG Road",
                zone="MG Road, Gurgaon",
                address="MGF Metropolitan Mall Area, MG Road, Gurugram",
                website_url="https://voguetech.example/mg-road",
                maps_url="https://maps.google.com/?q=MG+Road+Gurgaon",
                data_source="seeded_demo_archetype",
                rating=2.4,
                review_count=194,
                photos_count=6,
                gbp_richness_score=34,
                gbp_tier="THIN / HIGH-FRICTION PROFILE",
                gbp_attributes=["Low Rating (2.4★)", "Unanswered Q&As", "Expired Promo Risk"],
                reviews_summary=(
                    "2.4★ across 194 reviews. Frequent buyer complaints about bait-and-switch billing, "
                    "expired online promo codes, and mandatory ₹4,999 retail protection packs."
                ),
                website_summary=(
                    "Lists aggressive flash pricing online, but checkout terms mention expired promo "
                    "FLASH5K and mandatory in-store warranty add-on."
                ),
                catalog_items=["Galaxy S25+ 256GB", "OnePlus 13 256GB"],
                estimated_price_inr=70000,
                transparent_pricing=True,
                in_stock=True,
                stock_units=5,
                warranty_terms="3rd-party retail slip (mandatory ₹4,999 store pack)",
                delivery_eta="90-150 mins (in-store billing queue)",
                offers=[
                    OfferItem(
                        label="FLASH5K Promo (Expired 7 days ago)",
                        savings_inr=0,
                        status="EXPIRED_OR_BAIT",
                        terms="Promo expired; billing requires ₹4,999 mandatory protection bundle.",
                    )
                ],
            ),
            MerchantKnowledgeBase(
                slug="quickgadget-sohna-road",
                name="QuickGadget Sohna Rd",
                zone="Sohna Road, Gurgaon",
                address="Subhash Chowk, Sohna Road, Gurugram",
                website_url="https://quickgadget.example/catalog",
                maps_url="https://maps.google.com/?q=Sohna+Road+Gurgaon",
                data_source="seeded_demo_archetype",
                rating=4.1,
                review_count=128,
                photos_count=9,
                gbp_richness_score=44,
                gbp_tier="THIN / HIGH-FRICTION PROFILE",
                gbp_attributes=["No Public Price Sheet", "Unverified Card Offers"],
                reviews_summary=(
                    "4.1★ across 128 reviews. Fast Sohna Road dispatch, but buyers frequently note "
                    "rates are only shared via WhatsApp/phone call and change at pickup."
                ),
                website_summary=(
                    "Catalog lists flagship phones without prices: 'DM on WhatsApp or call executive "
                    "for today\'s dynamic rate.'"
                ),
                catalog_items=["256GB 5G Flagships (Unlisted Rate)"],
                estimated_price_inr=None,
                transparent_pricing=False,
                in_stock=True,
                stock_units=6,
                warranty_terms="Standard OEM (terms shared only on call)",
                delivery_eta="2-4 hrs Sohna Rd dispatch",
                offers=[
                    OfferItem(
                        label="Special Festive Offer (Call for Rate)",
                        savings_inr=0,
                        status="UNVERIFIED_OPAQUE",
                        terms="No structured price or card discount published.",
                    )
                ],
            ),
        ]
        for m in seeds:
            self.save_merchant(m)
        return seeds
