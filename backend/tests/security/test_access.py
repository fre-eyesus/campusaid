"""Every endpoint against every role (PRD §3.4, §10.2, §11.6).

The endpoint list comes from the application itself, so a new endpoint fails these tests until
someone decides, here, who may use it.
"""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.csrf import EXEMPT_PATHS
from app.main import create_app
from tests.conftest import Factory

MakeClient = Callable[..., TestClient]
ZERO = "00000000-0000-0000-0000-000000000000"

STUDENT, STAFF, MANAGER, ADMIN = "student", "staff", "manager", "admin"
ROLES = (STUDENT, STAFF, MANAGER, ADMIN)  # manager: staff with document permission
PUBLIC = None
ANYONE = set(ROLES)
HANDLERS = {STAFF, MANAGER, ADMIN}
DOCUMENTS = {MANAGER, ADMIN}

ACCESS: dict[str, set[str] | None] = {
    "GET /health": PUBLIC,
    "POST /auth/register": PUBLIC,
    "POST /auth/login": PUBLIC,
    "POST /auth/logout": PUBLIC,
    "POST /auth/forgot-password": PUBLIC,
    "POST /auth/reset-password": PUBLIC,
    "POST /auth/refresh": ANYONE,
    "GET /auth/me": ANYONE,
    "GET /users/me": ANYONE,
    "PATCH /users/me": ANYONE,
    "POST /users/me/password": ANYONE,
    "GET /departments": ANYONE,
    "GET /transcript-request-types": ANYONE,
    "GET /notifications": ANYONE,
    "PATCH /notifications/read-all": ANYONE,
    "PATCH /notifications/{notification_id}/read": ANYONE,
    "GET /conversations": ANYONE,
    "POST /conversations": ANYONE,
    "GET /conversations/{conversation_id}": ANYONE,
    "DELETE /conversations/{conversation_id}": ANYONE,
    "POST /conversations/{conversation_id}/messages": ANYONE,
    "GET /documents": ANYONE,
    "GET /documents/{document_id}/chunks/{chunk_id}": ANYONE,
    "GET /student/dashboard": {STUDENT},
    "GET /staff/dashboard": {STAFF, MANAGER},
    "GET /admin/dashboard": {ADMIN},
    "GET /admin/settings": {ADMIN},
    "GET /admin/audit-logs": {ADMIN},
    "GET /admin/users": {ADMIN},
    "POST /admin/users": {ADMIN},
    "GET /admin/users/{user_id}": {ADMIN},
    "PATCH /admin/users/{user_id}": {ADMIN},
    "PATCH /admin/users/{user_id}/status": {ADMIN},
    "POST /admin/departments": {ADMIN},
    "PATCH /admin/departments/{department_id}": {ADMIN},
    "DELETE /admin/departments/{department_id}": {ADMIN},
    "GET /admin/transcript-request-types": {ADMIN},
    "POST /admin/transcript-request-types": {ADMIN},
    "PATCH /admin/transcript-request-types/{type_id}": {ADMIN},
    "PATCH /admin/inquiries/{inquiry_id}/assign": {ADMIN},
    "PATCH /admin/transcript-requests/{request_id}/assign": {ADMIN},
    "GET /admin/documents": DOCUMENTS,
    "POST /admin/documents": DOCUMENTS,
    "GET /admin/documents/{document_id}": DOCUMENTS,
    "PATCH /admin/documents/{document_id}": DOCUMENTS,
    "DELETE /admin/documents/{document_id}": DOCUMENTS,
    "GET /admin/documents/{document_id}/versions": DOCUMENTS,
    "GET /admin/documents/{document_id}/chunks": DOCUMENTS,
    "GET /admin/documents/{document_id}/file": DOCUMENTS,
    "PATCH /admin/documents/{document_id}/approval": DOCUMENTS,
    "PATCH /admin/documents/{document_id}/status": DOCUMENTS,
    "POST /admin/documents/{document_id}/process": DOCUMENTS,
    "GET /inquiries": HANDLERS,
    "POST /inquiries": {STUDENT},
    "GET /inquiries/my": {STUDENT},
    "GET /inquiries/{inquiry_id}": ANYONE,
    "PATCH /inquiries/{inquiry_id}": {STUDENT},
    "GET /inquiries/{inquiry_id}/attachment": ANYONE,
    "POST /inquiries/{inquiry_id}/responses": ANYONE,
    "PATCH /inquiries/{inquiry_id}/status": HANDLERS,
    "GET /transcript-requests": HANDLERS,
    "POST /transcript-requests": {STUDENT},
    "GET /transcript-requests/my": {STUDENT},
    "GET /transcript-requests/{request_id}": ANYONE,
    "PATCH /transcript-requests/{request_id}": {STUDENT},
    "POST /transcript-requests/{request_id}/responses": ANYONE,
    "PATCH /transcript-requests/{request_id}/status": HANDLERS,
}


def endpoints() -> list[str]:
    return sorted(
        f"{method.upper()} {path.removeprefix('/api/v1')}"
        for path, operations in create_app().openapi()["paths"].items()
        for method in operations
    )


def call(client: TestClient, endpoint: str) -> Any:
    method, path = endpoint.split(" ")
    for name in ("user", "department", "type", "document", "chunk", "inquiry", "request"):
        path = path.replace(f"{{{name}_id}}", ZERO)
    path = path.replace("{conversation_id}", ZERO).replace("{notification_id}", ZERO)
    assert "{" not in path
    return client.request(method, f"/api/v1{path}", json={} if method != "GET" else None)


def test_every_endpoint_has_an_access_decision() -> None:
    assert set(endpoints()) == set(ACCESS)


def test_anonymous_visitors_reach_only_public_endpoints(make_client: MakeClient) -> None:
    client = make_client()
    client.cookies.set("ca_csrf", "c" * 20)
    client.headers["X-CSRF-Token"] = "c" * 20
    for endpoint, allowed in ACCESS.items():
        status = call(client, endpoint).status_code
        assert (status == 401) == (allowed is not PUBLIC), (endpoint, status)


@pytest.mark.parametrize("role", ROLES)
def test_roles_reach_only_their_endpoints(
    make_client: MakeClient, factory: Factory, app: Any, role: str
) -> None:
    user = factory.user(
        "staff" if role == MANAGER else role,
        department=factory.department(),
        can_manage_documents=role == MANAGER,
    )
    client = make_client(user)
    for endpoint, allowed in ACCESS.items():
        if endpoint in ("POST /auth/logout", "POST /auth/refresh"):
            continue  # these replace or end the session used here
        app.state.rate_limiter.reset()
        response = call(client, endpoint)
        assert response.status_code < 500, (endpoint, response.text)
        denied = response.status_code == 403
        assert denied == (allowed is not PUBLIC and role not in allowed), (role, endpoint)


def test_every_change_needs_a_csrf_token(make_client: MakeClient, factory: Factory) -> None:
    client = make_client(factory.user("admin"))
    del client.headers["X-CSRF-Token"]
    for endpoint in ACCESS:
        method, path = endpoint.split(" ")
        if method == "GET" or f"/api/v1{path}" in EXEMPT_PATHS:
            continue
        response = call(client, endpoint)
        assert response.status_code == 403, endpoint
        assert response.json()["error"]["code"] == "CSRF_FAILED", endpoint


def test_reading_never_changes_anything_by_method_override(
    make_client: MakeClient, factory: Factory
) -> None:
    target = factory.user("student")
    client = make_client(factory.user("admin"))
    del client.headers["X-CSRF-Token"]
    client.get(
        f"/api/v1/admin/users/{target.id}/status?is_active=false",
        headers={"X-HTTP-Method-Override": "PATCH"},
    )
    assert client.get(f"/api/v1/admin/users/{target.id}").json()["is_active"] is True
