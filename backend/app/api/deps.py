"""Shared FastAPI dependencies: database, settings, current user, and access gates.

The backend is the only place permissions are enforced (PRD §3.4). Role and activity are
always read from the database, never trusted from the token, so role changes and
deactivations take effect on the next request.
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.cookies import ACCESS_COOKIE
from app.core.email import EmailSender
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.rate_limit import RateLimiter, client_ip
from app.core.security import InvalidTokenError, decode_access_token
from app.db.session import get_db
from app.modules.users.models import User, UserRole
from app.storage.backends import StorageBackend

DB = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def get_rate_limiter(request: Request) -> RateLimiter:
    limiter: RateLimiter = request.app.state.rate_limiter
    return limiter


def get_email_sender(request: Request) -> EmailSender:
    sender: EmailSender = request.app.state.email_sender
    return sender


def get_storage(request: Request) -> StorageBackend:
    storage: StorageBackend = request.app.state.storage
    return storage


def get_client_ip(request: Request) -> str:
    return client_ip(request)


Limiter = Annotated[RateLimiter, Depends(get_rate_limiter)]
Mailer = Annotated[EmailSender, Depends(get_email_sender)]
Storage = Annotated[StorageBackend, Depends(get_storage)]
ClientIP = Annotated[str, Depends(get_client_ip)]


def get_current_user(request: Request, db: DB, settings: AppSettings) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise UnauthorizedError("Please sign in to continue.", code="NOT_AUTHENTICATED")
    try:
        claims = decode_access_token(token, secret=settings.secret_key)
    except InvalidTokenError:
        raise UnauthorizedError(
            "Your session has expired. Please sign in again.", code="SESSION_EXPIRED"
        ) from None
    user = db.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Please sign in to continue.", code="NOT_AUTHENTICATED")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: UserRole) -> Callable[[User], User]:
    allowed = set(roles)

    def dependency(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise ForbiddenError("You don't have permission to do this.")
        return user

    return dependency


def require_permission(permission: str) -> Callable[[User], User]:
    def dependency(user: CurrentUser) -> User:
        if not user.has_permission(permission):
            raise ForbiddenError("You don't have permission to do this.")
        return user

    return dependency


AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]
StaffOrAdmin = Annotated[User, Depends(require_role(UserRole.STAFF, UserRole.ADMIN))]
StudentUser = Annotated[User, Depends(require_role(UserRole.STUDENT))]
DocumentManager = Annotated[User, Depends(require_permission("documents:manage"))]
