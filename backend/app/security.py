import hashlib
import secrets
from datetime import datetime, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import now
from app.db import get_session
from app.errors import ApiError
from app.models import ApiToken, Profile, User

ph = PasswordHasher()


def hash_password(password: str) -> str:
    return ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_token() -> str:
    return "tw_" + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def current_user(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> tuple[User, Profile, ApiToken]:
    if not authorization or not authorization.startswith("Bearer "):
        raise ApiError(401, "unauthorized", "missing or invalid bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise ApiError(401, "unauthorized", "missing or invalid bearer token")
    token_hash = hash_token(token)
    row = session.execute(
        select(ApiToken).where(ApiToken.token_hash == token_hash, ApiToken.revoked_at.is_(None))
    ).scalar_one_or_none()
    if row is None:
        raise ApiError(401, "unauthorized", "missing or invalid bearer token")
    row.last_used_at = now()
    user = session.get(User, row.user_id)
    profile = session.get(Profile, row.user_id)
    if user is None or profile is None:
        raise ApiError(401, "unauthorized", "missing or invalid bearer token")
    session.flush()
    return user, profile, row
