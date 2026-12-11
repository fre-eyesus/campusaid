"""Phase 3 request services: visibility policy, status changes, assignment, history."""

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.modules.audit.models import AuditLog
from app.modules.audit.service import AuditAction, record
from app.modules.notifications.models import Notification
from app.modules.requests import service
from app.modules.requests.models import (
    CourseInquiry,
    InquiryStatus,
    RequestStatusHistory,
    TranscriptRequest,
    TranscriptStatus,
)
from app.modules.requests.policies import get_visible_or_404, visibility_filter
from app.modules.requests.status import InvalidTransitionError
from tests.conftest import Factory


@pytest.fixture
def world(factory: Factory) -> dict[str, object]:
    cs, math = factory.department("Computer Science"), factory.department("Mathematics")
    rtype = factory.request_type()
    student_a = factory.user("student", department=cs)
    student_b = factory.user("student", department=math)
    staff_cs = factory.user("staff", department=cs)
    staff_cs2 = factory.user("staff", department=cs)
    staff_math = factory.user("staff", department=math)
    admin = factory.user("admin")
    return {
        "cs": cs,
        "math": math,
        "rtype": rtype,
        "student_a": student_a,
        "student_b": student_b,
        "staff_cs": staff_cs,
        "staff_cs2": staff_cs2,
        "staff_math": staff_math,
        "admin": admin,
        # A's unassigned inquiry (CS), B's inquiry assigned to staff_cs2, A's transcript (CS).
        "inq_a": factory.inquiry(student_a),
        "inq_b_assigned": factory.inquiry(student_b, assigned=staff_cs2),
        "tr_a": factory.transcript(student_a, request_type=rtype),
    }


def _visible(db: Session, model: type, user: object) -> set[object]:
    return set(db.scalars(select(model.id).where(visibility_filter(model, user))))  # type: ignore[arg-type]


def test_visibility_matrix(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    w = world
    inq_a, inq_b, tr_a = w["inq_a"].id, w["inq_b_assigned"].id, w["tr_a"].id

    assert _visible(db, CourseInquiry, w["student_a"]) == {inq_a}
    assert _visible(db, CourseInquiry, w["student_b"]) == {inq_b}
    assert _visible(db, TranscriptRequest, w["student_b"]) == set()
    # staff_cs: unassigned CS requests only (B's inquiry is assigned to staff_cs2).
    assert _visible(db, CourseInquiry, w["staff_cs"]) == {inq_a}
    assert _visible(db, TranscriptRequest, w["staff_cs"]) == {tr_a}
    # staff_cs2: unassigned CS + their own assignment (even though it is a Math student's).
    assert _visible(db, CourseInquiry, w["staff_cs2"]) == {inq_a, inq_b}
    # staff_math: nothing (B's inquiry is assigned to someone else).
    assert _visible(db, CourseInquiry, w["staff_math"]) == set()
    assert _visible(db, CourseInquiry, w["admin"]) == {inq_a, inq_b}


def test_hidden_request_is_not_found(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    with pytest.raises(NotFoundError):
        get_visible_or_404(db, CourseInquiry, world["inq_a"].id, world["student_b"])
    with pytest.raises(NotFoundError):
        get_visible_or_404(db, TranscriptRequest, world["tr_a"].id, world["staff_math"])
    assert (
        get_visible_or_404(db, CourseInquiry, world["inq_a"].id, world["student_a"]).id
        == world["inq_a"].id
    )


def test_status_change_writes_history_notification_and_audit(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    inquiry = world["inq_a"]
    staff = world["staff_cs"]
    service.change_status(
        db, inquiry, InquiryStatus.UNDER_REVIEW, actor=staff, note="Looking into it", ip="10.0.0.1"
    )

    db.expire_all()
    assert db.get(CourseInquiry, inquiry.id).status is InquiryStatus.UNDER_REVIEW  # type: ignore[union-attr]
    history = db.scalars(select(RequestStatusHistory)).all()
    assert [(h.previous_status, h.new_status, h.note) for h in history] == [
        ("submitted", "under_review", "Looking into it")
    ]
    note = db.scalar(select(Notification).where(Notification.user_id == world["student_a"].id))
    assert note is not None and "Under review" in note.title
    assert note.related_entity_type == "inquiry" and note.related_entity_id == inquiry.id
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "request.status_changed"))
    assert audit is not None and audit.details == {"from": "submitted", "to": "under_review"}
    assert str(audit.ip_address) == "10.0.0.1"


def test_invalid_transition_is_rejected_without_side_effects(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    with pytest.raises(InvalidTransitionError):
        service.change_status(db, world["tr_a"], TranscriptStatus.COMPLETED, actor=world["admin"])
    db.rollback()
    assert db.scalars(select(RequestStatusHistory)).all() == []
    assert db.scalars(select(Notification)).all() == []


def test_wrong_status_enum_for_kind_is_rejected(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    from app.core.errors import AppError

    with pytest.raises(AppError):
        service.change_status(db, world["inq_a"], TranscriptStatus.APPROVED, actor=world["admin"])


def test_students_and_unrelated_staff_cannot_change_status(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    with pytest.raises(ForbiddenError):
        service.change_status(
            db, world["inq_a"], InquiryStatus.UNDER_REVIEW, actor=world["student_a"]
        )
    with pytest.raises(ForbiddenError):
        service.change_status(
            db, world["inq_a"], InquiryStatus.UNDER_REVIEW, actor=world["staff_math"]
        )


def test_stale_status_change_is_rejected(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    inquiry = world["inq_a"]
    # Someone else moves the request on after we loaded it.
    db.execute(
        text("UPDATE course_inquiries SET status = 'rejected' WHERE id = :id"), {"id": inquiry.id}
    )
    db.commit()
    inquiry.status = InquiryStatus.SUBMITTED  # our stale in-memory view
    with pytest.raises(ConflictError):
        service.change_status(db, inquiry, InquiryStatus.UNDER_REVIEW, actor=world["admin"])


def test_transcript_full_lifecycle(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    tr = world["tr_a"]
    staff = world["staff_cs"]
    for status in (
        TranscriptStatus.UNDER_REVIEW,
        TranscriptStatus.APPROVED,
        TranscriptStatus.READY_FOR_COLLECTION,
        TranscriptStatus.COMPLETED,
    ):
        service.change_status(db, tr, status, actor=staff)
    history = db.scalars(
        select(RequestStatusHistory).order_by(RequestStatusHistory.created_at)
    ).all()
    assert [h.new_status for h in history] == [
        "under_review",
        "approved",
        "ready_for_collection",
        "completed",
    ]
    assert (
        len(
            db.scalars(
                select(Notification).where(Notification.user_id == world["student_a"].id)
            ).all()
        )
        == 4
    )


def test_admin_assigns_request_and_staff_is_notified(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    inquiry, staff = world["inq_a"], world["staff_math"]
    service.assign(db, inquiry, staff.id, actor=world["admin"])
    db.expire_all()
    assert db.get(CourseInquiry, inquiry.id).assigned_staff_id == staff.id  # type: ignore[union-attr]
    note = db.scalar(select(Notification).where(Notification.user_id == staff.id))
    assert note is not None and note.type == "inquiry.assigned"
    # Assignment grants visibility across departments.
    get_visible_or_404(db, CourseInquiry, inquiry.id, staff)
    # ...and removes it from the department pool for others.
    with pytest.raises(NotFoundError):
        get_visible_or_404(db, CourseInquiry, inquiry.id, world["staff_cs"])


def test_assignment_rules(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    from app.core.errors import AppError

    with pytest.raises(ForbiddenError):
        service.assign(db, world["inq_a"], world["staff_cs"].id, actor=world["staff_cs"])
    with pytest.raises(AppError):
        service.assign(db, world["inq_a"], world["student_b"].id, actor=world["admin"])


def test_audit_log_is_append_only(db: Session, world: dict) -> None:  # type: ignore[type-arg]
    entry = record(db, AuditAction.USER_UPDATED, actor_id=world["admin"].id)
    db.commit()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(
            text("UPDATE audit_logs SET action = 'tampered' WHERE id = :id"), {"id": entry.id}
        )
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("DELETE FROM audit_logs WHERE id = :id"), {"id": entry.id})
    db.rollback()
