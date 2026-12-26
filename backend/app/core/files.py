"""Helpers for user-supplied files."""

import re
from pathlib import PurePosixPath
from urllib.parse import quote

from fastapi import Response


def safe_filename(name: str) -> str:
    """The bare file name, without folders or control characters, at most 255 characters."""
    base = PurePosixPath(name.replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    if len(base) > 255:
        suffix = PurePosixPath(base).suffix[:10]
        base = base[: 255 - len(suffix)] + suffix
    return base


def download(data: bytes, filename: str) -> Response:
    """Send a stored file as a download; it is never rendered on our own origin."""
    return Response(
        data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}"},
    )
