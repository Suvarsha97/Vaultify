"""File uploads: real-content checks, macros, zip bombs, unsafe names, and both storage places."""

import io
import zipfile

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from app.core.config import get_settings
from app.services import storage

PDF = b"%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 64
DOC = storage.OLE_MAGIC + b"\x00" * 512


def _docx(extra: dict | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
        for name, content in (extra or {}).items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _file(name, data, content_type="application/octet-stream"):
    return UploadFile(
        file=io.BytesIO(data), filename=name, headers=Headers({"content-type": content_type})
    )


def _rejected(name, data, content_type="application/octet-stream") -> str:
    with pytest.raises(HTTPException) as error:
        storage.validate_uploads([_file(name, data, content_type)])
    return error.value.detail


@pytest.mark.parametrize(
    ("name", "data", "expected"),
    [
        ("statement.pdf", PDF, "application/pdf"),
        ("screenshot.png", PNG, "image/png"),
        ("call.mp3", MP3, "audio/mpeg"),
        ("letter.doc", DOC, "application/msword"),
        ("letter.docx", _docx(), storage.DOCX),
    ],
)
def test_every_allowed_type_is_accepted(name, data, expected):
    [upload] = storage.validate_uploads([_file(name, data)])
    assert upload.content_type == expected


def test_a_renamed_file_is_refused():
    assert "does not look like a real MP3" in _rejected("song.mp3", PNG)


def test_a_wrong_declared_type_is_refused():
    assert "was sent as image/png" in _rejected("statement.pdf", PDF, "image/png")


def test_other_extensions_are_refused():
    assert "only PNG, JPG, PDF, DOC, DOCX, MP3 and MP4" in _rejected("tool.exe", b"MZ\x90\x00")


def test_word_files_with_macros_are_refused():
    assert "macros" in _rejected("invoice.docx", _docx({"word/vbaProject.bin": b"x"}))
    macro_doc = DOC + "_VBA_PROJECT".encode("utf-16-le")
    assert "macros" in _rejected("invoice.doc", macro_doc)


def test_zip_bombs_are_refused():
    bomb = _docx({"word/media/big.bin": b"\x00" * (20 * 1024 * 1024)})  # 20 MB of zeros
    assert "unsafe" in _rejected("report.docx", bomb)


def test_pdfs_with_scripts_are_refused():
    assert "scripts or embedded files" in _rejected(
        "statement.pdf", PDF + b"<< /S /JavaScript /JS (app.alert(1)) >>"
    )


def test_oversized_files_are_refused(monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    with pytest.raises(HTTPException) as error:
        storage.validate_uploads([_file("big.pdf", PDF + b"\x00" * (2 * 1024 * 1024))])
    assert error.value.status_code == 413


def test_unsafe_names_are_cleaned_and_never_used_as_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    [upload] = storage.validate_uploads([_file("../../etc/<script>passwd.pdf", PDF)])
    assert upload.file_name == "_script_passwd.pdf"
    first = storage.save_upload("VLT-2026-0001", upload)
    second = storage.save_upload("VLT-2026-0001", upload)  # the same name twice
    assert first != second  # never overwrites
    for reference in (first, second):
        path = storage.resolve_stored_path(reference)
        assert path is not None and tmp_path in path.parents and "passwd" not in path.name


def test_paths_outside_the_upload_folder_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    assert storage.resolve_stored_path("../../backend/.env") is None
    assert storage.read_stored("/etc/passwd") is None


class FakeContainer:
    """Stands in for an Azure Blob container (no network, no cost)."""

    def __init__(self):
        self.blobs = {}

    def upload_blob(self, name, data, overwrite=False):
        assert not overwrite and name not in self.blobs
        self.blobs[name] = data

    def download_blob(self, name):
        data = self.blobs[name]
        return type("Download", (), {"readall": lambda self: data})()

    def delete_blob(self, name):
        del self.blobs[name]


def test_blob_storage_saves_reads_and_deletes(monkeypatch):
    container = FakeContainer()
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_backend", "auto")
    monkeypatch.setattr(settings, "azure_storage_connection_string", "UseDevelopmentStorage=true")
    monkeypatch.setattr(storage, "_container", lambda name: container)

    [upload] = storage.validate_uploads([_file("statement.pdf", PDF)])
    reference = storage.save_upload("VLT-2026-0001", upload)
    assert reference.startswith("blob:attachments/VLT-2026-0001/") and reference.endswith(".pdf")
    assert storage.resolve_stored_path(reference) is None  # never a local path
    assert storage.read_stored(reference) == PDF
    storage.delete_stored(reference)
    assert storage.read_stored(reference) is None
    assert storage.read_stored("blob:attachments/../secrets") is None
