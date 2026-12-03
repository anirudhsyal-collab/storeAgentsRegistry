"""A laptop never writes into production: the database is chosen in code, and production refuses to start without its own."""
import pytest

import store


@pytest.fixture
def env(monkeypatch, tmp_path):
    for k in ("A2A_DB_PATH", "DEMO_FAKE_LLM", "VERCEL", "VERCEL_ENV", "VERCEL_URL", "A2A_STORE", "DATABASE_URL", "DATABASE_URL_POOLED"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(store, "LOCAL_PATH", str(tmp_path / "data" / "local.db"))
    made = []
    monkeypatch.setattr(store.RegistryStore, "__init__", lambda self, db_path=None, url=None, schema=None: made.append((db_path, url)) or None)
    return monkeypatch, made


def test_a_laptop_with_the_production_url_still_uses_its_own_file(env):
    mp, made = env
    mp.setenv("DATABASE_URL", "postgres://prod")
    store.RegistryStore.from_env()
    assert made[-1] == (store.LOCAL_PATH, None)


def test_production_uses_its_database_and_refuses_to_start_without_one(env):
    mp, made = env
    mp.setenv("VERCEL", "1")
    with pytest.raises(RuntimeError):
        store.RegistryStore.from_env()
    mp.setenv("DATABASE_URL", "postgres://prod")
    store.RegistryStore.from_env()
    assert made[-1] == (None, "postgres://prod")


def test_a_one_off_writes_to_production_only_when_it_says_so(env):
    mp, made = env
    mp.setenv("DATABASE_URL", "postgres://prod")
    mp.setenv("A2A_STORE", "production")
    store.RegistryStore.from_env()
    assert made[-1] == (None, "postgres://prod")
