"""Document administration and the ingestion pipeline (PRD FR-014 to FR-018)."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.modules.audit.models import AuditLog
from app.modules.documents.models import (
    Document,
    DocumentChunk,
    IngestionJob,
    JobStatus,
    ProcessingStatus,
    retrievable,
)
from app.modules.ingestion import service as ingestion
from app.modules.notifications.models import Notification
from app.providers.embeddings import EmbeddingError, FakeEmbeddingProvider
from tests.conftest import Factory
from tests.unit.test_ingestion import make_pdf

MakeClient = Callable[..., TestClient]
URL = "/api/v1/admin/documents"
ZERO = "00000000-0000-0000-0000-000000000000"
RULES = (
    b"Article 1: Load\nStudents may register for at most nineteen credit hours each semester, "
    b"unless the department head agrees in writing to a higher number of hours.\n"
)


@pytest.fixture
def admin(make_client: MakeClient, factory: Factory) -> TestClient:
    return make_client(factory.user("admin", email="admin@example.edu"))


@pytest.fixture
def work(app: Any) -> Callable[[], bool]:
    """Run one pass of the ingestion worker."""

    def _work() -> bool:
        return ingestion.process_next(
            get_sessionmaker(), settings=get_settings(), storage=app.state.storage
        )

    return _work


def upload(
    client: TestClient, data: bytes = RULES, name: str = "rules.txt", **fields: Any
) -> dict[str, Any]:
    form = {"title": "Credit Rules", "category": "academic_regulations", **fields}
    response = client.post(URL, data=form, files={"file": (name, data)})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def approve(client: TestClient, document_id: str, status: str = "approved") -> Any:
    return client.patch(f"{URL}/{document_id}/approval", json={"approval_status": status})


def retrievable_titles(db: Session) -> list[str]:
    db.rollback()
    return list(db.scalars(select(Document.title).where(retrievable()).order_by(Document.title)))


def jobs(db: Session) -> list[IngestionJob]:
    db.rollback()
    db.expire_all()
    return list(db.scalars(select(IngestionJob).order_by(IngestionJob.created_at)))


# ---- Access ----


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", ""),
        ("POST", ""),
        ("GET", f"/{ZERO}"),
        ("PATCH", f"/{ZERO}"),
        ("DELETE", f"/{ZERO}"),
        ("GET", f"/{ZERO}/versions"),
        ("GET", f"/{ZERO}/chunks"),
        ("GET", f"/{ZERO}/file"),
        ("PATCH", f"/{ZERO}/approval"),
        ("PATCH", f"/{ZERO}/status"),
        ("POST", f"/{ZERO}/process"),
    ],
)
def test_only_document_managers_have_access(
    make_client: MakeClient, factory: Factory, method: str, path: str
) -> None:
    dept = factory.department()
    for user in (factory.user("student"), factory.user("staff", department=dept)):
        assert make_client(user).request(method, URL + path).status_code == 403
    anonymous = make_client()
    anonymous.cookies.set("ca_csrf", "c" * 20)
    anonymous.headers["X-CSRF-Token"] = "c" * 20
    assert anonymous.request(method, URL + path).status_code == 401
    manager = factory.user("staff", department=dept, can_manage_documents=True)
    assert make_client(manager).request(method, URL + path).status_code not in (401, 403)


# ---- Upload to retrieval ----


def test_upload_process_approve_makes_document_retrievable(
    admin: TestClient, work: Callable[[], bool], db: Session
) -> None:
    pdf = make_pdf(["Article 1: Appeals\nAppeal a grade in 14 days.", "Contact the registrar."])
    doc = upload(admin, pdf, "C:\\fakepath\\Appeals.PDF", title="  Appeals   Policy ")
    assert doc["title"] == "Appeals Policy"
    assert doc["original_filename"] == "Appeals.PDF"
    assert (doc["processing_status"], doc["approval_status"]) == ("queued", "pending")
    assert (doc["page_count"], doc["version"], doc["is_current_version"]) == (2, 1, True)
    assert "storage_key" not in doc

    # Not approvable, and not retrievable, until it has been processed.
    assert approve(admin, doc["id"]).json()["error"]["code"] == "NOT_PROCESSED"
    assert work() is True
    assert work() is False  # queue is empty
    assert retrievable_titles(db) == []

    detail = admin.get(f"{URL}/{doc['id']}").json()
    assert detail["processing_status"] == "processed" and detail["chunk_count"] >= 1
    chunks = admin.get(f"{URL}/{doc['id']}/chunks").json()["items"]
    assert chunks[0]["section_title"] == "Article 1: Appeals"
    assert chunks[0]["page_number"] == 1
    assert chunks[0]["embedding_model"] == "fake-hashed-words"
    assert "embedding" not in chunks[0]

    assert approve(admin, doc["id"]).status_code == 200
    assert retrievable_titles(db) == ["Appeals Policy"]

    download = admin.get(f"{URL}/{doc['id']}/file")
    assert download.content == pdf
    assert download.headers["Content-Disposition"].startswith("attachment;")

    actions = set(db.scalars(select(AuditLog.action)))
    assert {"document.uploaded", "document.processed", "document.approved"} <= actions


def test_vector_search_finds_the_relevant_chunk(
    admin: TestClient, work: Callable[[], bool], db: Session
) -> None:
    upload(admin)
    upload(
        admin,
        b"Library books are returned to the main desk before the end of term.",
        title="Library",
    )
    work()
    work()
    query = FakeEmbeddingProvider(1536).embed(["how many credit hours may students register for"])
    best = db.scalar(
        select(DocumentChunk).order_by(DocumentChunk.embedding.cosine_distance(query[0])).limit(1)
    )
    assert best is not None and "nineteen credit hours" in best.content


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("malware.exe", b"MZ\x90"),
        ("fake.pdf", b"<script>alert(1)</script>"),
        ("broken.pdf", b"%PDF-1.7\nnot really"),
        ("binary.txt", b"\x00\x01\x02\x03 some text that looks fine otherwise"),
        ("blank.txt", b"\n\n   \n"),
    ],
)
def test_invalid_files_are_rejected_and_not_stored(
    admin: TestClient, app: Any, db: Session, name: str, data: bytes
) -> None:
    response = admin.post(
        URL, data={"title": "Bad file", "category": "other"}, files={"file": (name, data)}
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "INVALID_DOCUMENT"
    assert db.scalar(select(func.count()).select_from(Document)) == 0
    assert not list(app.state.storage.root.rglob("*.*"))


def test_oversized_file_is_rejected(admin: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    response = admin.post(
        URL,
        data={"title": "Too big", "category": "other"},
        files={"file": ("big.txt", b"a" * (1024 * 1024 + 1))},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_upload_validates_fields(admin: TestClient) -> None:
    response = admin.post(
        URL, data={"title": " x ", "category": "other"}, files={"file": ("a.txt", RULES)}
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"]["fields"][0]["field"] == "title"
    bad_category = admin.post(
        URL, data={"title": "Rules", "category": "nope"}, files={"file": ("a.txt", RULES)}
    )
    assert bad_category.status_code == 422


def test_duplicate_content_is_rejected(admin: TestClient) -> None:
    upload(admin)
    again = admin.post(
        URL,
        data={"title": "Other title", "category": "other"},
        files={"file": ("renamed.txt", RULES)},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "DUPLICATE_DOCUMENT"


# ---- Administration ----


def test_list_search_and_filters(admin: TestClient, work: Callable[[], bool]) -> None:
    upload(admin, title="100% Attendance")
    work()
    upload(admin, RULES + b"More.", title="Grading Scale", category="grading")

    def titles(query: str) -> list[str]:
        return [d["title"] for d in admin.get(f"{URL}?{query}").json()["items"]]

    assert titles("") == ["Grading Scale", "100% Attendance"]
    assert titles("q=grading") == ["Grading Scale"]
    assert titles("q=%25") == ["100% Attendance"]  # a literal %, not a wildcard
    assert titles("category=grading") == ["Grading Scale"]
    assert titles("processing_status=processed") == ["100% Attendance"]
    assert titles("approval_status=approved") == []


def test_update_metadata(admin: TestClient) -> None:
    doc = upload(admin, description="Old")
    response = admin.patch(f"{URL}/{doc['id']}", json={"title": "New title", "description": None})
    assert response.status_code == 200
    assert (response.json()["title"], response.json()["description"]) == ("New title", None)
    # Statuses only change through their own endpoints.
    sneaky = admin.patch(f"{URL}/{doc['id']}", json={"approval_status": "approved"})
    assert sneaky.status_code == 422


def test_deactivated_or_rejected_documents_are_not_retrievable(
    admin: TestClient, work: Callable[[], bool], db: Session
) -> None:
    doc = upload(admin)
    work()
    approve(admin, doc["id"])
    assert retrievable_titles(db) == ["Credit Rules"]
    admin.patch(f"{URL}/{doc['id']}/status", json={"is_active": False})
    assert retrievable_titles(db) == []
    admin.patch(f"{URL}/{doc['id']}/status", json={"is_active": True})
    assert retrievable_titles(db) == ["Credit Rules"]
    approve(admin, doc["id"], "rejected")
    assert retrievable_titles(db) == []


def test_delete_removes_chunks_jobs_and_file(
    admin: TestClient, work: Callable[[], bool], app: Any, db: Session
) -> None:
    doc = upload(admin)
    work()
    assert admin.delete(f"{URL}/{doc['id']}").status_code == 204
    assert admin.get(f"{URL}/{doc['id']}").status_code == 404
    for model in (Document, DocumentChunk, IngestionJob):
        assert db.scalar(select(func.count()).select_from(model)) == 0
    assert not list(app.state.storage.root.rglob("*.txt"))
    upload(admin)  # the same file can be uploaded again


# ---- Versions ----


def test_new_version_replaces_old_only_when_approved(
    admin: TestClient, work: Callable[[], bool], db: Session
) -> None:
    v1 = upload(admin, title="Guide v1")
    work()
    approve(admin, v1["id"])

    v2 = upload(admin, RULES + b"Updated.", title="Guide v2", supersedes_id=v1["id"])
    assert (v2["version"], v2["is_current_version"]) == (2, False)
    work()
    assert retrievable_titles(db) == ["Guide v1"]  # still in force during review
    assert approve(admin, v2["id"]).json()["is_current_version"] is True
    assert retrievable_titles(db) == ["Guide v2"]

    versions = admin.get(f"{URL}/{v1['id']}/versions").json()
    assert [(v["version"], v["is_current_version"]) for v in versions] == [(2, True), (1, False)]


def test_older_version_never_replaces_a_newer_one(
    admin: TestClient, work: Callable[[], bool], db: Session
) -> None:
    v1 = upload(admin, title="Guide v1")
    v2 = upload(admin, RULES + b"Two.", title="Guide v2", supersedes_id=v1["id"])
    v3 = upload(admin, RULES + b"Three.", title="Guide v3", supersedes_id=v1["id"])
    assert v3["version"] == 3
    for _ in range(3):
        assert work()
    for doc in (v1, v3, v2):  # v2 is approved last
        approve(admin, doc["id"])
    assert retrievable_titles(db) == ["Guide v3"]


# ---- Reprocessing, failures, and worker crashes ----


def test_reprocess_replaces_chunks(
    admin: TestClient, work: Callable[[], bool], db: Session
) -> None:
    doc = upload(admin)
    assert admin.post(f"{URL}/{doc['id']}/process").status_code == 409  # already queued
    work()
    approve(admin, doc["id"])
    before = set(db.scalars(select(DocumentChunk.id)))
    assert admin.post(f"{URL}/{doc['id']}/process").status_code == 202
    work()
    db.rollback()
    after = set(db.scalars(select(DocumentChunk.id)))
    assert len(after) == len(before) and not after & before
    assert retrievable_titles(db) == ["Credit Rules"]


class BrokenProvider:
    model = "broken"

    def __init__(self, *, retryable: bool) -> None:
        self.retryable = retryable

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise EmbeddingError("The embedding service is unavailable.", retryable=self.retryable)


def _break_embeddings(monkeypatch: pytest.MonkeyPatch, *, retryable: bool) -> None:
    monkeypatch.setattr(
        ingestion, "build_embedding_provider", lambda _: BrokenProvider(retryable=retryable)
    )


def test_permanent_failure_is_visible_and_notifies(
    admin: TestClient,
    work: Callable[[], bool],
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = upload(admin)
    _break_embeddings(monkeypatch, retryable=False)
    work()
    body = admin.get(f"{URL}/{doc['id']}").json()
    assert body["processing_status"] == "failed"
    assert body["processing_error"] == "The embedding service is unavailable."
    notes = db.scalars(select(Notification)).all()
    assert [n.type for n in notes] == ["document.processing_failed"]
    assert str(notes[0].related_entity_id) == doc["id"]
    assert work() is False

    monkeypatch.undo()
    admin.post(f"{URL}/{doc['id']}/process")
    work()
    fixed = admin.get(f"{URL}/{doc['id']}").json()
    assert (fixed["processing_status"], fixed["processing_error"]) == ("processed", None)


def test_temporary_failure_is_retried_then_gives_up(
    admin: TestClient,
    work: Callable[[], bool],
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = upload(admin)
    _break_embeddings(monkeypatch, retryable=True)
    for attempt in range(1, get_settings().worker_max_attempts + 1):
        assert work()
        job = jobs(db)[0]
        assert job.attempts == attempt
        if attempt < get_settings().worker_max_attempts:
            assert job.status is JobStatus.QUEUED
            assert work() is False  # backing off, not due yet
            db.execute(update(IngestionJob).values(run_after=datetime.now(UTC)))
            db.commit()
    assert jobs(db)[0].status is JobStatus.FAILED
    assert admin.get(f"{URL}/{doc['id']}").json()["processing_status"] == "failed"
    assert db.scalar(select(func.count()).select_from(Notification)) == 1


def _expire_lease(db: Session) -> None:
    long_ago = datetime.now(UTC) - timedelta(days=1)
    db.execute(update(IngestionJob).values(locked_at=long_ago))
    db.commit()


def test_crashed_worker_is_replaced_and_its_late_result_ignored(
    admin: TestClient, work: Callable[[], bool], app: Any, db: Session
) -> None:
    upload(admin)
    sessions, settings = get_sessionmaker(), get_settings()
    with sessions() as session:
        stale = ingestion.claim_next(session, settings)
    assert stale is not None
    assert work() is False  # claimed: nobody else may take it
    _expire_lease(db)
    assert work() is True
    before = set(db.scalars(select(DocumentChunk.id)))

    ingestion.run_claim(sessions, stale, settings=settings, storage=app.state.storage)
    db.rollback()
    assert set(db.scalars(select(DocumentChunk.id))) == before
    assert jobs(db)[0].attempts == 2


def test_document_that_keeps_killing_the_worker_is_given_up(
    admin: TestClient, work: Callable[[], bool], db: Session
) -> None:
    upload(admin)
    for _ in range(get_settings().worker_max_attempts):
        with get_sessionmaker()() as session:
            assert ingestion.claim_next(session, get_settings())
        _expire_lease(db)
    assert work()
    db.rollback()
    document = db.scalar(select(Document))
    assert document is not None
    db.refresh(document)
    assert document.processing_status is ProcessingStatus.FAILED
    assert "interrupted" in (document.processing_error or "")


def test_document_deleted_while_processing(admin: TestClient, app: Any, db: Session) -> None:
    doc = upload(admin)
    sessions, settings = get_sessionmaker(), get_settings()
    with sessions() as session:
        claim = ingestion.claim_next(session, settings)
    assert claim is not None
    assert admin.delete(f"{URL}/{doc['id']}").status_code == 204
    ingestion.run_claim(sessions, claim, settings=settings, storage=app.state.storage)
    assert db.scalar(select(func.count()).select_from(DocumentChunk)) == 0
