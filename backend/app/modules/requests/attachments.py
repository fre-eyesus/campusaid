"""Supporting files on inquiries (PRD FR-019). They are stored and handed back, never opened
or processed by the server."""

import uuid
from dataclasses import dataclass
from pathlib import PurePosixPath

from fastapi import UploadFile, status

from app.core.config import Settings
from app.core.errors import AppError
from app.core.files import safe_filename

SIGNATURES = {
    ".pdf": b"%PDF-",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
}


@dataclass(frozen=True)
class Attachment:
    filename: str
    data: bytes

    def new_key(self) -> str:
        return f"inquiries/{uuid.uuid4()}{PurePosixPath(self.filename).suffix.lower()}"


def read_attachment(file: UploadFile, settings: Settings) -> Attachment:
    limit = settings.max_attachment_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise AppError(
            f"The attachment is too large. The limit is {settings.max_attachment_mb} MB.",
            code="PAYLOAD_TOO_LARGE",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )
    filename = safe_filename(file.filename or "")
    signature = SIGNATURES.get(PurePosixPath(filename.lower()).suffix)
    if signature is None or not data.startswith(signature):
        message = "Attach a PDF, PNG, or JPG file."
        raise AppError(
            message,
            code="INVALID_ATTACHMENT",
            status_code=422,
            details={"fields": [{"field": "attachment", "message": message}]},
        )
    return Attachment(filename, data)
