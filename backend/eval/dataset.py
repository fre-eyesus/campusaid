"""Loading and checking the evaluation dataset."""

import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.core.config import Settings
from app.modules.ingestion.cleaning import to_blocks
from app.modules.ingestion.extraction import detect_type, extract_pages

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "dataset.jsonl"
SEED_DOCUMENTS = ROOT.parent / "seed" / "documents"
EVAL_DOCUMENTS = ROOT / "documents"


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: str
    quote: str


class PastTurn(BaseModel):
    question: str
    answer: str


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    category: str
    question: str
    history: list[PastTurn]
    should_answer: bool
    expected: str
    evidence: list[Evidence]
    # Every group needs at least one of its alternatives in the answer.
    must_include: list[list[str]]
    must_not_include: list[str]


def load_cases(path: Path = DATASET) -> list[Case]:
    return [Case.model_validate_json(line) for line in path.read_text().splitlines() if line]


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def document_paths() -> dict[str, Path]:
    return {p.name: p for folder in (SEED_DOCUMENTS, EVAL_DOCUMENTS) for p in folder.iterdir()}


def document_text(path: Path, settings: Settings) -> str:
    data = path.read_bytes()
    pages = extract_pages(data, detect_type(path.name, data), settings)
    return flat(" ".join(block.text for block in to_blocks(pages)))


def problems(cases: list[Case], settings: Settings) -> list[str]:
    """Mistakes in the dataset itself, above all evidence that isn't in the documents."""
    texts = {name: document_text(path, settings) for name, path in document_paths().items()}
    found = []
    if len({c.id for c in cases}) != len(cases):
        found.append("duplicate case ids")
    for case in cases:
        if case.should_answer != bool(case.evidence):
            found.append(f"{case.id}: answerable cases need evidence, and only those")
        for item in case.evidence:
            if flat(item.quote) not in texts.get(item.document, ""):
                found.append(f"{case.id}: quote not found in {item.document}: {item.quote!r}")
        evidence = flat(" ".join(e.quote for e in case.evidence) + " " + case.expected).lower()
        found += [
            f"{case.id}: required fact {group} is not in the evidence or expected answer"
            for group in case.must_include
            if not any(term.lower() in evidence for term in group)
        ]
    return found


def dump(rows: list[dict[str, object]], path: Path) -> None:
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")
