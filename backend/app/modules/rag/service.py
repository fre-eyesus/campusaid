"""Question answering (PRD FR-007 to FR-012, ARCHITECTURE.md §5.2).

An answer has to pass two evidence gates: the search must find passages that are close enough,
and the model must answer from them with at least one valid citation. Otherwise the reply is a
fixed refusal. Provider failures raise an error; they never turn into an answer.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ServiceUnavailableError
from app.modules.rag.citations import check_citations
from app.modules.rag.prompts import (
    ANSWER_SYSTEM,
    REWRITE_SYSTEM,
    Turn,
    answer_prompt,
    redact,
    rewrite_prompt,
)
from app.modules.rag.retrieval import Passage, search, supporting
from app.providers.embeddings import EmbeddingError, EmbeddingProvider, build_embedding_provider
from app.providers.llm import (
    Deadline,
    LLMDeclinedError,
    LLMError,
    LLMProvider,
    ModelAnswer,
    StandaloneQuestion,
    build_llm_provider,
)

logger = logging.getLogger("campusaid.rag")

REFUSAL = (
    "I couldn't find verified information about this in the available university documents, "
    "so I can't give you a reliable answer. Please contact the responsible department for "
    "confirmation, or try asking about it in a different way."
)
MAX_HISTORY_TURNS = 4


class AIUnavailableError(ServiceUnavailableError):
    code = "AI_UNAVAILABLE"

    def __init__(self) -> None:
        super().__init__(
            "The assistant is unavailable right now. Your question was saved; please try again "
            "in a few minutes."
        )


@dataclass(frozen=True)
class Answer:
    text: str
    is_refusal: bool
    conflict: bool = False
    citations: list[Passage] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


class Assistant:
    def __init__(
        self,
        settings: Settings,
        *,
        llm: Callable[[Settings], LLMProvider] = build_llm_provider,
        embeddings: Callable[[Settings], EmbeddingProvider] = build_embedding_provider,
    ) -> None:
        self.settings = settings
        # Built on first use, so a missing key disables the assistant rather than the whole app.
        self._build_llm = llm
        self._build_embeddings = embeddings
        self._providers: tuple[LLMProvider, EmbeddingProvider] | None = None

    def _get_providers(self) -> tuple[LLMProvider, EmbeddingProvider]:
        if self._providers is None:
            self._providers = (
                self._build_llm(self.settings),
                self._build_embeddings(self.settings),
            )
        return self._providers

    def answer(
        self, db: Session, question: str, history: list[Turn], *, private: list[str]
    ) -> Answer:
        """Answer one question. `private` lists identifiers to keep out of provider requests."""
        try:
            return self._answer(db, question, history, private)
        except (LLMError, EmbeddingError) as exc:
            # These messages name the kind of failure and contain no question text.
            logger.error("Assistant unavailable", extra={"reason": str(exc)})
            raise AIUnavailableError from None

    def _answer(
        self, db: Session, question: str, history: list[Turn], private: list[str]
    ) -> Answer:
        settings = self.settings
        started = time.monotonic()
        deadline = Deadline(settings.rag_time_budget_seconds)
        llm, embeddings = self._get_providers()

        question = redact(question, private)
        turns = [
            Turn(redact(t.question, private), redact(t.answer, private))
            for t in history[-MAX_HISTORY_TURNS:]
        ]
        query = self._standalone(llm, question, turns, deadline) if turns else question

        [vector] = embeddings.embed([query])
        found = search(db, vector, embedding_model=embeddings.model, limit=settings.rag_top_k)
        # Give the connection back before the slow model call.
        db.rollback()
        passages = supporting(
            found,
            threshold=settings.rag_similarity_threshold,
            margin=settings.rag_context_margin,
            minimum=settings.rag_min_supporting_chunks,
        )
        meta: dict[str, Any] = {
            "query": query,
            "llm_model": llm.model,
            "embedding_model": embeddings.model,
            "threshold": settings.rag_similarity_threshold,
            "passages": [
                {
                    "label": p.label,
                    "score": p.score,
                    "chunk_id": str(p.chunk_id),
                    "document_id": str(p.document_id),
                }
                for p in found
            ],
        }

        def finish(decision: str) -> dict[str, Any]:
            meta["decision"] = decision
            meta["duration_ms"] = round((time.monotonic() - started) * 1000)
            logger.info(
                "Question handled",
                extra={
                    "decision": decision,
                    "top_score": found[0].score if found else None,
                    "duration_ms": meta["duration_ms"],
                },
            )
            return meta

        if not passages:
            return Answer(REFUSAL, is_refusal=True, meta=finish("insufficient_evidence"))

        try:
            reply = llm.generate(
                system=ANSWER_SYSTEM,
                user=answer_prompt(question, turns, passages),
                output=ModelAnswer,
                deadline=deadline,
            )
        except LLMDeclinedError:
            return Answer(REFUSAL, is_refusal=True, meta=finish("model_declined"))
        if not reply.answerable or not reply.answer.strip():
            return Answer(REFUSAL, is_refusal=True, meta=finish("not_answerable"))

        checked = check_citations(reply.answer, reply.used_sources, passages)
        if checked.unknown_labels:
            meta["unknown_labels"] = checked.unknown_labels
            logger.warning(
                "The model cited unknown sources", extra={"labels": checked.unknown_labels}
            )
        if not checked.cited or not checked.text:
            return Answer(REFUSAL, is_refusal=True, meta=finish("no_valid_citation"))
        return Answer(
            checked.text,
            is_refusal=False,
            conflict=reply.conflict,
            citations=checked.cited,
            meta=finish("answered"),
        )

    def _standalone(
        self, llm: LLMProvider, question: str, turns: list[Turn], deadline: Deadline
    ) -> str:
        try:
            rewritten = llm.generate(
                system=REWRITE_SYSTEM,
                user=rewrite_prompt(question, turns),
                output=StandaloneQuestion,
                deadline=deadline,
            ).question
        except LLMDeclinedError:
            return question
        return " ".join(rewritten.split())[: self.settings.max_question_chars] or question
