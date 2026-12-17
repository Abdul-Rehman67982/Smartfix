"""Domain and persistence errors translated by the API layer."""

import uuid

from sqlalchemy.exc import IntegrityError

from app.core.config import settings


class ApiError(Exception):
    """Expected application error safe to return to an API client."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, str],
    ) -> None:
        """Store the status, code, message, and details returned by the API."""
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


class ResourceNotFound(ApiError):
    """Requested customer or worker profile does not exist."""

    def __init__(self, resource: str, resource_id: uuid.UUID) -> None:
        """Build a not-found response for the requested resource."""
        super().__init__(
            status_code=404,
            code="resource_not_found",
            message=f"{resource.capitalize()} was not found.",
            details={"resource": resource, "id": str(resource_id)},
        )


class EmailAlreadyRegistered(ApiError):
    """Email address is already associated with an account."""

    def __init__(self) -> None:
        """Build a conflict response for an email already in use."""
        super().__init__(
            status_code=409,
            code="email_already_registered",
            message="Email is already registered.",
            details={"field": "email", "reason": "already_registered"},
        )


class DatabaseConflict(ApiError):
    """Submitted data conflicts with a database constraint."""

    def __init__(self) -> None:
        """Build a safe conflict response for a database constraint error."""
        super().__init__(
            status_code=409,
            code="database_conflict",
            message="The request conflicts with existing data or a database rule.",
            details={
                "reason": (
                    "Check that the submitted values are unique and satisfy "
                    "the resource requirements."
                )
            },
        )


class AuthenticationFailed(ApiError):
    """Generic authentication failure that does not identify the failed factor."""

    def __init__(self) -> None:
        """Build a generic response that does not reveal login failure details."""
        super().__init__(
            status_code=401,
            code="invalid_credentials",
            message="Authentication failed. Check your credentials or sign in again.",
            details={},
        )


class EmailNotVerified(ApiError):
    """The account must verify its email before authentication."""

    def __init__(self) -> None:
        super().__init__(
            status_code=403,
            code="email_not_verified",
            message="Verify your email address before signing in.",
            details={},
        )


class InvalidAuthToken(ApiError):
    """A one-time authentication token is missing, expired, or consumed."""

    def __init__(self) -> None:
        super().__init__(
            status_code=400,
            code="invalid_or_expired_token",
            message="This link is invalid or has expired. Request a new one.",
            details={},
        )


class AuthEmailDeliveryFailed(ApiError):
    """An authentication email could not be accepted by the configured SMTP."""

    def __init__(self) -> None:
        super().__init__(
            status_code=503,
            code="auth_email_delivery_failed",
            message=(
                "Your account request was saved, but the email could not be sent. "
                "Try resending the verification email."
            ),
            details={},
        )


class EmailChangeRequiresVerification(ApiError):
    """Account email changes must use the dedicated verification workflow."""

    def __init__(self) -> None:
        super().__init__(
            status_code=409,
            code="email_change_requires_verification",
            message="Use the email change verification flow to update your email.",
            details={},
        )


class GoogleAuthenticationUnavailable(ApiError):
    """Google sign-in is unavailable because it is not configured."""

    def __init__(self) -> None:
        super().__init__(
            status_code=503,
            code="google_sign_in_unavailable",
            message="Google sign-in is not configured.",
            details={},
        )


class InvalidGoogleProfile(ApiError):
    """Required account profile details are missing or invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(
            status_code=422,
            code="google_profile_incomplete",
            message=message,
            details={},
        )


class AuthActionRateLimited(ApiError):
    """An authentication email action is still within its cooldown."""

    def __init__(self) -> None:
        super().__init__(
            status_code=429,
            code="auth_action_rate_limited",
            message="Please wait before requesting another authentication email.",
            details={},
        )
        self.headers = {"Retry-After": str(settings.auth_email_rate_limit_seconds)}


class LoginRateLimited(ApiError):
    """Too many login attempts within the configured rate window."""

    def __init__(self, retry_after_seconds: int) -> None:
        """Build a rate-limit response with its retry delay."""
        super().__init__(
            status_code=429,
            code="login_rate_limited",
            message="Too many login attempts. Try again later.",
            details={"retry_after_seconds": str(retry_after_seconds)},
        )
        self.headers = {"Retry-After": str(retry_after_seconds)}


class AuthenticationServiceUnavailable(ApiError):
    """Redis or another required authentication dependency is unavailable."""

    def __init__(self) -> None:
        """Build a service-unavailable response for auth dependencies."""
        super().__init__(
            status_code=503,
            code="authentication_service_unavailable",
            message="Authentication services are temporarily unavailable.",
            details={"service": "session_store"},
        )


class CsrfValidationFailed(ApiError):
    """Synchronizer token validation failed."""

    def __init__(self) -> None:
        """Build a forbidden response when CSRF validation fails."""
        super().__init__(
            status_code=403,
            code="csrf_validation_failed",
            message="A valid CSRF token is required.",
            details={"header": "X-CSRF-Token"},
        )


class AuthorizationDenied(ApiError):
    """The authenticated account does not have permission for this action."""

    def __init__(self) -> None:
        """Build a forbidden response for an account with the wrong role."""
        super().__init__(
            status_code=403,
            code="forbidden",
            message="You do not have permission to perform this action.",
            details={},
        )


class RequestConflict(ApiError):
    """A service request can no longer be changed in the requested way."""

    def __init__(
        self,
        message: str = "The service request is no longer available.",
    ) -> None:
        """Build a conflict response for an unavailable request transition."""
        super().__init__(
            status_code=409,
            code="service_request_conflict",
            message=message,
            details={},
        )


class InvalidServiceRequest(ApiError):
    """A service request form field is invalid."""

    def __init__(self, field: str, message: str) -> None:
        """Build a validation response naming the invalid request field."""
        super().__init__(
            status_code=422,
            code="invalid_service_request",
            message=message,
            details={"field": field},
        )


class InvalidUpload(ApiError):
    """An uploaded file is empty, unsupported, or invalid."""

    def __init__(self, field: str, message: str) -> None:
        """Build an upload response for unsupported or invalid file data."""
        super().__init__(
            status_code=415,
            code="invalid_upload",
            message=message,
            details={"field": field},
        )


class UploadTooLarge(ApiError):
    """An uploaded file exceeds the configured size limit."""

    def __init__(self, field: str, max_bytes: int) -> None:
        """Build an upload response that includes the allowed file size."""
        super().__init__(
            status_code=413,
            code="upload_too_large",
            message="An uploaded file exceeds the allowed size.",
            details={"field": field, "max_bytes": str(max_bytes)},
        )


class PrivateFileUnavailable(ApiError):
    """A private upload's database record exists but its file is unavailable."""

    def __init__(self) -> None:
        super().__init__(
            status_code=503,
            code="private_file_unavailable",
            message="The protected document is temporarily unavailable.",
            details={},
        )


def raise_integrity_error(error: IntegrityError) -> None:
    """Translate a known email conflict or return a safe generic conflict."""
    diagnostic = getattr(error.orig, "diag", None)
    if getattr(diagnostic, "constraint_name", None) == "ix_users_email":
        raise EmailAlreadyRegistered from error
    raise DatabaseConflict from error
