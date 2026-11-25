"""Move attachments saved on this computer (data/uploads) into Azure Blob Storage.

Run from the backend folder, on the laptop that holds the files:
    python -m app.services.move_uploads_to_blob

Safe to run again: attachments already in Blob Storage are skipped, and a local file is
only deleted after its copy in Blob Storage has been read back and matches.
"""

from sqlalchemy import select

from app.db.models import TicketAttachment
from app.db.session import SessionLocal
from app.services import storage


def main() -> None:
    if not storage.using_blob_storage():
        raise SystemExit("Set AZURE_STORAGE_CONNECTION_STRING in .env first.")
    moved = missing = 0
    with SessionLocal() as db:
        attachments = db.scalars(
            select(TicketAttachment).where(
                TicketAttachment.storage_path.not_like(f"{storage.BLOB_PREFIX}%")
            )
        ).all()
        for attachment in attachments:
            data = storage.read_stored(attachment.storage_path)
            if data is None:
                missing += 1  # not on this computer (e.g. demo data or another laptop)
                continue
            upload = storage.ValidatedUpload(attachment.file_name, attachment.content_type, data)
            reference = storage.save_upload(attachment.ticket_id, upload)
            if storage.read_stored(reference) != data:
                raise SystemExit(f"Copy check failed for attachment {attachment.attachment_id}")
            old_path = attachment.storage_path
            attachment.storage_path = reference
            db.commit()
            storage.delete_stored(old_path)
            moved += 1
    print(f"Moved {moved} file(s) to Azure Blob Storage; {missing} not found on this computer.")


if __name__ == "__main__":
    main()
