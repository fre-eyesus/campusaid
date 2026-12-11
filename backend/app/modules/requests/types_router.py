"""Transcript request types: active list for everyone signed in, full CRUD for admins."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, status
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DB, AdminUser, ClientIP, CurrentUser
from app.core.errors import ConflictError, NotFoundError
from app.modules.audit.service import AuditAction, record
from app.modules.requests.models import TranscriptRequestType
from app.modules.users.schemas import StrictInput

router = APIRouter(tags=["transcript request types"])


def _clean(value: str) -> str:
    value = " ".join(value.split())
    if len(value) < 3:
        raise ValueError("Use at least 3 characters.")
    return value


TypeName = Annotated[str, Field(max_length=120), AfterValidator(_clean)]


class RequestTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    is_active: bool
    created_at: datetime


class RequestTypeCreate(StrictInput):
    name: TypeName
    description: Annotated[str | None, Field(max_length=1000)] = None


class RequestTypeUpdate(StrictInput):
    name: TypeName | None = None
    description: Annotated[str | None, Field(max_length=1000)] = None
    is_active: bool | None = None


def _check_unique(db: Session, name: str, exclude: uuid.UUID | None = None) -> None:
    query = select(TranscriptRequestType.id).where(TranscriptRequestType.name == name)
    if exclude:
        query = query.where(TranscriptRequestType.id != exclude)
    if db.scalar(query):
        raise ConflictError("A request type with this name already exists.")


@router.get("/transcript-request-types", response_model=list[RequestTypeOut])
def list_active_types(_: CurrentUser, db: DB) -> list[TranscriptRequestType]:
    return list(
        db.scalars(
            select(TranscriptRequestType)
            .where(TranscriptRequestType.is_active.is_(True))
            .order_by(TranscriptRequestType.name)
        )
    )


@router.get("/admin/transcript-request-types", response_model=list[RequestTypeOut])
def list_all_types(_: AdminUser, db: DB) -> list[TranscriptRequestType]:
    return list(db.scalars(select(TranscriptRequestType).order_by(TranscriptRequestType.name)))


@router.post(
    "/admin/transcript-request-types",
    response_model=RequestTypeOut,
    status_code=status.HTTP_201_CREATED,
)
def create_type(
    body: RequestTypeCreate, actor: AdminUser, db: DB, ip: ClientIP
) -> TranscriptRequestType:
    _check_unique(db, body.name)
    item = TranscriptRequestType(name=body.name, description=body.description)
    db.add(item)
    db.flush()
    record(
        db,
        AuditAction.REQUEST_TYPE_CREATED,
        actor_id=actor.id,
        entity_type="transcript_request_type",
        entity_id=item.id,
        details={"name": item.name},
        ip_address=ip,
    )
    db.commit()
    db.refresh(item)
    return item


@router.patch("/admin/transcript-request-types/{type_id}", response_model=RequestTypeOut)
def update_type(
    type_id: uuid.UUID, body: RequestTypeUpdate, actor: AdminUser, db: DB, ip: ClientIP
) -> TranscriptRequestType:
    item = db.get(TranscriptRequestType, type_id)
    if item is None:
        raise NotFoundError("Request type not found.")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name"):
        _check_unique(db, changes["name"], exclude=item.id)
        item.name = changes["name"]
    if "description" in changes:
        item.description = changes["description"]
    if changes.get("is_active") is not None:
        item.is_active = changes["is_active"]
    record(
        db,
        AuditAction.REQUEST_TYPE_UPDATED,
        actor_id=actor.id,
        entity_type="transcript_request_type",
        entity_id=item.id,
        details={"fields": sorted(changes)},
        ip_address=ip,
    )
    db.commit()
    db.refresh(item)
    return item
