"""Hostile input (PRD §11.6): injection, privilege escalation, malicious files, and leaks."""

import io
import re
import zlib
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import CLEANUP_SECONDS, RateLimiter
from app.main import create_app
from app.modules.users.models import User, UserRole
from tests.conftest import PASSWORD, Factory

MakeClient = Callable[..., TestClient]
API = "/api/v1"
SQL = [
    "' OR '1'='1",
    "'; DROP TABLE users; --",
    "%' UNION SELECT password_hash FROM users --",
    "\\",
]
HTML = '<script>alert(1)</script><img src=x onerror="alert(1)">'


# ---- Injection ----


@pytest.mark.parametrize("payload", SQL)
def test_sql_injection_is_treated_as_text(
    make_client: MakeClient, factory: Factory, db: Session, payload: str
) -> None:
    admin = make_client(factory.user("admin"))
    factory.inquiry(factory.user("student"))
    before = db.scalar(select(func.count()).select_from(User))
    for path in (
        "/admin/users",
        "/admin/documents",
        "/documents",
        "/inquiries",
        "/transcript-requests",
    ):
        response = admin.get(f"{API}{path}", params={"q": payload})
        assert (response.status_code, response.json()["total"]) == (200, 0), path
    log = admin.get(f"{API}/admin/audit-logs", params={"action": payload, "entity_id": payload})
    assert log.json()["total"] == 0
    login = admin.post(f"{API}/auth/login", json={"email": payload, "password": payload})
    assert login.status_code == 422
    created = admin.post(f"{API}/admin/departments", json={"name": f"Dept {payload}"})
    assert " ".join(f"Dept {payload}".split()) == created.json()["name"]
    db.rollback()
    assert db.scalar(select(func.count()).select_from(User)) == before


def test_html_is_stored_as_text_and_never_served_as_a_page(
    make_client: MakeClient, factory: Factory
) -> None:
    student = make_client(factory.user("student"))
    form = {"title": f"Hi {HTML}", "category": "other", "description": HTML}
    created = student.post(f"{API}/inquiries", data=form)
    response = student.get(f"{API}/inquiries/{created.json()['id']}")
    assert response.json()["description"] == HTML  # escaped when displayed, not altered here
    assert response.headers["Content-Type"] == "application/json"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]


@pytest.mark.parametrize("value", ["\x00", "\ud800", "a\x00b" * 10])
def test_unstorable_text_is_rejected_cleanly(
    make_client: MakeClient, factory: Factory, value: str
) -> None:
    admin = make_client(factory.user("admin"))
    escaped = "".join(f"\\u{ord(c):04x}" for c in value)
    body = f'{{"name": "Dept {escaped}"}}'
    response = admin.post(
        f"{API}/admin/departments", content=body, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422, response.text


# ---- Privilege escalation ----


def test_nobody_can_grant_themselves_more_rights(
    make_client: MakeClient, factory: Factory, db: Session
) -> None:
    extra = {"role": "admin", "is_active": True, "can_manage_documents": True, "id": "x"}
    register = {
        "full_name": "Eve Example",
        "email": "eve@example.edu",
        "student_id": "UGR/9/26",
        "password": PASSWORD,
        "password_confirm": PASSWORD,
    }
    anonymous = make_client()
    student = make_client(factory.user("student"))
    staff = make_client(factory.user("staff", department=factory.department()))
    for field, value in extra.items():
        response = anonymous.post(f"{API}/auth/register", json=register | {field: value})
        assert response.status_code == 422, field
        for client in (student, staff):
            assert client.patch(f"{API}/users/me", json={field: value}).status_code == 422, field
    admins = select(func.count()).select_from(User).where(User.role == UserRole.ADMIN)
    assert db.scalar(admins) == 0


def test_a_token_cannot_claim_a_higher_role(make_client: MakeClient, factory: Factory) -> None:
    """Even a correctly signed token only identifies the user; the role comes from the database."""
    from datetime import timedelta

    from app.core.security import create_access_token

    student = factory.user("student")
    token, _ = create_access_token(
        user_id=student.id,
        role="admin",
        secret=get_settings().secret_key,
        ttl=timedelta(minutes=5),
    )
    client = make_client()
    client.cookies.set("ca_access", token)
    assert client.get(f"{API}/auth/me").json()["role"] == "student"
    assert client.get(f"{API}/admin/users").status_code == 403


# ---- Files ----


def _pdf_with_stream(data: bytes, length: int) -> bytes:
    out = io.BytesIO(b"")
    out.write(b"%PDF-1.4\n")
    offsets = []
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 9 9]/Contents 4 0 R/Resources<</Font<</F 5 0 R>>>>>>",
        b"<</Filter/FlateDecode/Length %d>>stream\n%s\nendstream" % (length, data),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj%s\nendobj\n" % (number, body))
    start = out.tell()
    out.write(b"xref\n0 6\n0000000000 65535 f \n")
    out.write(b"".join(b"%010d 00000 n \n" % o for o in offsets))
    out.write(b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % start)
    return out.getvalue()


def test_decompression_bomb_is_rejected(make_client: MakeClient, factory: Factory) -> None:
    compressor = zlib.compressobj(9)
    block = b"(A) Tj " * 150_000
    packed = b"".join(compressor.compress(block) for _ in range(1500)) + compressor.flush()
    bomb = _pdf_with_stream(packed, len(packed))
    assert len(bomb) < 6 * 1024 * 1024  # about 1.5 GB when unpacked
    admin = make_client(factory.user("admin"))
    response = admin.post(
        f"{API}/admin/documents",
        data={"title": "Bomb", "category": "other"},
        files={"file": ("bomb.pdf", bomb)},
    )
    assert (response.status_code, response.json()["error"]["code"]) == (422, "INVALID_DOCUMENT")
    assert admin.get(f"{API}/health").status_code == 200


@pytest.mark.parametrize(
    "name", ["../../etc/cron.d/x.txt", "C:\\evil\\x.txt", "a\r\nSet-Cookie: x.txt"]
)
def test_hostile_file_names_are_harmless(
    make_client: MakeClient, factory: Factory, app: Any, name: str
) -> None:
    from app.core.files import download, safe_filename

    safe = safe_filename(name)
    assert not re.search(r"[/\\\r\n]", safe)
    header = download(b"", f'{safe}"; x=\r\n').headers["Content-Disposition"]
    assert not re.search(r'[\r\n"]', header)


# ---- Leaks ----


def test_password_hashes_and_tokens_never_appear_in_responses(
    make_client: MakeClient, factory: Factory
) -> None:
    factory.user("staff", department=factory.department())
    admin = make_client(factory.user("admin"))
    pages = ["/auth/me", "/users/me", "/admin/users", "/admin/audit-logs", "/admin/settings"]
    text = "".join(admin.get(f"{API}{p}").text for p in pages)
    for secret in ("argon2", "password_hash", "token_hash", get_settings().secret_key):
        assert secret not in text


def production(**changes: Any) -> Settings:
    values: dict[str, Any] = {
        "environment": "production",
        "secret_key": "s" * 40,
        "database_url": get_settings().database_url,
        "email_backend": "smtp",
        "smtp_host": "mail.example.edu",
        "llm_provider": "openai",
        "_env_file": None,
    }
    return Settings(**(values | changes))


def test_production_hides_docs_and_protects_cookies() -> None:
    settings = production()
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/docs").status_code == 404
        assert client.get("/api/openapi.json").status_code == 404
        assert "max-age=" in client.get(f"{API}/health").headers["Strict-Transport-Security"]
    assert settings.secure_cookies


@pytest.mark.parametrize(
    "unsafe",
    [
        {"secret_key": "change-me-to-a-long-random-string-at-least-32-chars"},
        {"secret_key": "short"},
        {"email_backend": "console"},
        {"cookie_secure": False},
        {"llm_provider": "fake"},
    ],
)
def test_production_refuses_unsafe_settings(unsafe: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        production(**unsafe)


def test_other_websites_get_no_cors_permission(client: TestClient) -> None:
    for origin in ("https://evil.example", "null", "http://localhost:3000.evil.example"):
        response = client.options(
            f"{API}/users/me",
            headers={"Origin": origin, "Access-Control-Request-Method": "PATCH"},
        )
        assert "access-control-allow-origin" not in response.headers


# ---- Abuse ----


def test_rate_limiter_forgets_old_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [1000.0]
    monkeypatch.setattr("app.core.rate_limit.time.monotonic", lambda: now[0])
    limiter = RateLimiter()
    for i in range(500):
        limiter.hit(f"login:email:{i}@example.edu", limit=5)
    assert len(limiter._hits) == 500
    now[0] += CLEANUP_SECONDS + 1
    limiter.hit("another", limit=5)
    assert list(limiter._hits) == ["another"]


def test_mail_server_trouble_does_not_reveal_accounts(
    make_client: MakeClient, factory: Factory, app: Any
) -> None:
    class BrokenSender:
        def send(self, _: Any) -> None:
            raise OSError("mail server down")

    app.state.email_sender = BrokenSender()
    user = factory.user("student")
    client = make_client()
    known, unknown = (
        client.post(f"{API}/auth/forgot-password", json={"email": e})
        for e in (user.email, "nobody@example.edu")
    )
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert known.status_code == 202
