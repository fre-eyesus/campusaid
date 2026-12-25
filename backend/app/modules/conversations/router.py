"""The AI assistant, for every signed-in role (PRD §9.3)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DB, AppSettings, CurrentUser, Limiter
from app.core.pagination import Page, PageParams, page_params, paginate
from app.modules.conversations import service
from app.modules.conversations.models import Conversation, Message
from app.modules.conversations.schemas import (
    AskRequest,
    AskResponse,
    CitationOut,
    ConversationDetail,
    ConversationOut,
    MessageOut,
)
from app.modules.documents.models import Document, retrievable
from app.modules.rag.service import Assistant
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/conversations", tags=["assistant"])


def get_assistant(request: Request) -> Assistant:
    assistant: Assistant = request.app.state.assistant
    return assistant


def _messages_out(db: Session, user: User, messages: list[Message]) -> list[MessageOut]:
    cited = {c.document_id for m in messages for c in m.citations if c.document_id}
    current = (
        set(db.scalars(select(Document.id).where(Document.id.in_(cited), retrievable())))
        if cited
        else set()
    )
    return [
        MessageOut(
            id=m.id,
            role=m.role,
            content=m.content,
            is_refusal=m.is_refusal,
            conflict=m.conflict,
            citations=[
                CitationOut(
                    label=c.label,
                    document_id=c.document_id,
                    chunk_id=c.chunk_id,
                    document_title=c.document_title,
                    page_number=c.page_number,
                    section_title=c.section_title,
                    excerpt=c.excerpt,
                    is_current=c.document_id in current,
                )
                for c in m.citations
            ],
            created_at=m.created_at,
            retrieval_meta=m.retrieval_meta if user.role is UserRole.ADMIN else None,
        )
        for m in messages
    ]


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(user: CurrentUser, db: DB) -> Conversation:
    return service.create(db, user)


@router.get("", response_model=Page[ConversationOut])
def list_conversations(
    user: CurrentUser, db: DB, pagination: Annotated[PageParams, Depends(page_params)]
) -> Page[ConversationOut]:
    items, total = paginate(db, service.list_query(user), pagination)
    return Page(
        items=[ConversationOut.model_validate(c) for c in items],
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
    )


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: uuid.UUID, user: CurrentUser, db: DB) -> ConversationDetail:
    conversation = service.get_own(db, user, conversation_id)
    return ConversationDetail(
        **ConversationOut.model_validate(conversation).model_dump(),
        messages=_messages_out(db, user, service.messages(db, conversation)),
    )


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, db: DB) -> Response:
    service.delete(db, user, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{conversation_id}/messages", response_model=AskResponse)
def ask_question(
    conversation_id: uuid.UUID,
    body: AskRequest,
    user: CurrentUser,
    db: DB,
    settings: AppSettings,
    limiter: Limiter,
    assistant: Annotated[Assistant, Depends(get_assistant)],
) -> AskResponse:
    """Ask a question. The reply is grounded in approved documents, or an explicit refusal."""
    limiter.hit(f"ai:{user.id}", limit=settings.rate_limit_ai_per_minute)
    conversation, question, reply = service.ask(
        db, user, conversation_id, body.content, assistant=assistant, settings=settings
    )
    question_out, answer_out = _messages_out(db, user, [question, reply])
    return AskResponse(
        conversation=ConversationOut.model_validate(conversation),
        question=question_out,
        answer=answer_out,
    )
