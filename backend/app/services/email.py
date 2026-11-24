"""Sending email: really (SMTP, e.g. Gmail) or into a local outbox folder (console mode).

Safety rules:
  - Demo accounts (addresses like priya.menon.demo@gmail.com) NEVER receive real email:
    their messages always go to the outbox folder instead.
  - Email addresses and message contents are never written to the logs.
"""

import smtplib
import ssl
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from app.core.config import ROOT_DIR, get_settings
from app.core.logging import get_logger

logger = get_logger("vaultify.email")


class EmailError(Exception):
    """The email could not be sent."""


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str
    kind: str  # e.g. verification, welcome, ticket_received (used in logs, never the address)


def is_demo_address(address: str) -> bool:
    """Seeded demo customers (…demo@gmail.com) must never be emailed for real."""
    return address.split("@")[0].lower().endswith(".demo")


def outbox_dir() -> Path:
    path = Path(get_settings().email_outbox_dir)
    return path if path.is_absolute() else ROOT_DIR / path


def _build(message: Email) -> EmailMessage:
    settings = get_settings()
    mail = EmailMessage()
    mail["Subject"] = message.subject
    mail["From"] = formataddr(
        (settings.email_from_name, settings.smtp_username or "no-reply@vaultify.local")
    )
    mail["To"] = message.to
    reply_to = settings.email_reply_to or settings.smtp_username
    if reply_to:
        mail["Reply-To"] = reply_to  # customer replies reach the monitored support inbox
    mail.set_content(message.text)
    mail.add_alternative(message.html, subtype="html")
    return mail


def _save_to_outbox(mail: EmailMessage, kind: str) -> Path:
    folder = outbox_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")  # sorts in send order
    path = folder / f"{stamp}_{kind}_{uuid.uuid4().hex[:6]}.eml"
    path.write_bytes(bytes(mail))
    return path


def send_email(message: Email) -> None:
    """Send one email. Raises EmailError if a real send fails."""
    settings = get_settings()
    mail = _build(message)
    real = settings.email_mode == "smtp" and not is_demo_address(message.to)

    if not real:
        _save_to_outbox(mail, message.kind)
        logger.info("email saved to outbox", extra={"event": "email", "status": message.kind})
        return

    if not settings.smtp_username or not settings.smtp_password:
        raise EmailError("EMAIL_MODE=smtp needs SMTP_USERNAME and SMTP_PASSWORD")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(mail)
    except (smtplib.SMTPException, OSError) as error:
        logger.error("email failed", extra={"event": "email", "status": message.kind})
        raise EmailError(type(error).__name__) from error
    logger.info("email sent", extra={"event": "email", "status": message.kind})


def send_quietly(messages: list[Email]) -> None:
    """For notifications sent in the background: a failure is logged, never raised."""
    for message in messages:
        try:
            send_email(message)
        except EmailError:
            pass  # already logged; a missed notification must not break the app
