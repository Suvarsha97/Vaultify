"""Shared request dependencies: the database session, who is calling, and their rights.

Routes declare what they need through these types, for example:

    def approve(ticket_id: str, user: AgentUser, db: DbSession): ...

FastAPI then checks the login token (and role) before the route runs.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.models import Agent, Customer
from app.db.session import get_db

bearer = HTTPBearer(auto_error=False)  # adds the "Authorize" button to /docs

DbSession = Annotated[Session, Depends(get_db)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]

NOT_LOGGED_IN = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Please sign in again",
    headers={"WWW-Authenticate": "Bearer"},
)


@dataclass(frozen=True)
class CurrentUser:
    kind: str  # customer or agent
    user_id: str  # customer_id as text, or agent_code
    role: str  # customer, agent, lead or admin
    display_name: str
    email: str

    @property
    def customer_id(self) -> int:
        return int(self.user_id)


def get_current_user(credentials: BearerCredentials, db: DbSession) -> CurrentUser:
    """Read the token, then confirm the account still exists (and is active)."""
    if credentials is None:
        raise NOT_LOGGED_IN
    token = decode_access_token(credentials.credentials)
    if token is None:
        raise NOT_LOGGED_IN

    if token.kind == "customer":
        customer = db.get(Customer, int(token.user_id))
        if customer is None or token.version != (customer.token_version or 0):
            raise NOT_LOGGED_IN  # deleted, or signed out everywhere (e.g. after a reset)
        return CurrentUser(
            "customer", token.user_id, "customer", customer.full_name, customer.email
        )

    if token.kind == "agent":
        agent = db.get(Agent, token.user_id)
        if agent is None or not agent.is_active or token.version != (agent.token_version or 0):
            raise NOT_LOGGED_IN
        return CurrentUser(
            "agent", agent.agent_code, agent.role.value, agent.display_name, agent.email
        )

    raise NOT_LOGGED_IN


AnyUser = Annotated[CurrentUser, Depends(get_current_user)]


def require_customer(user: AnyUser) -> CurrentUser:
    if user.kind != "customer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only customers can do this")
    return user


def require_agent(user: AnyUser) -> CurrentUser:
    """Any support staff: agent, lead or admin."""
    if user.kind != "agent":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only support staff can do this")
    return user


CustomerUser = Annotated[CurrentUser, Depends(require_customer)]
AgentUser = Annotated[CurrentUser, Depends(require_agent)]


def require_admin(user: AgentUser) -> CurrentUser:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an administrator can do this")
    return user


AdminUser = Annotated[CurrentUser, Depends(require_admin)]


def get_optional_user(credentials: BearerCredentials, db: DbSession) -> CurrentUser | None:
    """The signed-in user if there is one; None for visitors (used by Penny on public pages)."""
    if credentials is None:
        return None
    try:
        return get_current_user(credentials, db)
    except HTTPException:
        return None


OptionalUser = Annotated[CurrentUser | None, Depends(get_optional_user)]
