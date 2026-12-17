from __future__ import annotations

from typing import Any

from google.auth import exceptions as google_auth_exceptions
from google.oauth2 import id_token
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models import AuthToken, User, UserRole
from app.services.errors import AuthenticationFailed, GoogleAuthenticationUnavailable


def test_registration_requires_email_verification_before_login(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    monkeypatch: Any,
) -> None:
    client, _, session_factory = api_client
    sent: dict[str, str] = {}
    monkeypatch.setattr(
        "app.api.routes.customers.send_verification_email",
        lambda email, token: sent.update(email=email, token=token),
    )
    email = "verify-flow@example.com"
    response = client.post(
        "/api/v1/customers/register",
        json={
            "email": email,
            "password": "test-password-123",
            "full_name": "Test Customer",
            "phone_number": "555-0100",
            "address": "100 Test Street",
            "city": "Test City",
        },
    )

    assert response.status_code == 201
    assert sent["email"] == email
    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == email))
        token = session.scalar(select(AuthToken))
        assert user is not None and not user.is_verified
        assert token is not None
        assert token.token_hash != sent["token"]

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    )
    assert login.status_code == 403
    assert login.json()["error"]["code"] == "email_not_verified"

    verified = client.post(
        "/api/v1/auth/verify-email",
        json={"token": sent["token"]},
    )
    assert verified.status_code == 200
    assert client.post(
        "/api/v1/auth/verify-email",
        json={"token": sent["token"]},
    ).status_code == 400
    assert client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    ).status_code == 200


def test_password_reset_is_private_single_use_and_revokes_sessions(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    monkeypatch: Any,
) -> None:
    client, redis, session_factory = api_client
    sent: dict[str, str] = {}
    monkeypatch.setattr(
        "app.api.routes.auth.send_password_reset_email",
        lambda email, token: sent.update(email=email, token=token),
    )
    email = "reset-flow@example.com"
    create_customer(email)
    assert client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    ).status_code == 200
    refresh_token = client.cookies.get("smartfix_refresh")
    session_id = refresh_token.split(".", 1)[0]

    existing = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": email},
    )
    unknown = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "unknown-reset@example.com"},
    )
    assert existing.status_code == unknown.status_code == 200
    assert existing.json() == unknown.json()
    assert sent["email"] == email
    with session_factory() as session:
        token = session.scalar(select(AuthToken))
        assert token is not None and token.token_hash != sent["token"]

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": sent["token"], "new_password": "new-strong-password"},
    )
    assert reset.status_code == 200
    assert f"smartfix:session:{session_id}" not in redis.hashes
    assert client.post(
        "/api/v1/auth/reset-password",
        json={"token": sent["token"], "new_password": "another-strong-password"},
    ).status_code == 400
    assert client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "new-strong-password"},
    ).status_code == 200


def test_auth_email_resend_rate_limit_returns_retry_after(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
) -> None:
    client, _, _ = api_client
    email = "rate-limit-email@example.com"
    create_customer(email)
    first = client.post(
        "/api/v1/auth/verify-email/resend",
        json={"email": email},
    )
    second = client.post(
        "/api/v1/auth/verify-email/resend",
        json={"email": email},
    )

    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) == settings.auth_email_rate_limit_seconds


def test_resending_verification_invalidates_the_previous_link(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    monkeypatch: Any,
) -> None:
    client, _, session_factory = api_client
    sent_tokens: list[str] = []
    monkeypatch.setattr(
        "app.api.routes.customers.send_verification_email",
        lambda _email, token: sent_tokens.append(token),
    )
    monkeypatch.setattr(
        "app.api.routes.auth.send_verification_email",
        lambda _email, token: sent_tokens.append(token),
    )
    email = "resend-rotates-token@example.com"
    registration = client.post(
        "/api/v1/customers/register",
        json={
            "email": email,
            "password": "test-password-123",
            "full_name": "Test Customer",
            "phone_number": "555-0100",
            "address": "100 Test Street",
            "city": "Test City",
        },
    )
    assert registration.status_code == 201
    assert len(sent_tokens) == 1

    resend = client.post(
        "/api/v1/auth/verify-email/resend",
        json={"email": email},
    )
    assert resend.status_code == 200
    assert len(sent_tokens) == 2
    assert sent_tokens[0] != sent_tokens[1]

    old_link = client.post(
        "/api/v1/auth/verify-email",
        json={"token": sent_tokens[0]},
    )
    new_link = client.post(
        "/api/v1/auth/verify-email",
        json={"token": sent_tokens[1]},
    )
    assert old_link.status_code == 400
    assert new_link.status_code == 200

    with session_factory() as session:
        tokens = session.scalars(
            select(AuthToken).order_by(AuthToken.created_at)
        ).all()
        user_tokens = [token for token in tokens if token.user.email == email]
        assert len(user_tokens) == 2
        assert all(token.consumed_at is not None for token in user_tokens)


def test_google_signup_creates_verified_profile_and_login_alert(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    monkeypatch: Any,
) -> None:
    client, _, session_factory = api_client
    alerts: list[tuple[str, str, str, str]] = []
    monkeypatch.setattr(
        "app.services.auth_service.verify_google_credential",
        lambda _credential: {
            "sub": "google-subject-123",
            "email": "google-flow@example.com",
            "name": "Google Customer",
        },
    )
    monkeypatch.setattr(
        "app.api.routes.auth.send_new_login_email",
        lambda *args: alerts.append(args),
    )
    response = client.post(
        "/api/v1/auth/google",
        json={
            "credential": "x" * 40,
            "role": "customer",
            "full_name": "Google Customer",
            "phone_number": "555-0102",
            "address": "200 Test Street",
            "city": "Test City",
        },
        headers={"user-agent": "Auth lifecycle test"},
    )

    assert response.status_code == 200
    assert response.json()["user"]["is_verified"] is True
    assert len(alerts) == 1
    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == "google-flow@example.com"))
        assert user is not None
        assert user.role == UserRole.CUSTOMER
        assert user.google_sub == "google-subject-123"
        assert user.password_hash is None


def test_google_identity_validation_checks_audience_and_provider_errors(
    monkeypatch: Any,
) -> None:
    monkeypatch.setattr(settings, "google_allowed_client_ids", ["web-client-id"])
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(
        id_token,
        "verify_oauth2_token",
        lambda _credential, _request, audience: {
            "iss": "https://accounts.google.com",
            "email_verified": True,
            "sub": "google-subject-123",
            "email": "valid@example.com",
        }
        if audience == ["web-client-id"]
        else pytest.fail("Configured client IDs were not passed to verification."),
    )
    from app.services.auth_service import verify_google_credential

    identity = verify_google_credential("valid-credential")
    assert identity == {
        "sub": "google-subject-123",
        "email": "valid@example.com",
        "name": "",
    }

    monkeypatch.setattr(
        id_token,
        "verify_oauth2_token",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            google_auth_exceptions.TransportError("provider unavailable")
        ),
    )
    with pytest.raises(GoogleAuthenticationUnavailable):
        verify_google_credential("valid-credential")

    monkeypatch.setattr(
        id_token,
        "verify_oauth2_token",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            ValueError("invalid credential")
        ),
    )
    with pytest.raises(AuthenticationFailed):
        verify_google_credential("invalid-credential")


def test_password_login_queues_new_session_email_alert(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    monkeypatch: Any,
) -> None:
    client, _, _ = api_client
    alerts: list[tuple[str, str, str, str]] = []
    monkeypatch.setattr(
        "app.api.routes.auth.send_new_login_email",
        lambda *args: alerts.append(args),
    )
    email = "login-alert@example.com"
    create_customer(email)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
        headers={"user-agent": "Auth lifecycle test"},
    )

    assert response.status_code == 200
    assert len(alerts) == 1
    assert alerts[0][0] == email
    assert alerts[0][1] == "198.51.100.10"
    assert alerts[0][2] == "Auth lifecycle test"


def test_email_change_requires_reauthentication_and_confirmation(
    api_client: tuple[TestClient, Any, sessionmaker[Session]],
    create_customer: Any,
    monkeypatch: Any,
) -> None:
    client, redis, session_factory = api_client
    sent: dict[str, str] = {}
    monkeypatch.setattr(
        "app.api.routes.auth.send_email_change_verification_email",
        lambda email, token: sent.update(email=email, token=token),
    )
    existing_email = "email-change-old@example.com"
    new_email = "email-change-new@example.com"
    profile = create_customer(existing_email)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": existing_email, "password": "test-password-123"},
    )
    assert login.status_code == 200
    csrf_token = login.json()["csrf_token"]
    refresh_token = client.cookies.get("smartfix_refresh")
    session_id = refresh_token.split(".", 1)[0]

    direct_update = client.patch(
        f"/api/v1/customers/{profile['id']}",
        json={"email": new_email},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert direct_update.status_code == 409
    assert direct_update.json()["error"]["code"] == "email_change_requires_verification"

    change = client.post(
        "/api/v1/auth/change-email",
        json={
            "new_email": new_email,
            "current_password": "test-password-123",
        },
        headers={"X-CSRF-Token": csrf_token},
    )
    assert change.status_code == 200
    assert sent["email"] == new_email
    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == existing_email))
        assert user is not None
        assert user.pending_email == new_email
    assert client.post(
        "/api/v1/auth/login",
        json={"email": new_email, "password": "test-password-123"},
    ).status_code == 401

    confirmed = client.post(
        "/api/v1/auth/confirm-email-change",
        json={"token": sent["token"]},
    )
    assert confirmed.status_code == 200
    assert f"smartfix:session:{session_id}" not in redis.hashes
    assert client.post(
        "/api/v1/auth/confirm-email-change",
        json={"token": sent["token"]},
    ).status_code == 400
    assert client.post(
        "/api/v1/auth/login",
        json={"email": existing_email, "password": "test-password-123"},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login",
        json={"email": new_email, "password": "test-password-123"},
    ).status_code == 200

