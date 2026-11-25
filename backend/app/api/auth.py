"""Sign-up (with email verification) and sign-in for customers, sign-in for support agents.

Sign-up in two steps:
  1. POST /auth/signup        -> the account is created but NOT active; a 6-digit code is emailed
  2. POST /auth/verify-email  -> the code is checked; the account is activated, the customer
                                 is signed in, and a welcome email is sent
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from sqlalchemy import func, select

from app.api.deps import AnyUser, DbSession
from app.core.logging import get_logger
from app.core.rate_limit import rate_limit
from app.core.security import TokenData, create_access_token, hash_password, verify_password
from app.db.models import Agent, Customer
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    MeResponse,
    MessageResponse,
    ResendCodeRequest,
    ResetPasswordRequest,
    ResetTokenRequest,
    SignUpRequest,
    TokenResponse,
    VerificationStarted,
    VerifyEmailRequest,
)
from app.services import login_guard, password_reset, security_log, verification
from app.services.email import EmailError, send_email, send_quietly
from app.services.notifications import (
    password_changed_email,
    password_reset_email,
    verification_email,
    welcome_email,
)
from app.services.profiles import ensure_profile

router = APIRouter(prefix="/auth", tags=["auth"])
logger = get_logger("vaultify.auth")

# One message for every login failure, so attackers cannot tell which part was wrong.
BAD_LOGIN = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
NOT_VERIFIED = HTTPException(
    status.HTTP_403_FORBIDDEN, "Please verify your email address before signing in."
)
SEND_FAILED = HTTPException(
    status.HTTP_503_SERVICE_UNAVAILABLE,
    "We could not send the verification email right now. Please try again in a minute.",
)


def _token_response(data: TokenData) -> TokenResponse:
    token, expires_in = create_access_token(data)
    return TokenResponse(
        access_token=token, expires_in=expires_in, role=data.role, display_name=data.name
    )


def _find_customer(db, email: str) -> Customer | None:
    return db.scalar(select(Customer).where(func.lower(Customer.email) == email.lower()))


def _send_code(db, customer: Customer) -> VerificationStarted:
    """Create a code, email it, and save. If the email cannot be sent, nothing is saved."""
    code = verification.new_code(customer)
    try:
        send_email(
            verification_email(customer.email, customer.full_name, code, verification.CODE_MINUTES)
        )
    except EmailError as error:
        db.rollback()
        raise SEND_FAILED from error
    db.commit()
    return VerificationStarted(
        email=customer.email,
        message="We have emailed you a 6-digit verification code.",
        resend_after_seconds=verification.RESEND_SECONDS,
    )


@router.post(
    "/signup",
    response_model=VerificationStarted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[rate_limit("signup", 5, 600)],
)
def sign_up(body: SignUpRequest, db: DbSession) -> VerificationStarted:
    """Create Account, step 1: save the account (inactive) and email a verification code."""
    email = body.email.lower()
    customer = _find_customer(db, email)
    if customer and customer.email_verified:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This email is already registered. Please sign in instead."
        )
    if customer:  # signed up before but never verified: start again with the new details
        customer.full_name = body.full_name
        customer.password_hash = hash_password(body.password)
    else:
        customer = Customer(
            full_name=body.full_name, email=email, password_hash=hash_password(body.password)
        )
        db.add(customer)
    db.flush()
    started = _send_code(db, customer)
    security_log.record(db, "signup", "success", customer)
    logger.info("customer signed up", extra={"event": "auth_signup", "status": "pending"})
    return started


@router.post(
    "/verify-email", response_model=TokenResponse, dependencies=[rate_limit("verify", 10, 600)]
)
def verify_email(
    body: VerifyEmailRequest, db: DbSession, background: BackgroundTasks
) -> TokenResponse:
    """Create Account, step 2: check the code, activate the account and sign the customer in."""
    customer = _find_customer(db, body.email)
    if customer is None or customer.email_verified:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "There is no account waiting to be verified for this email.",
        )
    problem = verification.check_code(customer, body.code)
    if problem:
        db.commit()  # keep the attempt count
        security_log.record(db, "verification_failed", "failure", customer)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, problem)

    customer.email_verified = True
    customer.verification_code_hash = None
    customer.verification_expires_at = None
    db.commit()
    background.add_task(send_quietly, [welcome_email(customer.email, customer.full_name)])
    security_log.record(db, "email_verified", "success", customer)
    try:
        ensure_profile(db, customer)  # the simulated banking profile, created once
    except Exception:  # never block a sign-up: /me/profile creates it later if needed
        db.rollback()
        logger.exception("profile creation failed", extra={"event": "profile_create"})
    logger.info("email verified", extra={"event": "auth_verify", "status": "success"})
    return _token_response(
        TokenData(
            "customer",
            str(customer.customer_id),
            "customer",
            customer.full_name,
            customer.token_version or 0,
        )
    )


@router.post(
    "/resend-code",
    response_model=VerificationStarted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[rate_limit("resend", 5, 600)],
)
def resend_code(body: ResendCodeRequest, db: DbSession) -> VerificationStarted:
    """Send a new verification code (at most once a minute)."""
    customer = _find_customer(db, body.email)
    if customer is None or customer.email_verified:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "There is no account waiting to be verified for this email.",
        )
    wait = verification.seconds_until_resend(customer)
    if wait:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, f"Please wait {wait} seconds before asking again."
        )
    return _send_code(db, customer)


# ---------------------------------------------------------------------------
# Forgot password
# ---------------------------------------------------------------------------
RESET_SENT = (
    "If a Vaultify account exists for this email, we have sent a link to reset the password. "
    "It works once, for 30 minutes."
)


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[rate_limit("forgot", 5, 600)],
)
def forgot_password(
    body: ForgotPasswordRequest, db: DbSession, background: BackgroundTasks
) -> MessageResponse:
    """Email a reset link. The answer is identical whether or not the account exists."""
    created = password_reset.create_token(db, body.email)
    security_log.record(
        db,
        "password_reset_requested",
        "success",
        created[0] if created else None,
        body.email,
        {"email_sent": bool(created)},
    )
    if created:
        customer, token = created
        link = password_reset.reset_link(token)
        background.add_task(
            send_quietly,
            [
                password_reset_email(
                    customer.email, customer.full_name, link, password_reset.LINK_MINUTES
                )
            ],
        )
    logger.info("password reset requested", extra={"event": "auth_reset", "status": "requested"})
    return MessageResponse(message=RESET_SENT)


@router.post(
    "/reset-password/check",
    response_model=MessageResponse,
    dependencies=[rate_limit("reset", 20, 600)],
)
def check_reset_link(body: ResetTokenRequest, db: DbSession) -> MessageResponse:
    """Lets the reset page say straight away if a link is invalid, used or expired."""
    try:
        password_reset.find_valid(db, body.token)
    except password_reset.ResetError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    return MessageResponse(message="This link is valid.")


@router.post(
    "/reset-password", response_model=MessageResponse, dependencies=[rate_limit("reset", 20, 600)]
)
def reset_password(
    body: ResetPasswordRequest, db: DbSession, background: BackgroundTasks
) -> MessageResponse:
    """Set a new password with a valid link; the link can never be used again."""
    try:
        account = password_reset.reset_password(db, body.token, body.password)
    except password_reset.ResetError as error:  # raised before anything is changed
        security_log.record(db, "password_reset_failed", "failure", details={"reason": str(error)})
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    security_log.record(db, "password_reset_completed", "success", account)
    staff = isinstance(account, Agent)
    background.add_task(
        send_quietly,
        [
            password_changed_email(
                account.email,
                account.display_name if staff else account.full_name,
                "/staff/signin" if staff else "/signin",
            )
        ],
    )
    logger.info("password reset completed", extra={"event": "auth_reset", "status": "success"})
    return MessageResponse(message="Your password has been changed. You can now sign in.")


@router.post("/login", response_model=TokenResponse, dependencies=[rate_limit("login", 20, 300)])
def customer_login(body: LoginRequest, db: DbSession) -> TokenResponse:
    """The customer Sign In screen. Locked for a while after repeated wrong passwords."""
    customer = _find_customer(db, body.email)
    try:
        login_guard.ensure_not_locked(customer, body.email)
    except HTTPException:
        security_log.record(db, "login_blocked", "blocked", customer, body.email)
        raise
    if not verify_password(body.password, customer.password_hash if customer else None):
        locked = login_guard.record_failure(db, customer, body.email)
        event = "account_locked" if locked else "login_failed"
        security_log.record(db, event, "failure", customer, body.email)
        logger.warning(
            "login failed",
            extra={"event": "auth_login", "status": "locked" if locked else "failed"},
        )
        raise BAD_LOGIN
    login_guard.record_success(db, customer)
    if not customer.email_verified:  # only said after the right password was given
        security_log.record(
            db, "login_failed", "failure", customer, details={"reason": "unverified"}
        )
        raise NOT_VERIFIED
    security_log.record(db, "login_success", "success", customer)
    return _token_response(
        TokenData(
            "customer",
            str(customer.customer_id),
            "customer",
            customer.full_name,
            customer.token_version or 0,
        )
    )


@router.post(
    "/agent/login", response_model=TokenResponse, dependencies=[rate_limit("login", 20, 300)]
)
def agent_login(body: LoginRequest, db: DbSession) -> TokenResponse:
    """The Support Agent Portal sign-in screen. Locked after repeated wrong passwords."""
    agent = db.scalar(select(Agent).where(func.lower(Agent.email) == body.email.lower()))
    try:
        login_guard.ensure_not_locked(agent, body.email)
    except HTTPException:
        security_log.record(db, "login_blocked", "blocked", agent, body.email, {"portal": "staff"})
        raise
    if not verify_password(body.password, agent.password_hash if agent else None):
        locked = login_guard.record_failure(db, agent, body.email)
        event = "account_locked" if locked else "login_failed"
        security_log.record(db, event, "failure", agent, body.email, {"portal": "staff"})
        logger.warning(
            "agent login failed",
            extra={"event": "auth_login", "status": "locked" if locked else "failed"},
        )
        raise BAD_LOGIN
    if not agent.is_active:
        security_log.record(db, "login_failed", "failure", agent, details={"reason": "inactive"})
        raise BAD_LOGIN
    login_guard.record_success(db, agent)
    security_log.record(db, "login_success", "success", agent, details={"portal": "staff"})
    return _token_response(
        TokenData(
            "agent",
            agent.agent_code,
            agent.role.value,
            agent.display_name,
            agent.token_version or 0,
        )
    )


@router.get("/me", response_model=MeResponse)
def me(user: AnyUser) -> MeResponse:
    """Who is signed in (the React app calls this to show 'Hello, Shruti!')."""
    return MeResponse(
        kind=user.kind,
        user_id=user.user_id,
        role=user.role,
        display_name=user.display_name,
        email=user.email,
    )


@router.post("/logout-all", response_model=MessageResponse)
def sign_out_everywhere(user: AnyUser, db: DbSession) -> MessageResponse:
    """Sign out of all devices: every token issued so far, including this one, stops working."""
    account = (
        db.get(Customer, user.customer_id)
        if user.kind == "customer"
        else db.get(Agent, user.user_id)
    )
    account.token_version = (account.token_version or 0) + 1
    db.commit()
    security_log.record(db, "logout_all", "success", account)
    logger.info("signed out everywhere", extra={"event": "auth_logout_all", "status": "success"})
    return MessageResponse(message="You have been signed out on every device.")


@router.post(
    "/agent/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[rate_limit("forgot", 5, 600)],
)
def agent_forgot_password(
    body: ForgotPasswordRequest, db: DbSession, background: BackgroundTasks
) -> MessageResponse:
    """Forgot password for agents and admins: the same rules and the same generic answer."""
    created = password_reset.create_token(db, body.email, kind="agent")
    security_log.record(
        db,
        "password_reset_requested",
        "success",
        created[0] if created else None,
        body.email,
        {"email_sent": bool(created), "portal": "staff"},
    )
    if created:
        agent, token = created
        link = password_reset.reset_link(token, kind="agent")
        background.add_task(
            send_quietly,
            [
                password_reset_email(
                    agent.email, agent.display_name, link, password_reset.LINK_MINUTES
                )
            ],
        )
    logger.info(
        "staff password reset requested", extra={"event": "auth_reset", "status": "requested"}
    )
    return MessageResponse(message=RESET_SENT)
