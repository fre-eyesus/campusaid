"""Session cookie names and helpers (ARCHITECTURE.md D2, D3)."""

from datetime import timedelta

from fastapi import Response

from app.core.config import Settings

ACCESS_COOKIE = "ca_access"
REFRESH_COOKIE = "ca_refresh"
CSRF_COOKIE = "ca_csrf"
CSRF_HEADER = "X-CSRF-Token"

# The refresh cookie is only sent to the auth endpoints that need it.
REFRESH_COOKIE_PATH = "/api/v1/auth"


def set_session_cookies(
    response: Response,
    *,
    settings: Settings,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
) -> None:
    secure = settings.secure_cookies
    access_age = int(timedelta(minutes=settings.access_token_ttl_minutes).total_seconds())
    refresh_age = int(timedelta(days=settings.refresh_token_ttl_days).total_seconds())

    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=access_age,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=refresh_age,
        httponly=True,
        secure=secure,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )
    # Readable by JavaScript on purpose: the frontend echoes it in the X-CSRF-Token header.
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=refresh_age,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookies(response: Response, *, settings: Settings) -> None:
    secure = settings.secure_cookies
    response.delete_cookie(ACCESS_COOKIE, path="/", secure=secure, httponly=True, samesite="lax")
    response.delete_cookie(
        REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, secure=secure, httponly=True, samesite="lax"
    )
    response.delete_cookie(CSRF_COOKIE, path="/", secure=secure, samesite="lax")
