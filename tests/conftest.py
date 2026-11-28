"""Tests never see the real .env: no sign-in gate, no hosted database, no real keys unless a test sets them.
Empty values here win, because the app's settings loader never overrides a variable that is already set."""
import os
import tempfile

for k in ("DEMO_PASSCODE", "SESSION_SECRET", "DATABASE_URL", "DATABASE_URL_POOLED", "VERCEL",
          "DEMO_MANDATE_KEY", "PUBLIC_BASE_URL", "DAILY_CAP_USD"):
    os.environ[k] = ""
os.environ["DAILY_CAP_USD"] = "10"
os.environ["A2A_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "import.db")
