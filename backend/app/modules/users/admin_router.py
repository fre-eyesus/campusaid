"""Administrator endpoints: users, departments, and the activity (audit) log."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select

from app.api.deps import DB, AdminUser, ClientIP
from app.core.pagination import Page, PageParams, page_params, paginate
from app.modules.audit.models import AuditLog
from app.modules.users import service
from app.modules.users.models import Department, User, UserRole
from app.modules.users.schemas import (
    AdminUserCreate,
    AdminUserUpdate,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    UserOut,
    UserStatusUpdate,
)

router = APIRouter(prefix="/admin", tags=["admin"])
Pagination = Annotated[PageParams, Depends(page_params)]


# ---- Users ----


@router.get("/users", response_model=Page[UserOut])
def list_users(
    _: AdminUser,
    db: DB,
    pagination: Pagination,
    q: Annotated[str | None, Query(max_length=100)] = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    department_id: uuid.UUID | None = None,
) -> Page[UserOut]:
    query = service.list_users_query(
        q=q, role=role, is_active=is_active, department_id=department_id
    )
    items, total = paginate(db, query, pagination)
    return Page(
        items=[UserOut.model_validate(u) for u in items],
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
    )


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: AdminUserCreate, actor: AdminUser, db: DB, ip: ClientIP) -> User:
    return service.create_user(db, actor, body, ip=ip)


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, _: AdminUser, db: DB) -> User:
    return service.get_user(db, user_id)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID, body: AdminUserUpdate, actor: AdminUser, db: DB, ip: ClientIP
) -> User:
    return service.update_user(db, actor, user_id, body, ip=ip)


@router.patch("/users/{user_id}/status", response_model=UserOut)
def set_user_status(
    user_id: uuid.UUID, body: UserStatusUpdate, actor: AdminUser, db: DB, ip: ClientIP
) -> User:
    return service.set_user_active(db, actor, user_id, body.is_active, ip=ip)


# ---- Departments ----


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(body: DepartmentCreate, actor: AdminUser, db: DB, ip: ClientIP) -> Department:
    return service.create_department(db, actor, body, ip=ip)


@router.patch("/departments/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: uuid.UUID, body: DepartmentUpdate, actor: AdminUser, db: DB, ip: ClientIP
) -> Department:
    return service.update_department(db, actor, department_id, body, ip=ip)


@router.delete("/departments/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_department(department_id: uuid.UUID, actor: AdminUser, db: DB, ip: ClientIP) -> Response:
    service.delete_department(db, actor, department_id, ip=ip)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- Activity log ----


class AuditActor(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    # Null for system actions and failed sign-ins with an unknown email.
    user: AuditActor | None
    action: str
    entity_type: str | None
    entity_id: str | None
    details: dict[str, Any]
    ip_address: str | None
    created_at: datetime

    @field_validator("ip_address", mode="before")
    @classmethod
    def _ip_to_str(cls, value: object) -> str | None:
        return str(value) if value is not None else None


@router.get("/audit-logs", response_model=Page[AuditLogOut])
def list_audit_logs(
    _: AdminUser,
    db: DB,
    pagination: Pagination,
    action: Annotated[str | None, Query(max_length=64)] = None,
    user_id: uuid.UUID | None = None,
    entity_type: Annotated[str | None, Query(max_length=64)] = None,
    entity_id: Annotated[str | None, Query(max_length=64)] = None,
) -> Page[AuditLogOut]:
    query = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id)
    if action:
        query = query.where(AuditLog.action == action)
    if user_id:
        query = query.where(AuditLog.user_id == user_id)
    if entity_type:
        query = query.where(AuditLog.entity_type == entity_type)
    if entity_id:
        query = query.where(AuditLog.entity_id == entity_id)
    items, total = paginate(db, query, pagination)
    return Page(
        items=[AuditLogOut.model_validate(i) for i in items],
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
    )
