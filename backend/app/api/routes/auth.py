"""Cookie-based authentication endpoints."""

import uuid
import hmac
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Request, Response
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.auth import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    expected_csrf_token,
    SESSION_KEY_PREFIX,
    get_current_active_user,
    get_redis,
    require_csrf,
    require_refresh_csrf,
)
from app.core.config import settings
from app.core.redis import RedisConnectionManager, RedisUnavailable
from app.db.session import get_db
from app.core.security import hash_token
from app.models import User
from app.schemas.auth import (
    AuthSessionResponse,
    AuthUserRead,
    CsrfTokenResponse,
    EmailChangeRequest,
    EmailAddressRequest,
    GoogleAuthRequest,
    LoginRequest,
    MessageResponse,
    PasswordResetRequest,
    VerifyEmailRequest,
)
from app.services import auth_service
from app.services.auth_email import (
    send_email_change_verification_email,
    send_new_login_email,
    send_password_reset_email,
    send_verification_email,
)
from app.services.auth_service import IssuedSession
from app.services.errors import (
    AuthenticationFailed,
    AuthenticationServiceUnavailable,
    InvalidGoogleProfile,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _set_auth_cookies(response: Response, issued: IssuedSession) -> None:
    """Set secure access and refresh cookies with different path scopes."""
    common = {
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
        "domain": settings.cookie_domain,
    }
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        issued.access_token,
        max_age=issued.expires_in,
        path="/",
        httponly=True,
        **common,
    )
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        issued.refresh_token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        path="/api/v1/auth",
        httponly=True,
        **common,
    )


def _clear_auth_cookies(response: Response) -> None:
    """Expire both authentication cookies using their original settings."""
    common = {
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
        "domain": settings.cookie_domain,
    }
    response.delete_cookie(
        ACCESS_COOKIE_NAME,
        path="/",
        httponly=True,
        **common,
    )
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path="/api/v1/auth",
        httponly=True,
        **common,
    )


def _session_response(issued: IssuedSession) -> AuthSessionResponse:
    """Build the public login response without exposing cookie tokens."""
    return AuthSessionResponse(
        csrf_token=issued.csrf_token,
        expires_in=issued.expires_in,
        user=issued.user,
    )


@router.post("/login", response_model=AuthSessionResponse)
async def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_db)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> AuthSessionResponse:
    """Authenticate the user and start a new cookie-based session."""
    client_ip = request.client.host if request.client else "unknown"
    issued = await auth_service.login(
        session,
        manager.client,
        data,
        client_ip,
    )
    _set_auth_cookies(response, issued)
    background_tasks.add_task(
        send_new_login_email,
        str(issued.user.email),
        request.client.host if request.client else "unknown",
        request.headers.get("user-agent", ""),
        datetime.now(timezone.utc).isoformat(),
    )
    return _session_response(issued)


@router.post("/google", response_model=AuthSessionResponse)
async def google_login_or_register(
    data: GoogleAuthRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_db)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> AuthSessionResponse:
    """Verify Google identity, sign in, or create a complete role profile."""
    try:
        issued = await auth_service.authenticate_google(
            session,
            manager.client,
            data,
        )
    except ValueError as exc:
        raise InvalidGoogleProfile(str(exc)) from None
    _set_auth_cookies(response, issued)
    background_tasks.add_task(
        send_new_login_email,
        str(issued.user.email),
        request.client.host if request.client else "unknown",
        request.headers.get("user-agent", ""),
        datetime.now(timezone.utc).isoformat(),
    )
    return _session_response(issued)


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(
    data: VerifyEmailRequest,
    session: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    auth_service.consume_auth_token(session, data.token, "verify_email")
    return MessageResponse(message="Email verified. You can now sign in.")


@router.post("/change-email", response_model=MessageResponse)
async def request_email_change(
    data: EmailChangeRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    user: Annotated[User, Depends(require_csrf)],
    session: Annotated[Session, Depends(get_db)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> MessageResponse:
    """Stage an email change and send confirmation to the new address."""
    email = str(data.new_email).strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    await auth_service.check_auth_email_rate_limit(
        manager.client,
        "email-change",
        f"{user.id}:{client_ip}",
    )
    eligible = auth_service.request_email_change(
        session,
        user,
        email,
        data.current_password,
        data.google_credential,
    )
    if eligible:
        token = auth_service.create_auth_token(session, user.id, "change_email")
        background_tasks.add_task(send_email_change_verification_email, email, token)
    return MessageResponse(
        message="If the address can be used, a confirmation email will be sent."
    )


@router.post("/confirm-email-change", response_model=MessageResponse)
async def confirm_email_change(
    data: VerifyEmailRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> MessageResponse:
    """Confirm a new email address and invalidate existing sessions."""
    user = auth_service.consume_auth_token(session, data.token, "change_email")
    await auth_service.revoke_all_sessions(manager.client, user.id)
    _clear_auth_cookies(response)
    return MessageResponse(message="Email address updated. Please sign in again.")


@router.post("/verify-email/resend", response_model=MessageResponse)
async def resend_verification_email(
    data: EmailAddressRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> MessageResponse:
    email = str(data.email).strip().lower()
    await auth_service.check_auth_email_rate_limit(
        manager.client,
        "verify",
        f"{email}:{request.client.host if request.client else 'unknown'}",
    )
    user = session.scalar(select(User).where(User.email == email))
    if user is not None and user.is_active and not user.is_verified:
        token = auth_service.create_auth_token(session, user.id, "verify_email")
        send_verification_email(email, token)
    return MessageResponse(
        message="If the account needs verification, an email will be sent shortly."
    )


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    data: EmailAddressRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_db)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> MessageResponse:
    email = str(data.email).strip().lower()
    await auth_service.check_auth_email_rate_limit(
        manager.client,
        "reset",
        f"{email}:{request.client.host if request.client else 'unknown'}",
    )
    user = session.scalar(select(User).where(User.email == email))
    if user is not None and user.is_active:
        token = auth_service.create_auth_token(session, user.id, "reset_password")
        background_tasks.add_task(send_password_reset_email, email, token)
    return MessageResponse(
        message="If an account exists for that email, reset instructions will be sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    data: PasswordResetRequest,
    session: Annotated[Session, Depends(get_db)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> MessageResponse:
    user_id = auth_service.reset_password_with_token(
        session,
        data.token,
        data.new_password,
    )
    await auth_service.revoke_all_sessions(manager.client, user_id)
    return MessageResponse(
        message="Password reset. Sign in with your new password."
    )


@router.post("/refresh", response_model=AuthSessionResponse)
async def refresh(
    response: Response,
    credentials: Annotated[
        tuple[str, str, dict[str, str]],
        Depends(require_refresh_csrf),
    ],
    session: Annotated[Session, Depends(get_db)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> AuthSessionResponse:
    """Rotate the refresh session and issue updated authentication cookies."""
    refresh_token, csrf_token, redis_session = credentials
    issued = await auth_service.refresh(
        session,
        manager.client,
        refresh_token,
        csrf_token,
        redis_session,
    )
    _set_auth_cookies(response, issued)
    return _session_response(issued)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    response: Response,
    credentials: Annotated[
        tuple[str, str, dict[str, str]],
        Depends(require_refresh_csrf),
    ],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> MessageResponse:
    """Revoke the current session and remove its authentication cookies."""
    refresh_token, csrf_token, redis_session = credentials
    try:
        user_id = uuid.UUID(redis_session["user_id"])
    except (KeyError, ValueError):
        raise AuthenticationFailed() from None
    await auth_service.revoke_current_session(
        manager.client,
        refresh_token,
        csrf_token,
        user_id,
        redis_session,
    )
    _clear_auth_cookies(response)
    return MessageResponse(message="Logged out.")


@router.post("/logout-all", response_model=MessageResponse)
async def logout_all(
    response: Response,
    user: Annotated[User, Depends(require_csrf)],
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
) -> MessageResponse:
    """Revoke all sessions for the signed-in user."""
    await auth_service.revoke_all_sessions(manager.client, user.id)
    _clear_auth_cookies(response)
    return MessageResponse(message="All sessions have been logged out.")


@router.get("/me", response_model=AuthUserRead)
async def me(
    user: Annotated[User, Depends(get_current_active_user)],
) -> AuthUserRead:
    """Return the safe profile details for the signed-in user."""
    return AuthUserRead.model_validate(user)


@router.get("/csrf", response_model=CsrfTokenResponse)
async def csrf_token(
    manager: Annotated[RedisConnectionManager, Depends(get_redis)],
    refresh_token: Annotated[
        str | None,
        Cookie(alias=REFRESH_COOKIE_NAME),
    ] = None,
) -> CsrfTokenResponse:
    """Return a CSRF token for a valid refresh cookie."""
    if not refresh_token:
        raise AuthenticationFailed()
    session_part, separator, secret = refresh_token.partition(".")
    if not separator or not secret:
        raise AuthenticationFailed()
    try:
        session_id = uuid.UUID(session_part)
    except ValueError:
        raise AuthenticationFailed() from None
    try:
        session_data = await manager.client.hgetall(
            f"{SESSION_KEY_PREFIX}{session_id}"
        )
    except (RedisError, RedisUnavailable):
        raise AuthenticationServiceUnavailable() from None
    if not session_data or not hmac.compare_digest(
        session_data.get("refresh_hash", ""),
        hash_token(refresh_token),
    ):
        raise AuthenticationFailed()
    nonce = session_data.get("csrf_nonce", "")
    if not nonce:
        raise AuthenticationFailed()
    return CsrfTokenResponse(
        csrf_token=expected_csrf_token(str(session_id), nonce),
    )
