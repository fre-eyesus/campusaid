import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.api.deps import DB, CurrentUser
from app.core.pagination import Page, PageParams, page_params, paginate
from app.modules.notifications import service
from app.modules.notifications.models import Notification

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    message: str
    type: str
    related_entity_type: str | None
    related_entity_id: uuid.UUID | None
    is_read: bool
    created_at: datetime


class NotificationPage(Page[NotificationOut]):
    unread_count: int


class MarkAllReadResponse(BaseModel):
    updated: int


@router.get("", response_model=NotificationPage)
def list_notifications(
    user: CurrentUser,
    db: DB,
    pagination: Annotated[PageParams, Depends(page_params)],
    unread_only: bool = False,
) -> NotificationPage:
    items, total = paginate(db, service.list_query(user.id, unread_only=unread_only), pagination)
    return NotificationPage(
        items=[NotificationOut.model_validate(n) for n in items],
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
        unread_count=service.unread_count(db, user.id),
    )


# Declared before /{notification_id}/read so "read-all" is never parsed as an ID.
@router.patch("/read-all", response_model=MarkAllReadResponse)
def mark_all_read(user: CurrentUser, db: DB) -> MarkAllReadResponse:
    return MarkAllReadResponse(updated=service.mark_all_read(db, user.id))


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: uuid.UUID, user: CurrentUser, db: DB) -> Notification:
    return service.mark_read(db, user.id, notification_id)
