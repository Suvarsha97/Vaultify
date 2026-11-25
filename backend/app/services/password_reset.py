"""Forgot password: secure, time-limited, single-use reset links.

    1. The customer asks for a link   -> a random token is emailed; only its hash is stored.
    2. They open the link and choose a new password -> the token is checked and used up.

Rules:
  - A link works for 30 minutes and only once; asking for a new link cancels older ones.
  - The answer to "send me a link" is always the same, so nobody can find out which
    emails have accounts.
  - The new password must pass the same rules as sign-up.
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.password_policy import password_problems
from app.core.security import hash_password
from app.db.models import Customer, PasswordResetToken

LINK_MINUTES = 30
RESEND_SECONDS = 60  # at most one email a minute per account


class ResetError(Exception):
    """The token is unknown, used or expired, or the new password is not allowed."""


def _hash(token: str) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, token.encode(), hashlib.sha256).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def reset_link(token: str) -> str:
    return f"{get_settings().app_base_url.rstrip('/')}/reset-password?token={token}"


def create_token(db: Session, email: str) -> tuple[Customer, str] | None:
    """A new token for this email's account, or None (unknown email, or asked too recently).

    Older unused tokens for the account are cancelled. The caller emails the link.
    """
    customer = db.scalar(select(Customer).where(func.lower(Customer.email) == email.lower()))
    if customer is None:
        return None
    latest = db.scalar(
        select(PasswordResetToken.created_at)
        .where(PasswordResetToken.customer_id == customer.customer_id)
        .order_by(PasswordResetToken.created_at.desc())
        .limit(1)
    )
    if latest and (_now() - latest).total_seconds() < RESEND_SECONDS:
        return None  # an email was sent moments ago; do not flood the inbox

    _cancel_open_tokens(db, customer.customer_id)
    token = secrets.token_urlsafe(32)  # 256 random bits
    db.add(
        PasswordResetToken(
            customer_id=customer.customer_id,
            token_hash=_hash(token),
            created_at=_now(),
            expires_at=_now() + timedelta(minutes=LINK_MINUTES),
        )
    )
    db.commit()
    return customer, token


def find_valid(db: Session, token: str) -> PasswordResetToken:
    """The stored token if it exists, is unused and has not expired."""
    record = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == _hash(token))
    )
    if record is None or record.used_at is not None or record.expires_at < _now():
        raise ResetError("This reset link is invalid or has expired. Please request a new one.")
    return record


def reset_password(db: Session, token: str, new_password: str) -> Customer:
    """Check the token and the password, then set the password and use up the token."""
    record = find_valid(db, token)
    customer = db.get(Customer, record.customer_id)
    problems = password_problems(new_password, customer.full_name, customer.email)
    if problems:
        raise ResetError("Password is not strong enough: " + "; ".join(problems))

    customer.password_hash = hash_password(new_password)
    customer.email_verified = True  # opening the emailed link proves they own the address
    customer.failed_logins, customer.locked_until = 0, None  # a reset also unlocks the account
    customer.token_version = (customer.token_version or 0) + 1  # sign out every old session
    record.used_at = _now()
    _cancel_open_tokens(db, customer.customer_id)
    db.commit()
    return customer


def _cancel_open_tokens(db: Session, customer_id: int) -> None:
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.customer_id == customer_id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=_now())
    )
