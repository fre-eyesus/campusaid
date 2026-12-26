"""In-app notifications (PRD FR-027). `notify` joins the caller's transaction."""

import uuid

from sqlalchemy import Select, func, select, update
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.modules.notifications.models import Notification
from app.modules.users.models import User, UserRole


def notify(
    db: Session,
    *,
    user_id: uuid.UUID,
    title: str,
    message: str,
    type: str,
    related_entity_type: str | None = None,
    related_entity_id: uuid.UUID | None = None,
) -> Notification:
    notification = Notification(
        user_id=user_id,
        title=title[:160],
        message=message,
        type=type,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )
    db.add(notification)
    return notification


def active_admin_ids(db: Session, *, exclude: uuid.UUID | None = None) -> list[uuid.UUID]:
    ids = db.scalars(select(User.id).where(User.role == UserRole.ADMIN, User.is_active.is_(True)))
    return [i for i in ids if i != exclude]


def notify_system_problem(db: Session, *, title: str, message: str, type: str) -> None:
    """Tell administrators about a system problem, at most once until they've read it."""
    already_told = set(
        db.scalars(
            select(Notification.user_id).where(
                Notification.type == type, Notification.is_read.is_(False)
            )
        )
    )
    for admin_id in active_admin_ids(db):
        if admin_id not in already_told:
            notify(db, user_id=admin_id, title=title, message=message, type=type)


def list_query(user_id: uuid.UUID, *, unread_only: bool) -> Select[Notification]:
    query = (
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc(), Notification.id)
    )
    if unread_only:
        query = query.where(Notification.is_read.is_(False))
    return query


def unread_count(db: Session, user_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        )
        or 0
    )


def mark_read(db: Session, user_id: uuid.UUID, notification_id: uuid.UUID) -> Notification:
    # Scoped by owner: another user's notification ID is indistinguishable from a missing one.
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user_id
        )
    )
    if notification is None:
        raise NotFoundError("Notification not found.")
    notification.is_read = True
    db.commit()
    db.refresh(notification)
    return notification


def mark_all_read(db: Session, user_id: uuid.UUID) -> int:
    result = db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    db.commit()
    return int(result.rowcount)  # type: ignore[attr-defined]
