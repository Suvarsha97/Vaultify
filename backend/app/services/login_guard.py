"""Brute-force protection for sign-in.

After LOGIN_MAX_FAILURES wrong passwords in a row, an account is locked for
LOGIN_LOCK_MINUTES. A correct password resets the count; a password reset unlocks it.

Emails that have no account are "locked" the same way (in memory), so the lock message
never reveals whether an email is registered.
"""

import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Agent, Customer

LOCKED_MESSAGE = (
    "Too many failed sign-in attempts. For your security, this account is locked for "
    "{minutes} minutes. You can reset your password to unlock it sooner."
)

# Failed attempts for emails that have no account: email -> (count, first failure time).
_unknown: dict[str, tuple[int, float]] = {}
_unknown_lock = threading.Lock()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _locked_error() -> HTTPException:
    minutes = get_settings().login_lock_minutes
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, LOCKED_MESSAGE.format(minutes=minutes))


def reset_unknown() -> None:
    """Forget failed attempts on unknown emails (used by tests)."""
    with _unknown_lock:
        _unknown.clear()


def ensure_not_locked(account: Customer | Agent | None, email: str) -> None:
    """Refuse straight away while the account (or the unknown email) is locked."""
    if account is not None:
        if account.locked_until and account.locked_until > _now():
            raise _locked_error()
        return
    settings = get_settings()
    with _unknown_lock:
        count, first = _unknown.get(email.lower(), (0, 0.0))
        if time.monotonic() - first > settings.login_lock_minutes * 60:
            _unknown.pop(email.lower(), None)
        elif count >= settings.login_max_failures:
            raise _locked_error()


def record_failure(db: Session, account: Customer | Agent | None, email: str) -> bool:
    """Count one wrong password. Returns True if this failure locked the account."""
    settings = get_settings()
    if account is None:
        with _unknown_lock:
            count, first = _unknown.get(email.lower(), (0, time.monotonic()))
            _unknown[email.lower()] = (count + 1, first)
        return False
    account.failed_logins = (account.failed_logins or 0) + 1
    locked = account.failed_logins >= settings.login_max_failures
    if locked:
        account.locked_until = _now() + timedelta(minutes=settings.login_lock_minutes)
        account.failed_logins = 0  # a fresh count once the lock ends
    db.commit()
    return locked


def record_success(db: Session, account: Customer | Agent) -> None:
    if account.failed_logins or account.locked_until:
        account.failed_logins, account.locked_until = 0, None
        db.commit()
