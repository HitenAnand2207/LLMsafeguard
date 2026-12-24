"""Runtime configuration, read once from the environment."""

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(BACKEND_DIR.parent / ".env")


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    return default if not raw else raw in {"1", "true", "yes", "on"}


def _list(name: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, "").split(",") if item.strip()]


APP_VERSION = "2.0.0"
PRODUCTION = os.getenv("APP_ENV", "development").strip().lower() == "production"

DATA_DIR = Path(os.getenv("DATA_DIR") or BACKEND_DIR / ".data")


def clean_database_url(raw: str) -> str:
    """Accepts the string as Neon copies it, including the `psql '...'` form."""
    url = raw.strip().removeprefix("psql ").strip().strip("'\"")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def _database_url() -> str:
    url = clean_database_url(os.getenv("DATABASE_URL", ""))
    if not url:
        if PRODUCTION:
            raise RuntimeError(
                "DATABASE_URL is required when APP_ENV=production. Without it, accounts "
                "would be stored on a disk that most free hosts erase on restart."
            )
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(DATA_DIR / 'safeguard.db').as_posix()}"
    return url


def _secret_key() -> str:
    key = os.getenv("SECRET_KEY", "").strip()
    if key:
        if PRODUCTION and len(key) < 32:
            raise RuntimeError("SECRET_KEY must be at least 32 characters.")
        return key
    if PRODUCTION:
        raise RuntimeError(
            "SECRET_KEY is required when APP_ENV=production. "
            'Generate one: python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )
    # Development: keep one on disk so saved provider keys survive a restart.
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / "secret_key"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


DATABASE_URL = _database_url()
SECRET_KEY = _secret_key()

COOKIE_SECURE = _bool("COOKIE_SECURE", PRODUCTION)
SESSION_DAYS = int(os.getenv("SESSION_DAYS", "14"))
SIGNUP_CODE = os.getenv("SIGNUP_CODE", "").strip()

# Optional key shared by every account that has not saved its own.
SHARED_GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
SHARED_KEY_DAILY_LIMIT = int(os.getenv("SHARED_KEY_DAILY_LIMIT", "50"))
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "openai/gpt-oss-120b").strip()

REQUESTS_PER_MINUTE = int(os.getenv("REQUESTS_PER_MINUTE", "60"))
HISTORY_LIMIT = max(1, int(os.getenv("HISTORY_LIMIT", "2000")))

# Only set this when a proxy you trust always overwrites the header.
CLIENT_IP_HEADER = os.getenv("CLIENT_IP_HEADER", "").strip()

# The dashboard is same-origin. This is only for browser apps that call /v1 directly.
CORS_ALLOWED_ORIGINS = _list("CORS_ALLOWED_ORIGINS")

FRONTEND_DIST = Path(
    os.getenv("FRONTEND_DIST") or BACKEND_DIR.parent / "frontend" / "dist"
).resolve()
