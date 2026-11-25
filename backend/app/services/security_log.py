"""The security event log: sign-ins, failures, lockouts, password resets, sign-outs.

    security_log.record(db, "login_failed", "failure", account=customer, email=body.email)

Each event keeps who (customer or staff code), a masked email, the IP address, the trace ID
and when. Passwords, codes and tokens are never recorded. Recording never breaks a request.
"""

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.tracing import client_ip_var, get_trace_id
from app.db.models import Agent, Customer, SecurityEvent

logger = get_logger("vaultify.security")

EVENT_TYPES = {
    "signup",
    "email_verified",
    "verification_failed",
    "login_success",
    "login_failed",
    "account_locked",
    "login_blocked",
    "logout_all",
    "password_reset_requested",
    "password_reset_completed",
    "password_reset_failed",
    "malware_detected",
    "staff_created",
    "staff_updated",
    "staff_deactivated",
    "card_blocked",
    "card_unblocked",
    "step_up_failed",
}


def mask_email(email: str | None) -> str | None:
    """priya.menon@gmail.com -> pr***@gmail.com (enough to recognise, not to reuse)."""
    if not email or "@" not in email:
        return None
    name, domain = email.lower().rsplit("@", 1)
    return f"{name[:2]}***@{domain}"


def _actor(account: Customer | Agent | None) -> tuple[str, str | None]:
    if isinstance(account, Customer):
        return "customer", str(account.customer_id)
    if isinstance(account, Agent):
        return "staff", account.agent_code
    return "unknown", None


def record(
    db: Session,
    event_type: str,
    outcome: str,
    account: Customer | Agent | None = None,
    email: str | None = None,
    details: dict | None = None,
) -> None:
    """Save one security event. Failures to record are logged, never raised."""
    actor_type, actor_code = _actor(account)
    try:
        db.add(
            SecurityEvent(
                event_type=event_type,
                outcome=outcome,
                actor_type=actor_type,
                actor_code=actor_code,
                email_masked=mask_email(email or getattr(account, "email", None)),
                ip_address=client_ip_var.get(),
                trace_id=get_trace_id(),
                details=details or {},
            )
        )
        db.commit()
    except Exception:  # the security log must never take a sign-in down
        db.rollback()
        logger.warning(
            "security event not recorded",
            extra={"event": "security_log", "status": "failed", "error_category": event_type},
        )
