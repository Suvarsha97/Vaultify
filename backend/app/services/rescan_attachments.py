"""Scan every attachment that is still waiting ("pending"): older files, and files that
arrived while the scanner was down.

Run from the backend folder (ClamAV must be running):
    python -m app.services.rescan_attachments
"""

from collections import Counter

from sqlalchemy import select

from app.db.models import TicketAttachment
from app.db.session import SessionLocal
from app.services.attachments import ensure_scanned


def main() -> None:
    results: Counter = Counter()
    with SessionLocal() as db:
        pending = db.scalars(
            select(TicketAttachment).where(TicketAttachment.scan_status == "pending")
        ).all()
        for attachment in pending:
            results[ensure_scanned(db, attachment)] += 1
    print(
        f"Scanned {sum(results.values())} pending file(s): {results['clean']} clean, "
        f"{results['infected']} infected (blocked), {results['pending']} still pending "
        "(scanner unavailable or file missing)."
    )


if __name__ == "__main__":
    main()
