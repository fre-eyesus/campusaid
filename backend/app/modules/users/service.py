"""Profile, user administration, and department use cases."""

import uuid

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.security import hash_password, verify_password
from app.modules.audit.service import AuditAction, record
from app.modules.auth.service import revoke_all_sessions
from app.modules.notifications.service import active_admin_ids, notify
from app.modules.requests.models import CourseInquiry, TranscriptRequest
from app.modules.requests.service import release_assignments
from app.modules.users.models import Department, User, UserRole
from app.modules.users.schemas import (
    AdminUserCreate,
    AdminUserUpdate,
    DepartmentCreate,
    DepartmentUpdate,
    PasswordChange,
    ProfileUpdate,
    check_new_password,
)


def _department_or_error(db: Session, department_id: uuid.UUID) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise AppError(
            "That department doesn't exist.",
            code="VALIDATION_ERROR",
            status_code=422,
            details={"fields": [{"field": "department_id", "message": "Unknown department."}]},
        )
    return department


# ---- Own profile ----


def update_profile(db: Session, user: User, data: ProfileUpdate, *, ip: str) -> User:
    changes = data.model_dump(exclude_unset=True)
    if "department_id" in changes and user.role is not UserRole.STUDENT:
        raise AppError(
            "Your department is managed by an administrator.",
            code="FORBIDDEN_FIELD",
            status_code=403,
        )
    if changes.get("department_id") is not None:
        _department_or_error(db, changes["department_id"])
    if "full_name" in changes and changes["full_name"] is None:
        del changes["full_name"]
    for field, value in changes.items():
        setattr(user, field, value)
    if changes:
        record(
            db,
            AuditAction.PROFILE_UPDATED,
            actor_id=user.id,
            entity_type="user",
            entity_id=user.id,
            details={"fields": sorted(changes)},
            ip_address=ip,
        )
    db.commit()
    db.refresh(user)
    return user


def change_password(db: Session, user: User, data: PasswordChange, *, ip: str) -> None:
    if not verify_password(data.current_password, user.password_hash):
        raise AppError(
            "Your current password is incorrect.",
            code="VALIDATION_ERROR",
            status_code=422,
            details={"fields": [{"field": "current_password", "message": "Incorrect password."}]},
        )
    try:
        check_new_password(data.new_password, user.email)
    except ValueError as exc:
        raise AppError(
            str(exc),
            code="VALIDATION_ERROR",
            status_code=422,
            details={"fields": [{"field": "new_password", "message": str(exc)}]},
        ) from None
    user.password_hash = hash_password(data.new_password)
    # Other devices are signed out; the caller issues a fresh session for this one.
    revoke_all_sessions(db, user.id)
    record(
        db,
        AuditAction.PASSWORD_CHANGED,
        actor_id=user.id,
        entity_type="user",
        entity_id=user.id,
        ip_address=ip,
    )
    db.commit()


# ---- Administration ----


def _alert_admins(db: Session, actor: User, title: str, message: str) -> None:
    """Changes to who holds administrator access are announced to the other administrators."""
    for admin_id in active_admin_ids(db, exclude=actor.id):
        notify(db, user_id=admin_id, title=title, message=message, type="admin.access_changed")


def list_users_query(
    *, q: str | None, role: UserRole | None, is_active: bool | None, department_id: uuid.UUID | None
) -> Select[User]:
    query = select(User).order_by(User.created_at.desc(), User.id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            or_(User.full_name.ilike(like), User.email.ilike(like), User.student_id.ilike(like))
        )
    if role is not None:
        query = query.where(User.role == role)
    if is_active is not None:
        query = query.where(User.is_active == is_active)
    if department_id is not None:
        query = query.where(User.department_id == department_id)
    return query


def get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return user


def create_user(db: Session, actor: User, data: AdminUserCreate, *, ip: str) -> User:
    if db.scalar(select(User.id).where(User.email == data.email)):
        raise ConflictError(
            "An account with this email already exists.",
            details={"fields": {"email": "An account with this email already exists."}},
        )
    if data.department_id is not None:
        _department_or_error(db, data.department_id)
    user = User(
        full_name=data.full_name,
        email=data.email,
        password_hash=hash_password(data.password),
        role=data.role,
        department_id=data.department_id,
        can_manage_documents=data.can_manage_documents and data.role is UserRole.STAFF,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictError("An account with this email already exists.") from None
    record(
        db,
        AuditAction.USER_CREATED,
        actor_id=actor.id,
        entity_type="user",
        entity_id=user.id,
        details={"role": user.role.value, "email": user.email},
        ip_address=ip,
    )
    if user.role is UserRole.ADMIN:
        _alert_admins(
            db,
            actor,
            "New administrator",
            f"{actor.full_name} created an administrator account for {user.full_name}.",
        )
    db.commit()
    db.refresh(user)
    return user


def _active_admin_count(db: Session) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == UserRole.ADMIN, User.is_active.is_(True))
        )
        or 0
    )


def update_user(
    db: Session, actor: User, user_id: uuid.UUID, data: AdminUserUpdate, *, ip: str
) -> User:
    user = get_user(db, user_id)
    changes = data.model_dump(exclude_unset=True)
    new_role = changes.get("role")

    if new_role is not None and new_role != user.role:
        if user.role is UserRole.STUDENT or new_role is UserRole.STUDENT:
            raise AppError(
                "Student accounts can't be converted to or from staff or admin accounts.",
                code="INVALID_ROLE_CHANGE",
                status_code=409,
            )
        if user.id == actor.id:
            raise AppError(
                "You can't change your own role.", code="INVALID_ROLE_CHANGE", status_code=409
            )
        if user.role is UserRole.ADMIN and _active_admin_count(db) <= 1:
            raise AppError(
                "At least one active administrator is required.", code="LAST_ADMIN", status_code=409
            )

    if changes.get("department_id") is not None:
        _department_or_error(db, changes["department_id"])
    effective_role = new_role or user.role
    if (
        effective_role is UserRole.STAFF
        and "department_id" in changes
        and changes["department_id"] is None
    ):
        raise AppError(
            "Staff accounts need a department.", code="VALIDATION_ERROR", status_code=422
        )
    if changes.get("can_manage_documents") and effective_role is not UserRole.STAFF:
        changes["can_manage_documents"] = False
    if "full_name" in changes and changes["full_name"] is None:
        del changes["full_name"]

    old_role = user.role
    for field, value in changes.items():
        setattr(user, field, value)
    if effective_role is not UserRole.STAFF:
        user.can_manage_documents = False

    if new_role is not None and new_role != old_role:
        record(
            db,
            AuditAction.USER_ROLE_CHANGED,
            actor_id=actor.id,
            entity_type="user",
            entity_id=user.id,
            details={"from": old_role.value, "to": new_role.value},
            ip_address=ip,
        )
        if old_role is UserRole.STAFF:
            release_assignments(db, user.id)
        gained = new_role is UserRole.ADMIN
        _alert_admins(
            db,
            actor,
            "Administrator access changed",
            f"{actor.full_name} {'gave' if gained else 'removed'} administrator access "
            f"{'to' if gained else 'from'} {user.full_name}.",
        )
    other = sorted(set(changes) - {"role"})
    if other:
        record(
            db,
            AuditAction.USER_UPDATED,
            actor_id=actor.id,
            entity_type="user",
            entity_id=user.id,
            details={"fields": other},
            ip_address=ip,
        )
    db.commit()
    db.refresh(user)
    return user


def set_user_active(
    db: Session, actor: User, user_id: uuid.UUID, is_active: bool, *, ip: str
) -> User:
    user = get_user(db, user_id)
    released = 0
    if user.is_active == is_active:
        return user
    if not is_active:
        if user.id == actor.id:
            raise AppError(
                "You can't deactivate your own account.", code="SELF_DEACTIVATION", status_code=409
            )
        if user.role is UserRole.ADMIN and _active_admin_count(db) <= 1:
            raise AppError(
                "At least one active administrator is required.", code="LAST_ADMIN", status_code=409
            )
        revoke_all_sessions(db, user.id)
        if user.role is UserRole.STAFF:
            released = release_assignments(db, user.id)
        elif user.role is UserRole.ADMIN:
            _alert_admins(
                db,
                actor,
                "Administrator deactivated",
                f"{actor.full_name} deactivated the account of {user.full_name}.",
            )
    user.is_active = is_active
    record(
        db,
        AuditAction.USER_ACTIVATED if is_active else AuditAction.USER_DEACTIVATED,
        actor_id=actor.id,
        entity_type="user",
        entity_id=user.id,
        details={"released_requests": released} if released else None,
        ip_address=ip,
    )
    db.commit()
    db.refresh(user)
    return user


# ---- Departments ----


def list_departments(db: Session) -> list[Department]:
    return list(db.scalars(select(Department).order_by(Department.name)))


def create_department(db: Session, actor: User, data: DepartmentCreate, *, ip: str) -> Department:
    if db.scalar(select(Department.id).where(Department.name == data.name)):
        raise ConflictError("A department with this name already exists.")
    department = Department(name=data.name, description=data.description)
    db.add(department)
    db.flush()
    record(
        db,
        AuditAction.DEPARTMENT_CREATED,
        actor_id=actor.id,
        entity_type="department",
        entity_id=department.id,
        details={"name": department.name},
        ip_address=ip,
    )
    db.commit()
    db.refresh(department)
    return department


def update_department(
    db: Session, actor: User, department_id: uuid.UUID, data: DepartmentUpdate, *, ip: str
) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise NotFoundError("Department not found.")
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name"):
        name = " ".join(changes["name"].split())
        clash = db.scalar(
            select(Department.id).where(Department.name == name, Department.id != department.id)
        )
        if clash:
            raise ConflictError("A department with this name already exists.")
        department.name = name
    if "description" in changes:
        department.description = changes["description"]
    record(
        db,
        AuditAction.DEPARTMENT_UPDATED,
        actor_id=actor.id,
        entity_type="department",
        entity_id=department.id,
        details={"fields": sorted(changes)},
        ip_address=ip,
    )
    db.commit()
    db.refresh(department)
    return department


def delete_department(db: Session, actor: User, department_id: uuid.UUID, *, ip: str) -> None:
    department = db.get(Department, department_id)
    if department is None:
        raise NotFoundError("Department not found.")
    in_use = (
        db.scalar(select(User.id).where(User.department_id == department.id).limit(1))
        or db.scalar(
            select(CourseInquiry.id).where(CourseInquiry.department_id == department.id).limit(1)
        )
        or db.scalar(
            select(TranscriptRequest.id)
            .where(TranscriptRequest.department_id == department.id)
            .limit(1)
        )
    )
    if in_use:
        raise ConflictError("This department is in use by users or requests and can't be deleted.")
    record(
        db,
        AuditAction.DEPARTMENT_DELETED,
        actor_id=actor.id,
        entity_type="department",
        entity_id=department.id,
        details={"name": department.name},
        ip_address=ip,
    )
    db.delete(department)
    db.commit()
