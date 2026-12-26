from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.documents.models import Document, retrievable
from app.modules.requests.models import CourseInquiry, TranscriptRequest, TranscriptRequestType
from app.modules.users.models import User, UserRole
from seed import demo
from tests.conftest import PASSWORD, sign_in


def test_demo_data(
    db: Session,
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(get_settings(), "storage_path", str(tmp_path))
    monkeypatch.setenv("CAMPUSAID_DEMO_PASSWORD", PASSWORD)
    db.add_all(
        [TranscriptRequestType(name=n) for n in ("Official transcript", "Unofficial transcript")]
    )
    db.commit()
    assert demo.main() == 0

    def count(model: type, *where: object) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0  # type: ignore[arg-type]

    # PRD §20.4: one administrator, two staff, several students, documents, and requests.
    assert count(User, User.role == UserRole.ADMIN) == 1
    assert count(User, User.role == UserRole.STAFF) == 2
    assert count(User, User.role == UserRole.STUDENT) == 4
    assert (count(Document), count(Document, retrievable())) == (5, 4)
    assert (count(CourseInquiry), count(TranscriptRequest)) == (5, 3)
    assert all(t.startswith("[SAMPLE]") for t in db.scalars(select(Document.title)))

    student = sign_in(client, demo.email_of("student1"))
    view = student.get("/api/v1/student/dashboard").json()
    assert view["waiting_for_you"] == 1 and view["unread_notifications"] > 5

    users = count(User)
    assert demo.main() == 0  # running it again changes nothing
    assert "already there" in capsys.readouterr().out
    assert count(User) == users


def test_demo_data_is_refused_in_production(monkeypatch: pytest.MonkeyPatch, db: Session) -> None:
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert demo.main() == 1
    assert db.scalar(select(func.count()).select_from(User)) == 0
