"""Safe storage for customer uploads (receipts, screenshots, short videos).

Files are checked by their actual content, not just their name, then saved under
data/uploads/<ticket_id>/ with a random name. Only their details go into the database.
"""

import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import ROOT_DIR, get_settings

MAX_FILES = 5
CHUNK = 1024 * 1024  # read uploads 1 MB at a time

# Allowed types: the file's first bytes ("magic number") must match its extension.
ALLOWED_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".pdf": "application/pdf",
    ".mp4": "video/mp4",
}


def _detect_type(head: bytes) -> str | None:
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"%PDF"):
        return "application/pdf"
    if len(head) >= 8 and head[4:8] == b"ftyp":
        return "video/mp4"
    return None


@dataclass(frozen=True)
class ValidatedUpload:
    file_name: str  # the customer's original name (display only)
    content_type: str
    data: bytes


def upload_root() -> Path:
    path = Path(get_settings().upload_dir)
    return path if path.is_absolute() else ROOT_DIR / path


def validate_uploads(files: list[UploadFile]) -> list[ValidatedUpload]:
    """Check every file before anything is saved; reject the whole request if one is bad."""
    if len(files) > MAX_FILES:
        raise HTTPException(422, f"At most {MAX_FILES} files")

    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    checked = []
    for upload in files:
        name = Path(upload.filename or "file").name[:200]  # drop any folder path
        extension = Path(name).suffix.lower()
        expected = ALLOWED_TYPES.get(extension)
        if expected is None:
            raise HTTPException(
                415,
                f"'{name}': only PNG, JPG, PDF and MP4 files are accepted",
            )

        data = bytearray()
        while chunk := upload.file.read(CHUNK):
            data.extend(chunk)
            if len(data) > max_bytes:
                raise HTTPException(
                    413,
                    f"'{name}' is larger than {get_settings().max_upload_mb} MB",
                )
        if not data:
            raise HTTPException(422, f"'{name}' is empty")
        if _detect_type(bytes(data[:16])) != expected:
            raise HTTPException(
                415,
                f"'{name}' does not look like a real {extension[1:].upper()} file",
            )
        checked.append(ValidatedUpload(name, expected, bytes(data)))
    return checked


def save_upload(ticket_id: str, upload: ValidatedUpload) -> str:
    """Write the file under a random name; return its path relative to the project root."""
    folder = upload_root() / ticket_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{Path(upload.file_name).suffix.lower()}"
    path.write_bytes(upload.data)
    try:
        return path.relative_to(ROOT_DIR).as_posix()
    except ValueError:
        return path.as_posix()  # an upload folder outside the project (used in tests)


def resolve_stored_path(storage_path: str) -> Path | None:
    """Turn a stored path back into a file path, refusing anything outside the upload folder."""
    path = Path(storage_path)
    path = (path if path.is_absolute() else ROOT_DIR / path).resolve()
    root = upload_root().resolve()
    if root not in path.parents or not path.is_file():
        return None
    return path
