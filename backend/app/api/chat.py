"""Penny's chat endpoint. Open to visitors too: Penny appears on the public pages."""

from fastapi import APIRouter

from app.api.deps import DbSession, OptionalUser
from app.core.rate_limit import rate_limit
from app.schemas.chat import ChatRequest, ChatResponse
from app.services import penny

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse, dependencies=[rate_limit("chat", 30, 60)])
def chat(body: ChatRequest, user: OptionalUser, db: DbSession) -> ChatResponse:
    """Send one message to Penny and get her reply (plus whether to show Raise a Ticket)."""
    customer = user if user and user.kind == "customer" else None
    first_name = customer.display_name.split()[0] if customer else None
    # Account questions are answered for the signed-in customer only (from the token).
    customer_id = customer.customer_id if customer else None
    return penny.reply(db, body.message, first_name, customer_id=customer_id)
