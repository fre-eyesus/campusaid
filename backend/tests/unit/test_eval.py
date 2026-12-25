"""The evaluation has to be right before its numbers mean anything."""

import csv
from collections import Counter
from pathlib import Path

import pytest

from app.core.config import get_settings
from eval.dataset import Case, load_cases, problems
from eval.metrics import contains, has_key_facts, retrieval
from eval.report import END, START, update_report
from eval.review import summarize
from eval.run import REVIEW_COLUMNS, write_review_sheet
from eval.run import summarize as summarize_results


def test_dataset_is_valid_and_large_enough() -> None:
    cases = load_cases()
    assert problems(cases, get_settings()) == []
    counts = Counter(c.category for c in cases)
    # PRD §11.1: every required kind of question, 60 or more in total.
    assert len(cases) >= 60
    assert sum(not c.should_answer for c in cases) >= 15
    assert {
        "answerable",
        "multi_section",
        "unanswerable",
        "ambiguous",
        "conflicting",
        "outdated",
        "follow_up",
    } <= set(counts)


def test_dataset_check_catches_wrong_evidence() -> None:
    good = load_cases()[0]
    bad = good.model_copy(deep=True)
    bad.evidence[0].quote = "between 12 and 30 credit hours"
    assert "quote not found" in problems([bad], get_settings())[0]
    unsupported: Case = good.model_copy(update={"must_include": [["42"]]})
    assert "required fact" in problems([unsupported], get_settings())[0]


def test_retrieval_metrics() -> None:
    # Two pieces of evidence; the first is in two overlapping passages.
    m = retrieval(["x", "a1", "a2", "y", "z", "b"], [{"a1", "a2"}, {"b"}], k=5)
    assert (m.precision, m.precision_ceiling) == (0.4, 0.6)
    assert (m.recall, m.hit, m.reciprocal_rank) == (0.5, True, 0.5)
    missed = retrieval(["x"], [{"a"}], k=5)
    assert (missed.recall, missed.hit, missed.reciprocal_rank) == (0, False, 0)


@pytest.mark.parametrize(
    ("text", "term", "found"),
    [
        ("at most 15 hours", "15", True),
        ("within 150 days", "15", False),
        ("B is 3.00", "3", True),
        ("a GPA of 1.3", "3", False),
        ("grade C or better", "C", True),
        ("a course", "C", False),
        ("Apply for Readmission", "readmi", True),
    ],
)
def test_fact_matching(text: str, term: str, found: bool) -> None:
    assert contains(text, term) is found


def test_key_facts_need_every_group_and_no_forbidden_text() -> None:
    assert has_key_facts("Three times", [["three", "3"]], [])
    assert not has_key_facts("Three times", [["three"], ["C"]], [])
    assert not has_key_facts("Three, not the first week", [["three"]], ["first week"])


def row(**fields: object) -> dict[str, object]:
    return {
        "id": "a",
        "category": "answerable",
        "question": "=1+1",
        "expected": "x",
        "answer": "y",
        "should_answer": True,
        "error": False,
        "refused": False,
        "conflict": False,
        "citations": [
            {"supports": True, "document": "D", "section": "S", "page": 1, "excerpt": "E"}
        ],
        "unknown_labels": [],
        "leaked": [],
        "evidence_cited": 1,
        "evidence_total": 1,
        "key_facts": True,
        "duration_ms": 10,
        "retrieval": {
            "precision": 0.2,
            "precision_ceiling": 0.2,
            "recall": 1.0,
            "hit": True,
            "reciprocal_rank": 1.0,
        },
    } | fields


def test_provider_errors_are_not_counted_as_refusals() -> None:
    refused = row(should_answer=False, refused=True, key_facts=None, citations=[], retrieval=None)
    summary = summarize_results(
        [row(), row(refused=True, key_facts=None), refused, row(error=True)]
    )
    assert (summary["cases"], summary["errors"]) == (4, 1)
    assert summary["correct_refusal"] == {"value": 1.0, "count": 1, "of": 1}
    assert summary["false_refusal"] == {"value": 0.5, "count": 1, "of": 2}
    assert summary["citation_support"]["of"] == 1


def test_review_sheet_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "review.csv"
    write_review_sheet([row(id="1"), row(id="2")], path)  # type: ignore[list-item]
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["question"] == "'=1+1"  # not a spreadsheet formula
    assert "None of the 2" in summarize(path)

    rows[0].update(dict.fromkeys(REVIEW_COLUMNS, "2") | {"groundedness": "0"})
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    text = summarize(path)
    assert "1 of 2 answers scored" in text
    assert "correctness   0.00" in text  # unsupported content is never correct


def test_report_replaces_only_the_results(tmp_path: Path) -> None:
    path = tmp_path / "report.md"
    path.write_text(f"Intro\n{START}\nprevious numbers\n{END}\nLimits")
    report = {
        "created_at": "2026-12-25T10:00:00",
        "language_model": "m",
        "embedding_model": "e",
        "offline": True,
        "settings": {
            "rag_top_k": 5,
            "chunk_size_tokens": 800,
            "rag_similarity_threshold": 0.35,
        },
        "summary": summarize_results([row()]),
    }
    update_report(report, path)
    text = path.read_text()
    assert text.startswith("Intro\n") and text.endswith("\nLimits")
    assert "previous numbers" not in text and "not from an AI model" in text
