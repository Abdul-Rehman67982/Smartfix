"""Cookie-based authentication and synchronizer-token CSRF dependencies."""

import hashlib
import hmac
import uuid
from typing import Annotated

import jwt
from fastapi import Cookie, Depends, Header, Request
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.redis import RedisConnectionManager, RedisUnavailable
from app.core.security import decode_access_token, hash_token
from app.db.session import get_db
from app.models import User
from app.services.errors import (
    AuthenticationServiceUnavailable,
    AuthenticationFailed,
    CsrfValidationFailed,
    EmailNotVerified,
)

ACCESS_COOKIE_NAME = "smartfix_access"
REFRESH_COOKIE_NAME = "smartfix_refresh"
CSRF_HEADER_NAME = "X-CSRF-Token"
SESSION_KEY_PREFIX = "smartfix:session:"


def expected_csrf_token(session_id: str, csrf_nonce: str) -> str:
    """Create the expected signed CSRF value for a session nonce."""
    key = settings.csrf_secret_key.get_secret_value().encode("utf-8")
    message = f"{session_id}:{csrf_nonce}".encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def get_redis(request: Request) -> RedisConnectionManager:
    """Get the Redis manager stored during application startup."""
    manager = getattr(request.app.state, "redis_manager", None)
    if manager is None:
        raise AuthenticationServiceUnavailable()
    return manager


async def get_current_user(
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
    access_token: Annotated[str | None, Cookie(alias=ACCESS_COOKIE_NAME)] = None,
) -> User:
    """Validate the access cookie, active session, and matching database user."""
    if not access_token:
        raise AuthenticationFailed()
    try:
        payload = decode_access_token(access_token)
        user_id = uuid.UUID(str(payload["sub"]))
        session_id = uuid.UUID(str(payload["sid"]))
    except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
        raise AuthenticationFailed() from None

    try:
        redis_session = await manager.client.hgetall(
            f"{SESSION_KEY_PREFIX}{session_id}"
        )
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None

    if not redis_session or redis_session.get("user_id") != str(user_id):
        raise AuthenticationFailed()

    try:
        with session.begin():
            user = session.scalar(select(User).where(User.id == user_id))
    except SQLAlchemyError:
        raise AuthenticationServiceUnavailable() from None
    if user is None or user.role.value != payload.get("role"):
        raise AuthenticationFailed()
    request.state.auth_session_id = str(session_id)
    return user


async def get_current_active_user(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Reject authenticated accounts that are currently inactive."""
    if not user.is_active:
        raise AuthenticationFailed()
    if not user.is_verified:
        raise EmailNotVerified()
    return user


async def require_csrf(
    request: Request,
    user: Annotated[User, Depends(get_current_active_user)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
    csrf_token: Annotated[str | None, Header(alias=CSRF_HEADER_NAME)] = None,
) -> User:
    """Check the CSRF header for a request using an access-cookie session."""
    session_id = getattr(request.state, "auth_session_id", None)
    if not session_id or not csrf_token:
        raise CsrfValidationFailed()
    try:
        csrf_nonce = await manager.client.hget(
            f"{SESSION_KEY_PREFIX}{session_id}",
            "csrf_nonce",
        )
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None
    if not csrf_nonce or not hmac.compare_digest(
        expected_csrf_token(session_id, csrf_nonce),
        csrf_token,
    ):
        raise CsrfValidationFailed()
    return user


async def require_refresh_csrf(
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
    csrf_token: Annotated[str | None, Header(alias=CSRF_HEADER_NAME)] = None,
) -> tuple[str, str, dict[str, str]]:
    """Validate refresh-cookie session data and its CSRF header."""
    if not refresh_token or not csrf_token:
        raise AuthenticationFailed()
    parts = refresh_token.split(".", 1)
    if len(parts) != 2 or not parts[1]:
        raise AuthenticationFailed()
    try:
        session_id = uuid.UUID(parts[0])
        redis_session = await manager.client.hgetall(
            f"{SESSION_KEY_PREFIX}{session_id}"
        )
    except ValueError:
        raise AuthenticationFailed() from None
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None

    if not redis_session:
        raise AuthenticationFailed()
    csrf_nonce = redis_session.get("csrf_nonce", "")
    stored_refresh_hash = redis_session.get("refresh_hash", "")
    presented_refresh_hash = hash_token(refresh_token)
    refresh_matches = bool(stored_refresh_hash) and hmac.compare_digest(
        stored_refresh_hash,
        presented_refresh_hash,
    )
    csrf_matches = bool(csrf_nonce) and hmac.compare_digest(
        expected_csrf_token(str(session_id), csrf_nonce),
        csrf_token,
    )
    if not csrf_matches and refresh_matches:
        raise CsrfValidationFailed()
    return refresh_token, csrf_token, redis_session
