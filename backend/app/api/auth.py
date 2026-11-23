"""Sign-up and sign-in for customers, sign-in for support agents."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from app.api.deps import AnyUser, DbSession
from app.core.logging import get_logger
from app.core.security import TokenData, create_access_token, hash_password, verify_password
from app.db.models import Agent, Customer
from app.schemas.auth import LoginRequest, MeResponse, SignUpRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])
logger = get_logger("vaultify.auth")

# One message for every login failure, so attackers cannot tell which part was wrong.
BAD_LOGIN = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")


def _token_response(data: TokenData) -> TokenResponse:
    token, expires_in = create_access_token(data)
    return TokenResponse(
        access_token=token, expires_in=expires_in, role=data.role, display_name=data.name
    )


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def sign_up(body: SignUpRequest, db: DbSession) -> TokenResponse:
    """Create a customer account (the Create Account screen) and sign the customer in."""
    email = body.email.lower()
    exists = db.scalar(select(Customer).where(func.lower(Customer.email) == email))
    if exists:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This email is already registered. Please sign in instead."
        )

    customer = Customer(
        full_name=body.full_name, email=email, password_hash=hash_password(body.password)
    )
    db.add(customer)
    db.commit()
    logger.info("customer signed up", extra={"event": "auth_signup", "status": "success"})
    return _token_response(
        TokenData("customer", str(customer.customer_id), "customer", customer.full_name)
    )


@router.post("/login", response_model=TokenResponse)
def customer_login(body: LoginRequest, db: DbSession) -> TokenResponse:
    """The customer Sign In screen."""
    customer = db.scalar(select(Customer).where(func.lower(Customer.email) == body.email.lower()))
    if not verify_password(body.password, customer.password_hash if customer else None):
        logger.warning("login failed", extra={"event": "auth_login", "status": "failed"})
        raise BAD_LOGIN
    return _token_response(
        TokenData("customer", str(customer.customer_id), "customer", customer.full_name)
    )


@router.post("/agent/login", response_model=TokenResponse)
def agent_login(body: LoginRequest, db: DbSession) -> TokenResponse:
    """The Support Agent Portal sign-in screen."""
    agent = db.scalar(select(Agent).where(func.lower(Agent.email) == body.email.lower()))
    valid = verify_password(body.password, agent.password_hash if agent else None)
    if not valid or not agent.is_active:
        logger.warning("agent login failed", extra={"event": "auth_login", "status": "failed"})
        raise BAD_LOGIN
    return _token_response(
        TokenData("agent", agent.agent_code, agent.role.value, agent.display_name)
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
