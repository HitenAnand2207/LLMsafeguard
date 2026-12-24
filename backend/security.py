"""Password hashing, tokens, encryption, rate limits and request authentication."""

import base64
import hashlib
import secrets
import time
from collections import deque
from threading import Lock

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, Response
from sqlalchemy import select

import config
from db import ApiKey, LoginSession, User, db_session

SESSION_COOKIE = "sg_session"
CSRF_HEADER = "x-safeguard-client"
API_KEY_PREFIX = "sg_"

# OWASP's 19 MiB Argon2id profile, small enough for a 512 MB free instance.
_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))
_fernet = Fernet(
    base64.urlsafe_b64encode(hashlib.sha256(b"provider-keys:" + config.SECRET_KEY.encode()).digest())
)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Takes the same time whether or not the account exists."""
    try:
        return _hasher.verify(stored_hash or _DUMMY_HASH, password) and stored_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def hash_token(token: str) -> str:
    """Plain SHA-256 is enough here: every token we hash is long and random."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_recovery_code() -> str:
    alphabet = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(5))


def hash_recovery_code(code: str) -> str:
    return hash_token("".join(ch for ch in code.upper() if ch.isalnum()))


def encrypt(value: str) -> str:
    return _fernet.encrypt(value.encode()).decode()


def decrypt(value: str) -> str | None:
    try:
        return _fernet.decrypt(value.encode()).decode()
    except InvalidToken:  # SECRET_KEY was changed
        return None


# ─── Rate limiting ────────────────────────────────────────────────────────────


class RateLimiter:
    """Sliding window held in memory, which is right for a single instance."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check(self, key: str, limit: int, window: int) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:
                self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] < 3600}
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= window:
                hits.popleft()
            if len(hits) >= limit:
                wait = int(window - (now - hits[0])) + 1
                pause = f"{wait} seconds" if wait < 90 else f"{round(wait / 60)} minutes"
                raise HTTPException(
                    429, f"Too many attempts. Try again in {pause}.", {"Retry-After": str(wait)}
                )
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    if config.CLIENT_IP_HEADER:
        value = request.headers.get(config.CLIENT_IP_HEADER, "").strip()
        if value:
            return value[:64]
    return request.client.host if request.client else "unknown"


# ─── Sessions ─────────────────────────────────────────────────────────────────


def start_session(db, response: Response, user_id: str) -> None:
    token = secrets.token_urlsafe(32)
    lifetime = config.SESSION_DAYS * 86400
    db.query(LoginSession).filter(LoginSession.expires_at < time.time()).delete()
    db.add(
        LoginSession(token_hash=hash_token(token), user_id=user_id, expires_at=time.time() + lifetime)
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=lifetime,
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, secure=config.COOKIE_SECURE, samesite="lax"
    )


def require_browser_client(request: Request) -> None:
    """CSRF guard: other sites cannot add a custom header without a CORS preflight."""
    if request.method not in {"GET", "HEAD"} and request.headers.get(CSRF_HEADER) != "web":
        raise HTTPException(403, "This request must come from the Safeguard site.")


def _session_user(request: Request) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    with db_session() as db:
        return db.scalar(
            select(User)
            .join(LoginSession, LoginSession.user_id == User.id)
            .where(LoginSession.token_hash == hash_token(token), LoginSession.expires_at > time.time())
        )


def current_user(request: Request) -> User:
    """Dashboard endpoints: signed-in browser only. API keys are not accepted."""
    require_browser_client(request)
    user = _session_user(request)
    if user is None:
        raise HTTPException(401, "Log in to continue.")
    return user


def api_caller(request: Request) -> User:
    """Guard endpoints: an API key, or the signed-in dashboard."""
    header = request.headers.get("authorization", "")
    if header:
        scheme, _, token = header.partition(" ")
        token = token.strip()
        user = None
        if scheme.lower() == "bearer" and token.startswith(API_KEY_PREFIX):
            with db_session() as db:
                key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_token(token)))
                if key:
                    if not key.last_used_at or time.time() - key.last_used_at > 60:
                        key.last_used_at = time.time()
                    user = db.get(User, key.user_id)
        if user is None:
            raise HTTPException(
                401,
                "Unknown Safeguard API key. Create one on the API keys page.",
                {"WWW-Authenticate": "Bearer"},
            )
    else:
        user = _session_user(request)
        if user is None:
            raise HTTPException(
                401,
                "Send a Safeguard API key: Authorization: Bearer sg_…",
                {"WWW-Authenticate": "Bearer"},
            )
        require_browser_client(request)
    limiter.check(f"guard:{user.id}", config.REQUESTS_PER_MINUTE, 60)
    return user
