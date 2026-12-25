"""File validation and text extraction (PRD FR-015, FR-016 steps 2-4)."""

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.core.config import Settings

PDF_MIME = "application/pdf"
TXT_MIME = "text/plain"
MIME_BY_EXTENSION = {".pdf": PDF_MIME, ".txt": TXT_MIME}

# Fewer letters or digits than this in the whole file means there is nothing to search.
MIN_TEXT_CHARS = 20

_BACKEND_ROOT = Path(__file__).resolve().parents[3]
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0e-\x1f\x7f]")

PDF_ERRORS = {
    "encrypted": "This PDF is password-protected. Upload an unprotected copy.",
    "too_many_pages": "This PDF has too many pages (the limit is {max_pages}).",
    "too_complex": "This PDF is too complex to process. Try re-exporting it.",
    "corrupt": "This PDF is damaged or invalid and can't be read.",
}


class InvalidDocumentError(Exception):
    """The file can't be used. The message is safe to show to users."""


@dataclass(frozen=True)
class Page:
    """Text of one page. `number` is None for formats without pages."""

    number: int | None
    text: str


def detect_type(filename: str, data: bytes) -> str:
    """Return the MIME type when the extension and the actual content agree."""
    extension = PurePosixPath(filename.lower()).suffix
    mime = MIME_BY_EXTENSION.get(extension)
    if mime is None:
        raise InvalidDocumentError("Only PDF and TXT files are supported.")
    if not data:
        raise InvalidDocumentError("The file is empty.")
    is_pdf = data.startswith(b"%PDF-")
    if mime == PDF_MIME and not is_pdf:
        raise InvalidDocumentError("This file has a .pdf name but isn't a PDF.")
    if mime == TXT_MIME and is_pdf:
        raise InvalidDocumentError("This file has a .txt name but is a PDF. Rename it to .pdf.")
    return mime


def _extract_txt(data: bytes) -> list[Page]:
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidDocumentError("Text files must use UTF-8 encoding.") from None
    if _CONTROL_CHARS.search(content):
        raise InvalidDocumentError("This file contains binary data, not plain text.")
    return [Page(None, content)]


def _extract_pdf(data: bytes, settings: Settings) -> list[Page]:
    try:
        # Fixed command, no shell; the untrusted bytes only ever reach stdin.
        result = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "app.modules.ingestion.pdf_child",
                str(settings.max_pdf_pages),
            ],
            input=data,
            capture_output=True,
            timeout=settings.extraction_timeout_seconds,
            cwd=_BACKEND_ROOT,
            env={"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(_BACKEND_ROOT)},
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise InvalidDocumentError(PDF_ERRORS["too_complex"]) from None
    try:
        payload = json.loads(result.stdout) if result.returncode == 0 else {"error": "too_complex"}
    except ValueError:
        payload = {"error": "corrupt"}
    if "error" in payload:
        raise InvalidDocumentError(
            PDF_ERRORS[payload["error"]].format(max_pages=settings.max_pdf_pages)
        )
    return [
        # PostgreSQL text can't store NUL, and lone surrogates can't be encoded as UTF-8.
        Page(i, _CONTROL_CHARS.sub("", t).encode("utf-8", "ignore").decode("utf-8"))
        for i, t in enumerate(payload["pages"], start=1)
    ]


def extract_pages(data: bytes, mime: str, settings: Settings) -> list[Page]:
    pages = _extract_pdf(data, settings) if mime == PDF_MIME else _extract_txt(data)
    if sum(ch.isalnum() for page in pages for ch in page.text) < MIN_TEXT_CHARS:
        raise InvalidDocumentError(
            "No readable text was found. Scanned or image-only documents aren't supported."
            if mime == PDF_MIME
            else "The file contains no readable text."
        )
    return pages
