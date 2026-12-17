"""Gmail SMTP delivery for account verification, recovery, and login alerts."""

from __future__ import annotations

import logging
import smtplib
from html import escape
from email.message import EmailMessage
from urllib.parse import quote

from app.core.config import settings
from app.services.errors import AuthEmailDeliveryFailed

logger = logging.getLogger(__name__)


def _send_email(
    recipient: str,
    subject: str,
    body: str,
    html_body: str | None = None,
) -> bool:
    password = settings.smtp_password.get_secret_value()
    if not settings.smtp_username or not password or not settings.smtp_from_email:
        logger.warning("Authentication email was not sent: SMTP is not configured.")
        raise AuthEmailDeliveryFailed()

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message.set_content(body)
    if html_body is not None:
        message.add_alternative(html_body, subtype="html")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.ehlo()
            if settings.smtp_starttls:
                smtp.starttls()
                smtp.ehlo()
            smtp.login(settings.smtp_username, password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException):
        logger.exception("Authentication email delivery failed.")
        raise AuthEmailDeliveryFailed() from None
    logger.info("Authentication email accepted by SMTP server.")
    return True


def _action_email_html(
    *,
    heading: str,
    message: str,
    link: str,
    button_label: str,
    expiry_minutes: int,
    footer: str,
) -> str:
    safe_link = escape(link, quote=True)
    return f"""\
<!doctype html>
<html lang="en">
  <body style="margin:0;background:#f4f4f5;color:#18181b;font-family:Arial,Helvetica,sans-serif;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f4f4f5;padding:32px 12px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#ffffff;border:1px solid #e4e4e7;border-radius:16px;">
            <tr>
              <td style="padding:32px;">
                <p style="margin:0 0 24px;font-size:20px;font-weight:700;">SmartFix<span style="color:#15803d;">.</span></p>
                <h1 style="margin:0 0 16px;font-size:24px;line-height:1.3;">{escape(heading)}</h1>
                <p style="margin:0 0 24px;color:#52525b;font-size:16px;line-height:1.6;">{escape(message)}</p>
                <p style="margin:0 0 24px;">
                  <a href="{safe_link}" style="display:inline-block;border-radius:10px;background:#18181b;padding:13px 20px;color:#ffffff;font-size:15px;font-weight:700;text-decoration:none;">{escape(button_label)}</a>
                </p>
                <p style="margin:0 0 12px;color:#71717a;font-size:13px;line-height:1.6;">This link expires in {expiry_minutes} minutes.</p>
                <p style="margin:0;color:#71717a;font-size:13px;line-height:1.6;">{escape(footer)}</p>
                <hr style="height:1px;margin:24px 0;border:0;background:#e4e4e7;">
                <p style="margin:0;color:#a1a1aa;font-size:12px;line-height:1.5;">If the button doesn’t work, copy and paste this link into your browser:<br><a href="{safe_link}" style="color:#166534;word-break:break-all;">{safe_link}</a></p>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""


def send_verification_email(recipient: str, token: str) -> bool:
    link = (
        f"{settings.frontend_base_url.rstrip('/')}/verify-email"
        f"?token={quote(token, safe='')}"
    )
    expiry = settings.auth_verification_token_minutes
    return _send_email(
        recipient,
        "Verify your SmartFix email",
        "Click or copy this verification link into your browser:\n\n"
        f"{link}\n\n"
        f"This link expires in {expiry} minutes. "
        "If you did not create this account, ignore this email.",
        _action_email_html(
            heading="Verify your email",
            message="Confirm your email address to finish creating your SmartFix account.",
            link=link,
            button_label="Verify email",
            expiry_minutes=expiry,
            footer="If you didn’t create this account, you can safely ignore this email.",
        ),
    )


def send_email_change_verification_email(recipient: str, token: str) -> bool:
    link = (
        f"{settings.frontend_base_url.rstrip('/')}/verify-email"
        f"?token={quote(token, safe='')}&purpose=email_change"
    )
    expiry = settings.auth_verification_token_minutes
    return _send_email(
        recipient,
        "Confirm your SmartFix email change",
        "Confirm the new email address for your SmartFix account by opening "
        "this one-time link:\n\n"
        f"{link}\n\n"
        f"This link expires in {expiry} minutes. "
        "If you did not request this change, ignore this email.",
        _action_email_html(
            heading="Confirm your new email",
            message="Confirm this address to complete the email change on your SmartFix account.",
            link=link,
            button_label="Confirm email change",
            expiry_minutes=expiry,
            footer="If you didn’t request this change, you can safely ignore this email.",
        ),
    )


def send_password_reset_email(recipient: str, token: str) -> bool:
    link = (
        f"{settings.frontend_base_url.rstrip('/')}/reset-password"
        f"?token={quote(token, safe='')}"
    )
    expiry = settings.auth_password_reset_token_minutes
    return _send_email(
        recipient,
        "Reset your SmartFix password",
        "Reset your password using this one-time link:\n\n"
        f"{link}\n\n"
        f"This link expires in {expiry} minutes. "
        "If you did not request a reset, ignore this email.",
        _action_email_html(
            heading="Reset your password",
            message="We received a request to reset the password for your SmartFix account.",
            link=link,
            button_label="Reset password",
            expiry_minutes=expiry,
            footer="If you didn’t request a reset, you can safely ignore this email.",
        ),
    )


def send_new_login_email(
    recipient: str,
    client_ip: str,
    user_agent: str,
    occurred_at: str,
) -> bool:
    safe_agent = user_agent[:300] or "Not provided"
    try:
        return _send_email(
            recipient,
            "New sign-in to your SmartFix account",
            "A new SmartFix session was created.\n\n"
            f"Time (UTC): {occurred_at}\n"
            f"IP address: {client_ip[:64]}\n"
            f"Device/browser: {safe_agent}\n\n"
            "If this was not you, reset your password and sign out other sessions.",
        )
    except AuthEmailDeliveryFailed:
        logger.warning("New-login email notification could not be delivered.")
        return False
