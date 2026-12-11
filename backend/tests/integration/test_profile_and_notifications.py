from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.notifications.service import notify
from tests.conftest import PASSWORD, Factory, sign_in

MakeClient = Callable[..., TestClient]


# ---- Profile (FR-005) ----


def test_student_updates_name_and_department(make_client: MakeClient, factory: Factory) -> None:
    dept = factory.department("Computer Science")
    client = make_client(factory.user())
    response = client.patch(
        "/api/v1/users/me", json={"full_name": "Abebe  Kebede", "department_id": str(dept.id)}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Abebe Kebede"
    assert body["department"]["name"] == "Computer Science"


def test_student_cannot_edit_role_or_student_id(make_client: MakeClient, factory: Factory) -> None:
    client = make_client(factory.user())
    for field, value in (
        ("role", "admin"),
        ("student_id", "NEW/0001"),
        ("is_active", False),
        ("email", "x@example.edu"),
    ):
        response = client.patch("/api/v1/users/me", json={field: value})
        assert response.status_code == 422, field
    assert client.get("/api/v1/users/me").json()["role"] == "student"


def test_staff_cannot_change_own_department(make_client: MakeClient, factory: Factory) -> None:
    dept = factory.department()
    client = make_client(factory.user("staff", department=dept))
    response = client.patch(
        "/api/v1/users/me", json={"department_id": str(factory.department().id)}
    )
    assert response.status_code == 403


def test_unknown_department_is_rejected(make_client: MakeClient, factory: Factory) -> None:
    client = make_client(factory.user())
    response = client.patch(
        "/api/v1/users/me", json={"department_id": "00000000-0000-0000-0000-000000000000"}
    )
    assert response.status_code == 422


def test_change_password_keeps_current_session_and_ends_others(
    make_client: MakeClient, factory: Factory
) -> None:
    user = factory.user()
    other_device = make_client(user)
    client = make_client(user)

    wrong = client.post(
        "/api/v1/users/me/password",
        json={"current_password": "Nope-Nope-2026", "new_password": "Brand-New-Pass-2026"},
    )
    assert wrong.status_code == 422
    weak = client.post(
        "/api/v1/users/me/password", json={"current_password": PASSWORD, "new_password": "weak"}
    )
    assert weak.status_code == 422

    ok = client.post(
        "/api/v1/users/me/password",
        json={"current_password": PASSWORD, "new_password": "Brand-New-Pass-2026"},
    )
    assert ok.status_code == 204
    client.headers["X-CSRF-Token"] = client.cookies["ca_csrf"]
    assert client.post("/api/v1/auth/refresh").status_code == 200
    assert other_device.post("/api/v1/auth/refresh").status_code == 401
    sign_in(make_client(), user.email, "Brand-New-Pass-2026")


def test_departments_list_requires_sign_in(make_client: MakeClient, factory: Factory) -> None:
    factory.department("Mathematics")
    assert make_client().get("/api/v1/departments").status_code == 401
    names = [d["name"] for d in make_client(factory.user()).get("/api/v1/departments").json()]
    assert names == ["Mathematics"]


# ---- Notifications (FR-027) ----


def test_notifications_are_private_and_can_be_marked_read(
    make_client: MakeClient, factory: Factory, db: Session
) -> None:
    alice, bob = factory.user(), factory.user()
    for i in range(3):
        notify(
            db,
            user_id=alice.id,
            title=f"Update {i}",
            message="Status changed.",
            type="inquiry.status_changed",
        )
    bobs = notify(db, user_id=bob.id, title="For Bob", message="Hi", type="test")
    db.commit()

    client = make_client(alice)
    page = client.get("/api/v1/notifications?page_size=2").json()
    assert page["total"] == 3 and len(page["items"]) == 2 and page["unread_count"] == 3
    assert all(n["title"] != "For Bob" for n in page["items"])

    first = page["items"][0]["id"]
    marked = client.patch(f"/api/v1/notifications/{first}/read")
    assert marked.status_code == 200 and marked.json()["is_read"] is True
    assert client.get("/api/v1/notifications?unread_only=true").json()["total"] == 2

    # Another user's notification looks like it doesn't exist.
    assert client.patch(f"/api/v1/notifications/{bobs.id}/read").status_code == 404

    assert client.patch("/api/v1/notifications/read-all").json() == {"updated": 2}
    assert client.get("/api/v1/notifications").json()["unread_count"] == 0
    db.refresh(bobs)
    assert bobs.is_read is False
