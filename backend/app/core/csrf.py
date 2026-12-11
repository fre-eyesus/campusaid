"""Double-submit CSRF protection (ARCHITECTURE.md D3).

Unsafe requests (POST/PUT/PATCH/DELETE) to /api/ must send an X-CSRF-Token header equal
to the ca_csrf cookie. Endpoints that run before a session exists are exempt; they don't
act on a cookie-authenticated identity, so a cross-site form gains nothing from them.
"""

import json

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.cookies import CSRF_COOKIE
from app.core.errors import error_body
from app.core.security import tokens_match

SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}
EXEMPT_PATHS = {
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/forgot-password",
    "/api/v1/auth/reset-password",
}


def _cookie(scope: Scope, name: str) -> str | None:
    for key, value in scope["headers"]:
        if key == b"cookie":
            raw: str = value.decode("latin-1")
            for part in raw.split(";"):
                k, _, v = part.strip().partition("=")
                if k == name:
                    return v
    return None


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope["headers"]:
        if key == name:
            decoded: str = value.decode("latin-1")
            return decoded
    return None


class CSRFMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] in SAFE_METHODS
            or not scope["path"].startswith("/api/")
            or scope["path"] in EXEMPT_PATHS
        ):
            await self.app(scope, receive, send)
            return

        cookie = _cookie(scope, CSRF_COOKIE)
        header = _header(scope, b"x-csrf-token")
        if cookie and header and tokens_match(cookie, header):
            await self.app(scope, receive, send)
            return

        body = json.dumps(
            error_body("CSRF_FAILED", "Your session could not be verified. Refresh and try again.")
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
