"""Check the malware scanner: is ClamAV running, and does it catch the EICAR test file?

Run from the backend folder (ClamAV must be running, see app/services/malware_scan.py):
    python -m app.services.check_scanner

EICAR is the industry-standard, harmless antivirus test string. It is built in memory
here and never written to disk, so Windows Defender does not quarantine anything.
"""

import io
import zipfile

from app.core.config import get_settings
from app.services import malware_scan


def _eicar() -> bytes:
    # Built from two halves so this source file never contains the full test string.
    return ("X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + "EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*").encode()


def _docx_with(inner: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
        archive.writestr("word/media/test.com", inner)
    return buffer.getvalue()


def main() -> None:
    settings = get_settings()
    print(f"Scanner: {settings.malware_scanner} at {settings.clamav_host}:{settings.clamav_port}")
    if not malware_scan.ping():
        raise SystemExit(
            "  [FAIL] ClamAV is not reachable. Start it with:\n"
            "         docker start vaultify-clamav   (or the docker run command in the guide)\n"
            "         It can take a few minutes after the first start to load its signatures."
        )
    print("  [ OK ] ClamAV answers")
    checks = [
        ("a clean PDF", b"%PDF-1.7\n%%EOF", "clean"),
        ("the EICAR test file", _eicar(), "infected"),
        ("EICAR hidden inside a DOCX", _docx_with(_eicar()), "infected"),
    ]
    for label, data, expected in checks:
        result = malware_scan.scan_bytes(data)
        mark = "OK" if result.status == expected else "FAIL"
        print(f"  [{mark:>4}] {label}: {result.status} {result.detail}".rstrip())
        if result.status != expected:
            raise SystemExit("Scanner check failed.")
    print("All good: clean files pass and the test virus is caught.")


if __name__ == "__main__":
    main()
