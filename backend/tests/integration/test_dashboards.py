from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.modules.documents.models import ApprovalStatus, ProcessingStatus
from tests.conftest import Factory

MakeClient = Callable[..., TestClient]
API = "/api/v1"


def test_dashboards_count_only_what_each_role_may_see(
    make_client: MakeClient, factory: Factory
) -> None:
    cs, math = factory.department(), factory.department()
    admin, staff = factory.user("admin"), factory.user("staff", department=cs)
    hanna = factory.user("student", department=cs, full_name="Hanna Bekele")
    other = factory.user("student", department=math)
    kind = factory.request_type()
    factory.inquiry(hanna, status="resolved")
    waiting = factory.inquiry(hanna, status="waiting_for_student")
    unassigned = factory.inquiry(hanna)
    mine = factory.transcript(other, request_type=kind, assigned=staff, status="under_review")
    factory.transcript(other, request_type=kind)
    factory.document("In force", "Text.", uploaded_by=admin.id)
    factory.document("New", "Text.", uploaded_by=admin.id, approval_status=ApprovalStatus.PENDING)
    factory.document(
        "Broken", "Text.", uploaded_by=admin.id, processing_status=ProcessingStatus.FAILED
    )

    student_view = make_client(hanna).get(f"{API}/student/dashboard").json()
    assert (student_view["open_requests"], student_view["waiting_for_you"]) == (2, 1)
    assert len(student_view["recent_requests"]) == 3

    staff_view = make_client(staff).get(f"{API}/staff/dashboard").json()
    assert (
        staff_view["assigned_to_you"],
        staff_view["unassigned"],
        staff_view["waiting_for_student"],
    ) == (1, 2, 1)
    # Oldest first, without the one that is waiting for the student.
    assert [r["id"] for r in staff_view["to_do"]] == [str(unassigned.id), str(mine.id)]
    assert str(waiting.id) not in str(staff_view["to_do"])

    view: dict[str, Any] = make_client(admin).get(f"{API}/admin/dashboard").json()
    recent = view.pop("recent_requests")
    assert len(recent) == 5 and {r["kind"] for r in recent} == {"inquiry", "transcript"}
    assert view == {
        "students": 2,
        "staff": 1,
        "documents": 3,
        "active_documents": 1,
        "documents_to_review": 1,
        "failed_documents": 1,
        "inquiries": 3,
        "transcript_requests": 2,
        "pending_requests": 4,
        "unassigned_requests": 3,
    }


@pytest.mark.parametrize("path", ["student", "staff", "admin"])
def test_each_dashboard_is_for_one_role(
    make_client: MakeClient, factory: Factory, path: str
) -> None:
    dept = factory.department()
    for role in ("student", "staff", "admin"):
        client = make_client(factory.user(role, department=dept))
        expected = 200 if role == path else 403
        assert client.get(f"{API}/{path}/dashboard").status_code == expected
        assert client.get(f"{API}/admin/settings").status_code == (200 if role == "admin" else 403)


def test_settings_view_has_no_secrets(make_client: MakeClient, factory: Factory) -> None:
    view = make_client(factory.user("admin")).get(f"{API}/admin/settings")
    assert view.json()["rag_top_k"] == 5
    for word in ("key", "secret", "password", "database", "url"):
        assert word not in view.text.lower()


def test_activity_log_names_the_actor(make_client: MakeClient, factory: Factory) -> None:
    admin = make_client(factory.user("admin", full_name="Abeba Admin"))
    entry = admin.get(f"{API}/admin/audit-logs").json()["items"][0]
    assert entry["user"]["full_name"] == "Abeba Admin"
    assert "password_hash" not in str(entry)
