"""Six-digit email verification codes. Only a keyed hash of the code is stored."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.db.models import Customer

CODE_MINUTES = 10  # a code works for 10 minutes ...
MAX_ATTEMPTS = 5  # ... and for at most 5 wrong guesses
RESEND_SECONDS = 60  # a new code can be requested once a minute


def _hash(code: str) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, code.encode(), hashlib.sha256).hexdigest()


def new_code(customer: Customer) -> str:
    """Create a fresh code for this customer and return it (to put in the email)."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = datetime.now(timezone.utc)
    customer.verification_code_hash = _hash(code)
    customer.verification_expires_at = now + timedelta(minutes=CODE_MINUTES)
    customer.verification_sent_at = now
    customer.verification_attempts = 0
    return code


def seconds_until_resend(customer: Customer) -> int:
    if customer.verification_sent_at is None:
        return 0
    waited = (datetime.now(timezone.utc) - customer.verification_sent_at).total_seconds()
    return max(0, int(RESEND_SECONDS - waited))


def check_code(customer: Customer, code: str) -> str | None:
    """None if the code is right; otherwise the reason it was refused."""
    if customer.verification_attempts >= MAX_ATTEMPTS:
        return "Too many wrong attempts. Please request a new code."
    if not customer.verification_expires_at or customer.verification_expires_at < datetime.now(
        timezone.utc
    ):
        return "This code has expired. Please request a new code."
    if not customer.verification_code_hash or not hmac.compare_digest(
        customer.verification_code_hash, _hash(code)
    ):
        customer.verification_attempts += 1
        return "That code is not correct. Please check the email and try again."
    return None
