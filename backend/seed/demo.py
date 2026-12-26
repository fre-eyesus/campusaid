"""Fill a development database with fictional demo data.

    docker compose exec backend python -m seed.demo

Creates demo accounts, departments, documents, and requests in different states. It goes
through the application's own services, so histories, notifications, and the activity log look
as they would in use. Everything is invented, and it refuses to run in production.

All demo accounts share one password: CAMPUSAID_DEMO_PASSWORD, or a random one that is
printed once.
"""

import os
import secrets
import sys
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.security import hash_password, password_policy_errors
from app.db.session import get_sessionmaker
from app.modules.documents import service as documents
from app.modules.documents.models import (
    ApprovalStatus,
    Document,
    DocumentCategory,
    ProcessingStatus,
)
from app.modules.documents.schemas import DocumentFields
from app.modules.ingestion.service import process_next
from app.modules.requests import service as requests
from app.modules.requests.models import (
    CourseInquiry,
    InquiryCategory,
    InquiryStatus,
    TranscriptRequest,
    TranscriptRequestType,
    TranscriptStatus,
)
from app.modules.requests.schemas import InquiryCreate, TranscriptCreate
from app.modules.users.models import Department, User, UserRole
from app.storage.backends import StorageBackend, build_storage

DOCUMENTS = Path(__file__).parent / "documents"
IP = "127.0.0.1"
PROCESSING_TIMEOUT_SECONDS = 120

DEPARTMENTS = {
    "Computer Science": "Fictional demo department.",
    "Electrical Engineering": "Fictional demo department.",
    "Business Administration": "Fictional demo department.",
}
# key: (name, role, department, student ID, may manage documents)
PEOPLE: dict[str, tuple[str, UserRole, str | None, str | None, bool]] = {
    "admin": ("Abeba Tesfaye", UserRole.ADMIN, None, None, False),
    "staff.cs": ("Dawit Haile", UserRole.STAFF, "Computer Science", None, True),
    "staff.ee": ("Marta Girma", UserRole.STAFF, "Electrical Engineering", None, False),
    "student1": ("Hana Mulugeta", UserRole.STUDENT, "Computer Science", "DEMO/0001/26", False),
    "student2": ("Yonas Bekele", UserRole.STUDENT, "Computer Science", "DEMO/0002/26", False),
    "student3": ("Liya Solomon", UserRole.STUDENT, "Electrical Engineering", "DEMO/0003/26", False),
    "student4": ("Samuel Worku", UserRole.STUDENT, None, "DEMO/0004/26", False),
}
FILES = [
    ("academic_regulations.txt", "Undergraduate Academic Regulations", "academic_regulations"),
    ("grading_policy.pdf", "Grading and Examination Policy", "grading"),
    ("transcript_request_procedure.txt", "Transcript Request Procedure", "transcripts_records"),
    ("course_registration_guide_2025.txt", "Course Registration Guide", "course_registration"),
]
NEW_GUIDE = "course_registration_guide_2026.txt"


def email_of(key: str) -> str:
    return f"{key}.demo@example.edu"


def _people(db: Session, password: str) -> dict[str, User]:
    departments: dict[str, Department] = {}
    for name, description in DEPARTMENTS.items():
        department = db.scalar(select(Department).where(Department.name == name))
        if department is None:
            department = Department(name=name, description=description)
            db.add(department)
        departments[name] = department
    db.flush()
    hashed = hash_password(password)
    people = {}
    for key, (name, role, dept, student_id, manages) in PEOPLE.items():
        people[key] = User(
            full_name=name,
            email=email_of(key),
            student_id=student_id,
            password_hash=hashed,
            role=role,
            department_id=departments[dept].id if dept else None,
            can_manage_documents=manages,
        )
        db.add(people[key])
    db.commit()
    return people


def _wait_until_processed(
    sessions: sessionmaker[Session], document: Document, settings: Settings, storage: StorageBackend
) -> None:
    """Works with or without the worker service running."""
    deadline = time.monotonic() + PROCESSING_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        with sessions() as db:
            status = db.scalar(select(Document.processing_status).where(Document.id == document.id))
        if status is ProcessingStatus.PROCESSED:
            return
        if status is ProcessingStatus.FAILED:
            raise RuntimeError(f"{document.title} couldn't be processed. Check the AI settings.")
        if not process_next(sessions, settings=settings, storage=storage):
            time.sleep(0.5)
    raise RuntimeError(f"{document.title} wasn't processed in time.")


def _documents(
    sessions: sessionmaker[Session], admin: User, settings: Settings, storage: StorageBackend
) -> None:
    previous: Document | None = None
    for filename, title, category in [*FILES, (NEW_GUIDE, FILES[-1][1], FILES[-1][2])]:
        replaces = previous if filename == NEW_GUIDE else None
        with sessions() as db:
            document = documents.upload_document(
                db,
                admin,
                DocumentFields(
                    title=f"[SAMPLE] {title}",
                    description="Fictional sample. Not a real university document.",
                    category=DocumentCategory(category),
                    academic_period="2025/26" if "2025" in filename else "2026/27",
                ),
                filename=filename,
                data=(DOCUMENTS / filename).read_bytes(),
                supersedes_id=replaces.id if replaces else None,
                settings=settings,
                storage=storage,
                ip=IP,
            )
        _wait_until_processed(sessions, document, settings, storage)
        with sessions() as db:
            documents.set_approval(db, admin, document.id, ApprovalStatus.APPROVED, ip=IP)
        previous = document


def _inquiry(
    db: Session,
    storage: StorageBackend,
    student: User,
    title: str,
    category: InquiryCategory,
    description: str,
) -> CourseInquiry:
    return requests.submit_inquiry(
        db,
        student,
        InquiryCreate(title=title, category=category, description=description),
        attachment=None,
        idempotency_key=None,
        storage=storage,
        ip=IP,
    )


def _requests(db: Session, people: dict[str, User], storage: StorageBackend) -> None:
    cs, ee, admin = people["staff.cs"], people["staff.ee"], people["admin"]
    hana, yonas, liya, samuel = (people[f"student{i}"] for i in range(1, 5))

    def move(request: CourseInquiry | TranscriptRequest, actor: User, *steps: object) -> None:
        for step in steps:
            status, note = step if isinstance(step, tuple) else (step, None)
            requests.change_status(
                db,
                request,
                status,
                actor=actor,
                note=note,
                ip=IP,
            )

    answered = _inquiry(
        db,
        storage,
        hana,
        "Retaking Data Structures",
        InquiryCategory.COURSE_REPETITION,
        "I received a D in Data Structures. May I take it again to improve my grade?",
    )
    move(answered, cs, InquiryStatus.UNDER_REVIEW)
    guide = db.scalar(
        select(Document.id).where(
            Document.title == f"[SAMPLE] {FILES[-1][1]}", Document.is_current_version.is_(True)
        )
    )
    requests.respond(
        db,
        answered,
        "Yes. A course with a D may be repeated, and the higher grade counts. See section 6 of "
        "the guide.",
        actor=cs,
        document_ids=[guide] if guide else None,
        ip=IP,
    )
    move(answered, cs, InquiryStatus.RESOLVED)

    waiting = _inquiry(
        db,
        storage,
        hana,
        "Registering for 21 credit hours",
        InquiryCategory.CREDIT_HOUR_LIMITATIONS,
        "I would like to take 21 credit hours next semester. How do I get approval?",
    )
    move(waiting, cs, InquiryStatus.UNDER_REVIEW)
    requests.respond(
        db,
        waiting,
        "Check the grade point average with the registrar before approving.",
        actor=cs,
        is_internal=True,
        ip=IP,
    )
    note = "Please send your current cumulative grade point average and your course plan."
    move(waiting, cs, (InquiryStatus.WAITING_FOR_STUDENT, note))

    _inquiry(
        db,
        storage,
        yonas,
        "Prerequisite for Operating Systems",
        InquiryCategory.PREREQUISITE_REQUIREMENTS,
        "Can I register for Operating Systems while I am repeating Computer Architecture?",
    )
    assigned = _inquiry(
        db,
        storage,
        liya,
        "Withdrawing from Circuit Analysis",
        InquiryCategory.COURSE_WITHDRAWAL,
        "I have been ill. Is it still possible to withdraw in week nine?",
    )
    requests.assign(db, assigned, ee.id, actor=admin, ip=IP)
    # No department chosen yet, so this one goes to the administrators.
    _inquiry(
        db,
        storage,
        samuel,
        "Changing my programme",
        InquiryCategory.OTHER,
        "Whom do I ask about moving to another programme?",
    )

    types = {t.name.lower(): t for t in db.scalars(select(TranscriptRequestType))}
    official = types.get("official transcript") or next(iter(types.values()))
    unofficial = types.get("unofficial transcript") or official

    def transcript(student: User, kind: TranscriptRequestType, purpose: str) -> TranscriptRequest:
        department = student.department_id or cs.department_id
        assert department is not None  # noqa: S101 - every demo student with a request has one
        return requests.submit_transcript(
            db,
            student,
            TranscriptCreate(
                request_type_id=kind.id,
                department_id=department,
                program="BSc (demo programme)",
                year_of_study=3,
                purpose=purpose,
            ),
            idempotency_key=None,
            ip=IP,
        )

    ready = transcript(hana, official, "Scholarship application")
    move(ready, cs, TranscriptStatus.UNDER_REVIEW, TranscriptStatus.APPROVED)
    requests.change_status(
        db,
        ready,
        TranscriptStatus.READY_FOR_COLLECTION,
        actor=cs,
        completion_notes="Collect it at the Registrar's Office and bring your student ID card.",
        ip=IP,
    )
    rejected = transcript(yonas, official, "Job application")
    reason = "Two library books are overdue. Submit a new request after returning them."
    move(rejected, cs, TranscriptStatus.UNDER_REVIEW, (TranscriptStatus.REJECTED, reason))
    transcript(liya, unofficial, "Personal records")


def main() -> int:
    settings = get_settings()
    if settings.is_production:
        print("Demo data can't be added to a production system.", file=sys.stderr)
        return 1
    password = os.environ.get("CAMPUSAID_DEMO_PASSWORD") or f"Demo-{secrets.token_urlsafe(9)}-7"
    if errors := password_policy_errors(password):
        print("CAMPUSAID_DEMO_PASSWORD rejected: " + " ".join(errors), file=sys.stderr)
        return 1

    sessions, storage = get_sessionmaker(), build_storage(settings)
    with sessions() as db:
        if db.scalar(select(User.id).where(User.email == email_of("admin"))):
            print("The demo data is already there.")
            return 0
        titles = select(Document.id).where(Document.title.startswith("[SAMPLE]"))
        has_documents = db.scalar(titles.limit(1)) is not None
        people = _people(db, password)
    if not has_documents:
        _documents(sessions, people["admin"], settings, storage)
    with sessions() as db:
        # Loaded in this session, with their departments.
        people = {
            k: db.scalars(select(User).where(User.id == u.id)).one() for k, u in people.items()
        }
        _requests(db, people, storage)

    print("Demo data added. Accounts (all fictional, same password):\n")
    for key, (name, role, department, *_rest) in PEOPLE.items():
        print(
            f"  {email_of(key):<32}{role.value:<9}{name}{f', {department}' if department else ''}"
        )
    print(f"\n  Password: {password}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
