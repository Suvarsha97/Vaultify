"""Check the file storage settings: write, read and delete one small test file.

Run from the backend folder:
    python -m app.services.check_storage
"""

from app.core.config import get_settings
from app.services import storage


def main() -> None:
    settings = get_settings()
    if not storage.using_blob_storage():
        print("Storage: this computer (data/uploads). Set AZURE_STORAGE_CONNECTION_STRING in")
        print(".env to share files through Azure Blob Storage.")
        return
    print(f"Storage: Azure Blob Storage, container '{settings.blob_container_attachments}'")
    test = storage.ValidatedUpload("check.txt", "text/plain", b"Vaultify storage check")
    reference = storage.save_upload("storage-check", test)
    print(f"  [ OK ] wrote   {reference}")
    if storage.read_stored(reference) != test.data:
        raise SystemExit("  [FAIL] could not read the file back")
    print("  [ OK ] read it back")
    storage.delete_stored(reference)
    if storage.read_stored(reference) is not None:
        raise SystemExit("  [FAIL] could not delete the file")
    print("  [ OK ] deleted it")
    print("All good.")


if __name__ == "__main__":
    main()
