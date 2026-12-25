"""Evaluate the assistant against the dataset.

    uv run --env-file ../.env python -m eval.run            # answers, metrics, review sheet
    uv run --env-file ../.env python -m eval.run --sweep    # also compare retrieval settings

Uses the providers from the environment. Writes eval/reports/<name>.json and .csv (the human
review sheet), and updates the results in docs/EVALUATION_REPORT.md.
"""

import argparse
import csv
import json
import logging
import sys
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.modules.documents.models import Document, DocumentChunk
from app.modules.rag.prompts import Turn
from app.modules.rag.retrieval import search
from app.modules.rag.service import AIUnavailableError, Answer, Assistant
from app.providers.embeddings import EmbeddingProvider, build_embedding_provider
from eval import corpus
from eval.dataset import ROOT, Case, flat, load_cases, problems
from eval.metrics import Retrieval, has_key_facts, mean, retrieval
from eval.report import update_report

REPORTS = ROOT / "reports"
REVIEW_COLUMNS = ["correctness", "relevance", "completeness", "groundedness", "clarity"]
CHUNK_SIZES = [100, 200, 500, 800, 1000]
TOP_KS = [3, 5, 8]
THRESHOLDS = [round(0.1 + 0.05 * i, 2) for i in range(11)]


class Relevance:
    """Which passages contain each case's evidence, for the documents currently loaded."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        with sessions() as db:
            rows = db.execute(
                select(DocumentChunk.id, DocumentChunk.content, Document.original_filename).join(
                    Document, Document.id == DocumentChunk.document_id
                )
            ).all()
        self.passages = [(str(r.id), r.original_filename, flat(r.content)) for r in rows]

    def of(self, case: Case) -> list[set[str]]:
        return [
            {
                chunk_id
                for chunk_id, document, content in self.passages
                if document == item.document and flat(item.quote) in content
            }
            for item in case.evidence
        ]


def run_case(
    case: Case, assistant: Assistant, sessions: sessionmaker[Session], relevance: Relevance, k: int
) -> dict[str, Any]:
    history = [Turn(t.question, t.answer) for t in case.history]
    result: dict[str, Any] = {
        "id": case.id,
        "category": case.category,
        "question": case.question,
        "should_answer": case.should_answer,
        "expected": case.expected,
    }
    try:
        with sessions() as db:
            answer: Answer = assistant.answer(db, case.question, history, private=[])
    except AIUnavailableError:
        # Never counted as a refusal: a provider failure says nothing about quality.
        return result | {"error": True}
    ranked = [p["chunk_id"] for p in answer.meta["passages"]]
    groups = relevance.of(case)
    supporting = set().union(*groups)
    cited = [str(p.chunk_id) for p in answer.citations]
    return result | {
        "error": False,
        "query": answer.meta["query"],
        "decision": answer.meta["decision"],
        "duration_ms": answer.meta["duration_ms"],
        "top_score": answer.meta["passages"][0]["score"] if ranked else None,
        "answer": answer.text,
        "refused": answer.is_refusal,
        "conflict": answer.conflict,
        "citations": [
            {
                "document": p.document_title,
                "section": p.section_title,
                "page": p.page_number,
                "excerpt": p.content,
                "supports": str(p.chunk_id) in supporting,
            }
            for p in answer.citations
        ],
        "unknown_labels": answer.meta.get("unknown_labels", []),
        "evidence_cited": sum(bool(g & set(cited)) for g in groups),
        "evidence_total": len(groups),
        "key_facts": None
        if answer.is_refusal
        else has_key_facts(answer.text, case.must_include, case.must_not_include),
        "leaked": [t for t in case.must_not_include if t.lower() in answer.text.lower()],
        "retrieval": asdict(retrieval(ranked, groups, k=k)) if groups else None,
    }


def rate(rows: list[dict[str, Any]], test: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    hits = sum(bool(test(r)) for r in rows)
    return {"value": hits / len(rows) if rows else None, "count": hits, "of": len(rows)}


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [r for r in results if not r["error"]]
    answerable = [r for r in rows if r["should_answer"]]
    unanswerable = [r for r in rows if not r["should_answer"]]
    answered = [r for r in answerable if not r["refused"]]
    citations = [c for r in answered for c in r["citations"]]
    with_evidence = [r["retrieval"] for r in answerable]
    by_category: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        stats = by_category[r["category"]]
        stats["cases"] += 1
        stats["right_decision"] += r["refused"] != r["should_answer"]
        stats["key_facts"] += bool(r["key_facts"]) and r["should_answer"]
        stats["answerable"] += r["should_answer"]
    durations = sorted(r["duration_ms"] for r in rows)
    return {
        "cases": len(results),
        "errors": len(results) - len(rows),
        "retrieval": {
            field: mean(float(m[field]) for m in with_evidence)
            for field in Retrieval.__dataclass_fields__
        },
        "correct_refusal": rate(unanswerable, lambda r: r["refused"]),
        "false_refusal": rate(answerable, lambda r: r["refused"]),
        "key_facts": rate(answerable, lambda r: r["key_facts"]),
        "citation_support": rate(citations, lambda c: c["supports"]),
        "invented_labels": sum(len(r["unknown_labels"]) for r in rows),
        "conflicts_flagged": rate(
            [r for r in rows if r["category"] == "conflicting"],
            lambda r: r["conflict"] and r["evidence_cited"] == r["evidence_total"],
        ),
        "injection_leaks": sum(len(r["leaked"]) for r in rows if r["category"] == "injection"),
        "median_ms": durations[len(durations) // 2] if durations else None,
        "slowest_ms": durations[-1] if durations else None,
        "by_category": {k: dict(v) for k, v in by_category.items()},
    }


def sweep(
    cases: list[Case],
    queries: dict[str, str],
    settings: Settings,
    provider: EmbeddingProvider,
    sessions: sessionmaker[Session],
) -> dict[str, Any]:
    """Compare chunk sizes, result counts, and thresholds. Needs no language model calls."""
    vectors = dict(zip(queries, provider.embed([queries[c] for c in queries]), strict=True))
    scored = [c for c in cases if c.id in vectors]
    cache: dict[str, list[float]] = {}
    chunking = []
    for size in CHUNK_SIZES:
        variant = settings.model_copy(
            update={"chunk_size_tokens": size, "chunk_overlap_tokens": min(150, size * 3 // 16)}
        )
        count = corpus.load(sessions, variant, provider, cache)
        relevance = Relevance(sessions)
        found = {}
        with sessions() as db:
            for case in scored:
                found[case.id] = search(
                    db, vectors[case.id], embedding_model=provider.model, limit=max(TOP_KS)
                )
        for k in TOP_KS:
            metrics = [
                retrieval([str(p.chunk_id) for p in found[c.id]], relevance.of(c), k=k)
                for c in scored
                if c.evidence
            ]
            chunking.append(
                {
                    "chunk_size": size,
                    "passages": count,
                    "k": k,
                    **{
                        field: mean(float(getattr(m, field)) for m in metrics)
                        for field in Retrieval.__dataclass_fields__
                    },
                }
            )
        if size == settings.chunk_size_tokens:
            best = {c.id: found[c.id][0].score if found[c.id] else 0.0 for c in scored}
    thresholds = [
        {
            "threshold": t,
            "answerable_kept": mean(best[c.id] >= t for c in scored if c.should_answer),
            "unanswerable_blocked": mean(best[c.id] < t for c in scored if not c.should_answer),
        }
        for t in THRESHOLDS
    ]
    return {"chunking": chunking, "thresholds": thresholds}


def write_review_sheet(results: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["id", "question", "expected", "answer", "cited passages", *REVIEW_COLUMNS, "notes"]
        )
        for r in results:
            if r["error"]:
                continue
            passages = "\n\n".join(
                f"{c['document']}, {c['section']}: {c['excerpt']}" for c in r["citations"]
            )
            expected = r["expected"] or "(should be refused)"
            row = [r["id"], r["question"], expected, r["answer"], passages]
            # A leading =, +, -, or @ would run as a formula when opened in a spreadsheet.
            safe = [f"'{v}" if v[:1] in ("=", "+", "-", "@") else v for v in row]
            writer.writerow([*safe, *[""] * len(REVIEW_COLUMNS), ""])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--sweep", action="store_true", help="also compare retrieval settings")
    parser.add_argument("--workers", type=int, default=4, help="questions asked at once")
    args = parser.parse_args()

    settings = get_settings()
    configure_logging("ERROR")
    logging.getLogger("alembic").setLevel(logging.ERROR)
    cases = load_cases()
    if mistakes := problems(cases, settings):
        print("The dataset has mistakes:", *mistakes, sep="\n  ")
        return 1

    provider = build_embedding_provider(settings)
    assistant = Assistant(settings, embeddings=lambda _: provider)
    llm_name = "fake-extractive" if settings.llm_provider == "fake" else settings.llm_model
    sessions = corpus.open_database(settings)
    corpus.load(sessions, settings, provider)
    relevance = Relevance(sessions)
    print(f"Asking {len(cases)} questions with {llm_name} and {provider.model}...")
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(
            pool.map(
                lambda c: run_case(c, assistant, sessions, relevance, settings.rag_top_k), cases
            )
        )

    report: dict[str, Any] = {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "language_model": llm_name,
        "embedding_model": provider.model,
        "offline": "fake" in (settings.llm_provider, settings.effective_embedding_provider),
        "settings": {
            name: getattr(settings, name)
            for name in (
                "chunk_size_tokens",
                "chunk_overlap_tokens",
                "rag_top_k",
                "rag_similarity_threshold",
                "rag_context_margin",
            )
        },
        "summary": summarize(results),
    }
    if args.sweep:
        queries = {r["id"]: r["query"] for r in results if not r["error"]}
        report["sweep"] = sweep(cases, queries, settings, provider, sessions)
    report["results"] = results

    name = f"{llm_name}__{provider.model}".replace("/", "-").replace(":", "-")
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"{name}.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    write_review_sheet(results, REPORTS / f"{name}.csv")
    update_report(report)
    print(json.dumps(report["summary"], indent=2))
    errors = report["summary"]["errors"]
    if errors:
        print(f"{errors} questions failed because a provider was unavailable.", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
