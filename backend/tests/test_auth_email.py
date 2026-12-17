from __future__ import annotations

from email.message import EmailMessage
from typing import Any

import pytest
from pydantic import SecretStr

from app.core.config import settings
from app.services import auth_email
from app.services.errors import AuthEmailDeliveryFailed


class FakeSMTP:
    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        self.message: EmailMessage | None = None

    def __enter__(self) -> FakeSMTP:
        return self

    def __exit__(self, *_args: Any) -> None:
        return None

    def ehlo(self) -> None:
        return None

    def starttls(self) -> None:
        return None

    def login(self, _username: str, _password: str) -> None:
        return None

    def send_message(self, message: EmailMessage) -> None:
        self.message = message


@pytest.mark.parametrize(
    ("sender", "expected_path", "expected_button"),
    [
        (auth_email.send_verification_email, "/verify-email?token=", "Verify email"),
        (
            auth_email.send_email_change_verification_email,
            "/verify-email?token=",
            "Confirm email change",
        ),
        (
            auth_email.send_password_reset_email,
            "/reset-password?token=",
            "Reset password",
        ),
    ],
)
def test_action_emails_include_clickable_html_anchor_and_plain_text(
    monkeypatch: Any,
    sender: Any,
    expected_path: str,
    expected_button: str,
) -> None:
    sent: list[EmailMessage] = []
    monkeypatch.setattr(settings, "smtp_username", "sender@example.com")
    monkeypatch.setattr(settings, "smtp_password", SecretStr("test-app-password"))
    monkeypatch.setattr(settings, "smtp_from_email", "sender@example.com")

    class CapturingSMTP(FakeSMTP):
        def send_message(self, message: EmailMessage) -> None:
            sent.append(message)

    monkeypatch.setattr(auth_email.smtplib, "SMTP", CapturingSMTP)

    assert sender("recipient@example.com", "sample-token") is True
    assert len(sent) == 1
    message = sent[0]
    assert message.get_content_type() == "multipart/alternative"
    assert message.get_body(preferencelist=("plain",)).get_content().find(
        expected_path
    ) >= 0

    html_part = message.get_body(preferencelist=("html",))
    assert html_part is not None
    html_body = html_part.get_content()
    assert f'href="http://localhost:5173{expected_path}sample-token' in html_body
    assert f">{expected_button}</a>" in html_body
    plain_body = message.get_body(preferencelist=("plain",)).get_content()
    assert f"http://localhost:5173{expected_path}sample-token" in plain_body
    assert "<a " not in plain_body


def test_email_send_fails_explicitly_when_smtp_is_unconfigured(
    monkeypatch: Any,
) -> None:
    monkeypatch.setattr(settings, "smtp_username", "")
    monkeypatch.setattr(settings, "smtp_password", SecretStr(""))
    monkeypatch.setattr(settings, "smtp_from_email", "")

    with pytest.raises(AuthEmailDeliveryFailed):
        auth_email.send_verification_email("recipient@example.com", "sample-token")
