"""Sign-up, log-in, recovery, account settings and API keys."""

import re
import secrets
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

import config
import security
from db import ApiKey, LoginSession, User, db_session
from security import current_user, limiter, require_browser_client

router = APIRouter(prefix="/api", tags=["account"])
MAX_API_KEYS = 20


class Email(BaseModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalise(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s.]+", value):
            raise ValueError("Enter a full email address, like name@example.com.")
        return value


def _check_new_password(value: str) -> str:
    if len(value) < 10:
        raise ValueError("Use at least 10 characters for the password.")
    if len(set(value)) < 4:
        raise ValueError("Choose a password with more variety.")
    return value


class SignUp(Email):
    password: str = Field(max_length=128)
    signup_code: str = Field(default="", max_length=128)
    _password = field_validator("password")(_check_new_password)


class LogIn(Email):
    password: str = Field(max_length=128)


class Recover(Email):
    recovery_code: str = Field(max_length=64)
    new_password: str = Field(max_length=128)
    _password = field_validator("new_password")(_check_new_password)


class ChangePassword(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)
    _password = field_validator("new_password")(_check_new_password)


class ConfirmPassword(BaseModel):
    password: str = Field(max_length=128)


class ProviderKey(BaseModel):
    key: str = Field(min_length=20, max_length=200, pattern=r"^\S+$")


class Policy(BaseModel):
    block_level: Literal["balanced", "strict"]
    block_confidential: bool


class NewApiKey(BaseModel):
    name: str = Field(max_length=60)

    @field_validator("name")
    @classmethod
    def strip(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Give the key a name.")
        return value.strip()


def public_user(user: User) -> dict:
    return {
        "email": user.email,
        "created_at": user.created_at,
        "has_provider_key": bool(user.groq_key_encrypted),
        "block_level": user.block_level,
        "block_confidential": user.block_confidential,
    }


def _limit_credentials(request: Request, email: str) -> None:
    limiter.check(f"auth-ip:{security.client_ip(request)}", 40, 900)
    limiter.check(f"auth-email:{email}", 10, 900)


def _confirm_password(user: User, password: str) -> None:
    limiter.check(f"confirm:{user.id}", 10, 900)
    if not security.verify_password(password, user.password_hash):
        raise HTTPException(403, "That is not your current password.")


@router.get("/config")
def public_config():
    return {
        "signup_code_required": bool(config.SIGNUP_CODE),
        "shared_key_daily_limit": config.SHARED_KEY_DAILY_LIMIT if config.SHARED_GROQ_API_KEY else 0,
        "history_limit": config.HISTORY_LIMIT,
        "default_model": config.DEFAULT_MODEL,
    }


# ─── Sessions ─────────────────────────────────────────────────────────────────


@router.post("/auth/signup", status_code=201, dependencies=[Depends(require_browser_client)])
def sign_up(body: SignUp, request: Request, response: Response):
    _limit_credentials(request, body.email)
    if config.SIGNUP_CODE and not secrets.compare_digest(
        body.signup_code.strip().encode(), config.SIGNUP_CODE.encode()
    ):
        raise HTTPException(403, "That invite code is not right. Ask whoever runs this site for it.")
    code = security.new_recovery_code()
    user = User(
        email=body.email,
        password_hash=security.hash_password(body.password),
        recovery_hash=security.hash_recovery_code(code),
        block_level="balanced",
        block_confidential=False,
    )
    try:
        with db_session() as db:
            db.add(user)
            db.flush()
            security.start_session(db, response, user.id)
    except IntegrityError:
        raise HTTPException(409, "An account with this email already exists. Log in instead.")
    return {"user": public_user(user), "recovery_code": code}


@router.post("/auth/login", dependencies=[Depends(require_browser_client)])
def log_in(body: LogIn, request: Request, response: Response):
    _limit_credentials(request, body.email)
    with db_session() as db:
        user = db.scalar(select(User).where(User.email == body.email))
        if not security.verify_password(body.password, user.password_hash if user else None):
            raise HTTPException(401, "Email or password is incorrect.")
        security.start_session(db, response, user.id)
    return {"user": public_user(user)}


@router.post("/auth/recover", dependencies=[Depends(require_browser_client)])
def recover(body: Recover, request: Request, response: Response):
    _limit_credentials(request, body.email)
    code = security.new_recovery_code()
    with db_session() as db:
        user = db.scalar(select(User).where(User.email == body.email))
        given = security.hash_recovery_code(body.recovery_code)
        if not secrets.compare_digest(given, user.recovery_hash if user else "0" * 64):
            raise HTTPException(401, "Email or recovery code is incorrect.")
        user.password_hash = security.hash_password(body.new_password)
        user.recovery_hash = security.hash_recovery_code(code)
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
        security.start_session(db, response, user.id)
    return {"user": public_user(user), "recovery_code": code}


@router.post("/auth/logout", dependencies=[Depends(require_browser_client)])
def log_out(request: Request, response: Response):
    token = request.cookies.get(security.SESSION_COOKIE)
    if token:
        with db_session() as db:
            db.execute(
                delete(LoginSession).where(LoginSession.token_hash == security.hash_token(token))
            )
    security.clear_session_cookie(response)
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return {"user": public_user(user)}


# ─── Account settings ─────────────────────────────────────────────────────────


@router.post("/account/password")
def change_password(body: ChangePassword, response: Response, user: User = Depends(current_user)):
    _confirm_password(user, body.current_password)
    with db_session() as db:
        db.get(User, user.id).password_hash = security.hash_password(body.new_password)
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
        security.start_session(db, response, user.id)
    return {"ok": True}


@router.post("/account/recovery-code")
def replace_recovery_code(body: ConfirmPassword, user: User = Depends(current_user)):
    _confirm_password(user, body.password)
    code = security.new_recovery_code()
    with db_session() as db:
        db.get(User, user.id).recovery_hash = security.hash_recovery_code(code)
    return {"recovery_code": code}


@router.post("/account/logout-everywhere")
def log_out_everywhere(response: Response, user: User = Depends(current_user)):
    with db_session() as db:
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    security.clear_session_cookie(response)
    return {"ok": True}


@router.post("/account/delete")
def delete_account(body: ConfirmPassword, response: Response, user: User = Depends(current_user)):
    _confirm_password(user, body.password)
    with db_session() as db:
        db.execute(delete(User).where(User.id == user.id))  # everything else cascades
    security.clear_session_cookie(response)
    return {"ok": True}


@router.put("/account/provider-key")
def save_provider_key(body: ProviderKey, user: User = Depends(current_user)):
    with db_session() as db:
        db.get(User, user.id).groq_key_encrypted = security.encrypt(body.key)
    return {"ok": True}


@router.delete("/account/provider-key")
def remove_provider_key(user: User = Depends(current_user)):
    with db_session() as db:
        db.get(User, user.id).groq_key_encrypted = None
    return {"ok": True}


@router.put("/account/policy")
def save_policy(body: Policy, user: User = Depends(current_user)):
    with db_session() as db:
        row = db.get(User, user.id)
        row.block_level = body.block_level
        row.block_confidential = body.block_confidential
    return {"user": public_user(row)}


# ─── API keys ─────────────────────────────────────────────────────────────────


def _public_key(key: ApiKey) -> dict:
    return {
        "id": key.id,
        "name": key.name,
        "prefix": key.prefix,
        "created_at": key.created_at,
        "last_used_at": key.last_used_at,
    }


@router.get("/keys")
def list_keys(user: User = Depends(current_user)):
    with db_session() as db:
        rows = db.scalars(
            select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.created_at.desc())
        ).all()
    return {"keys": [_public_key(row) for row in rows]}


@router.post("/keys", status_code=201)
def create_key(body: NewApiKey, user: User = Depends(current_user)):
    token = security.API_KEY_PREFIX + secrets.token_urlsafe(32)
    with db_session() as db:
        count = db.scalar(select(func.count()).select_from(ApiKey).where(ApiKey.user_id == user.id))
        if count >= MAX_API_KEYS:
            raise HTTPException(409, f"You can have {MAX_API_KEYS} keys. Revoke one you no longer use.")
        key = ApiKey(
            user_id=user.id, name=body.name, prefix=token[:9], key_hash=security.hash_token(token)
        )
        db.add(key)
        db.flush()
    return {"key": _public_key(key), "secret": token}


@router.delete("/keys/{key_id}")
def revoke_key(key_id: str, user: User = Depends(current_user)):
    with db_session() as db:
        removed = db.execute(
            delete(ApiKey).where(ApiKey.id == key_id, ApiKey.user_id == user.id)
        ).rowcount
    if not removed:
        raise HTTPException(404, "That key no longer exists.")
    return {"ok": True}
