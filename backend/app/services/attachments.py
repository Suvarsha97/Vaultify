"""Uploads go through quarantine and a malware scan before anyone can open them.

    upload -> checks (type, signature, size, macros...) -> QUARANTINE -> ClamAV scan
        clean     -> moved to the attachments store, status "clean" (can be downloaded)
        infected  -> stays isolated in quarantine; the upload is refused; security event
        error     -> stays in quarantine, status "pending" (nobody can download it);
                     scanned again when someone opens it, or with the rescan command

Nobody, customer or staff, can download a file that is not "clean".
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db.models import TicketAttachment
from app.services import malware_scan, security_log, storage


class InfectedFileError(Exception):
    def __init__(self, file_name: str, signature: str):
        super().__init__(file_name)
        self.file_name = file_name
        self.signature = signature


def store_upload(ticket_id: str, upload: storage.ValidatedUpload) -> tuple[str, str, str]:
    """Quarantine, scan and (if clean) release one file.

    Returns (storage reference, scan status, scan detail). Raises InfectedFileError for a
    threat; the file then stays isolated in quarantine and is never released.
    """
    quarantined = storage.save_upload(ticket_id, upload, quarantine=True)
    result = malware_scan.scan_bytes(upload.data)
    if result.status == "infected":
        raise InfectedFileError(upload.file_name, result.detail)
    if result.clean:
        released = storage.save_upload(ticket_id, upload)
        storage.delete_stored(quarantined)
        return released, "clean", ""
    return quarantined, "pending", result.detail


def ensure_scanned(db: Session, attachment: TicketAttachment) -> str:
    """Scan a "pending" attachment again; returns its (possibly new) scan status."""
    if attachment.scan_status != "pending":
        return attachment.scan_status
    data = storage.read_stored(attachment.storage_path)
    if data is None:
        return "pending"
    result = malware_scan.scan_bytes(data)
    now = datetime.now(timezone.utc)
    if result.status == "error":
        attachment.scan_result = result.detail
        db.commit()
        return "pending"
    upload = storage.ValidatedUpload(attachment.file_name, attachment.content_type, data)
    old = attachment.storage_path
    if result.clean:
        if storage.is_quarantined(old):
            attachment.storage_path = storage.save_upload(attachment.ticket_id, upload)
        attachment.scan_status, attachment.scan_result = "clean", ""
    else:
        if not storage.is_quarantined(old):  # an older file: isolate it now
            attachment.storage_path = storage.save_upload(
                attachment.ticket_id, upload, quarantine=True
            )
        attachment.scan_status, attachment.scan_result = "infected", result.detail
        record_infection(db, attachment.ticket_id, attachment.file_name, result.detail)
    attachment.scanned_at = now
    db.commit()
    if attachment.storage_path != old:
        storage.delete_stored(old)
    return attachment.scan_status


def record_infection(db: Session, ticket_id: str, file_name: str, signature: str) -> None:
    security_log.record(
        db,
        "malware_detected",
        "blocked",
        details={"ticket_id": ticket_id, "file_name": file_name, "signature": signature},
    )
