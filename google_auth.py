"""Sign in with Google, for Singleinterface accounts only.

The page sends the person to Google; Google sends them back to /auth/google/callback with a one-time code; the server
swaps the code for an ID token directly with Google over TLS and admits only a verified singleinterface.com address."""
from __future__ import annotations

import base64
import json
import os
import time
from urllib.parse import urlencode

import httpx

DOMAIN = "singleinterface.com"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"https://accounts.google.com", "accounts.google.com"}

# what a refused sign-in says on the sign-in screen; the code travels in the address, never the detail
REFUSALS = {
    "domain": "Only Singleinterface Google accounts can sign in here. Guests: use the passcode below.",
    "unverified": "That Google account's email isn't verified. Try another account.",
    "cancelled": "Google sign-in was cancelled.",
    "expired": "That sign-in took too long. Try again.",
    "failed": "Google sign-in didn't complete. Try again, or use the passcode.",
}


def client_id() -> str:
    return os.getenv("GOOGLE_CLIENT_ID", "").strip()


def enabled() -> bool:
    return bool(client_id() and os.getenv("GOOGLE_CLIENT_SECRET", "").strip())


def start_url(redirect_uri: str, state: str) -> str:
    return AUTH_URL + "?" + urlencode({"client_id": client_id(), "redirect_uri": redirect_uri, "response_type": "code",
                                       "scope": "openid email profile", "state": state, "hd": DOMAIN,
                                       "prompt": "select_account"})


def claims(id_token: str) -> dict:
    """The ID token's claims. Its signature is not checked here because it came straight from Google's token
    endpoint over TLS, which Google documents as sufficient; every claim we rely on is checked in identity()."""
    try:
        body = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except Exception as exc:
        raise ValueError("failed") from exc


def identity(c: dict, now: float | None = None) -> str:
    """The person's name, if this token is for us and for a verified Singleinterface address; else ValueError(code)."""
    now = time.time() if now is None else now
    if c.get("iss") not in ISSUERS or c.get("aud") != client_id() or float(c.get("exp", 0)) < now:
        raise ValueError("failed")
    email = str(c.get("email") or "").lower()
    if not email.endswith("@" + DOMAIN) or c.get("hd") != DOMAIN:
        raise ValueError("domain")
    if c.get("email_verified") is not True:
        raise ValueError("unverified")
    name = " ".join(str(c.get("name") or "").split())[:40]
    return name or email.split("@")[0]


async def exchange(code: str, redirect_uri: str) -> dict:
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.post(TOKEN_URL, data={"code": code, "client_id": client_id(),
                                             "client_secret": os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
                                             "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
    if r.status_code != 200 or "id_token" not in r.json():
        raise ValueError("failed")
    return claims(r.json()["id_token"])
