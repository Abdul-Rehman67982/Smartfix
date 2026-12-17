"""Authentication request and safe response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.models.user import UserRole


class LoginRequest(BaseModel):
    """Validate the email and password supplied to the login endpoint."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AuthUserRead(BaseModel):
    """Expose safe user account details in authentication responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: UserRole
    is_active: bool
    is_verified: bool
    created_at: datetime


class AuthSessionResponse(BaseModel):
    """Return session metadata while tokens remain in secure cookies."""

    csrf_token: str
    expires_in: int
    user: AuthUserRead


class MessageResponse(BaseModel):
    """Return a short success message from an authentication endpoint."""

    message: str


class CsrfTokenResponse(BaseModel):
    """Return the CSRF token needed for protected cookie-based requests."""

    csrf_token: str


class EmailAddressRequest(BaseModel):
    email: EmailStr


class EmailChangeRequest(BaseModel):
    """Request a verified address change after reauthentication."""

    new_email: EmailStr
    current_password: str | None = Field(default=None, min_length=1, max_length=128)
    google_credential: str | None = Field(default=None, min_length=32, max_length=8192)

    @model_validator(mode="after")
    def require_one_reauthentication_factor(self) -> EmailChangeRequest:
        if bool(self.current_password) == bool(self.google_credential):
            raise ValueError(
                "Provide exactly one reauthentication credential."
            )
        return self


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)


class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)


class GoogleAuthRequest(BaseModel):
    credential: str = Field(min_length=32, max_length=8192)
    role: UserRole | None = None
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone_number: str | None = Field(default=None, min_length=1, max_length=32)
    address: str | None = Field(default=None, min_length=1)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    bio: str | None = None
    skills: list[str] = Field(default_factory=list, max_length=50)
    experience_years: int = Field(default=0, ge=0)
    service_areas: list[str] = Field(default_factory=list, max_length=100)
    is_available: bool = True

    @model_validator(mode="after")
    def reject_administrator_signup(self) -> "GoogleAuthRequest":
        if self.role == UserRole.ADMIN:
            raise ValueError("Administrator accounts cannot be created through sign-up.")
        return self
