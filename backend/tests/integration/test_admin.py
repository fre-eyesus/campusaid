"""Administrator endpoints and role enforcement (PRD §3.4, FR-029, FR-030)."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from tests.conftest import PASSWORD, Factory, sign_in

MakeClient = Callable[..., TestClient]
ZERO = "00000000-0000-0000-0000-000000000000"

ADMIN_ENDPOINTS = [
    ("GET", "/api/v1/admin/users"),
    ("POST", "/api/v1/admin/users"),
    ("GET", f"/api/v1/admin/users/{ZERO}"),
    ("PATCH", f"/api/v1/admin/users/{ZERO}"),
    ("PATCH", f"/api/v1/admin/users/{ZERO}/status"),
    ("POST", "/api/v1/admin/departments"),
    ("PATCH", f"/api/v1/admin/departments/{ZERO}"),
    ("DELETE", f"/api/v1/admin/departments/{ZERO}"),
    ("GET", "/api/v1/admin/transcript-request-types"),
    ("POST", "/api/v1/admin/transcript-request-types"),
    ("PATCH", f"/api/v1/admin/transcript-request-types/{ZERO}"),
    ("GET", "/api/v1/admin/audit-logs"),
]


@pytest.mark.parametrize("role", ["student", "staff"])
@pytest.mark.parametrize(("method", "path"), ADMIN_ENDPOINTS)
def test_non_admins_are_forbidden(
    make_client: MakeClient, factory: Factory, role: str, method: str, path: str
) -> None:
    dept = factory.department()
    client = make_client(factory.user(role, department=dept, can_manage_documents=True))
    response = client.request(method, path, json={})
    assert response.status_code == 403, (role, method, path, response.text)


@pytest.mark.parametrize(("method", "path"), ADMIN_ENDPOINTS)
def test_anonymous_is_unauthorized(make_client: MakeClient, method: str, path: str) -> None:
    client = make_client()
    client.cookies.set("ca_csrf", "c" * 20)
    client.headers["X-CSRF-Token"] = "c" * 20
    assert client.request(method, path, json={}).status_code == 401


@pytest.fixture
def admin_client(make_client: MakeClient, factory: Factory) -> TestClient:
    return make_client(factory.user("admin", email="admin@example.edu"))


def test_admin_creates_staff_account(
    admin_client: TestClient, factory: Factory, make_client: MakeClient, db: Session
) -> None:
    dept = factory.department("Registrar")
    response = admin_client.post(
        "/api/v1/admin/users",
        json={
            "full_name": "Selam Tadesse",
            "email": "Selam@Example.edu",
            "password": PASSWORD,
            "role": "staff",
            "department_id": str(dept.id),
            "can_manage_documents": True,
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["role"] == "staff" and body["can_manage_documents"] is True
    assert body["department"]["name"] == "Registrar"
    sign_in(make_client(), "selam@example.edu")
    assert db.scalar(select(AuditLog).where(AuditLog.action == "user.created")) is not None


def test_admin_create_user_validation(admin_client: TestClient, factory: Factory) -> None:
    dept = factory.department()
    base = {"full_name": "X Y", "email": "x@example.edu", "password": PASSWORD}
    # Students self-register.
    assert (
        admin_client.post("/api/v1/admin/users", json={**base, "role": "student"}).status_code
        == 422
    )
    # Staff need a department.
    assert (
        admin_client.post("/api/v1/admin/users", json={**base, "role": "staff"}).status_code == 422
    )
    # Weak password.
    weak = {**base, "password": "weak", "role": "staff", "department_id": str(dept.id)}
    assert admin_client.post("/api/v1/admin/users", json=weak).status_code == 422
    # Duplicate email.
    factory.user("staff", email="taken@example.edu", department=dept)
    dup = {**base, "email": "taken@example.edu", "role": "staff", "department_id": str(dept.id)}
    assert admin_client.post("/api/v1/admin/users", json=dup).status_code == 409


def test_admin_lists_and_filters_users(admin_client: TestClient, factory: Factory) -> None:
    dept = factory.department()
    for _ in range(3):
        factory.user("student")
    factory.user("staff", department=dept, full_name="Meron Alemu")

    page = admin_client.get("/api/v1/admin/users?role=student&page_size=2").json()
    assert page["total"] == 3 and len(page["items"]) == 2 and page["page"] == 1
    search = admin_client.get("/api/v1/admin/users?q=meron").json()
    assert [u["full_name"] for u in search["items"]] == ["Meron Alemu"]
    assert admin_client.get("/api/v1/admin/users?page_size=500").status_code == 422


def test_role_change_is_audited_and_takes_effect(
    admin_client: TestClient, factory: Factory, make_client: MakeClient, db: Session
) -> None:
    dept = factory.department()
    staff = factory.user("staff", department=dept)
    staff_client = make_client(staff)
    assert staff_client.get("/api/v1/admin/users").status_code == 403

    response = admin_client.patch(f"/api/v1/admin/users/{staff.id}", json={"role": "admin"})
    assert response.status_code == 200 and response.json()["role"] == "admin"
    # Role is read from the database on every request, so the existing session is promoted.
    assert staff_client.get("/api/v1/admin/users").status_code == 200
    log = db.scalar(select(AuditLog).where(AuditLog.action == "user.role_changed"))
    assert log is not None and log.details == {"from": "staff", "to": "admin"}


def test_role_change_guards(admin_client: TestClient, factory: Factory, db: Session) -> None:
    student = factory.user("student")
    me = admin_client.get("/api/v1/auth/me").json()

    assert (
        admin_client.patch(f"/api/v1/admin/users/{student.id}", json={"role": "staff"}).status_code
        == 409
    )
    own = admin_client.patch(f"/api/v1/admin/users/{me['id']}", json={"role": "staff"})
    assert own.status_code == 409


def test_last_admin_cannot_be_demoted_or_deactivated(
    admin_client: TestClient, factory: Factory, make_client: MakeClient
) -> None:
    other_admin = factory.user("admin")
    other_client = make_client(other_admin)
    me = admin_client.get("/api/v1/auth/me").json()

    # Two admins: one may deactivate the other.
    assert (
        other_client.patch(
            f"/api/v1/admin/users/{me['id']}/status", json={"is_active": False}
        ).status_code
        == 200
    )
    # Now only other_admin remains and can't remove themselves.
    response = other_client.patch(
        f"/api/v1/admin/users/{other_admin.id}/status", json={"is_active": False}
    )
    assert response.status_code == 409


def test_deactivation_ends_sessions(
    admin_client: TestClient, factory: Factory, make_client: MakeClient, db: Session
) -> None:
    student = factory.user()
    student_client = make_client(student)
    response = admin_client.patch(
        f"/api/v1/admin/users/{student.id}/status", json={"is_active": False}
    )
    assert response.status_code == 200 and response.json()["is_active"] is False
    assert student_client.get("/api/v1/auth/me").status_code == 401
    assert student_client.post("/api/v1/auth/refresh").status_code == 401
    assert db.scalar(select(AuditLog).where(AuditLog.action == "user.deactivated")) is not None

    assert (
        admin_client.patch(
            f"/api/v1/admin/users/{student.id}/status", json={"is_active": True}
        ).status_code
        == 200
    )
    sign_in(make_client(), student.email)


def test_admin_cannot_deactivate_self(admin_client: TestClient) -> None:
    me = admin_client.get("/api/v1/auth/me").json()
    assert (
        admin_client.patch(
            f"/api/v1/admin/users/{me['id']}/status", json={"is_active": False}
        ).status_code
        == 409
    )


def test_unknown_user_is_404(admin_client: TestClient) -> None:
    assert admin_client.get(f"/api/v1/admin/users/{ZERO}").status_code == 404


def test_department_crud(admin_client: TestClient, factory: Factory) -> None:
    created = admin_client.post("/api/v1/admin/departments", json={"name": "Software Engineering"})
    assert created.status_code == 201
    dept_id = created.json()["id"]
    assert (
        admin_client.post(
            "/api/v1/admin/departments", json={"name": "software engineering"}
        ).status_code
        == 409
    )

    renamed = admin_client.patch(
        f"/api/v1/admin/departments/{dept_id}", json={"description": "SE dept"}
    )
    assert renamed.status_code == 200 and renamed.json()["description"] == "SE dept"

    in_use = factory.department("Physics")
    factory.user("staff", department=in_use)
    assert admin_client.delete(f"/api/v1/admin/departments/{in_use.id}").status_code == 409
    assert admin_client.delete(f"/api/v1/admin/departments/{dept_id}").status_code == 204
    assert admin_client.delete(f"/api/v1/admin/departments/{dept_id}").status_code == 404


def test_transcript_request_types(
    admin_client: TestClient, factory: Factory, make_client: MakeClient
) -> None:
    created = admin_client.post(
        "/api/v1/admin/transcript-request-types",
        json={"name": "Official transcript", "description": "Sealed"},
    )
    assert created.status_code == 201
    type_id = created.json()["id"]
    assert (
        admin_client.post(
            "/api/v1/admin/transcript-request-types", json={"name": "official TRANSCRIPT"}
        ).status_code
        == 409
    )

    student = make_client(factory.user())
    assert [t["name"] for t in student.get("/api/v1/transcript-request-types").json()] == [
        "Official transcript"
    ]

    assert (
        admin_client.patch(
            f"/api/v1/admin/transcript-request-types/{type_id}", json={"is_active": False}
        ).status_code
        == 200
    )
    assert student.get("/api/v1/transcript-request-types").json() == []
    assert len(admin_client.get("/api/v1/admin/transcript-request-types").json()) == 1


def test_audit_log_listing_and_filters(admin_client: TestClient, factory: Factory) -> None:
    admin_client.post("/api/v1/admin/departments", json={"name": "Chemistry"})
    page = admin_client.get("/api/v1/admin/audit-logs").json()
    actions = [item["action"] for item in page["items"]]
    assert "department.created" in actions and "auth.login_succeeded" in actions
    filtered = admin_client.get("/api/v1/admin/audit-logs?action=department.created").json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["details"] == {"name": "Chemistry"}
