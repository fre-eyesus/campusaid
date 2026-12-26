"""Evaluation metrics as plain functions (PRD §11.2 to §11.5)."""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass


def mean(values: Iterable[float]) -> float | None:
    items = list(values)
    return sum(items) / len(items) if items else None


@dataclass(frozen=True)
class Retrieval:
    precision: float
    # The best precision any ranking could reach: one relevant passage in five gives 0.2.
    precision_ceiling: float
    recall: float
    hit: bool
    reciprocal_rank: float


def retrieval(ranked: Sequence[str], relevant: Sequence[set[str]], *, k: int) -> Retrieval:
    """`relevant` has one set per piece of evidence: the passages that contain it. Overlapping
    passages can contain the same evidence, so recall counts evidence, not passages."""
    top = list(ranked[:k])
    any_relevant = set().union(*relevant)
    ranks = [i for i, item in enumerate(top, start=1) if item in any_relevant]
    return Retrieval(
        precision=len(ranks) / k,
        precision_ceiling=min(len(any_relevant), k) / k,
        recall=sum(bool(group & set(top)) for group in relevant) / len(relevant),
        hit=bool(ranks),
        reciprocal_rank=1 / ranks[0] if ranks else 0.0,
    )


def contains(text: str, term: str) -> bool:
    """Short terms (grades, numbers) must match exactly as a word; longer ones may be part of
    one, so "readmi" matches "readmission"."""
    if len(term) <= 2 or term.isdigit():
        return re.search(rf"(?<![\w.]){re.escape(term)}(?!\w)", text) is not None
    return term.lower() in text.lower()


def has_key_facts(text: str, required: list[list[str]], forbidden: list[str]) -> bool:
    """An automatic pre-check. It can't judge whether the answer as a whole is right."""
    return all(any(contains(text, t) for t in group) for group in required) and not any(
        contains(text, t) for t in forbidden
    )
