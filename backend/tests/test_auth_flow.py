from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies.auth import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME
from app.core.config import settings
from app.core.security import hash_token, verify_password
from app.models import User


LOGIN_URL = "/api/v1/auth/login"
REFRESH_URL = "/api/v1/auth/refresh"
ME_URL = "/api/v1/auth/me"


def _login(client: TestClient, email: str) -> Any:
    """Log in with the shared test password and return the API response."""
    return client.post(
        LOGIN_URL,
        json={"email": email, "password": "test-password-123"},
    )


def _csrf(client: TestClient) -> str:
    """Fetch and return a CSRF token for the current refresh cookie."""
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    return response.json()["csrf_token"]


def _credentials(
    session_factory: sessionmaker[Session],
    email: str,
) -> tuple[uuid.UUID, str]:
    """Read a user's ID and password hash from the test database."""
    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None
        return user.id, user.password_hash


def test_login_hashing_cookie_safety_and_generic_failures(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    """Check password storage, cookie flags, and generic login failures."""
    client, redis, session_factory = api_client
    email = "login-test@example.com"
    create_customer(email)

    user_id, stored_hash = _credentials(session_factory, email)
    assert stored_hash != "test-password-123"
    assert verify_password(stored_hash, "test-password-123")

    response = _login(client, email)
    assert response.status_code == 200
    body = response.json()
    assert not {"access_token", "refresh_token", "password_hash"} & body.keys()
    assert body["user"]["id"] == str(user_id)
    access_cookie = next(
        value for value in response.headers.get_list("set-cookie")
        if value.startswith(f"{ACCESS_COOKIE_NAME}=")
    )
    refresh_cookie = next(
        value for value in response.headers.get_list("set-cookie")
        if value.startswith(f"{REFRESH_COOKIE_NAME}=")
    )
    assert "httponly" in access_cookie.lower()
    assert "httponly" in refresh_cookie.lower()
    assert "secure" not in access_cookie.lower()
    assert "path=/api/v1/auth" in refresh_cookie.lower()

    refresh_token = client.cookies.get(REFRESH_COOKIE_NAME)
    session_id = refresh_token.split(".", 1)[0]
    redis_session = redis.hashes[f"smartfix:session:{session_id}"]
    assert redis_session["refresh_hash"] == hash_token(refresh_token)
    assert refresh_token not in repr(redis_session)

    wrong_password = client.post(
        LOGIN_URL,
        json={"email": email, "password": "wrong-password"},
    )
    missing_account = client.post(
        LOGIN_URL,
        json={"email": "not-found@example.com", "password": "wrong-password"},
    )
    assert wrong_password.status_code == missing_account.status_code == 401
    assert wrong_password.json()["error"]["message"] == missing_account.json()["error"]["message"]


def test_refresh_rotates_tokens_and_reuse_revokes_session(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    """Check token rotation, CSRF validation, and refresh-token reuse defense."""
    client, redis, _ = api_client
    email = "rotation-test@example.com"
    create_customer(email)
    login_response = _login(client, email)
    assert login_response.status_code == 200
    old_refresh = client.cookies.get(REFRESH_COOKIE_NAME)
    old_csrf = login_response.json()["csrf_token"]
    session_id = old_refresh.split(".", 1)[0]

    invalid_csrf = client.post(
        REFRESH_URL,
        headers={"X-CSRF-Token": "invalid"},
    )
    assert invalid_csrf.status_code == 403
    assert f"smartfix:session:{session_id}" in redis.hashes

    rotated = client.post(
        REFRESH_URL,
        headers={"X-CSRF-Token": old_csrf},
    )
    assert rotated.status_code == 200
    new_refresh = client.cookies.get(REFRESH_COOKIE_NAME)
    assert new_refresh != old_refresh
    assert "refresh_token" not in rotated.json()
    assert old_refresh not in repr(redis.hashes[f"smartfix:session:{session_id}"])

    client.cookies.delete(REFRESH_COOKIE_NAME)
    client.cookies.set(
        REFRESH_COOKIE_NAME,
        old_refresh,
        path="/api/v1/auth",
    )
    reused = client.post(
        REFRESH_URL,
        headers={"X-CSRF-Token": old_csrf},
    )
    assert reused.status_code == 401
    assert f"smartfix:session:{session_id}" not in redis.hashes
    assert client.get(ME_URL).status_code == 401


def test_logout_logout_all_and_csrf_bootstrap(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    """Check current-session logout, all-session logout, and CSRF bootstrap."""
    client, redis, session_factory = api_client
    email = "logout-test@example.com"
    create_customer(email)

    first_login = _login(client, email)
    assert first_login.status_code == 200
    first_access = client.cookies.get(ACCESS_COOKIE_NAME)
    first_refresh = client.cookies.get(REFRESH_COOKIE_NAME)
    first_session_id = first_refresh.split(".", 1)[0]

    second_login = _login(client, email)
    assert second_login.status_code == 200
    second_refresh = client.cookies.get(REFRESH_COOKIE_NAME)
    second_session_id = second_refresh.split(".", 1)[0]
    csrf_token = _csrf(client)

    bad_logout = client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": "invalid"},
    )
    assert bad_logout.status_code == 403
    logout_response = client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert logout_response.status_code == 200
    assert logout_response.json()["message"] == "Logged out."
    assert client.get(ME_URL).status_code == 401

    third_login = _login(client, email)
    assert third_login.status_code == 200
    third_refresh = client.cookies.get(REFRESH_COOKIE_NAME)
    third_session_id = third_refresh.split(".", 1)[0]
    fourth_login = _login(client, email)
    assert fourth_login.status_code == 200
    fourth_refresh = client.cookies.get(REFRESH_COOKIE_NAME)
    fourth_session_id = fourth_refresh.split(".", 1)[0]
    csrf_token = _csrf(client)
    logout_all = client.post(
        "/api/v1/auth/logout-all",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert logout_all.status_code == 200

    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None
        assert redis.sorted_sets.get(f"smartfix:user-sessions:{user.id}", {}) == {}
    for session_id in (
        first_session_id,
        second_session_id,
        third_session_id,
        fourth_session_id,
    ):
        if session_id:
            assert f"smartfix:session:{session_id}" not in redis.hashes

    client.cookies.delete(ACCESS_COOKIE_NAME)
    client.cookies.set(
        ACCESS_COOKIE_NAME,
        first_access,
        path="/",
    )
    assert client.get(ME_URL).status_code == 401
    client.cookies.clear()
    assert client.get(ME_URL).status_code == 401


def test_expired_invalid_and_inactive_authentication(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    """Reject expired tokens, malformed refresh tokens, and inactive users."""
    client, _, session_factory = api_client
    email = "invalid-auth-test@example.com"
    create_customer(email)
    user_id, _ = _credentials(session_factory, email)

    with session_factory.begin() as session:
        user = session.get(User, user_id)
        assert user is not None
        user.is_active = False
    inactive_login = _login(client, email)
    assert inactive_login.status_code == 401
    with session_factory.begin() as session:
        user = session.get(User, user_id)
        assert user is not None
        user.is_active = True

    valid_login = _login(client, email)
    assert valid_login.status_code == 200
    with session_factory.begin() as session:
        user = session.get(User, user_id)
        assert user is not None
        user.is_active = False
    assert client.get(ME_URL).status_code == 401
    with session_factory.begin() as session:
        user = session.get(User, user_id)
        assert user is not None
        user.is_active = True
    client.cookies.delete(ACCESS_COOKIE_NAME)
    assert client.get(ME_URL).status_code == 401

    expired_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    expired_token = jwt.encode(
        {
            "sub": str(user_id),
            "role": "customer",
            "sid": str(uuid.uuid4()),
            "iat": expired_at - timedelta(minutes=5),
            "exp": expired_at,
            "jti": str(uuid.uuid4()),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "type": "access",
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
    )
    client.cookies.delete(ACCESS_COOKIE_NAME)
    client.cookies.set(
        ACCESS_COOKIE_NAME,
        expired_token,
        path="/",
    )
    assert client.get(ME_URL).status_code == 401

    client.cookies.delete(REFRESH_COOKIE_NAME)
    client.cookies.set(
        REFRESH_COOKIE_NAME,
        "invalid-refresh-token",
        path="/api/v1/auth",
    )
    assert client.post(
        REFRESH_URL,
        headers={"X-CSRF-Token": "invalid"},
    ).status_code == 401


def test_secure_cookie_configuration_and_rate_limiting(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    """Check secure cookie flags and login attempt throttling."""
    client, _, _ = api_client
    email = "secure-cookie-test@example.com"
    create_customer(email)
    settings.cookie_secure = True
    try:
        response = _login(client, email)
        assert response.status_code == 200
        cookies = response.headers.get_list("set-cookie")
        assert all("secure" in cookie.lower() for cookie in cookies)
        assert all("httponly" in cookie.lower() for cookie in cookies)
    finally:
        settings.cookie_secure = False

    settings.login_rate_limit = 2
    with TestClient(
        client.app,
        client=("198.51.100.11", 50001),
    ) as throttled:
        for _ in range(2):
            response = throttled.post(
                LOGIN_URL,
                json={
                    "email": "rate-limit-test@example.com",
                    "password": "wrong-password",
                },
            )
            assert response.status_code == 401
        limited = throttled.post(
            LOGIN_URL,
            json={
                "email": "rate-limit-test@example.com",
                "password": "wrong-password",
            },
        )
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers
    settings.login_rate_limit = 100


def test_redis_unavailable_fails_closed(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    """Return a service error rather than authenticating when Redis is down."""
    client, redis, _ = api_client
    email = "redis-unavailable-test@example.com"
    create_customer(email)
    assert _login(client, email).status_code == 200
    redis.fail = True
    try:
        unavailable = client.get(ME_URL)
        assert unavailable.status_code == 503
        assert unavailable.json()["error"]["code"] == "authentication_service_unavailable"
    finally:
        redis.fail = False
