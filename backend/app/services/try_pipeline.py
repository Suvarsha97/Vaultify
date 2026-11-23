"""Try the ticket pipeline from the terminal without saving anything.

Run from the backend folder:
    python -m app.services.try_pipeline "ATM cash not dispensed" "Rs 10,000 debited, no cash"
    python -m app.services.try_pipeline "Transfer pending" "NEFT pending" --mode timeout
    python -m app.services.try_pipeline "ATM" "No cash came out" --provider azure
"""

import argparse
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.azure_provider import AzureProvider
from app.ai.fake_provider import FakeProvider
from app.db.models import Customer
from app.db.session import engine
from app.schemas.ticket import TicketCreate
from app.services.ticket_pipeline import create_ticket


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one ticket through the pipeline.")
    parser.add_argument("subject")
    parser.add_argument("description")
    parser.add_argument("--product", default="other")
    parser.add_argument(
        "--mode", default="normal", choices=["normal", "slow", "timeout", "quota", "invalid_output"]
    )
    parser.add_argument("--provider", default="fake", choices=["fake", "azure"])
    args = parser.parse_args()
    provider = (
        AzureProvider()
        if args.provider == "azure"
        else FakeProvider(mode=args.mode, slow_seconds=2)
    )
    logging.getLogger().setLevel(logging.WARNING)  # hide the per-stage log lines here

    with engine.connect() as connection:
        transaction = connection.begin()
        db = Session(bind=connection, join_transaction_mode="create_savepoint")
        customer = db.scalar(select(Customer).order_by(Customer.customer_id))
        data = TicketCreate(
            product=args.product, subject=args.subject, description=args.description
        )
        ticket = create_ticket(db, customer, data, provider)
        run = ticket.ai_runs[-1]

        print(f"\nTicket     : {ticket.ticket_id} for {customer.full_name} (not saved)")
        print(f"Redacted   : {ticket.redacted_description}")
        print(f"Intent     : {ticket.intent}   Sentiment: {ticket.sentiment}")
        print(f"Priority   : {ticket.priority}  ({ticket.priority_reason})")
        print(f"Confidence : {ticket.confidence_level}  {ticket.confidence_reasons}")
        print(f"Status     : {ticket.status}")
        print(f"Sources    : {[(s.kb_doc_id, s.score) for s in ticket.sources]}")
        print(f"\nDraft ({ticket.draft_type}):\n{ticket.draft_reply}\n")
        print(f"AI run     : {run.status}  error={run.error_type}  {run.latency_ms} ms")
        print(
            f"Model      : {run.model_id}  prompt={run.prompt_version}  "
            f"tokens in/out={run.tokens_in}/{run.tokens_out}"
        )
        print(f"Trace ID   : {run.trace_id}")
        for event in run.trace_events:
            print(f"   {event.span_name:18} {event.duration_ms:6} ms  {event.status}")
        transaction.rollback()  # nothing is kept


if __name__ == "__main__":
    main()
