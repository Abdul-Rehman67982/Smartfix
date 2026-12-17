"""Password hashing helpers for account registration."""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt

from app.core.config import settings

_password_hasher = PasswordHasher()
_dummy_password_hash = _password_hasher.hash("smartfix-invalid-account-password")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a password hash, returning false for invalid or mismatched hashes."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_password_for_missing_user(password: str) -> None:
    """Perform an Argon2 verification for a nonexistent account."""
    verify_password(_dummy_password_hash, password)


def hash_token(token: str) -> str:
    """Return a one-way SHA-256 digest for a high-entropy opaque token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    session_id: uuid.UUID,
) -> str:
    """Create a short-lived access JWT with the required identity claims."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "sid": str(session_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
        "jti": str(uuid.uuid4()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "type": "access",
    }
    return jwt.encode(payload, settings.jwt_secret_key.get_secret_value(), algorithm="HS256")


def decode_access_token(token: str) -> dict[str, object]:
    """Validate an access JWT signature, algorithm, audience, issuer and claims."""
    payload = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=["HS256"],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
        options={
            "require": [
                "sub",
                "role",
                "sid",
                "iat",
                "exp",
                "jti",
                "iss",
                "aud",
                "type",
            ]
        },
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Unexpected token type.")
    uuid.UUID(str(payload["sub"]))
    uuid.UUID(str(payload["sid"]))
    uuid.UUID(str(payload["jti"]))
    if payload.get("role") not in {"customer", "worker", "admin"}:
        raise jwt.InvalidTokenError("Unexpected account role.")
    return payload
