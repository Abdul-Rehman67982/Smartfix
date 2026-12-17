"""Login, refresh rotation, revocation, and rate-limiting business logic."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies.auth import SESSION_KEY_PREFIX, expected_csrf_token
from app.core.config import settings
from app.core.redis import RedisUnavailable
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    verify_password,
    verify_password_for_missing_user,
)
from app.models import (
    AuthToken,
    CustomerProfile,
    ProfessionalVerificationStatus,
    User,
    UserRole,
    WorkerProfile,
    WorkerVerificationHistory,
)
from app.schemas.auth import AuthUserRead, GoogleAuthRequest, LoginRequest
from app.services.errors import (
    AuthActionRateLimited,
    AuthenticationFailed,
    AuthenticationServiceUnavailable,
    CsrfValidationFailed,
    EmailNotVerified,
    GoogleAuthenticationUnavailable,
    InvalidAuthToken,
    LoginRateLimited,
)

_RATE_LIMIT_SCRIPT = """
-- Count login attempts by email and IP in one atomic Redis operation.
local max_count = 0
local retry_after = tonumber(ARGV[2])
for i, key in ipairs(KEYS) do
    local count = redis.call('INCR', key)
    if count == 1 then
        redis.call('EXPIRE', key, tonumber(ARGV[2]))
    end
    local ttl = redis.call('TTL', key)
    if count > max_count then max_count = count end
    if ttl > retry_after then retry_after = ttl end
end
return {max_count, retry_after}
"""

async def check_auth_email_rate_limit(
    redis: Redis,
    action: str,
    identifier: str,
) -> None:
    """Apply a privacy-preserving per-action cooldown using hashed identifiers."""
    digest = hashlib.sha256(identifier.strip().lower().encode("utf-8")).hexdigest()
    try:
        created = await redis.set(
            f"smartfix:auth-email:{action}:{digest}",
            "1",
            ex=settings.auth_email_rate_limit_seconds,
            nx=True,
        )
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None
    if not created:
        raise AuthActionRateLimited()

_ROTATE_SESSION_SCRIPT = """
-- Replace refresh and CSRF secrets only if the stored session still matches.
local user_id = redis.call('HGET', KEYS[1], 'user_id')
if not user_id then return {0, ''} end
local current_refresh = redis.call('HGET', KEYS[1], 'refresh_hash')
if current_refresh ~= ARGV[1] then
    redis.call('DEL', KEYS[1])
    redis.call('ZREM', KEYS[2], ARGV[7])
    return {-1, ''}
end
local current_csrf = redis.call('HGET', KEYS[1], 'csrf_nonce')
if current_csrf ~= ARGV[2] then return {-2, ''} end
redis.call('HSET', KEYS[1],
    'refresh_hash', ARGV[3],
    'csrf_nonce', ARGV[4])
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[5]))
redis.call('ZADD', KEYS[2], tonumber(ARGV[6]), ARGV[7])
redis.call('EXPIRE', KEYS[2], tonumber(ARGV[5]) + 86400)
return {1, user_id}
"""

_REVOKE_SESSION_SCRIPT = """
-- Remove one session only when its refresh token and CSRF token are valid.
local user_id = redis.call('HGET', KEYS[1], 'user_id')
if not user_id then return 0 end
local current_refresh = redis.call('HGET', KEYS[1], 'refresh_hash')
if current_refresh ~= ARGV[1] then
    redis.call('DEL', KEYS[1])
    redis.call('ZREM', KEYS[2], ARGV[3])
    return -1
end
local current_csrf = redis.call('HGET', KEYS[1], 'csrf_nonce')
if current_csrf ~= ARGV[2] then return -2 end
redis.call('DEL', KEYS[1])
redis.call('ZREM', KEYS[2], ARGV[3])
return 1
"""

_REVOKE_ALL_SCRIPT = """
-- Delete every session key recorded for a user, then clear the session index.
local sessions = redis.call('ZRANGE', KEYS[1], 0, -1)
for _, session_id in ipairs(sessions) do
    redis.call('DEL', ARGV[1] .. session_id)
end
redis.call('DEL', KEYS[1])
return #sessions
"""


def _new_csrf_token(session_id: uuid.UUID) -> tuple[str, str]:
    """Create a signed CSRF token and return its secret nonce for storage."""
    nonce = secrets.token_urlsafe(32)
    key = settings.csrf_secret_key.get_secret_value().encode("utf-8")
    message = f"{session_id}:{nonce}".encode("utf-8")
    token = hmac.new(key, message, hashlib.sha256).hexdigest()
    return token, nonce


@dataclass(frozen=True)
class IssuedSession:
    """Hold the tokens and safe user details created for a login session."""

    access_token: str
    refresh_token: str
    csrf_token: str
    expires_in: int
    user: AuthUserRead


def _session_ttl() -> int:
    """Convert the configured refresh lifetime from days to seconds."""
    return settings.refresh_token_days * 24 * 60 * 60


def _new_refresh_token(session_id: uuid.UUID) -> tuple[str, str]:
    """Create a refresh token and its one-way hash for Redis storage."""
    secret = secrets.token_urlsafe(48)
    token = f"{session_id}.{secret}"
    return token, hash_token(token)


def _session_key(session_id: str) -> str:
    """Build the Redis key used to store one session."""
    return f"{SESSION_KEY_PREFIX}{session_id}"


def _user_sessions_key(user_id: uuid.UUID) -> str:
    """Build the Redis sorted-set key that indexes a user's sessions."""
    return f"smartfix:user-sessions:{user_id}"


def _hash_rate_key(value: str) -> str:
    """Hash a login identifier before using it in a Redis key."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _create_tokens(
    user: User,
    session_id: uuid.UUID,
) -> tuple[IssuedSession, str, str]:
    """Create access, refresh, and CSRF tokens for a user session."""
    refresh_token, refresh_hash = _new_refresh_token(session_id)
    csrf_token, csrf_nonce = _new_csrf_token(session_id)
    return IssuedSession(
        access_token=create_access_token(
            user_id=user.id,
            role=user.role.value,
            session_id=session_id,
        ),
        refresh_token=refresh_token,
        csrf_token=csrf_token,
        expires_in=settings.access_token_minutes * 60,
        user=AuthUserRead.model_validate(user),
    ), refresh_hash, csrf_nonce


async def _check_login_rate_limit(redis: Redis, email: str, client_ip: str) -> None:
    """Enforce login limits for both the normalized email and client IP."""
    email_key = _hash_rate_key(email)
    ip_key = _hash_rate_key(client_ip or "unknown")
    try:
        count, retry_after = await redis.eval(
            _RATE_LIMIT_SCRIPT,
            2,
            f"smartfix:login:email:{email_key}",
            f"smartfix:login:ip:{ip_key}",
            settings.login_rate_limit,
            settings.login_rate_window_seconds,
        )
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None
    if int(count) > settings.login_rate_limit:
        raise LoginRateLimited(max(1, int(retry_after)))


async def login(
    session: Session,
    redis: Redis,
    data: LoginRequest,
    client_ip: str,
) -> IssuedSession:
    """Verify credentials, enforce rate limits, and save a new session."""
    email = str(data.email).strip().lower()
    await _check_login_rate_limit(redis, email, client_ip)
    try:
        user = session.scalar(select(User).where(User.email == email))
    except SQLAlchemyError:
        raise AuthenticationServiceUnavailable() from None

    if user is None:
        verify_password_for_missing_user(data.password)
        raise AuthenticationFailed()
    if not verify_password(user.password_hash or "", data.password) or not user.is_active:
        raise AuthenticationFailed()
    if not user.is_verified:
        raise EmailNotVerified()

    return await create_session(user, redis)


async def create_session(user: User, redis: Redis) -> IssuedSession:
    """Create and persist a new cookie session for an already verified user."""

    session_id = uuid.uuid4()
    (tokens, refresh_hash, csrf_nonce) = _create_tokens(user, session_id)
    session_key = _session_key(str(session_id))
    user_sessions_key = _user_sessions_key(user.id)
    expires_at = int(time.time()) + _session_ttl()
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.zremrangebyscore(user_sessions_key, "-inf", int(time.time()))
            pipe.hset(
                session_key,
                mapping={
                    "user_id": str(user.id),
                    "refresh_hash": refresh_hash,
                    "csrf_nonce": csrf_nonce,
                },
            )
            pipe.expire(session_key, _session_ttl())
            pipe.zadd(user_sessions_key, {str(session_id): expires_at})
            pipe.expire(user_sessions_key, _session_ttl() + 86400)
            await pipe.execute()
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None
    return tokens


def create_auth_token(
    session: Session,
    user_id: uuid.UUID,
    purpose: str,
) -> str:
    """Store only a hash of a random one-time auth token."""
    lifetime = (
        settings.auth_verification_token_minutes
        if purpose in {"verify_email", "change_email"}
        else settings.auth_password_reset_token_minutes
    )
    raw_token = secrets.token_urlsafe(40)
    now = datetime.now(timezone.utc)
    try:
        session.query(AuthToken).filter(
            AuthToken.user_id == user_id,
            AuthToken.purpose == purpose,
            AuthToken.consumed_at.is_(None),
        ).update({AuthToken.consumed_at: now}, synchronize_session=False)
        session.add(
            AuthToken(
                user_id=user_id,
                token_hash=hash_token(raw_token),
                purpose=purpose,
                expires_at=now + timedelta(minutes=lifetime),
            )
        )
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise AuthenticationServiceUnavailable() from None
    return raw_token


def consume_auth_token(
    session: Session,
    raw_token: str,
    purpose: str,
) -> User:
    """Consume an unexpired single-use token in the same transaction as its action."""
    now = datetime.now(timezone.utc)
    try:
        with session.begin():
            token = session.scalar(
                select(AuthToken)
                .where(
                    AuthToken.token_hash == hash_token(raw_token),
                    AuthToken.purpose == purpose,
                    AuthToken.consumed_at.is_(None),
                )
                .with_for_update()
            )
            if token is None:
                raise InvalidAuthToken()
            expires_at = token.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at <= now:
                raise InvalidAuthToken()
            user = session.get(User, token.user_id)
            if user is None or not user.is_active:
                raise InvalidAuthToken()
            token.consumed_at = now
            if purpose == "verify_email":
                user.is_verified = True
            elif purpose == "change_email":
                if not user.pending_email:
                    raise InvalidAuthToken()
                conflicting_user = session.scalar(
                    select(User.id).where(
                        User.email == user.pending_email,
                        User.id != user.id,
                    )
                )
                if conflicting_user is not None:
                    raise InvalidAuthToken()
                user.email = user.pending_email
                user.pending_email = None
                user.is_verified = True
            elif purpose == "reset_password":
                raise RuntimeError("Password reset must use reset_password_token.")
            session.flush()
    except IntegrityError:
        if purpose == "change_email":
            raise InvalidAuthToken() from None
        raise
    return user


def request_email_change(
    session: Session,
    user: User,
    new_email: str,
    current_password: str | None,
    google_credential: str | None,
) -> bool:
    """Reauthenticate the account and stage a new address for verification."""
    email = new_email.strip().lower()
    if user.password_hash is not None:
        if (
            current_password is None
            or google_credential is not None
            or not verify_password(user.password_hash, current_password)
        ):
            raise AuthenticationFailed()
    else:
        if current_password is not None or google_credential is None:
            raise AuthenticationFailed()
        identity = verify_google_credential(google_credential)
        if identity["sub"] != user.google_sub:
            raise AuthenticationFailed()

    with session.begin():
        existing = session.scalar(
            select(User).where(
                ((User.email == email) | (User.pending_email == email))
                & (User.id != user.id)
            )
        )
        if existing is not None or email == user.email:
            return False
        user.pending_email = email
        session.flush()
    return True


def reset_password_with_token(
    session: Session,
    raw_token: str,
    new_password: str,
) -> uuid.UUID:
    """Consume a password-reset token and replace the password atomically."""
    now = datetime.now(timezone.utc)
    with session.begin():
        token = session.scalar(
            select(AuthToken)
            .where(
                AuthToken.token_hash == hash_token(raw_token),
                AuthToken.purpose == "reset_password",
                AuthToken.consumed_at.is_(None),
            )
            .with_for_update()
        )
        if token is None:
            raise InvalidAuthToken()
        expires_at = token.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        user = session.get(User, token.user_id)
        if expires_at <= now or user is None or not user.is_active:
            raise InvalidAuthToken()
        user.password_hash = hash_password(new_password)
        token.consumed_at = now
        user_id = user.id
        session.flush()
    return user_id


def verify_google_credential(credential: str) -> dict[str, str]:
    """Verify a Google ID token signature, audience, issuer, and email status."""
    allowed_audiences = settings.google_allowed_client_ids or (
        [settings.google_client_id] if settings.google_client_id else []
    )
    if not allowed_audiences:
        raise GoogleAuthenticationUnavailable()
    try:
        from google.auth import exceptions as google_auth_exceptions
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token

        payload = id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            audience=allowed_audiences,
        )
    except GoogleAuthenticationUnavailable:
        raise
    except google_auth_exceptions.TransportError:
        raise GoogleAuthenticationUnavailable() from None
    except (ValueError, google_auth_exceptions.GoogleAuthError):
        raise AuthenticationFailed() from None
    if (
        payload.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}
        or payload.get("email_verified") is not True
        or not payload.get("sub")
        or not payload.get("email")
    ):
        raise AuthenticationFailed()
    return {
        "sub": str(payload["sub"]),
        "email": str(payload["email"]).strip().lower(),
        "name": str(payload.get("name") or "").strip(),
    }


async def authenticate_google(
    session: Session,
    redis: Redis,
    data: GoogleAuthRequest,
) -> IssuedSession:
    """Sign in or create a Google account after verified identity and full profile data."""
    identity = verify_google_credential(data.credential)
    try:
        with session.begin():
            user = session.scalar(
                select(User).where(
                    (User.google_sub == identity["sub"])
                    | (User.email == identity["email"])
                )
            )
            created_worker_profile = False
            if user is not None:
                if user.google_sub not in {None, identity["sub"]} or not user.is_active:
                    raise AuthenticationFailed()
                if data.role is not None and user.role != data.role:
                    raise AuthenticationFailed()
                user.google_sub = identity["sub"]
                user.is_verified = True
            else:
                if data.role is None or not data.full_name or not data.phone_number:
                    raise ValueError(
                        "Google sign-up requires a role, full name, and phone number."
                    )
                if data.role == UserRole.CUSTOMER and (
                    not data.address or not data.city
                ):
                    raise ValueError(
                        "Customer Google sign-up requires an address and city."
                    )
                user = User(
                    email=identity["email"],
                    password_hash=None,
                    google_sub=identity["sub"],
                    role=data.role,
                    is_verified=True,
                )
                if data.role == UserRole.CUSTOMER:
                    user.customer_profile = CustomerProfile(
                        full_name=data.full_name.strip(),
                        phone_number=data.phone_number.strip(),
                        address=(data.address or "").strip(),
                        city=(data.city or "").strip(),
                    )
                else:
                    user.worker_profile = WorkerProfile(
                        full_name=data.full_name.strip(),
                        phone_number=data.phone_number.strip(),
                        bio=data.bio.strip() if data.bio else None,
                        skills=[item.strip() for item in data.skills],
                        experience_years=data.experience_years,
                        service_areas=[item.strip() for item in data.service_areas],
                        is_available=data.is_available,
                    )
                    created_worker_profile = True
                session.add(user)
            session.flush()
            if created_worker_profile:
                profile = user.worker_profile
                if profile is None:
                    raise RuntimeError("Worker profile was not created.")
                session.add(
                    WorkerVerificationHistory(
                        worker_id=profile.id,
                        previous_status=None,
                        new_status=ProfessionalVerificationStatus.NOT_SUBMITTED.value,
                        changed_by_user_id=user.id,
                    )
                )
    except ValueError:
        session.rollback()
        raise
    except AuthenticationFailed:
        session.rollback()
        raise
    except SQLAlchemyError:
        session.rollback()
        raise AuthenticationFailed() from None
    return await create_session(user, redis)


def _parse_refresh_token(refresh_token: str) -> uuid.UUID:
    """Read the session ID from a refresh token or reject its format."""
    session_part, separator, secret = refresh_token.partition(".")
    if not separator or not secret:
        raise AuthenticationFailed()
    try:
        session_id = uuid.UUID(session_part)
    except ValueError:
        raise AuthenticationFailed() from None
    return session_id


async def refresh(
    session: Session,
    redis: Redis,
    refresh_token: str,
    csrf_token: str,
    redis_session: dict[str, str],
) -> IssuedSession:
    """Validate and rotate a refresh session so its old token cannot be reused."""
    session_id = _parse_refresh_token(refresh_token)
    try:
        user_id = uuid.UUID(redis_session["user_id"])
    except (KeyError, ValueError):
        raise AuthenticationFailed() from None

    try:
        user = session.scalar(select(User).where(User.id == user_id))
    except SQLAlchemyError:
        raise AuthenticationServiceUnavailable() from None
    if user is None or not user.is_active:
        await revoke_session(redis, session_id)
        raise AuthenticationFailed()

    (tokens, new_refresh_hash, new_csrf_nonce) = _create_tokens(user, session_id)
    csrf_nonce = redis_session.get("csrf_nonce", "")
    current_refresh_hash = redis_session.get("refresh_hash", "")
    csrf_matches = bool(csrf_nonce) and hmac.compare_digest(
        expected_csrf_token(str(session_id), csrf_nonce),
        csrf_token,
    )
    refresh_matches = bool(current_refresh_hash) and hmac.compare_digest(
        current_refresh_hash,
        hash_token(refresh_token),
    )
    if refresh_matches and not csrf_matches:
        raise CsrfValidationFailed()
    try:
        result = await redis.eval(
            _ROTATE_SESSION_SCRIPT,
            2,
            _session_key(str(session_id)),
            _user_sessions_key(user_id),
            hash_token(refresh_token),
            csrf_nonce,
            new_refresh_hash,
            new_csrf_nonce,
            _session_ttl(),
            int(time.time()) + _session_ttl(),
            str(session_id),
        )
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None
    status_code = int(result[0])
    if status_code == -2:
        raise CsrfValidationFailed()
    if status_code != 1 or result[1] != str(user_id):
        raise AuthenticationFailed()
    return tokens


async def revoke_current_session(
    redis: Redis,
    refresh_token: str,
    csrf_token: str,
    user_id: uuid.UUID,
    redis_session: dict[str, str],
) -> None:
    """Validate CSRF protection and revoke the current refresh session."""
    session_id = _parse_refresh_token(refresh_token)
    csrf_nonce = redis_session.get("csrf_nonce", "")
    refresh_matches = hmac.compare_digest(
        redis_session.get("refresh_hash", ""),
        hash_token(refresh_token),
    )
    csrf_matches = bool(csrf_nonce) and hmac.compare_digest(
        expected_csrf_token(str(session_id), csrf_nonce),
        csrf_token,
    )
    if refresh_matches and not csrf_matches:
        raise CsrfValidationFailed()
    try:
        result = await redis.eval(
            _REVOKE_SESSION_SCRIPT,
            2,
            _session_key(str(session_id)),
            _user_sessions_key(user_id),
            hash_token(refresh_token),
            csrf_nonce,
            str(session_id),
        )
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None
    if int(result) == -2:
        raise CsrfValidationFailed()
    if int(result) == -1:
        raise AuthenticationFailed()


async def revoke_session(redis: Redis, session_id: uuid.UUID) -> None:
    """Remove one session and its entry from the user's session index."""
    try:
        session_data = await redis.hgetall(_session_key(str(session_id)))
        user_id_value = session_data.get("user_id")
        if not user_id_value:
            return
        user_id = uuid.UUID(user_id_value)
        async with redis.pipeline(transaction=True) as pipe:
            pipe.delete(_session_key(str(session_id)))
            pipe.zrem(_user_sessions_key(user_id), str(session_id))
            await pipe.execute()
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None


async def revoke_all_sessions(redis: Redis, user_id: uuid.UUID) -> int:
    """Revoke every session for a user and return the number removed."""
    try:
        return int(
            await redis.eval(
                _REVOKE_ALL_SCRIPT,
                1,
                _user_sessions_key(user_id),
                SESSION_KEY_PREFIX,
            )
        )
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None
