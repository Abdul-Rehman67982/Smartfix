"""Environment-backed settings for the FastAPI backend."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Load application settings and validate security-critical values."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str = Field(
        description=(
            "SQLAlchemy PostgreSQL URL, for example "
            "postgresql+psycopg://user:password@localhost:5433/smartfix"
        )
    )
    redis_url: SecretStr
    jwt_secret_key: SecretStr
    csrf_secret_key: SecretStr
    app_env: Literal["development", "test", "production"]
    access_token_minutes: int = Field(ge=10, le=15)
    refresh_token_days: int = Field(ge=1, le=30)
    cookie_secure: bool
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_domain: str | None = None
    frontend_origins: list[str]
    login_rate_limit: int = Field(default=5, ge=1, le=100)
    login_rate_window_seconds: int = Field(default=900, ge=1, le=86400)
    redis_connect_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    request_upload_dir: Path = PROJECT_ROOT / "uploads" / "requests"
    verification_upload_dir: Path = PROJECT_ROOT / "uploads" / "verifications"
    request_image_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1)
    request_audio_max_bytes: int = Field(default=25 * 1024 * 1024, ge=1)
    request_max_images: int = Field(default=5, ge=1, le=20)
    verification_document_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1)
    verification_document_max_files: int = Field(default=5, ge=1, le=10)
    jwt_issuer: str = "smartfix-ai"
    jwt_audience: str = "smartfix-ai-api"
    frontend_base_url: str = "http://localhost:5173"
    auth_verification_token_minutes: int = Field(default=30, ge=5, le=1440)
    auth_password_reset_token_minutes: int = Field(default=30, ge=5, le=120)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("GMAIL_APP_PASSWORD", "SMTP_PASSWORD"),
    )
    smtp_from_email: str = ""
    smtp_starttls: bool = True
    google_client_id: str = ""
    google_allowed_client_ids: list[str] = Field(default_factory=list)
    auth_email_rate_limit_seconds: int = Field(default=60, ge=1, le=3600)

    @model_validator(mode="after")
    def validate_security_settings(self) -> Settings:
        """Reject weak secrets and unsafe origins or cookie settings."""
        secret = self.jwt_secret_key.get_secret_value()
        if len(secret.encode("utf-8")) < 32:
            raise ValueError("JWT_SECRET_KEY must contain at least 32 bytes.")
        csrf_secret = self.csrf_secret_key.get_secret_value()
        if len(csrf_secret.encode("utf-8")) < 32:
            raise ValueError("CSRF_SECRET_KEY must contain at least 32 bytes.")
        if self.app_env == "production" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true in production.")
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true when COOKIE_SAMESITE is none.")
        if not self.frontend_origins:
            raise ValueError("FRONTEND_ORIGINS must contain at least one origin.")
        normalized_origins = []
        for origin in self.frontend_origins:
            parsed = urlsplit(origin)
            if (
                "*" in origin
                or parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("FRONTEND_ORIGINS must contain explicit origins.")
            if self.app_env == "production" and parsed.scheme != "https":
                raise ValueError("Production FRONTEND_ORIGINS must use HTTPS.")
            normalized_origins.append(f"{parsed.scheme}://{parsed.netloc}")
        self.frontend_origins = normalized_origins
        return self


settings = Settings()
