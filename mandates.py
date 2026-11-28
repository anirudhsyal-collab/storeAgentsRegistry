"""AP2-style mandates (Intent -> Cart -> Payment), signed with a demo key. No real money ever moves.

The signature is real HMAC-SHA256 over the canonical JSON body, so a business agent can check that the
mandate came from the buyer's agent and was not altered. The key is a demo key kept in data/demo_mandate.key.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path

KINDS = ("IntentMandate", "CartMandate", "PaymentMandate")
KEY_PATH = Path(os.getenv("DEMO_MANDATE_KEY_PATH", Path(__file__).parent / "data" / "demo_mandate.key"))


def _key() -> bytes:
    env = os.getenv("DEMO_MANDATE_KEY", "").strip()
    if env:  # hosted: the key lives in the host's encrypted settings, not a file
        return bytes.fromhex(env)
    if not KEY_PATH.exists():
        KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        KEY_PATH.write_text(secrets.token_hex(32))
        os.chmod(KEY_PATH, 0o600)
    return bytes.fromhex(KEY_PATH.read_text().strip())


def _normalize(v):
    """A2A carries data as protobuf Struct, where every number is a double (70000 -> 70000.0).
    Whole-number floats are signed as integers so a mandate survives the wire."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, dict):
        return {k: _normalize(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_normalize(x) for x in v]
    return v


def _canonical(body: dict) -> bytes:
    return json.dumps(_normalize(body), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sign(kind: str, body: dict) -> dict:
    if kind not in KINDS:
        raise ValueError(f"Unknown mandate kind: {kind}")
    payload = {
        "kind": kind,
        "id": f"{kind[:3].lower()}-{uuid.uuid4().hex[:10]}",
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "demo": True,
        **body,
    }
    sig = hmac.new(_key(), _canonical(payload), hashlib.sha256).hexdigest()
    return {"payload": payload, "signature": sig, "alg": "HMAC-SHA256 (demo key)"}


def verify(mandate: dict) -> bool:
    try:
        payload, sig = mandate["payload"], mandate["signature"]
    except (KeyError, TypeError):
        return False
    if not isinstance(payload, dict) or not isinstance(sig, str):
        return False
    expected = hmac.new(_key(), _canonical(payload), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)
