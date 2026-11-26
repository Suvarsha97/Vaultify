"""Vaultify's demo kit: every demo command behind one entry point.

Run from the backend folder (with the virtual environment active):

    python -m app.demo                       readiness check (the same as "status")
    python -m app.demo status                what is set up, what is missing, what to fix
    python -m app.demo accounts              who signs in where, for the demo
    python -m app.demo prepare               profiles for every customer + fresh alerts
    python -m app.demo alerts <email>        a shortfall alert for one customer
    python -m app.demo incident              five customers report the same card problem
    python -m app.demo check-ai              try the Azure chat, JSON and embedding calls

"status" and "accounts" only read. "prepare" is safe to repeat. "alerts" and "incident"
add simulated data to the database DATABASE_URL points at (the shared one, normally).
Nothing here ever deletes data: the only command that can is "python -m app.db.seed
--reset", and it is deliberately not part of the demo kit.
"""

import argparse
import sys

from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from app.core.config import get_settings

DEMO_PASSWORD = "Vaultify@123"  # the demo accounts' password (see the README)
OPEN = ("manual_triage", "draft_ready", "info_received", "escalated", "reopened")
WAITING = ("info_requested",)
DONE = ("approved", "rejected", "closed")


def _line(label: str, value, warn: bool = False) -> None:
    mark = "!" if warn else " "
    print(f" {mark} {label:<28} {value}")


def status() -> int:
    """Print what the demo needs and whether it is ready. Read-only."""
    from app.ai.vector_index import INDEX_FILE
    from app.db.migrate import current_revision, head_revision
    from app.db.models import Agent, Customer, Incident, Ticket
    from app.db.session import SessionLocal, check_database
    from app.services import incident_bulk

    settings = get_settings()
    todo: list[str] = []
    url = make_url(settings.database_url)
    where = "this computer" if url.host in ("localhost", "127.0.0.1") else url.host
    print("\nVaultify demo readiness\n")

    print("Database")
    if not check_database():
        _line("Connection", f"NOT reachable ({where})", warn=True)
        print("\n  Fix: start PostgreSQL, or add your IP to the Azure firewall, then try again.")
        return 1
    _line("Connection", f"OK ({where})")
    current, head = current_revision(), head_revision()
    behind = current != head
    _line("Schema", f"revision {current}" + (f" (latest is {head})" if behind else ""), behind)
    if behind:
        todo.append("python -m app.db.migrate")

    print("\nServices")
    azure = settings.ai_provider == "azure"
    _line("AI provider", "Azure OpenAI" if azure else "stand-in (fake)", not azure)
    if not azure:
        todo.append("Set AI_PROVIDER=azure in .env for the real AI, then restart uvicorn")
    index = INDEX_FILE.exists()
    _line("Policy search index", "built" if index else "missing (keyword search only)", not index)
    if azure and not index:
        todo.append("python -m app.ai.build_index")
    _line(
        "Email", "sent through Gmail" if settings.email_mode == "smtp" else "saved to data/outbox"
    )
    blob = settings.storage_backend != "local" and bool(settings.azure_storage_connection_string)
    _line("Attachments", "Azure Blob Storage" if blob else "this computer (data/uploads)")
    _line("Malware scanning", settings.malware_scanner)
    _line(
        "Incident rule",
        f">= {settings.incident_min_tickets} tickets from >= {settings.incident_min_customers} "
        f"customers in {settings.incident_window_minutes} min, similarity "
        f">= {settings.incident_similarity}",
    )

    with SessionLocal() as db:
        print("\nPeople")
        customers = db.scalar(
            select(func.count()).select_from(Customer).where(Customer.email_verified.is_(True))
        )
        staff = db.scalar(select(func.count()).select_from(Agent).where(Agent.is_active.is_(True)))
        _line("Verified customers", customers, customers < settings.incident_min_customers)
        _line("Active staff", staff, staff == 0)
        if customers < settings.incident_min_customers:
            todo.append("The incident demo needs more verified customers (python -m app.db.seed)")

        print("\nTickets")
        by_status = dict(
            db.execute(select(Ticket.status, func.count()).group_by(Ticket.status)).all()
        )

        def total(names):
            return sum(n for s, n in by_status.items() if s.value in names)

        _line("Waiting for staff", total(OPEN))
        _line("Waiting for the customer", total(WAITING))
        _line("Answered or closed", total(DONE))

        print("\nIncidents")
        groups = db.scalars(
            select(Incident).where(Incident.status.in_(("suspected", "confirmed", "resolved")))
        ).all()
        suspected = [i for i in groups if i.status.value == "suspected"]
        ready = []
        for incident in groups:
            if incident.status.value in ("confirmed", "resolved"):
                waiting = sum(m.can_reply for m in incident_bulk.group_tickets(db, incident))
                if waiting:
                    ready.append((incident, waiting))
        _line("Suspected (to confirm)", ", ".join(i.incident_id for i in suspected) or "none")
        _line(
            "Groups waiting for a reply",
            ", ".join(f"{i.incident_id} ({n} tickets)" for i, n in ready) or "none",
        )
        if not suspected and not ready:
            todo.append("python -m app.demo incident   (for the Incident Groups part of the demo)")

    print()
    if todo:
        print("Before the demo:")
        for step in todo:
            print(f"  - {step}")
        print()
        return 1
    print("Ready for the demo.\n")
    return 0


def accounts() -> int:
    from app.db.seed import AGENTS, CUSTOMERS

    print(f"\nDemo accounts (password for all: {DEMO_PASSWORD})\n")
    print("Staff - sign in at /staff/signin")
    for code, name, email, role in AGENTS:
        print(f"  {name:<14} {role.value:<7} {email}  ({code})")
    print("\nCustomers - sign in at /signin")
    for name, email in CUSTOMERS.values():
        print(f"  {name:<14} {email}")
    print(
        "\nTip: use one browser window per person (or a private window), so each keeps its "
        "own sign-in.\n"
    )
    return 0


def prepare() -> int:
    """Safe to repeat: a profile for every verified customer, then fresh financial alerts."""
    from app.services import financial_monitor
    from app.services.profiles import backfill

    backfill.main()
    financial_monitor.main()
    return status()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.demo", description="Vaultify demo commands (see docs/DEMO.md)."
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("status", help="readiness check (read-only)")
    commands.add_parser("accounts", help="the demo sign-ins")
    commands.add_parser("prepare", help="profiles for every customer and fresh alerts")
    alerts = commands.add_parser("alerts", help="a shortfall alert for one customer")
    alerts.add_argument("email", help="a verified customer's email")
    commands.add_parser("incident", help="five customers report the same card problem")
    commands.add_parser("check-ai", help="try the Azure OpenAI calls (needs AI_PROVIDER=azure)")
    args = parser.parse_args(argv)

    if args.command in (None, "status"):
        return status()
    if args.command == "accounts":
        return accounts()
    if args.command == "prepare":
        return prepare()
    if args.command == "alerts":
        from app.services import demo_alerts

        demo_alerts.main(args.email)
        return 0
    if args.command == "incident":
        from app.services import demo_incident

        demo_incident.main()
        print("\nNext: Staff Portal -> Incident Groups (see docs/DEMO.md, part 4).")
        return 0
    if args.command == "check-ai":
        from app.ai import check_azure

        return check_azure.main() or 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
