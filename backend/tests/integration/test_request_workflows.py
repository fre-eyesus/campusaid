"""Inquiry and transcript request workflows through the API (PRD §4.4, §4.5, FR-027)."""

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.audit.models import AuditLog
from app.modules.notifications.models import Notification
from app.modules.requests import service
from app.modules.requests.models import CourseInquiry, TranscriptRequest
from tests.conftest import Factory

MakeClient = Callable[..., TestClient]
INQ = "/api/v1/inquiries"
TRN = "/api/v1/transcript-requests"
PNG = b"\x89PNG\r\n\x1a\n" + b"image bytes"
SECRET = "SECRET staff-only remark"


@pytest.fixture
def w(make_client: MakeClient, factory: Factory) -> SimpleNamespace:
    """Two departments with a student and staff each, an administrator, and signed-in clients."""
    cs, math = factory.department("Computer Science"), factory.department("Mathematics")
    people = {
        "student": factory.user("student", department=cs, full_name="Hanna Bekele"),
        "other": factory.user("student", department=math, full_name="Dawit Alemu"),
        "staff": factory.user("staff", department=cs, full_name="Sara Staff"),
        "colleague": factory.user("staff", department=cs),
        "outsider": factory.user("staff", department=math),
        "admin": factory.user("admin"),
    }
    return SimpleNamespace(
        cs=cs,
        math=math,
        type=factory.request_type("Official transcript"),
        ids={name: str(user.id) for name, user in people.items()},
        users=people,
        **{name: make_client(user) for name, user in people.items()},
    )


def new_inquiry(client: TestClient, headers: Any = None, files: Any = None, **fields: Any) -> Any:
    form = {
        "title": "Prerequisite for Algorithms",
        "category": "prerequisite_requirements",
        "description": "Can I take Algorithms without Discrete Math?",
    } | fields
    return client.post(INQ, data=form, headers=headers, files=files)


def new_transcript(client: TestClient, w: Any, headers: Any = None, **fields: Any) -> Any:
    body = {
        "request_type_id": str(w.type.id),
        "department_id": str(w.cs.id),
        "program": "BSc Software Engineering",
        "year_of_study": 3,
        "purpose": "Scholarship application",
    } | fields
    return client.post(TRN, json=body, headers=headers)


def move(client: TestClient, url: str, status: str, **fields: Any) -> Any:
    return client.patch(f"{url}/status", json={"status": status} | fields)


def reply(client: TestClient, url: str, message: str = "A message", **fields: Any) -> Any:
    return client.post(f"{url}/responses", json={"message": message} | fields)


def inbox(client: TestClient) -> list[str]:
    return [n["type"] for n in client.get("/api/v1/notifications").json()["items"]]


def code(response: Any) -> str:
    result: str = response.json()["error"]["code"]
    return result


# ---- Full lifecycles ----


def test_inquiry_lifecycle(w: SimpleNamespace, factory: Factory, db: Session) -> None:
    regulation = factory.document("Registration Guide", "You need all prerequisites.")
    created = new_inquiry(w.student)
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "submitted"
    url = f"{INQ}/{created.json()['id']}"
    assert inbox(w.student) == ["inquiry.received"]
    assert inbox(w.staff) == inbox(w.colleague) == ["inquiry.submitted"]
    assert inbox(w.outsider) == inbox(w.admin) == []

    assert move(w.staff, url, "under_review").json()["allowed_statuses"] == [
        "rejected",
        "resolved",
        "waiting_for_student",
    ]
    assert reply(w.staff, url, SECRET, is_internal=True).status_code == 201
    assert move(w.staff, url, "waiting_for_student", note="Which semester?").status_code == 200

    answer = reply(w.student, url, "Next semester.")
    assert answer.status_code == 201
    assert w.student.get(url).json()["status"] == "under_review"  # moved back automatically

    linked = reply(w.staff, url, "You need Discrete Math.", document_ids=[str(regulation.id)])
    assert linked.json()["documents"] == [
        {"document_id": str(regulation.id), "title": "Registration Guide"}
    ]
    assert move(w.staff, url, "resolved").status_code == 200

    seen = w.student.get(url).json()
    assert [h["new_status"] for h in seen["history"]] == [
        "submitted",
        "under_review",
        "waiting_for_student",
        "under_review",
        "resolved",
    ]
    assert seen["history"][2]["note"] == "Which semester?"
    assert [r["message"] for r in seen["responses"]] == [
        "Next semester.",
        "You need Discrete Math.",
    ]
    assert inbox(w.student)[::-1] == [
        "inquiry.received",
        "inquiry.status_changed",
        "inquiry.status_changed",
        "inquiry.responded",
        "inquiry.status_changed",
    ]
    assert "inquiry.student_replied" in inbox(w.staff)
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"request.submitted", "request.responded", "request.status_changed"} <= actions
    details = str(db.scalars(select(AuditLog.details)).all())
    assert "SECRET" not in details and "Discrete" not in details  # content stays out of the log


def test_transcript_lifecycle(w: SimpleNamespace) -> None:
    created = new_transcript(w.student, w)
    assert created.status_code == 201, created.text
    body = created.json()
    # Identity comes from the account.
    assert body["full_name"] == "Hanna Bekele"
    assert body["student_number"] == w.users["student"].student_id
    assert (body["department_name"], body["request_type"]["name"]) == (
        "Computer Science",
        "Official transcript",
    )
    url = f"{TRN}/{body['id']}"
    for status in ("under_review", "approved"):
        assert move(w.staff, url, status).status_code == 200
    done = move(w.staff, url, "ready_for_collection", completion_notes="Desk 4, bring your ID.")
    assert done.status_code == 200, done.text
    assert move(w.staff, url, "completed").json()["allowed_statuses"] == []
    seen = w.student.get(url).json()
    assert (seen["status"], seen["completion_notes"]) == ("completed", "Desk 4, bring your ID.")
    assert inbox(w.student).count("transcript.status_changed") == 4


# ---- Internal notes and private fields ----


def test_internal_notes_never_reach_the_student(w: SimpleNamespace) -> None:
    for url in (
        f"{INQ}/{new_inquiry(w.student).json()['id']}",
        f"{TRN}/{new_transcript(w.student, w).json()['id']}",
    ):
        before = w.student.get(url).json()
        assert reply(w.staff, url, SECRET, is_internal=True).json()["is_internal"] is True
        after = w.student.get(url)
        assert after.json() == before  # not even the "updated" time gives it away
        for page in (url, url.rsplit("/", 1)[0] + "/my", "/api/v1/notifications"):
            text = w.student.get(page).text
            for hidden in (
                "SECRET",
                "internal",
                "assigned_staff",
                "allowed_statuses",
                "storage_key",
            ):
                assert hidden not in text, (page, hidden)
        assert SECRET in w.colleague.get(url).text


def test_students_cannot_use_staff_features(w: SimpleNamespace, factory: Factory) -> None:
    document = factory.document("Guide", "Some text.")
    url = f"{INQ}/{new_inquiry(w.student).json()['id']}"
    assert reply(w.student, url, is_internal=True).status_code == 403
    assert reply(w.student, url, document_ids=[str(document.id)]).status_code == 403
    assert move(w.student, url, "resolved").status_code == 403
    assert w.student.get(INQ).status_code == 403
    assert w.student.get(TRN).status_code == 403
    assign = {"staff_id": w.ids["staff"]}
    path = f"/api/v1/admin/inquiries/{url.rsplit('/', 1)[1]}/assign"
    assert w.student.patch(path, json=assign).status_code == 403
    assert w.staff.patch(path, json=assign).status_code == 403


def test_only_students_submit_and_edit(w: SimpleNamespace) -> None:
    url = f"{INQ}/{new_inquiry(w.student).json()['id']}"
    for client in (w.staff, w.admin):
        assert new_inquiry(client).status_code == 403
        assert new_transcript(client, w).status_code == 403
        assert client.get(f"{INQ}/my").status_code == 403
        assert client.patch(url, json={"title": "Changed"}).status_code == 403


# ---- Access by ID (IDOR) ----


@pytest.mark.parametrize("kind", ["inquiry", "transcript"])
def test_unrelated_users_cannot_reach_a_request(w: SimpleNamespace, kind: str) -> None:
    created = (
        new_inquiry(w.student, files={"attachment": ("id.png", PNG)})
        if kind == "inquiry"
        else new_transcript(w.student, w)
    )
    url = f"{INQ if kind == 'inquiry' else TRN}/{created.json()['id']}"
    for client in (w.other, w.outsider):
        assert client.get(url).status_code == 404
        assert reply(client, url).status_code == 404
        if kind == "inquiry":
            assert client.get(f"{url}/attachment").status_code == 404
    assert w.other.patch(url, json={}).status_code == 404
    assert move(w.outsider, url, "under_review").status_code == 404
    base = url.rsplit("/", 1)[0]
    assert w.other.get(f"{base}/my").json()["total"] == 0
    assert w.outsider.get(base).json()["total"] == 0
    assert w.admin.get(url).status_code == 200


def test_assignment_controls_access_and_notifies(w: SimpleNamespace) -> None:
    inquiry_id = new_inquiry(w.student).json()["id"]
    url, assign = f"{INQ}/{inquiry_id}", f"/api/v1/admin/inquiries/{inquiry_id}/assign"
    assert w.admin.patch(assign, json={"staff_id": w.ids["student"]}).status_code == 422
    done = w.admin.patch(assign, json={"staff_id": w.ids["outsider"]})
    assert done.json()["assigned_staff"]["id"] == w.ids["outsider"]
    assert inbox(w.outsider) == ["inquiry.assigned"]
    assert w.staff.get(url).status_code == 404  # no longer in the department's shared list
    assert w.outsider.get(f"{INQ}?assigned=me").json()["total"] == 1

    # Replies now go to the assignee, who is also told when someone else changes the request.
    reply(w.student, url)
    move(w.admin, url, "under_review")
    assert inbox(w.outsider) == ["inquiry.updated", "inquiry.student_replied", "inquiry.assigned"]
    assert "inquiry.student_replied" not in inbox(w.staff)

    assert w.admin.patch(assign, json={"staff_id": None}).status_code == 200
    assert w.staff.get(url).status_code == 200
    move(w.admin, url, "resolved")
    closed = w.admin.patch(assign, json={"staff_id": w.ids["staff"]})
    assert code(closed) == "REQUEST_CLOSED"


def test_requests_without_staff_go_to_administrators(
    w: SimpleNamespace, make_client: MakeClient, factory: Factory
) -> None:
    student = make_client(factory.user("student"))  # no department chosen yet
    url = f"{INQ}/{new_inquiry(student).json()['id']}"
    assert inbox(w.admin) == ["inquiry.submitted"]
    assert w.staff.get(url).status_code == 404
    empty = factory.department("Physics")
    new_transcript(student, w, department_id=str(empty.id))
    assert inbox(w.admin)[0] == "transcript.submitted"


@pytest.mark.parametrize("change", ["deactivated", "promoted"])
def test_departing_staff_release_their_open_requests(
    w: SimpleNamespace, factory: Factory, db: Session, change: str
) -> None:
    user = w.users["staff"]
    still_open = factory.inquiry(w.users["student"], assigned=user)
    closed = factory.inquiry(w.users["student"], assigned=user, status="resolved")
    path = f"/api/v1/admin/users/{w.ids['staff']}"
    if change == "deactivated":
        response = w.admin.patch(f"{path}/status", json={"is_active": False})
    else:
        response = w.admin.patch(path, json={"role": "admin"})
    assert response.status_code == 200, response.text
    db.expire_all()
    assert db.get(CourseInquiry, still_open.id).assigned_staff_id is None  # type: ignore[union-attr]
    assert db.get(CourseInquiry, closed.id).assigned_staff_id == user.id  # type: ignore[union-attr]
    assert w.colleague.get(f"{INQ}/{still_open.id}").status_code == 200


# ---- Rules ----


def test_notes_are_required_when_the_student_needs_an_explanation(w: SimpleNamespace) -> None:
    url = f"{TRN}/{new_transcript(w.student, w).json()['id']}"
    for body in ({}, {"note": "   "}):
        rejected = move(w.staff, url, "rejected", **body)
        assert rejected.status_code == 422
        assert rejected.json()["error"]["details"]["fields"][0]["field"] == "note"
    early = move(w.staff, url, "under_review", completion_notes="Done")
    assert early.json()["error"]["details"]["fields"][0]["field"] == "completion_notes"
    assert code(move(w.staff, url, "completed")) == "INVALID_STATUS_TRANSITION"
    assert w.student.get(url).json()["status"] == "submitted"
    assert move(w.staff, url, "rejected", note="Unpaid balance.").status_code == 200


def test_closed_requests_accept_only_internal_notes(w: SimpleNamespace) -> None:
    url = f"{INQ}/{new_inquiry(w.student).json()['id']}"
    move(w.staff, url, "rejected", note="Wrong office.")
    assert code(reply(w.student, url)) == "REQUEST_CLOSED"
    assert code(reply(w.staff, url)) == "REQUEST_CLOSED"
    assert reply(w.staff, url, is_internal=True).status_code == 201


def test_reply_changes_status_only_when_information_was_requested(w: SimpleNamespace) -> None:
    url = f"{TRN}/{new_transcript(w.student, w).json()['id']}"
    reply(w.student, url)
    assert w.student.get(url).json()["status"] == "submitted"
    move(w.staff, url, "under_review")
    move(w.staff, url, "waiting_for_student", note="Send your ID number.")
    reply(w.student, url)
    assert w.student.get(url).json()["status"] == "under_review"


def test_students_edit_only_until_review_starts(w: SimpleNamespace) -> None:
    url = f"{TRN}/{new_transcript(w.student, w, additional_information='Two copies').json()['id']}"
    edited = w.student.patch(url, json={"year_of_study": 4, "additional_information": None})
    assert (edited.json()["year_of_study"], edited.json()["additional_information"]) == (4, None)
    assert edited.json()["purpose"] == "Scholarship application"
    for field, value in (("status", "approved"), ("full_name", "Someone Else")):
        assert w.student.patch(url, json={field: value}).status_code == 422
    move(w.staff, url, "under_review")
    assert code(w.student.patch(url, json={"year_of_study": 2})) == "NOT_EDITABLE"


def test_linked_documents_must_be_in_force(w: SimpleNamespace, factory: Factory) -> None:
    old = factory.document("Old guide", "Old text.", is_active=False)
    current = factory.document("New guide", "New text.")
    url = f"{INQ}/{new_inquiry(w.student).json()['id']}"
    ids = [str(old.id), str(current.id)]
    assert reply(w.staff, url, document_ids=ids).status_code == 422
    assert w.staff.get(url).json()["responses"] == []
    library = w.student.get("/api/v1/documents").json()["items"]
    assert [d["title"] for d in library] == ["New guide"]
    assert "original_filename" not in library[0]


def test_input_validation(w: SimpleNamespace, factory: Factory, db: Session) -> None:
    assert new_inquiry(w.student, title=" a ").status_code == 422
    assert new_inquiry(w.student, description="  \n ").status_code == 422
    assert new_inquiry(w.student, category="nope").status_code == 422
    assert new_transcript(w.student, w, year_of_study=0).status_code == 422
    assert new_transcript(w.student, w, full_name="Someone Else").status_code == 422
    assert new_transcript(w.student, w, department_id=w.ids["admin"]).status_code == 422
    w.type.is_active = False
    db.commit()
    assert new_transcript(w.student, w).status_code == 422
    cleaned = new_inquiry(w.student, description="Line one\r\nLine two\x00 ")
    assert cleaned.json()["description"] == "Line one\nLine two"
    # Unstorable text is a validation error, not a crash.
    assert w.staff.get(f"{INQ}?q=%00").status_code == 422


# ---- Duplicates and attachments ----


def test_repeated_submission_creates_one_request(w: SimpleNamespace, db: Session, app: Any) -> None:
    key = {"Idempotency-Key": "form-12345678"}
    files = {"attachment": ("id.png", PNG)}
    first, second = (new_inquiry(w.student, key, files).json() for _ in range(2))
    assert first["id"] == second["id"]
    assert len(list(app.state.storage.root.rglob("*.png"))) == 1
    assert new_inquiry(w.other, key).json()["id"] != first["id"]  # keys belong to one student
    assert len({new_transcript(w.student, w, key).json()["id"] for _ in range(2)}) == 1
    assert db.scalar(select(func.count()).select_from(CourseInquiry)) == 2
    assert db.scalar(select(func.count()).select_from(TranscriptRequest)) == 1
    assert inbox(w.student) == ["transcript.received", "inquiry.received"]
    assert new_inquiry(w.student, {"Idempotency-Key": "bad key!"}).status_code == 422


def test_simultaneous_duplicates_are_caught_by_the_database(
    w: SimpleNamespace, app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = {"Idempotency-Key": "race-12345678"}
    files = {"attachment": ("id.png", PNG)}
    first = new_inquiry(w.student, key, files).json()
    real, calls = service._find_by_key, []

    def misses_once(*args: Any) -> Any:
        calls.append(1)
        return None if len(calls) == 1 else real(*args)

    monkeypatch.setattr(service, "_find_by_key", misses_once)
    second = new_inquiry(w.student, key, files)
    assert second.status_code == 201 and second.json()["id"] == first["id"]
    assert len(list(app.state.storage.root.rglob("*.png"))) == 1  # the extra file is removed
    assert w.student.get(f"{INQ}/{first['id']}/attachment").content == PNG


def test_attachment_download(w: SimpleNamespace) -> None:
    created = new_inquiry(w.student, files={"attachment": ("../my id.PNG", PNG)}).json()
    assert (created["attachment_filename"], created["attachment_size_bytes"]) == (
        "my id.PNG",
        len(PNG),
    )
    for client in (w.student, w.staff):
        file = client.get(f"{INQ}/{created['id']}/attachment")
        assert file.content == PNG
        assert file.headers["Content-Disposition"].startswith("attachment;")
        assert file.headers["Content-Type"] == "application/octet-stream"
    bare = new_inquiry(w.student).json()
    assert w.student.get(f"{INQ}/{bare['id']}/attachment").status_code == 404


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("page.html", b"<script>alert(1)</script>"),
        ("fake.png", b"<svg onload=alert(1)>"),
        ("photo.svg", b"<svg/>"),
        ("empty.pdf", b""),
        ("mismatch.pdf", PNG),
    ],
)
def test_unsafe_attachments_are_rejected(
    w: SimpleNamespace, app: Any, db: Session, name: str, data: bytes
) -> None:
    response = new_inquiry(w.student, files={"attachment": (name, data)})
    assert (response.status_code, code(response)) == (422, "INVALID_ATTACHMENT")
    assert db.scalar(select(func.count()).select_from(CourseInquiry)) == 0
    assert not list(app.state.storage.root.rglob("*.*"))


def test_oversized_attachment(w: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_attachment_mb", 1)
    big = PNG + b"0" * (1024 * 1024)
    assert new_inquiry(w.student, files={"attachment": ("a.png", big)}).status_code == 413


# ---- Lists ----


def test_staff_list_search_and_filters(w: SimpleNamespace) -> None:
    first = new_inquiry(w.student, title="100% attendance rule", category="other").json()
    second = new_inquiry(w.student).json()
    move(w.staff, f"{INQ}/{second['id']}", "under_review")
    number = w.users["student"].student_id

    def ids(query: str, client: TestClient = w.staff, url: str = INQ) -> list[str]:
        response = client.get(f"{url}?{query}")
        assert response.status_code == 200, response.text
        return [i["id"] for i in response.json()["items"]]

    assert ids("") == [second["id"], first["id"]]
    assert ids("status=under_review") == [second["id"]]
    assert ids("category=other") == [first["id"]]
    assert ids("q=algorithms") == [second["id"]]
    assert ids("q=%25") == [first["id"]]  # a literal %, not a wildcard
    assert len(ids(f"q={number}")) == len(ids("q=hanna")) == 2
    assert ids("q=dawit") == ids("assigned=me") == []
    assert len(ids("assigned=none")) == 2
    assert ids("status=under_review", w.student, f"{INQ}/my") == [second["id"]]
    item = w.staff.get(INQ).json()["items"][0]
    assert item["student"]["student_id"] == number

    transcript = new_transcript(w.student, w).json()["id"]
    assert ids(f"q={number}&request_type_id={w.type.id}", url=TRN) == [transcript]


def test_submissions_are_rate_limited(w: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_requests_per_minute", 2)
    assert [new_inquiry(w.student).status_code for _ in range(3)] == [201, 201, 429]


# ---- Administrator notifications ----


def test_admins_hear_about_changes_to_admin_access(
    w: SimpleNamespace, factory: Factory, make_client: MakeClient
) -> None:
    second = make_client(factory.user("admin"))
    w.admin.patch(f"/api/v1/admin/users/{w.ids['staff']}", json={"role": "admin"})
    assert inbox(second) == ["admin.access_changed"]
    assert inbox(w.admin) == []  # not about your own action
    second.patch(f"/api/v1/admin/users/{w.ids['staff']}/status", json={"is_active": False})
    assert inbox(w.admin) == ["admin.access_changed"]


def test_admins_are_told_once_when_the_assistant_is_down(
    w: SimpleNamespace, app: Any, db: Session
) -> None:
    from app.modules.rag.service import Assistant

    app.state.assistant = Assistant(
        get_settings().model_copy(update={"llm_provider": "openai", "openai_api_key": ""})
    )
    conversation = w.student.post("/api/v1/conversations").json()["id"]
    url = f"/api/v1/conversations/{conversation}/messages"
    for _ in range(3):
        assert w.student.post(url, json={"content": "What is the limit?"}).status_code == 503
    assert inbox(w.admin) == ["system.ai_unavailable"]
    text = db.scalar(select(Notification.message))
    assert text is not None and "limit" not in text  # the question stays private
