"""Google sign-in admits only verified Singleinterface accounts, and only via a matching state."""
import time

import pytest

import google_auth


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "s")


def tok(**over):
    c = {"iss": "https://accounts.google.com", "aud": "cid.apps.googleusercontent.com", "exp": time.time() + 600,
         "email": "bibi@singleinterface.com", "hd": "singleinterface.com", "email_verified": True, "name": "Bibi Rao"}
    return {**c, **over}


def test_a_verified_singleinterface_account_gets_in_by_name():
    assert google_auth.identity(tok()) == "Bibi Rao"


@pytest.mark.parametrize("over,code", [
    ({"email": "bibi@gmail.com", "hd": None}, "domain"),
    ({"email": "bibi@singleinterface.com.evil.io", "hd": "evil.io"}, "domain"),
    ({"hd": None}, "domain"),                                  # a personal account that happens to share the address
    ({"email_verified": False}, "unverified"),
    ({"aud": "someone-else"}, "failed"),
    ({"iss": "https://evil.example"}, "failed"),
    ({"exp": time.time() - 5}, "failed"),
])
def test_everyone_else_is_refused_with_a_named_reason(over, code):
    with pytest.raises(ValueError, match=code):
        google_auth.identity(tok(**over))


async def test_the_callback_refuses_a_state_it_did_not_issue(monkeypatch):
    import httpx, main
    monkeypatch.delenv("VERCEL", raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as c:
        start = await c.get("/auth/google?next=/proto")
        assert start.status_code == 303 and "hd=singleinterface.com" in start.headers["location"]
        r = await c.get("/auth/google/callback?code=x&state=forged")
        assert r.status_code == 303 and r.headers["location"] == "/proto?signin_error=expired"
        assert "a2a_session" not in r.headers.get("set-cookie", "")


async def test_a_good_callback_signs_in_and_returns_to_the_page(monkeypatch):
    import httpx, main
    monkeypatch.delenv("VERCEL", raising=False)
    async def exchange(code, redirect_uri):
        assert code == "c1" and redirect_uri.endswith("/auth/google/callback")
        return tok()
    monkeypatch.setattr(google_auth, "exchange", exchange)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as c:
        state = (await c.get("/auth/google?next=/proto")).headers["location"].split("state=")[1].split("&")[0]
        r = await c.get(f"/auth/google/callback?code=c1&state={state}")
        assert r.status_code == 303 and r.headers["location"] == "/proto"
        assert (await c.get("/api/me")).json()["name"] == "Bibi Rao"     # the session cookie now rides along
