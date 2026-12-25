"""Conversations with the assistant (PRD FR-011). Each belongs to one user, and nobody else,
administrators included, can open it."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.modules.conversations.models import (
    Conversation,
    Message,
    MessageCitation,
    MessageRole,
)
from app.modules.notifications.service import notify_system_problem
from app.modules.rag.prompts import Turn
from app.modules.rag.service import MAX_HISTORY_TURNS, AIUnavailableError, Assistant
from app.modules.users.models import User

DEFAULT_TITLE = "New conversation"
TITLE_LENGTH = 80
MAX_MESSAGES = 200


def list_query(user: User) -> Select[Conversation]:
    return (
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id)
    )


def create(db: Session, user: User) -> Conversation:
    conversation = Conversation(user_id=user.id, title=DEFAULT_TITLE)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def get_own(db: Session, user: User, conversation_id: uuid.UUID) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user.id
        )
    )
    if conversation is None:
        raise NotFoundError("Conversation not found.")
    return conversation


def messages(db: Session, conversation: Conversation) -> list[Message]:
    return list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at, Message.id)
            .options(selectinload(Message.citations))
        )
    )


def delete(db: Session, user: User, conversation_id: uuid.UUID) -> None:
    db.delete(get_own(db, user, conversation_id))  # messages and citations cascade
    db.commit()


def _recent_turns(db: Session, conversation: Conversation) -> list[Turn]:
    """The latest answered questions. A question whose answer failed is skipped."""
    recent = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc(), Message.id)
        .limit(MAX_HISTORY_TURNS * 4)
    ).all()
    turns: list[Turn] = []
    question: str | None = None
    for message in reversed(recent):
        if message.role is MessageRole.USER:
            question = message.content
        elif question is not None:
            turns.append(Turn(question, message.content))
            question = None
    return turns[-MAX_HISTORY_TURNS:]


def _title_from(question: str) -> str:
    if len(question) <= TITLE_LENGTH:
        return question
    return question[:TITLE_LENGTH].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def ask(
    db: Session,
    user: User,
    conversation_id: uuid.UUID,
    content: str,
    *,
    assistant: Assistant,
    settings: Settings,
) -> tuple[Conversation, Message, Message]:
    limit = settings.max_question_chars
    if len(content) > limit:
        message = f"Keep your question under {limit} characters."
        raise AppError(
            message,
            code="VALIDATION_ERROR",
            status_code=422,
            details={"fields": [{"field": "content", "message": message}]},
        )
    conversation = get_own(db, user, conversation_id)
    count = db.scalar(
        select(func.count()).select_from(Message).where(Message.conversation_id == conversation.id)
    )
    if (count or 0) >= MAX_MESSAGES:
        raise ConflictError(
            "This conversation is full. Start a new one to keep asking questions.",
            code="CONVERSATION_FULL",
        )

    history = _recent_turns(db, conversation)
    private = [user.email, user.student_id or "", user.full_name]
    question = Message(
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=content,
        created_at=datetime.now(UTC),
    )
    db.add(question)
    if not count:
        conversation.title = _title_from(content)
    conversation.updated_at = question.created_at
    # Saved before calling the model, so a provider failure doesn't lose the question.
    db.commit()

    try:
        answer = assistant.answer(db, content, history, private=private)
    except AIUnavailableError:
        db.rollback()
        notify_system_problem(
            db,
            title="The AI assistant is unavailable",
            message=(
                "A question couldn't be answered because the AI provider failed. Check the "
                "provider settings and the backend log."
            ),
            type="system.ai_unavailable",
        )
        db.commit()
        raise

    now = datetime.now(UTC)
    reply = Message(
        conversation_id=conversation_id,
        role=MessageRole.ASSISTANT,
        content=answer.text,
        is_refusal=answer.is_refusal,
        conflict=answer.conflict,
        retrieval_meta=answer.meta,
        created_at=now,
        citations=[
            MessageCitation(
                position=position,
                label=passage.label,
                document_id=passage.document_id,
                chunk_id=passage.chunk_id,
                document_title=passage.document_title,
                page_number=passage.page_number,
                section_title=passage.section_title,
                excerpt=passage.content,
            )
            for position, passage in enumerate(answer.citations)
        ],
    )
    # Looked up again: it may have been deleted while the model was working.
    conversation = get_own(db, user, conversation_id)
    conversation.updated_at = now
    db.add(reply)
    try:
        db.commit()
    except IntegrityError:
        # A cited passage was reprocessed or deleted in the last moments.
        db.rollback()
        get_own(db, user, conversation_id)
        raise ConflictError(
            "The documents were updated while answering. Please ask again.",
            code="DOCUMENTS_CHANGED",
        ) from None
    db.refresh(conversation)
    db.refresh(question)
    return conversation, question, reply
