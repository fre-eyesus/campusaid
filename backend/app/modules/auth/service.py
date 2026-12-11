"""Authentication use cases: registration, login, session rotation, logout, password reset."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.email import Email, EmailSender
from app.core.errors import AppError, ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    password_needs_rehash,
    verify_password,
)
from app.modules.audit.service import AuditAction, record
from app.modules.auth.models import PasswordResetToken, RefreshToken
from app.modules.auth.schemas import RegisterRequest
from app.modules.users.models import User, UserRole

logger = logging.getLogger("campusaid.auth")

INVALID_CREDENTIALS = "Invalid email or password."


@dataclass(frozen=True)
class IssuedSession:
    user: User
    access_token: str
    refresh_token: str
    csrf_token: str


def _now() -> datetime:
    return datetime.now(UTC)


def register_student(db: Session, data: RegisterRequest, *, ip: str) -> User:
    conflicts: dict[str, str] = {}
    if db.scalar(select(User.id).where(User.email == data.email)):
        conflicts["email"] = "An account with this email already exists."
    if db.scalar(select(User.id).where(User.student_id == data.student_id)):
        conflicts["student_id"] = "This student ID is already registered."
    if conflicts:
        raise ConflictError("Some details are already in use.", details={"fields": conflicts})

    user = User(
        full_name=data.full_name,
        email=data.email,
        student_id=data.student_id,
        password_hash=hash_password(data.password),
        role=UserRole.STUDENT,  # Always student: never taken from input (PRD FR-001).
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        # A concurrent registration won the race.
        db.rollback()
        raise ConflictError("Some details are already in use.") from None
    record(
        db,
        AuditAction.REGISTERED,
        actor_id=user.id,
        entity_type="user",
        entity_id=user.id,
        ip_address=ip,
    )
    db.commit()
    return user


def authenticate(db: Session, *, email: str, password: str, ip: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(password, user.password_hash):
        record(
            db,
            AuditAction.LOGIN_FAILED,
            actor_id=user.id if user else None,
            entity_type="user",
            entity_id=user.id if user else None,
            # The attempted email is kept for investigating brute-force attempts.
            details={"email": email},
            ip_address=ip,
        )
        db.commit()
        raise UnauthorizedError(INVALID_CREDENTIALS, code="INVALID_CREDENTIALS")
    if not user.is_active:
        # The password was correct, so revealing the account state leaks nothing.
        raise AppError(
            "This account has been deactivated. Contact the university administrator.",
            code="ACCOUNT_INACTIVE",
            status_code=403,
        )
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = _now()
    record(
        db,
        AuditAction.LOGIN_SUCCEEDED,
        actor_id=user.id,
        entity_type="user",
        entity_id=user.id,
        ip_address=ip,
    )
    return user


def _issue(db: Session, user: User, settings: Settings, family_id: uuid.UUID) -> IssuedSession:
    access_token, _ = create_access_token(
        user_id=user.id,
        role=user.role.value,
        secret=settings.secret_key,
        ttl=timedelta(minutes=settings.access_token_ttl_minutes),
    )
    refresh_token = new_opaque_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            family_id=family_id,
            expires_at=_now() + timedelta(days=settings.refresh_token_ttl_days),
        )
    )
    return IssuedSession(
        user=user,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=new_opaque_token(),
    )


def start_session(db: Session, user: User, settings: Settings) -> IssuedSession:
    session = _issue(db, user, settings, family_id=uuid.uuid4())
    db.commit()
    return session


def _revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def revoke_all_sessions(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def rotate_session(
    db: Session, raw_refresh_token: str | None, settings: Settings, *, ip: str
) -> IssuedSession:
    expired = UnauthorizedError(
        "Your session has expired. Please sign in again.", code="SESSION_EXPIRED"
    )
    if not raw_refresh_token:
        raise expired

    token = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_refresh_token))
        .with_for_update()
    )
    if token is None:
        raise expired
    if token.rotated_at is not None:
        # An already-rotated token was replayed: assume theft and end every session in the family.
        _revoke_family(db, token.family_id)
        record(
            db,
            AuditAction.REFRESH_TOKEN_REUSE,
            actor_id=token.user_id,
            entity_type="user",
            entity_id=token.user_id,
            ip_address=ip,
        )
        db.commit()
        logger.warning("Refresh token reuse detected", extra={"user_id": str(token.user_id)})
        raise expired
    if token.revoked_at is not None or token.expires_at <= _now():
        raise expired

    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        _revoke_family(db, token.family_id)
        db.commit()
        raise expired

    token.revoked_at = token.rotated_at = _now()
    session = _issue(db, user, settings, family_id=token.family_id)
    db.commit()
    return session


def end_session(
    db: Session, raw_refresh_token: str | None, *, user_id: uuid.UUID | None, ip: str
) -> None:
    if raw_refresh_token:
        token = db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh_token))
        )
        if token is not None:
            _revoke_family(db, token.family_id)
            user_id = user_id or token.user_id
    if user_id is not None:
        record(
            db,
            AuditAction.LOGOUT,
            actor_id=user_id,
            entity_type="user",
            entity_id=user_id,
            ip_address=ip,
        )
    db.commit()


def request_password_reset(
    db: Session, *, email: str, settings: Settings, sender: EmailSender, ip: str
) -> None:
    """Always succeeds from the caller's point of view, so it can't reveal which emails exist."""
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active:
        return

    # Invalidate earlier unused links so only the newest one works.
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=_now())
    )
    raw = new_opaque_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=_now() + timedelta(minutes=settings.password_reset_ttl_minutes),
        )
    )
    record(
        db,
        AuditAction.PASSWORD_RESET_REQUESTED,
        actor_id=user.id,
        entity_type="user",
        entity_id=user.id,
        ip_address=ip,
    )
    db.commit()

    link = f"{settings.frontend_url.rstrip('/')}/reset-password#token={raw}"
    sender.send(
        Email(
            to=user.email,
            subject="Reset your CampusAid password",
            body=(
                f"Hello {user.full_name},\n\n"
                "We received a request to reset your CampusAid password. "
                f"Open this link within {settings.password_reset_ttl_minutes} minutes "
                "to choose a new one:\n\n"
                f"{link}\n\n"
                "If you didn't ask for this, you can ignore this email; your password won't change."
            ),
        )
    )


def reset_password(db: Session, *, raw_token: str, new_password: str, ip: str) -> None:
    token = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_token(raw_token))
        .with_for_update()
    )
    if token is None or token.used_at is not None or token.expires_at <= _now():
        raise AppError(
            "This reset link is invalid or has expired. Request a new one.",
            code="INVALID_RESET_TOKEN",
        )
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise AppError(
            "This reset link is invalid or has expired. Request a new one.",
            code="INVALID_RESET_TOKEN",
        )

    token.used_at = _now()
    user.password_hash = hash_password(new_password)
    # A password reset signs out every existing session.
    revoke_all_sessions(db, user.id)
    record(
        db,
        AuditAction.PASSWORD_RESET_COMPLETED,
        actor_id=user.id,
        entity_type="user",
        entity_id=user.id,
        ip_address=ip,
    )
    db.commit()
