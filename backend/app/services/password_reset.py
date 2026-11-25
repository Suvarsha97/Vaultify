"""Forgot password: secure, time-limited, single-use reset links for customers and staff.

    1. Someone asks for a link   -> a random token is emailed; only its hash is stored.
    2. They open the link and choose a new password -> the token is checked and used up.

Rules:
  - A link works for 30 minutes and only once; asking for a new link cancels older ones.
  - The answer to "send me a link" is always the same, so nobody can find out which
    emails have accounts.
  - The new password must pass the same rules as sign-up.
  - A reset unlocks the account and signs out every old session.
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
from app.db.models import Agent, Customer, PasswordResetToken

LINK_MINUTES = 30
RESEND_SECONDS = 60  # at most one email a minute per account
INVALID_LINK = "This reset link is invalid or has expired. Please request a new one."


class ResetError(Exception):
    """The token is unknown, used or expired, or the new password is not allowed."""


def _hash(token: str) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, token.encode(), hashlib.sha256).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def reset_link(token: str, kind: str = "customer") -> str:
    path = "/agent/reset-password" if kind == "agent" else "/reset-password"
    return f"{get_settings().app_base_url.rstrip('/')}{path}?token={token}"


def _owner(account: Customer | Agent):
    """The condition that selects this account's tokens."""
    if isinstance(account, Agent):
        return PasswordResetToken.agent_code == account.agent_code
    return PasswordResetToken.customer_id == account.customer_id


def create_token(
    db: Session, email: str, kind: str = "customer", minutes: int = LINK_MINUTES
) -> tuple[Customer | Agent, str] | None:
    """A new token for this email's account, or None (unknown email, or asked too recently).

    kind is "customer" or "agent" (agents and admins; inactive staff get nothing).
    Older unused tokens for the account are cancelled. The caller emails the link.
    """
    if kind == "agent":
        account = db.scalar(
            select(Agent).where(func.lower(Agent.email) == email.lower(), Agent.is_active.is_(True))
        )
    else:
        account = db.scalar(select(Customer).where(func.lower(Customer.email) == email.lower()))
    if account is None:
        return None
    latest = db.scalar(
        select(PasswordResetToken.created_at)
        .where(_owner(account))
        .order_by(PasswordResetToken.created_at.desc())
        .limit(1)
    )
    if latest and (_now() - latest).total_seconds() < RESEND_SECONDS:
        return None  # an email was sent moments ago; do not flood the inbox

    _cancel_open_tokens(db, account)
    token = secrets.token_urlsafe(32)  # 256 random bits
    db.add(
        PasswordResetToken(
            customer_id=account.customer_id if isinstance(account, Customer) else None,
            agent_code=account.agent_code if isinstance(account, Agent) else None,
            token_hash=_hash(token),
            created_at=_now(),
            expires_at=_now() + timedelta(minutes=minutes),
        )
    )
    db.commit()
    return account, token


def find_valid(db: Session, token: str) -> PasswordResetToken:
    """The stored token if it exists, is unused and has not expired."""
    record = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == _hash(token))
    )
    if record is None or record.used_at is not None or record.expires_at < _now():
        raise ResetError(INVALID_LINK)
    return record


def reset_password(db: Session, token: str, new_password: str) -> Customer | Agent:
    """Check the token and the password, then set the password and use up the token."""
    record = find_valid(db, token)
    if record.agent_code:
        account = db.get(Agent, record.agent_code)
        if account is None or not account.is_active:
            raise ResetError(INVALID_LINK)
        name = account.display_name
    else:
        account = db.get(Customer, record.customer_id)
        name = account.full_name
    problems = password_problems(new_password, name, account.email)
    if problems:
        raise ResetError("Password is not strong enough: " + "; ".join(problems))

    account.password_hash = hash_password(new_password)
    if isinstance(account, Customer):
        account.email_verified = True  # opening the emailed link proves they own the address
    account.failed_logins, account.locked_until = 0, None  # a reset also unlocks the account
    account.token_version = (account.token_version or 0) + 1  # sign out every old session
    record.used_at = _now()
    _cancel_open_tokens(db, account)
    db.commit()
    return account


def _cancel_open_tokens(db: Session, account: Customer | Agent) -> None:
    db.execute(
        update(PasswordResetToken)
        .where(_owner(account), PasswordResetToken.used_at.is_(None))
        .values(used_at=_now())
    )
