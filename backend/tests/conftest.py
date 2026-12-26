"""Shared fixtures.

Integration tests need a real PostgreSQL + pgvector database. They read TEST_DATABASE_URL
(defaulting to the docker-compose `db-test` service) and are skipped if it is unreachable.
The test database is dedicated to tests: migrations are applied and rolled back freely.
"""

import os

# Settings must be valid before any app module is imported.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://campusaid:campusaid@localhost:5433/campusaid_test"
)
# Parallel runs (pytest -n) give every worker process its own database, created on demand.
BASE_DATABASE_URL = TEST_DATABASE_URL
if _worker := os.environ.get("PYTEST_XDIST_WORKER"):
    TEST_DATABASE_URL = f"{BASE_DATABASE_URL}_{_worker}"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-0123456789")
os.environ["ENVIRONMENT"] = "test"
os.environ["LLM_PROVIDER"] = "fake"

from collections.abc import Callable, Iterator  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = TEST_DATABASE_URL
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="session")
def database_available() -> None:
    engine = create_engine(
        BASE_DATABASE_URL, connect_args={"connect_timeout": 3}, isolation_level="AUTOCOMMIT"
    )
    try:
        with engine.connect() as conn:
            name = make_url(TEST_DATABASE_URL).database
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
            )
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{name}"'))
    except OperationalError:
        pytest.skip(f"Test database unreachable at {TEST_DATABASE_URL.split('@')[-1]}")
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def migrated_db(database_available: None) -> Iterator[None]:
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


# ---- Database-backed fixtures (Phase 2+) ----

PASSWORD = "Campus-Aid-2026!"


@pytest.fixture
def db(migrated_db: None) -> Iterator[Session]:
    """A session on the migrated test database; every table is emptied afterwards."""
    from app.db.models import Base
    from app.db.session import get_sessionmaker

    session = get_sessionmaker()()
    # A fresh migration adds default request types; tests create the ones they need.
    session.execute(text("DELETE FROM transcript_request_types"))
    session.commit()
    try:
        yield session
    finally:
        session.rollback()
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        session.commit()
        session.close()


@pytest.fixture
def app(db: Session, tmp_path: Path) -> Any:
    from app.main import create_app
    from app.storage.backends import LocalStorage

    application = create_app()
    application.state.storage = LocalStorage(tmp_path / "storage")
    return application


class Factory:
    """Creates rows directly in the database for test setup."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self._n = 0

    def _next(self) -> int:
        self._n += 1
        return self._n

    def department(self, name: str | None = None) -> Any:
        from app.modules.users.models import Department

        dept = Department(name=name or f"Department {self._next()}")
        self.db.add(dept)
        self.db.commit()
        return dept

    def user(
        self,
        role: str = "student",
        *,
        email: str | None = None,
        password: str = PASSWORD,
        department: Any = None,
        is_active: bool = True,
        can_manage_documents: bool = False,
        full_name: str | None = None,
    ) -> Any:
        from app.core.security import hash_password
        from app.modules.users.models import User, UserRole

        n = self._next()
        user = User(
            full_name=full_name or f"{role.title()} User {n}",
            email=email or f"{role}{n}@example.edu",
            student_id=f"UGR/{1000 + n}/26" if role == "student" else None,
            password_hash=hash_password(password),
            role=UserRole(role),
            department_id=department.id if department is not None else None,
            is_active=is_active,
            can_manage_documents=can_manage_documents,
        )
        self.db.add(user)
        self.db.commit()
        return user

    def request_type(self, name: str = "Official transcript") -> Any:
        from app.modules.requests.models import TranscriptRequestType

        item = TranscriptRequestType(name=name)
        self.db.add(item)
        self.db.commit()
        return item

    def inquiry(
        self,
        student: Any,
        *,
        department: Any = None,
        assigned: Any = None,
        status: str = "submitted",
    ) -> Any:
        from app.modules.requests.models import CourseInquiry, InquiryCategory, InquiryStatus

        item = CourseInquiry(
            student_id=student.id,
            department_id=department.id if department is not None else student.department_id,
            assigned_staff_id=assigned.id if assigned is not None else None,
            title=f"Inquiry {self._next()}",
            category=InquiryCategory.PREREQUISITE_REQUIREMENTS,
            description="Can I take this course without the prerequisite?",
            status=InquiryStatus(status),
        )
        self.db.add(item)
        self.db.commit()
        return item

    def transcript(
        self,
        student: Any,
        *,
        request_type: Any,
        department: Any = None,
        assigned: Any = None,
        status: str = "submitted",
    ) -> Any:
        from app.modules.requests.models import TranscriptRequest, TranscriptStatus

        item = TranscriptRequest(
            student_id=student.id,
            department_id=department.id if department is not None else student.department_id,
            assigned_staff_id=assigned.id if assigned is not None else None,
            request_type_id=request_type.id,
            full_name=student.full_name,
            student_number=student.student_id,
            department_name="Computer Science",
            program="BSc Software Engineering",
            year_of_study=3,
            purpose="Scholarship application",
            status=TranscriptStatus(status),
        )
        self.db.add(item)
        self.db.commit()
        return item

    def document(self, title: str, *chunks: str, **fields: Any) -> Any:
        """An approved, processed, retrievable document, one passage per chunk."""
        from app.modules.documents.models import (
            ApprovalStatus,
            Document,
            DocumentCategory,
            DocumentChunk,
            ProcessingStatus,
        )
        from app.providers.embeddings import FakeEmbeddingProvider

        n = self._next()
        provider = FakeEmbeddingProvider(1536)
        values: dict[str, Any] = {
            "title": title,
            "category": DocumentCategory.OTHER,
            "original_filename": f"doc{n}.txt",
            "storage_key": f"documents/test-{n}.txt",
            "mime_type": "text/plain",
            "size_bytes": 1,
            "content_sha256": f"{n:064d}",
            "approval_status": ApprovalStatus.APPROVED,
            "processing_status": ProcessingStatus.PROCESSED,
        } | fields
        if "uploaded_by" not in values:
            values["uploaded_by"] = self.user("admin").id
        document = Document(**values)
        self.db.add(document)
        self.db.flush()
        for index, (content, vector) in enumerate(
            zip(chunks, provider.embed(list(chunks)), strict=True)
        ):
            self.db.add(
                DocumentChunk(
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                    page_number=index + 1,
                    section_title=f"Section {index + 1}",
                    token_count=10,
                    embedding=vector,
                    embedding_model=provider.model,
                )
            )
        self.db.commit()
        return document


@pytest.fixture
def factory(db: Session) -> Factory:
    return Factory(db)


def sign_in(client: TestClient, email: str, password: str = PASSWORD) -> TestClient:
    """Log in and configure the client to send the CSRF header like the frontend does."""
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = client.cookies["ca_csrf"]
    return client


@pytest.fixture
def make_client(app: Any) -> Iterator[Callable[..., TestClient]]:
    """Build independent clients (separate cookie jars) against one app instance."""
    clients: list[TestClient] = []

    def _make(user: Any = None, password: str = PASSWORD) -> TestClient:
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        if user is not None:
            sign_in(c, user.email, password)
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)
