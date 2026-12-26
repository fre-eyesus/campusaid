"""Authentication flows (PRD FR-001 to FR-005, §10.2)."""

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from app.modules.auth.models import PasswordResetToken, RefreshToken
from app.modules.users.models import User
from tests.conftest import PASSWORD, Factory, sign_in

MakeClient = Callable[..., TestClient]

REGISTRATION = {
    "full_name": "  Hanna   Bekele ",
    "email": "Hanna.Bekele@Example.edu",
    "student_id": "ugr/1234/15",
    "password": PASSWORD,
    "password_confirm": PASSWORD,
}


def _actions(db: Session) -> list[str]:
    db.expire_all()
    return list(db.scalars(select(AuditLog.action).order_by(AuditLog.created_at)))


# ---- Registration ----


def test_register_creates_signed_in_student(make_client: MakeClient, db: Session) -> None:
    client = make_client()
    response = client.post("/api/v1/auth/register", json=REGISTRATION)

    assert response.status_code == 201, response.text
    user = response.json()["user"]
    assert user["role"] == "student"
    assert user["full_name"] == "Hanna Bekele"
    assert user["email"] == "hanna.bekele@example.edu"
    assert user["student_id"] == "UGR/1234/15"
    assert "password_hash" not in user and "password" not in response.text
    for cookie in ("ca_access", "ca_refresh", "ca_csrf"):
        assert cookie in client.cookies

    set_cookie = "\n".join(response.headers.get_list("set-cookie"))
    assert re.search(r"ca_access=[^;]+;.*HttpOnly", set_cookie, re.IGNORECASE)
    assert re.search(r"ca_refresh=[^;]+;.*Path=/api/v1/auth", set_cookie, re.IGNORECASE)
    assert "samesite=lax" in set_cookie.lower()

    stored = db.scalar(select(User).where(User.email == "hanna.bekele@example.edu"))
    assert stored is not None and stored.password_hash.startswith("$argon2id$")
    assert "auth.registered" in _actions(db)
    assert client.get("/api/v1/auth/me").json()["email"] == "hanna.bekele@example.edu"


def test_register_rejects_role_field(make_client: MakeClient) -> None:
    response = make_client().post("/api/v1/auth/register", json={**REGISTRATION, "role": "admin"})
    assert response.status_code == 422
    assert any(f["field"] == "role" for f in response.json()["error"]["details"]["fields"])


def test_register_duplicate_email_and_student_id(make_client: MakeClient, factory: Factory) -> None:
    existing = factory.user("student", email="hanna.bekele@example.edu")
    body = {**REGISTRATION, "student_id": existing.student_id}
    response = make_client().post("/api/v1/auth/register", json=body)
    assert response.status_code == 409
    fields = response.json()["error"]["details"]["fields"]
    assert set(fields) == {"email", "student_id"}


def test_register_validates_password(make_client: MakeClient) -> None:
    client = make_client()
    weak = client.post(
        "/api/v1/auth/register",
        json={**REGISTRATION, "password": "password", "password_confirm": "password"},
    )
    assert weak.status_code == 422
    mismatch = client.post(
        "/api/v1/auth/register", json={**REGISTRATION, "password_confirm": "Different-2026!"}
    )
    assert mismatch.status_code == 422
    assert "match" in mismatch.text


def test_register_validates_student_id_and_email(make_client: MakeClient) -> None:
    client = make_client()
    assert (
        client.post(
            "/api/v1/auth/register", json={**REGISTRATION, "student_id": "<script>"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/auth/register", json={**REGISTRATION, "email": "not-an-email"}
        ).status_code
        == 422
    )


# ---- Login / logout ----


def test_login_success_records_audit_and_last_login(
    make_client: MakeClient, factory: Factory, db: Session
) -> None:
    user = factory.user("staff")
    client = make_client()
    response = client.post(
        "/api/v1/auth/login", json={"email": user.email.upper(), "password": PASSWORD}
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "staff"
    db.refresh(user)
    assert user.last_login_at is not None
    assert "auth.login_succeeded" in _actions(db)


def test_login_failure_is_generic(make_client: MakeClient, factory: Factory, db: Session) -> None:
    user = factory.user()
    client = make_client()
    wrong = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": "Wrong-Pass-2026"}
    )
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.edu", "password": "Wrong-Pass-2026"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["message"] == "Invalid email or password."
    assert _actions(db).count("auth.login_failed") == 2


def test_inactive_user_cannot_log_in(make_client: MakeClient, factory: Factory) -> None:
    user = factory.user(is_active=False)
    response = make_client().post(
        "/api/v1/auth/login", json={"email": user.email, "password": PASSWORD}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_protected_endpoint_requires_session(make_client: MakeClient) -> None:
    response = make_client().get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_tampered_access_cookie_is_rejected(make_client: MakeClient, factory: Factory) -> None:
    client = make_client(factory.user())
    tampered = client.cookies["ca_access"][:-4] + "abcd"
    client.cookies.clear()
    client.cookies.set("ca_access", tampered)
    assert client.get("/api/v1/auth/me").status_code == 401


def test_logout_revokes_refresh_token(
    make_client: MakeClient, factory: Factory, db: Session
) -> None:
    client = make_client(factory.user())
    refresh_cookie = client.cookies["ca_refresh"]

    response = client.post("/api/v1/auth/logout")
    assert response.status_code == 204
    assert "ca_access" not in client.cookies

    # Replaying the old refresh token no longer works.
    attacker = make_client()
    attacker.cookies.set("ca_refresh", refresh_cookie, path="/api/v1/auth")
    attacker.cookies.set("ca_csrf", "x" * 20)
    attacker.headers["X-CSRF-Token"] = "x" * 20
    assert attacker.post("/api/v1/auth/refresh").status_code == 401
    actions = _actions(db)
    assert "auth.logout" in actions
    # A token ended by logout is just expired; only replaying a rotated token is theft.
    assert "auth.refresh_token_reuse_detected" not in actions


# ---- Refresh rotation ----


def test_refresh_rotates_tokens(make_client: MakeClient, factory: Factory) -> None:
    client = make_client(factory.user())
    old_refresh = client.cookies["ca_refresh"]

    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 200
    assert client.cookies["ca_refresh"] != old_refresh
    client.headers["X-CSRF-Token"] = client.cookies["ca_csrf"]
    assert client.get("/api/v1/auth/me").status_code == 200


def test_refresh_token_reuse_revokes_the_family(
    make_client: MakeClient, factory: Factory, db: Session
) -> None:
    client = make_client(factory.user())
    stolen = client.cookies["ca_refresh"]
    assert client.post("/api/v1/auth/refresh").status_code == 200  # legitimate rotation
    client.headers["X-CSRF-Token"] = client.cookies["ca_csrf"]

    thief = make_client()
    thief.cookies.set("ca_refresh", stolen, path="/api/v1/auth")
    thief.cookies.set("ca_csrf", "t" * 20)
    thief.headers["X-CSRF-Token"] = "t" * 20
    assert thief.post("/api/v1/auth/refresh").status_code == 401

    # The legitimate client's newer token was revoked too.
    assert client.post("/api/v1/auth/refresh").status_code == 401
    db.expire_all()
    assert all(t.revoked_at is not None for t in db.scalars(select(RefreshToken)))
    assert "auth.refresh_token_reuse_detected" in _actions(db)


def test_expired_refresh_token_is_rejected(
    make_client: MakeClient, factory: Factory, db: Session
) -> None:
    client = make_client(factory.user())
    db.execute(update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_deactivated_user_loses_access_immediately(
    make_client: MakeClient, factory: Factory, db: Session
) -> None:
    user = factory.user()
    client = make_client(user)
    user.is_active = False
    db.commit()
    assert client.get("/api/v1/auth/me").status_code == 401


# ---- CSRF ----


def test_unsafe_request_without_csrf_header_is_rejected(
    make_client: MakeClient, factory: Factory
) -> None:
    client = make_client(factory.user())
    del client.headers["X-CSRF-Token"]
    response = client.patch("/api/v1/users/me", json={"full_name": "New Name"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"

    client.headers["X-CSRF-Token"] = "forged-value-that-does-not-match"
    assert client.patch("/api/v1/users/me", json={"full_name": "New Name"}).status_code == 403
    assert client.post("/api/v1/auth/logout").status_code == 403


# ---- Rate limiting ----


def test_login_is_rate_limited_per_email(make_client: MakeClient, factory: Factory) -> None:
    user = factory.user()
    client = make_client()
    statuses = [
        client.post(
            "/api/v1/auth/login", json={"email": user.email, "password": "Wrong-Pass-2026"}
        ).status_code
        for _ in range(11)
    ]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429
    blocked = client.post("/api/v1/auth/login", json={"email": user.email, "password": PASSWORD})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"


# ---- Password recovery ----


def _reset_token(app: Any) -> str:
    body = app.state.email_sender.outbox[-1].body
    match = re.search(r"#token=([A-Za-z0-9_\-]+)", body)
    assert match
    return match.group(1)


def test_forgot_password_does_not_reveal_accounts(make_client: MakeClient, app: Any) -> None:
    response = make_client().post(
        "/api/v1/auth/forgot-password", json={"email": "nobody@example.edu"}
    )
    assert response.status_code == 202
    assert app.state.email_sender.outbox == []


def test_password_reset_flow(
    make_client: MakeClient, factory: Factory, app: Any, db: Session
) -> None:
    user = factory.user()
    signed_in = make_client(user)

    client = make_client()
    known = client.post("/api/v1/auth/forgot-password", json={"email": user.email})
    assert known.status_code == 202
    assert known.json() == {
        "message": "If an account exists for that email, we've sent a link to reset the password."
    }
    email = app.state.email_sender.outbox[-1]
    assert email.to == user.email
    token = _reset_token(app)
    stored = db.scalar(select(PasswordResetToken))
    assert stored is not None and stored.token_hash != token  # only the hash is stored

    new_password = "Brand-New-Pass-2026"
    body = {"token": token, "new_password": new_password, "new_password_confirm": new_password}
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 200

    # Single use.
    again = client.post("/api/v1/auth/reset-password", json=body)
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "INVALID_RESET_TOKEN"

    # Old password fails, new one works, and other sessions were signed out.
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": user.email, "password": PASSWORD}
        ).status_code
        == 401
    )
    sign_in(make_client(), user.email, new_password)
    assert signed_in.post("/api/v1/auth/refresh").status_code == 401
    assert "auth.password_reset_completed" in _actions(db)


def test_expired_reset_token_is_rejected(
    make_client: MakeClient, factory: Factory, app: Any, db: Session
) -> None:
    user = factory.user()
    client = make_client()
    client.post("/api/v1/auth/forgot-password", json={"email": user.email})
    token = _reset_token(app)
    db.execute(
        update(PasswordResetToken).values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
    )
    db.commit()
    body = {
        "token": token,
        "new_password": "Brand-New-Pass-2026",
        "new_password_confirm": "Brand-New-Pass-2026",
    }
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 400


def test_newer_reset_link_invalidates_older_one(
    make_client: MakeClient, factory: Factory, app: Any
) -> None:
    user = factory.user()
    client = make_client()
    client.post("/api/v1/auth/forgot-password", json={"email": user.email})
    first = _reset_token(app)
    client.post("/api/v1/auth/forgot-password", json={"email": user.email})
    body = {
        "token": first,
        "new_password": "Brand-New-Pass-2026",
        "new_password_confirm": "Brand-New-Pass-2026",
    }
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 400


def test_failed_refresh_clears_the_cookies(
    make_client: MakeClient, factory: Factory, db: Session
) -> None:
    """Regression: a deactivated user was sent back and forth between two pages."""
    user = factory.user()
    client = make_client(user)
    user.is_active = False
    db.commit()
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "SESSION_EXPIRED"
    assert not client.cookies
