"""For demos: five different customers report the same debit card problem within a minute,
so Smart Incident Detection finds a suspected incident. Uses the real ticket pipeline
(AI triage and drafts) for each ticket, then the incident check.

Run from the backend folder:
    python -m app.services.demo_incident
"""

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Customer, CustomerProfile
from app.db.session import SessionLocal
from app.schemas.ticket import TicketCreate
from app.services import incident_engine
from app.services.ticket_pipeline import create_ticket

REPORTS = [
    (
        "Debit card declined at shops",
        "My debit card is getting declined at every shop since morning.",
    ),
    ("Card payment failing", "Cannot make POS payments with my debit card, it says declined."),
    (
        "Debit card not working",
        "My debit card is not working at stores today, payment fails each time.",
    ),
    (
        "Card declined at petrol pump",
        "Debit card payments are failing at the supermarket and petrol pump.",
    ),
    (
        "Card not working in shops",
        "Card payments keep failing at shops, my debit card gets declined.",
    ),
]


def main() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        customers = db.scalars(
            select(Customer)
            .join(CustomerProfile, CustomerProfile.customer_id == Customer.customer_id)
            .where(Customer.email_verified.is_(True))
            .order_by(Customer.customer_id)
            .limit(len(REPORTS))
        ).all()
        if len(customers) < settings.incident_min_customers:
            raise SystemExit(
                f"Needs {settings.incident_min_customers} verified customers with profiles."
            )
        embedder = incident_engine.get_embedder()
        incident, ids = None, []
        for customer, (subject, description) in zip(customers, REPORTS, strict=False):
            ticket = create_ticket(
                db,
                customer,
                TicketCreate(product="cards", subject=subject, description=description),
            )
            ids.append(ticket.ticket_id)
            incident = incident_engine.process_ticket(db, ticket.ticket_id, embedder) or incident
            db.commit()
            print(f"  {ticket.ticket_id} from {customer.full_name}: {subject}")
        if incident:
            print(f"\nSuspected incident {incident.incident_id}: {incident.title}")
            print(f"  {incident.ticket_count} tickets · status {incident.status.value}")
        else:
            vectors = [
                incident_engine._unit(db.get(incident_engine.TicketEmbedding, t).vector)
                for t in ids
            ]
            sims = [float(vectors[-1] @ v) for v in vectors[:-1]]
            print(
                f"\nNo incident: the similarity threshold is {settings.incident_similarity}, "
                f"but these tickets scored {min(sims):.2f}-{max(sims):.2f} against the last one."
                "\nRun python -m app.eval.incident_calibration and set INCIDENT_SIMILARITY."
            )


if __name__ == "__main__":
    main()
