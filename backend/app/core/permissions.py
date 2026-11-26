"""Who may do what: one table of permissions, enforced by the backend.

Roles: customer, agent, lead (also called Supervisor) and admin. The role is read from the
database on every request (see app/api/deps.py), never from the browser or the token's text.

    @router.post("/cards/{card_id}/block")
    def block(card_id: int, user: Annotated[CurrentUser, require("cards.manage")]): ...

React hides buttons people may not use, but that is only for convenience: these checks are
what actually protects each action.
"""

from fastapi import Depends, HTTPException, status

from app.api.deps import AnyUser, CurrentUser

CUSTOMER, AGENT, LEAD, ADMIN = "customer", "agent", "lead", "admin"
STAFF = {AGENT, LEAD, ADMIN}

PERMISSIONS: dict[str, set[str]] = {
    # Customers: only ever their own data (the customer comes from the sign-in token).
    "profile.view_own": {CUSTOMER},
    "notifications.view_own": {CUSTOMER},
    # Ticket work (existing Agent Console rules still apply on top of this).
    "tickets.work": STAFF,
    "tickets.assign_any": {LEAD, ADMIN},
    # Customer and card data.
    "cards.view_on_ticket": STAFF,  # card product and status on that ticket's customer
    "customers.view": {ADMIN},
    "cards.manage": {ADMIN},  # block, unblock, change status (simulated cards only)
    "payments.record_outcome": {ADMIN},
    # Incidents: agents see the badge on tickets; Supervisors (leads) and admins decide.
    "incidents.view": STAFF,
    "incidents.manage": {LEAD, ADMIN},
    # Incident Groups: any staff member answers a confirmed incident's tickets with one reply.
    "incidents.respond": STAFF,
    # Administration.
    "staff.manage": {ADMIN},
    "logs.view": {ADMIN},
}


def role_of(user: CurrentUser) -> str:
    return CUSTOMER if user.kind == "customer" else user.role


def can(user: CurrentUser, permission: str) -> bool:
    if permission not in PERMISSIONS:
        raise KeyError(f"Unknown permission: {permission}")  # a typo must fail loudly
    return role_of(user) in PERMISSIONS[permission]


def require(permission: str):
    """A FastAPI dependency: the signed-in user, if their role has this permission."""
    if permission not in PERMISSIONS:
        raise KeyError(f"Unknown permission: {permission}")

    def dependency(user: AnyUser) -> CurrentUser:
        if not can(user, permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to do this")
        return user

    return Depends(dependency)
