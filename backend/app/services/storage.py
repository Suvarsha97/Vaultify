"""Safe storage for customer uploads (receipts, statements, screenshots, short videos, audio).

Every file is checked by its real content, not just its name:
  - allowed types only: PNG, JPG, PDF, DOC, DOCX, MP3, MP4
  - the extension, the browser's declared type and the file's first bytes must all agree
  - size limit per file, at most 5 files per request
  - Word files with macros are refused; DOCX files are checked against "zip bombs"
  - PDFs with JavaScript, launch actions or embedded files are refused

Files are saved under a random server-made name (the customer's file name is only shown,
never used as a path) in one of two places:
  - Azure Blob Storage (private container) when AZURE_STORAGE_CONNECTION_STRING is set,
    so both developers and any server see the same files;
  - data/uploads/<ticket_id>/ on this computer otherwise (and always in tests).
Only the file's details and storage reference go into the database.
"""

import io
import re
import unicodedata
import uuid
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import ROOT_DIR, get_settings

MAX_FILES = 5
CHUNK = 1024 * 1024  # read uploads 1 MB at a time
BLOB_PREFIX = "blob:"  # storage references that live in Azure Blob Storage
QUARANTINE_DIR = "_quarantine"  # local quarantine folder inside data/uploads

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# Extension -> the type Vaultify stores, plus the types a browser may declare for it.
ALLOWED_TYPES = {
    ".png": ("image/png", {"image/png"}),
    ".jpg": ("image/jpeg", {"image/jpeg", "image/jpg", "image/pjpeg"}),
    ".jpeg": ("image/jpeg", {"image/jpeg", "image/jpg", "image/pjpeg"}),
    ".pdf": ("application/pdf", {"application/pdf", "application/x-pdf"}),
    ".mp4": ("video/mp4", {"video/mp4"}),
    ".mp3": ("audio/mpeg", {"audio/mpeg", "audio/mp3", "audio/x-mpeg", "audio/mpeg3"}),
    ".doc": ("application/msword", {"application/msword"}),
    ".docx": (DOCX, {DOCX}),
}
UNKNOWN_DECLARED = {"", "application/octet-stream"}  # some browsers send no specific type
ACCEPTED_LABEL = "PNG, JPG, PDF, DOC, DOCX, MP3 and MP4"

# Zip-bomb limits for DOCX (a DOCX is a zip archive).
DOCX_MAX_ENTRIES = 1000
DOCX_MAX_UNPACKED = 100 * 1024 * 1024  # 100 MB once unpacked
DOCX_MAX_RATIO = 100  # unpacked size at most 100 times the packed size

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # legacy Office (DOC) files
VBA_MARKERS = ("_VBA_PROJECT".encode("utf-16-le"), "Macros".encode("utf-16-le"))
PDF_ACTIVE = (b"/JavaScript", b"/Launch", b"/EmbeddedFile")


def _detect_type(data: bytes) -> str | None:
    head = data[:16]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"%PDF"):
        return "application/pdf"
    if len(head) >= 8 and head[4:8] == b"ftyp":
        return "video/mp4"
    if head.startswith(b"ID3") or (len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "audio/mpeg"
    if head.startswith(OLE_MAGIC):
        return "application/msword"
    if head.startswith(b"PK\x03\x04"):
        return DOCX  # confirmed below by looking inside the archive
    return None


def safe_display_name(raw: str | None) -> str:
    """The customer's file name, made harmless for display: no folders, no control or odd
    characters, at most 120 characters. It is never used to build a storage path."""
    name = Path((raw or "file").replace("\\", "/")).name
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"[^\w.\- ()]", "_", name).strip(" .") or "file"
    stem, suffix = Path(name).stem[:100], Path(name).suffix[:10]
    return f"{stem}{suffix}"


def _check_docx(name: str, data: bytes) -> None:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        entries = archive.infolist()
    except zipfile.BadZipFile as error:
        raise HTTPException(415, f"'{name}' is not a valid DOCX file") from error
    names = {entry.filename for entry in entries}
    if "[Content_Types].xml" not in names or "word/document.xml" not in names:
        raise HTTPException(415, f"'{name}' is not a real DOCX file")
    if any(n.lower().endswith("vbaproject.bin") for n in names):
        raise HTTPException(415, f"'{name}' contains macros. Please remove them or send a PDF.")
    unpacked = sum(entry.file_size for entry in entries)
    if (
        len(entries) > DOCX_MAX_ENTRIES
        or unpacked > DOCX_MAX_UNPACKED
        or unpacked > DOCX_MAX_RATIO * max(len(data), 1)
    ):
        raise HTTPException(415, f"'{name}' was refused: its compressed content is unsafe")


def _check_content(name: str, content_type: str, data: bytes) -> None:
    """Deeper checks for file types that can carry active content."""
    if content_type == DOCX:
        _check_docx(name, data)
    elif content_type == "application/msword":
        if any(marker in data for marker in VBA_MARKERS):
            raise HTTPException(415, f"'{name}' contains macros. Please remove them or send a PDF.")
    elif content_type == "application/pdf":
        if any(marker in data for marker in PDF_ACTIVE):
            raise HTTPException(
                415,
                f"'{name}' contains scripts or embedded files, which are not accepted. "
                "Please print it to a new PDF and try again.",
            )


@dataclass(frozen=True)
class ValidatedUpload:
    file_name: str  # the customer's file name, made safe for display only
    content_type: str
    data: bytes


def validate_uploads(files: list[UploadFile]) -> list[ValidatedUpload]:
    """Check every file before anything is saved; reject the whole request if one is bad."""
    if len(files) > MAX_FILES:
        raise HTTPException(422, f"At most {MAX_FILES} files")

    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    checked = []
    for upload in files:
        name = safe_display_name(upload.filename)
        extension = Path(name).suffix.lower()
        if extension not in ALLOWED_TYPES:
            raise HTTPException(415, f"'{name}': only {ACCEPTED_LABEL} files are accepted")
        expected, declared_ok = ALLOWED_TYPES[extension]
        declared = (upload.content_type or "").split(";")[0].strip().lower()
        if declared not in declared_ok and declared not in UNKNOWN_DECLARED:
            raise HTTPException(
                415, f"'{name}' was sent as {declared}, not a real {extension[1:].upper()}"
            )

        data = bytearray()
        while chunk := upload.file.read(CHUNK):
            data.extend(chunk)
            if len(data) > max_bytes:
                raise HTTPException(
                    413, f"'{name}' is larger than {get_settings().max_upload_mb} MB"
                )
        if not data:
            raise HTTPException(422, f"'{name}' is empty")
        if _detect_type(bytes(data)) != expected:
            raise HTTPException(
                415, f"'{name}' does not look like a real {extension[1:].upper()} file"
            )
        _check_content(name, expected, bytes(data))
        checked.append(ValidatedUpload(name, expected, bytes(data)))
    return checked


# ---------------------------------------------------------------------------
# Where files live: Azure Blob Storage, or this computer
# ---------------------------------------------------------------------------
def using_blob_storage() -> bool:
    settings = get_settings()
    if settings.storage_backend == "local":
        return False
    return bool(settings.azure_storage_connection_string)


@lru_cache
def _blob_service(connection_string: str):
    from azure.storage.blob import BlobServiceClient  # only needed when Azure is used

    return BlobServiceClient.from_connection_string(connection_string)


def _container(name: str):
    return _blob_service(get_settings().azure_storage_connection_string).get_container_client(name)


def upload_root() -> Path:
    path = Path(get_settings().upload_dir)
    return path if path.is_absolute() else ROOT_DIR / path


def _new_name(ticket_id: str, file_name: str) -> str:
    return f"{ticket_id}/{uuid.uuid4().hex}{Path(file_name).suffix.lower()}"


def save_upload(ticket_id: str, upload: ValidatedUpload, quarantine: bool = False) -> str:
    """Store the file under a random name; return its storage reference.

    quarantine=True puts it in the quarantine area, where nothing can be downloaded."""
    settings = get_settings()
    name = _new_name(ticket_id, upload.file_name)
    if using_blob_storage():
        container = (
            settings.blob_container_quarantine
            if quarantine
            else settings.blob_container_attachments
        )
        _container(container).upload_blob(name, upload.data, overwrite=False)
        return f"{BLOB_PREFIX}{container}/{name}"
    path = upload_root() / (f"{QUARANTINE_DIR}/{name}" if quarantine else name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(upload.data)
    try:
        return path.relative_to(ROOT_DIR).as_posix()
    except ValueError:
        return path.as_posix()  # an upload folder outside the project (used in tests)


def is_quarantined(storage_path: str) -> bool:
    if storage_path.startswith(BLOB_PREFIX):
        return storage_path.startswith(f"{BLOB_PREFIX}{get_settings().blob_container_quarantine}/")
    return f"/{QUARANTINE_DIR}/" in f"/{storage_path}"


def _blob_parts(reference: str) -> tuple[str, str] | None:
    container, _, name = reference[len(BLOB_PREFIX) :].partition("/")
    if not container or not name or ".." in name.split("/"):
        return None
    return container, name


def resolve_stored_path(storage_path: str) -> Path | None:
    """A local stored path as a file path, refusing anything outside the upload folder."""
    if storage_path.startswith(BLOB_PREFIX):
        return None
    path = Path(storage_path)
    path = (path if path.is_absolute() else ROOT_DIR / path).resolve()
    root = upload_root().resolve()
    if root not in path.parents or not path.is_file():
        return None
    return path


def read_stored(storage_path: str) -> bytes | None:
    """The file's bytes, from Blob Storage or this computer (None if it is not there)."""
    if storage_path.startswith(BLOB_PREFIX):
        parts = _blob_parts(storage_path)
        if parts is None or not get_settings().azure_storage_connection_string:
            return None
        try:
            return _container(parts[0]).download_blob(parts[1]).readall()
        except Exception:  # missing blob or storage unreachable: reported as unavailable
            return None
    path = resolve_stored_path(storage_path)
    return path.read_bytes() if path else None


def delete_stored(storage_path: str) -> None:
    """Remove a stored file (used to clean up after a failed request)."""
    if storage_path.startswith(BLOB_PREFIX):
        parts = _blob_parts(storage_path)
        if parts and get_settings().azure_storage_connection_string:
            try:
                _container(parts[0]).delete_blob(parts[1])
            except Exception:
                pass
        return
    path = resolve_stored_path(storage_path)
    if path:
        path.unlink(missing_ok=True)
