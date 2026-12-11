"""Who may see and handle which service requests (ARCHITECTURE.md §4.2).

- Students: only their own requests.
- Staff: requests assigned to them, plus unassigned requests in their own department.
- Admins: everything.

A request the caller may not see is reported as "not found", so IDs can't be probed (IDOR).
"""

import uuid

from sqlalchemy import ColumnElement, and_, false, or_, select, true
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.modules.requests.models import CourseInquiry, TranscriptRequest
from app.modules.users.models import User, UserRole

RequestModel = type[CourseInquiry] | type[TranscriptRequest]
RequestRow = CourseInquiry | TranscriptRequest


def visibility_filter(model: RequestModel, user: User) -> ColumnElement[bool]:
    if user.role is UserRole.ADMIN:
        return true()
    if user.role is UserRole.STUDENT:
        return model.student_id == user.id
    if user.role is UserRole.STAFF:
        assigned = model.assigned_staff_id == user.id
        if user.department_id is None:
            return assigned
        unassigned_in_dept = and_(
            model.assigned_staff_id.is_(None), model.department_id == user.department_id
        )
        return or_(assigned, unassigned_in_dept)
    return false()


def can_view(request: RequestRow, user: User) -> bool:
    if user.role is UserRole.ADMIN:
        return True
    if user.role is UserRole.STUDENT:
        return request.student_id == user.id
    if user.role is UserRole.STAFF:
        if request.assigned_staff_id == user.id:
            return True
        return (
            request.assigned_staff_id is None
            and user.department_id is not None
            and request.department_id == user.department_id
        )
    return False


def can_handle(request: RequestRow, user: User) -> bool:
    """Change status, respond as staff, add internal notes."""
    return user.role in (UserRole.STAFF, UserRole.ADMIN) and can_view(request, user)


def get_visible_or_404[M: (CourseInquiry, TranscriptRequest)](
    db: Session, model: type[M], request_id: uuid.UUID, user: User, *, for_update: bool = False
) -> M:
    query = select(model).where(model.id == request_id, visibility_filter(model, user))
    if for_update:
        query = query.with_for_update(of=model)
    row = db.scalars(query).unique().one_or_none()
    if row is None:
        raise NotFoundError("Request not found.")
    return row
