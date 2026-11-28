"""Small shared helpers. The Gemini onboarding compiler that lived here was replaced by scan.py (Agent Market)."""
from __future__ import annotations

import re


def make_slug(name: str, zone: str) -> str:
    raw = f"{name}-{zone}".lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")
    return slug[:48] or "merchant-agent"
