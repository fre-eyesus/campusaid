"""Measure API response times with a realistic amount of data (PRD §10.1).

    uv run --env-file ../.env python -m perf.run

Creates `<database>_perf` next to the configured database, fills it once, starts the API on a
local port, and sends real HTTP requests. The real database isn't touched. AI providers aren't
called: the offline stand-ins are used, so the assistant's own overhead is what's measured.
"""

import json
import os
import statistics
import subprocess
import sys
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, make_url, text

from app.core.config import get_settings
from app.core.security import hash_password

ROOT = Path(__file__).resolve().parents[1]
PORT = 8123
USERS_AT_ONCE = 10
REQUESTS_EACH = 40
TARGET_MS = 500
PASSWORD = "Performance-Test-1"  # noqa: S105 - for a throwaway database on this machine
STUDENTS, INQUIRIES, TRANSCRIPTS, DOCUMENTS, CHUNKS = 5_000, 20_000, 20_000, 200, 10_000

# Random data generated inside PostgreSQL, which takes seconds instead of minutes.
FILL = [
    "INSERT INTO departments (id, name) SELECT gen_random_uuid(), 'Department '||i "
    "FROM generate_series(1, 20) i",
    "INSERT INTO users (id, full_name, email, student_id, password_hash, role, department_id) "
    "SELECT gen_random_uuid(), 'Student '||i, 'student'||i||'@example.edu', 'PERF/'||i, :hash, "
    "'student', (SELECT id FROM departments WHERE name = 'Department '||(1 + i % 20)) "
    "FROM generate_series(1, :students) i",
    "INSERT INTO users (id, full_name, email, password_hash, role, department_id) "
    "SELECT gen_random_uuid(), 'Staff '||i, 'staff'||i||'@example.edu', :hash, 'staff', "
    "(SELECT id FROM departments WHERE name = 'Department '||i) FROM generate_series(1, 20) i",
    "INSERT INTO users (id, full_name, email, password_hash, role) "
    "VALUES (gen_random_uuid(), 'Admin', 'admin@example.edu', :hash, 'admin')",
    "CREATE TEMP TABLE s AS SELECT id, department_id, row_number() OVER () n FROM users "
    "WHERE role = 'student'",
    "INSERT INTO course_inquiries (id, student_id, department_id, title, category, description, "
    "status, created_at, updated_at) SELECT gen_random_uuid(), s.id, s.department_id, "
    "'Question '||i, 'other', repeat('Some text. ', 20), "
    "(ARRAY['submitted','under_review','waiting_for_student','resolved','resolved'])[1 + i % 5], "
    "t, t FROM generate_series(1, :inquiries) i JOIN s ON s.n = 1 + i % :students, "
    "LATERAL (SELECT now() - i * interval '5 minutes' t) x",
    "INSERT INTO transcript_requests (id, student_id, department_id, request_type_id, full_name, "
    "student_number, department_name, program, year_of_study, purpose, status, created_at, "
    "updated_at) SELECT gen_random_uuid(), s.id, s.department_id, "
    "(SELECT id FROM transcript_request_types LIMIT 1), 'Student', 'PERF', 'Department', 'BSc', 3, "
    "'Purpose', (ARRAY['submitted','under_review','approved','completed','completed'])[1 + i % 5], "
    "t, t FROM generate_series(1, :transcripts) i JOIN s ON s.n = 1 + i % :students, "
    "LATERAL (SELECT now() - i * interval '5 minutes' t) x",
    "INSERT INTO request_status_history (id, request_type, request_id, new_status, changed_by) "
    "SELECT gen_random_uuid(), 'inquiry', id, 'submitted', student_id FROM course_inquiries",
    "INSERT INTO notifications (id, user_id, title, message, type, is_read) "
    "SELECT gen_random_uuid(), s.id, 'Update', 'Something changed.', 'inquiry.status_changed', "
    "i % 3 > 0 FROM generate_series(1, 20) i CROSS JOIN s",
    "INSERT INTO audit_logs (id, user_id, action, metadata) SELECT gen_random_uuid(), s.id, "
    "'auth.login_succeeded', '{}' FROM generate_series(1, 20) i CROSS JOIN s",
    "INSERT INTO documents (id, title, category, original_filename, storage_key, mime_type, "
    "size_bytes, content_sha256, series_id, version, approval_status, processing_status, "
    "uploaded_by) SELECT gen_random_uuid(), 'Document '||i, 'other', i||'.txt', 'perf/'||i, "
    "'text/plain', 1, lpad(i::text, 64, '0'), gen_random_uuid(), 1, 'approved', 'processed', "
    "(SELECT id FROM users WHERE role = 'admin') FROM generate_series(1, :documents) i",
    "INSERT INTO document_chunks (id, document_id, chunk_index, content, token_count, embedding, "
    "embedding_model, metadata) SELECT gen_random_uuid(), d.id, i, "
    "'Students may register for courses under rule '||i||' of this document.', 20, "
    # Mentioning i makes PostgreSQL compute a new vector every time.
    "(SELECT array_agg(random() + 0 * g)::vector FROM generate_series(1, 1536) g WHERE g > 0 * i), "
    "'fake-hashed-words', '{}' FROM (SELECT id, row_number() OVER () n FROM documents) d, "
    "generate_series(1, :chunks / :documents) i",
    "ANALYZE",
]


def prepare() -> str:
    url = make_url(get_settings().database_url)
    name = f"{url.database}_perf"
    server = create_engine(url, isolation_level="AUTOCOMMIT")
    with server.connect() as conn:
        if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}):
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    server.dispose()
    target = url.set(database=name).render_as_string(hide_password=False)
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes.update(database_url=target, configure_logger=False)
    command.upgrade(config, "head")
    engine: Engine = create_engine(target)
    with engine.begin() as conn:
        if not conn.scalar(text("SELECT count(*) FROM users")):
            print("Filling the database (once)...", flush=True)
            values = {
                "hash": hash_password(PASSWORD),
                "students": STUDENTS,
                "inquiries": INQUIRIES,
                "transcripts": TRANSCRIPTS,
                "documents": DOCUMENTS,
                "chunks": CHUNKS,
            }
            for statement in FILL:
                conn.execute(text(statement), values)
    engine.dispose()
    return target


class Client:
    def __init__(self, email: str) -> None:
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.call("POST", "/auth/login", {"email": email, "password": PASSWORD})

    def call(self, method: str, path: str, body: object = None) -> tuple[float, object]:
        csrf = next((c.value for c in self.jar if c.name == "ca_csrf"), None) or ""
        request = urllib.request.Request(
            f"http://127.0.0.1:{PORT}/api/v1{path}",
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "X-CSRF-Token": csrf},
            method=method,
        )
        started = time.perf_counter()
        with self.opener.open(request, timeout=60) as response:
            data = response.read()
        return (time.perf_counter() - started) * 1000, json.loads(data) if data else None


def measure(clients: list[Client], method: str, path: str, body: object = None) -> list[float]:
    def one(client: Client) -> list[float]:
        return [client.call(method, path, body)[0] for _ in range(REQUESTS_EACH)]

    with ThreadPoolExecutor(len(clients)) as pool:
        return sorted(t for times in pool.map(one, clients) for t in times)


def main() -> int:
    environment = os.environ | {
        "DATABASE_URL": prepare(),
        "LLM_PROVIDER": "fake",
        "EMBEDDING_PROVIDER": "fake",
        "RAG_SIMILARITY_THRESHOLD": "0",
        "RATE_LIMIT_ENABLED": "false",
        "LOG_LEVEL": "ERROR",
    }
    server = subprocess.Popen(  # noqa: S603 - fixed command
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)],
        cwd=ROOT,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/v1/health")
                break
            except OSError:
                time.sleep(0.2)
        many = range(1, USERS_AT_ONCE + 1)
        students = [Client(f"student{i}@example.edu") for i in many]
        staff = [Client(f"staff{i}@example.edu") for i in many]
        admins = [Client("admin@example.edu") for _ in many]
        conversation = {id(c): c.call("POST", "/conversations")[1] for c in students}
        inquiry = admins[0].call("GET", "/inquiries?page_size=1")[1]["items"][0]["id"]  # type: ignore[index]

        rows = [
            ("Student dashboard", students, "GET", "/student/dashboard"),
            ("Own inquiries", students, "GET", "/inquiries/my"),
            ("Notifications", students, "GET", "/notifications"),
            ("Staff dashboard", staff, "GET", "/staff/dashboard"),
            ("Staff inquiry list", staff, "GET", "/inquiries"),
            ("Admin dashboard", admins, "GET", "/admin/dashboard"),
            ("Admin: all inquiries, page 200", admins, "GET", "/inquiries?page=200"),
            ("Admin: search inquiries", admins, "GET", "/inquiries?q=student%2042"),
            ("Admin: search users", admins, "GET", "/admin/users?q=student42"),
            ("Admin: activity log", admins, "GET", "/admin/audit-logs"),
            ("Inquiry detail", admins, "GET", f"/inquiries/{inquiry}"),
            ("Document library", students, "GET", "/documents"),
        ]
        print(
            f"\n{USERS_AT_ONCE} users at once, {USERS_AT_ONCE * REQUESTS_EACH} requests each: "
            f"{STUDENTS:,} students, {INQUIRIES + TRANSCRIPTS:,} requests, {CHUNKS:,} passages\n"
        )
        print("| Request | Median | 95th percentile | Slowest |\n|---|---:|---:|---:|")
        slow = []

        def show(name: str, times: list[float]) -> None:
            p95 = times[int(len(times) * 0.95)]
            cells = " | ".join(f"{ms:.0f} ms" for ms in (statistics.median(times), p95, times[-1]))
            print(f"| {name} | {cells} |")
            if p95 >= TARGET_MS:
                slow.append(name)

        for name, clients, method, path in rows:
            show(name, measure(clients, method, path))

        def ask(client: Client) -> list[float]:
            path = f"/conversations/{conversation[id(client)]['id']}/messages"  # type: ignore[index]
            return [
                client.call("POST", path, {"content": f"Which rule applies? {uuid.uuid4().hex}"})[0]
                for _ in range(15)
            ]

        with ThreadPoolExecutor(len(students)) as pool:
            show(
                "Assistant, without the AI provider",
                sorted(t for times in pool.map(ask, students) for t in times),
            )
        print(
            f"\nTarget: 95th percentile under {TARGET_MS} ms. "
            + (f"Missed: {', '.join(slow)}" if slow else "Met by all.")
        )
        return 1 if slow else 0
    finally:
        server.terminate()
        server.wait(10)


if __name__ == "__main__":
    raise SystemExit(main())
