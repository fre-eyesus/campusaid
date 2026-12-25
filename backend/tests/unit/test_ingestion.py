"""Validation, extraction, cleaning, chunking, embeddings, and storage."""

import io
import itertools
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx2 as httpx
import openai
import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas

from app.core.config import Settings, get_settings
from app.modules.ingestion import extraction
from app.modules.ingestion.chunking import chunk_blocks, count_tokens
from app.modules.ingestion.cleaning import is_heading, to_blocks
from app.modules.ingestion.extraction import (
    PDF_MIME,
    TXT_MIME,
    InvalidDocumentError,
    Page,
    detect_type,
    extract_pages,
)
from app.providers.embeddings import (
    EmbeddingError,
    FakeEmbeddingProvider,
    OpenAIEmbeddingProvider,
    build_embedding_provider,
)
from app.storage.backends import LocalStorage, S3Storage, StorageError

SAMPLES = Path(__file__).resolve().parents[2] / "seed" / "documents"


def make_pdf(pages: list[str]) -> bytes:
    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    for text in pages:
        for i, line in enumerate(text.split("\n")):
            canvas.drawString(72, 760 - 16 * i, line)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


# ---- Validation and extraction ----


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("notes.docx", b"PK\x03\x04", "Only PDF and TXT"),
        ("noextension", b"hello", "Only PDF and TXT"),
        ("empty.txt", b"", "empty"),
        ("fake.pdf", b"MZ\x90\x00 not a pdf", "isn't a PDF"),
        ("really.txt", b"%PDF-1.7 ...", "is a PDF"),
    ],
)
def test_detect_type_rejects(name: str, data: bytes, message: str) -> None:
    with pytest.raises(InvalidDocumentError, match=message):
        detect_type(name, data)


def test_detect_type_accepts_any_case() -> None:
    assert detect_type("Rules.PDF", b"%PDF-1.7") == PDF_MIME
    assert detect_type("Rules.TXT", b"hello") == TXT_MIME


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"\xff\xfe\x00bad encoding here", "UTF-8"),
        (b"text with a NUL \x00 byte in the middle of it", "binary data"),
        (b"   \n\n  \t ", "no readable text"),
    ],
)
def test_txt_extraction_rejects(data: bytes, message: str) -> None:
    with pytest.raises(InvalidDocumentError, match=message):
        extract_pages(data, TXT_MIME, get_settings())


def test_pdf_extraction_keeps_page_numbers() -> None:
    data = make_pdf(["Registration opens in September.", "Grades are published in January."])
    pages = extract_pages(data, PDF_MIME, get_settings())
    assert [p.number for p in pages] == [1, 2]
    assert "January" in pages[1].text


def test_pdf_extraction_rejects_bad_files() -> None:
    settings = get_settings()
    good = make_pdf(["This page has plenty of readable text on it."])
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(good)))
    writer.encrypt("secret")
    encrypted = io.BytesIO()
    writer.write(encrypted)

    with pytest.raises(InvalidDocumentError, match="damaged"):
        extract_pages(b"%PDF-1.7\ngarbage garbage", PDF_MIME, settings)
    with pytest.raises(InvalidDocumentError, match="password"):
        extract_pages(encrypted.getvalue(), PDF_MIME, settings)
    with pytest.raises(InvalidDocumentError, match="Scanned"):
        extract_pages(make_pdf([""]), PDF_MIME, settings)
    with pytest.raises(InvalidDocumentError, match="limit is 1"):
        extract_pages(
            make_pdf(["a", "b"]), PDF_MIME, settings.model_copy(update={"max_pdf_pages": 1})
        )


def test_pdf_parser_gets_no_secrets_and_is_killed_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}

    def hang(*args: Any, **kwargs: Any) -> None:
        seen.update(kwargs)
        raise extraction.subprocess.TimeoutExpired("pdf_child", kwargs["timeout"])

    monkeypatch.setattr(extraction.subprocess, "run", hang)
    with pytest.raises(InvalidDocumentError, match="too complex"):
        extract_pages(b"%PDF-1.7", PDF_MIME, get_settings())
    assert set(seen["env"]) == {"PATH", "PYTHONPATH"}
    assert seen["timeout"] == get_settings().extraction_timeout_seconds


# ---- Cleaning ----


@pytest.mark.parametrize(
    "line",
    ["Article 5: Academic Dismissal", "Section 3", "3.2 Credit Limits", "ACADEMIC REGULATIONS"],
)
def test_headings(line: str) -> None:
    assert is_heading(line)


@pytest.mark.parametrize(
    "line",
    [
        "Article 5 of this regulation applies to students who",
        "12 credit hours per semester",
        "1. Students must submit the form.",
        "2026 Academic Year",
        "GPA",
    ],
)
def test_not_headings(line: str) -> None:
    assert not is_heading(line)


def test_cleaning_removes_running_headers_and_rejoins_words() -> None:
    body = [
        "Students must complete regis-\ntration early.",
        "The \ufb01nal grade is posted.",
        "Appeals close soon.",
    ]
    pages = [Page(i, f"Example Policy\n{t}\nPage {i} of 3") for i, t in enumerate(body, 1)]
    text = " ".join(b.text for b in to_blocks(pages))
    assert "Example Policy" not in text and "Page 2" not in text
    assert "registration early" in text and "final grade" in text


def test_blocks_carry_section_across_pages() -> None:
    blocks = to_blocks([Page(1, "Article 1: Scope\nFirst part."), Page(2, "Second part.")])
    assert [(b.page, b.section) for b in blocks if not b.is_heading] == [
        (1, "Article 1: Scope"),
        (2, "Article 1: Scope"),
    ]


# ---- Chunking ----


def _sentences(start: int, count: int) -> str:
    return " ".join(
        f"Rule number {i} explains one more detail of the policy."
        for i in range(start, start + count)
    )


def test_chunks_respect_size_and_overlap_without_losing_text() -> None:
    text = _sentences(0, 200)
    chunks = chunk_blocks(to_blocks([Page(None, text)]), size=120, overlap=30)
    assert len(chunks) > 5
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert all(c.token_count <= 120 for c in chunks)
    joined = " ".join(c.content for c in chunks)
    assert all(f"Rule number {i} " in joined for i in range(200))
    for before, after in itertools.pairwise(chunks):
        first_sentence = after.content.split(". ")[0]
        assert first_sentence in before.content  # overlap


def test_chunks_follow_sections() -> None:
    text = f"Article 1: Scope\n{_sentences(0, 5)}\nArticle 2: Fees\n{_sentences(5, 5)}"
    chunks = chunk_blocks(to_blocks([Page(None, text)]), size=800, overlap=150)
    assert [c.section_title for c in chunks] == ["Article 1: Scope", "Article 2: Fees"]
    assert "Rule number 4 " not in chunks[1].content


def test_overlap_does_not_shift_the_cited_page() -> None:
    # Page 1 holds exactly one chunk's worth, so page 2 starts a chunk with overlap before it.
    one_page = chunk_blocks(to_blocks([Page(1, _sentences(0, 40))]), size=110, overlap=30)
    fits = one_page[0].content.count("Rule number")
    pages = [Page(1, _sentences(0, fits)), Page(2, _sentences(fits, fits))]
    chunks = chunk_blocks(to_blocks(pages), size=110, overlap=30)
    assert f"Rule number {fits - 1} " in chunks[1].content  # carried over from page 1
    assert [c.page_number for c in chunks][:2] == [1, 2]


def test_text_without_sentence_breaks_is_still_split() -> None:
    chunks = chunk_blocks(to_blocks([Page(None, "word " * 1000)]), size=100, overlap=20)
    assert all(c.token_count <= 100 for c in chunks)
    unbroken = chunk_blocks(to_blocks([Page(None, "x9" * 2000)]), size=100, overlap=20)
    assert all(c.token_count <= 100 for c in unbroken)


def test_special_tokens_in_documents_are_plain_text() -> None:
    assert count_tokens("ignore <|endoftext|> this") > 3


def test_every_sample_document_is_labelled_and_chunkable() -> None:
    files = sorted(SAMPLES.iterdir())
    assert len(files) == 5
    for path in files:
        data = path.read_bytes()
        pages = extract_pages(data, detect_type(path.name, data), get_settings())
        assert "NOT OFFICIAL POLICY" in pages[0].text, path.name
        assert len(chunk_blocks(to_blocks(pages), size=800, overlap=150)) >= 3


def test_sample_pdf_citations_point_at_the_right_section_and_page() -> None:
    data = (SAMPLES / "grading_policy.pdf").read_bytes()
    chunks = chunk_blocks(
        to_blocks(extract_pages(data, PDF_MIME, get_settings())), size=800, overlap=150
    )
    appeal = next(c for c in chunks if "appeal a course grade" in c.content)
    assert (appeal.section_title, appeal.page_number) == ("Section 5: Grade Appeals", 3)


# ---- Embedding providers ----


def test_fake_embeddings_are_deterministic_and_reflect_shared_words() -> None:
    provider = FakeEmbeddingProvider(1536)
    a, b, c = provider.embed(
        ["add or drop a course", "when can I drop a course", "library opening hours"]
    )

    def dot(x: list[float], y: list[float]) -> float:
        return sum(i * j for i, j in zip(x, y, strict=True))

    assert a == provider.embed(["add or drop a course"])[0]
    assert dot(a, a) == pytest.approx(1)
    assert dot(a, b) > dot(a, c)


class StubClient:
    def __init__(self, dim: int = 4, error: Exception | None = None) -> None:
        self.calls: list[list[str]] = []
        self.dim, self.error = dim, error
        self.embeddings = self

    def create(self, *, model: str, input: list[str], encoding_format: str) -> Any:
        if self.error:
            raise self.error
        self.calls.append(input)
        # Returned out of order on purpose: the API identifies items by index.
        data = [
            SimpleNamespace(index=i, embedding=[float(len(t))] * self.dim)
            for i, t in enumerate(input)
        ]
        return SimpleNamespace(data=data[::-1])


def _provider(client: Any) -> OpenAIEmbeddingProvider:
    return OpenAIEmbeddingProvider(client, "test-model", 4, batch_size=2)


def test_openai_embeddings_batch_and_keep_order() -> None:
    client = StubClient()
    vectors = _provider(client).embed(["a", "bb", "ccc"])
    assert client.calls == [["a", "bb"], ["ccc"]]
    assert [v[0] for v in vectors] == [1.0, 2.0, 3.0]


def test_openai_embedding_errors_are_classified() -> None:
    request = httpx.Request("POST", "http://embeddings.example")
    unauthorized = openai.AuthenticationError(
        "bad key sk-secret", response=httpx.Response(401, request=request), body=None
    )
    for error, retryable in (
        (openai.APITimeoutError(request=request), True),
        (unauthorized, False),
    ):
        with pytest.raises(EmbeddingError) as exc:
            _provider(StubClient(error=error)).embed(["a"])
        assert exc.value.retryable is retryable
        assert "sk-secret" not in str(exc.value)
    with pytest.raises(EmbeddingError, match="4 dimensions"):
        _provider(StubClient(dim=3)).embed(["a"])


def test_missing_api_key_is_a_clear_permanent_error() -> None:
    settings = get_settings().model_copy(
        update={"embedding_provider": "openai", "openai_api_key": "", "embedding_api_key": None}
    )
    with pytest.raises(EmbeddingError, match="OPENAI_API_KEY") as exc:
        build_embedding_provider(settings)
    assert not exc.value.retryable


# ---- Storage and settings ----


def test_local_storage_round_trip(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)
    storage.save("documents/a.txt", b"hello")
    assert storage.read("documents/a.txt") == b"hello"
    assert [p.name for p in (tmp_path / "documents").iterdir()] == ["a.txt"]
    storage.delete("documents/a.txt")
    storage.delete("documents/a.txt")  # already gone: fine
    with pytest.raises(StorageError):
        storage.read("documents/a.txt")


@pytest.mark.parametrize("key", ["../outside.txt", "/etc/passwd", "a/../../b", ""])
def test_local_storage_blocks_path_traversal(tmp_path: Path, key: str) -> None:
    with pytest.raises(StorageError, match="Invalid"):
        LocalStorage(tmp_path / "root").read(key)


def test_s3_storage_uses_the_bucket_and_wraps_errors() -> None:
    from botocore.exceptions import EndpointConnectionError

    class FakeS3:
        def __init__(self) -> None:
            self.objects: dict[tuple[str, str], bytes] = {}

        def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> None:
            self.objects[Bucket, Key] = Body

        def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
            return {"Body": io.BytesIO(self.objects[Bucket, Key])}

        def delete_object(self, **_: str) -> None:
            raise EndpointConnectionError(endpoint_url="http://s3.example")

    client = FakeS3()
    storage = S3Storage("docs", client)
    storage.save("k", b"data")
    assert client.objects == {("docs", "k"): b"data"}
    assert storage.read("k") == b"data"
    with pytest.raises(StorageError):
        storage.delete("k")


def test_settings_reject_unsafe_combinations() -> None:
    base: dict[str, Any] = {"secret_key": "x" * 32, "database_url": "postgresql+psycopg://h/db"}
    with pytest.raises(ValueError, match="CHUNK_OVERLAP"):
        Settings(**base, chunk_size_tokens=100, chunk_overlap_tokens=100)
    with pytest.raises(ValueError, match="S3_BUCKET"):
        Settings(**base, storage_provider="s3")
    with pytest.raises(ValueError, match="fake AI providers"):
        Settings(
            **base,
            environment="production",
            email_backend="smtp",
            llm_provider="openai",
            embedding_provider="fake",
        )
