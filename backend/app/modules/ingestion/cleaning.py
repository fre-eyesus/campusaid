"""Text cleanup and structure detection (PRD FR-016 step 3)."""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from app.modules.ingestion.extraction import Page

_LIGATURES = str.maketrans(
    {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl"}
    | {"\u00a0": " ", "\u00ad": None, "\u200b": None, "\ufeff": None}
)
_KEYWORD_HEADING = re.compile(
    r"^(article|section|chapter|part|appendix|annex)\s+(\d+(\.\d+)*|[ivxlc]+|[a-z])"
    r"\s*([:.\-\u2013\u2014]\s*\S.*)?$",
    re.IGNORECASE,
)
_NUMBERED_HEADING = re.compile(r"^\d{1,2}(\.\d{1,2})*\.?\s+[A-Z][^\n]*$")

# A line is a running header or footer when it repeats on most pages of a longer document.
_MIN_PAGES_FOR_HEADERS = 3
_HEADER_SHARE = 0.6
_EDGE_LINES = 2


@dataclass(frozen=True)
class Block:
    """A heading or a paragraph, with where it came from."""

    text: str
    page: int | None
    section: str | None
    is_heading: bool = False


def is_heading(line: str) -> bool:
    if len(line) > 90 or len(line.split()) > 12 or line[-1] in ".,;:?!":
        return False
    if _KEYWORD_HEADING.match(line) or _NUMBERED_HEADING.match(line):
        return True
    letters = [c for c in line if c.isalpha()]
    return len(letters) >= 4 and len(line.split()) >= 2 and line == line.upper()


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text.translate(_LIGATURES))
    text = re.sub(r"\r\n?|\f|\v", "\n", text)
    # Rejoin words hyphenated across a line break: "regis-\ntration" -> "registration".
    text = re.sub(r"([a-z])-\n([a-z])", r"\1\2", text)
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n"))


def _header_key(line: str) -> str:
    return re.sub(r"\d+", "#", line.lower())


def _edges(lines: list[str]) -> set[int]:
    filled = [i for i, line in enumerate(lines) if line]
    return set(filled[:_EDGE_LINES] + filled[-_EDGE_LINES:])


def _strip_running_headers(pages: list[list[str]]) -> list[list[str]]:
    if len(pages) < _MIN_PAGES_FOR_HEADERS:
        return pages
    counts: Counter[str] = Counter()
    for lines in pages:
        counts.update({_header_key(lines[i]) for i in _edges(lines)})
    repeated = {key for key, n in counts.items() if n >= len(pages) * _HEADER_SHARE}
    return [
        [line for i, line in enumerate(lines) if not (i in edges and _header_key(line) in repeated)]
        for lines, edges in ((lines, _edges(lines)) for lines in pages)
    ]


def to_blocks(pages: list[Page]) -> list[Block]:
    """Split cleaned pages into headings and paragraphs, tracking page and section."""
    blocks: list[Block] = []
    section: str | None = None
    cleaned = _strip_running_headers([_normalize(p.text).split("\n") for p in pages])
    for page, lines in zip(pages, cleaned, strict=True):
        paragraph: list[str] = []

        def flush(number: int | None, current: str | None, buffer: list[str]) -> None:
            if buffer:
                blocks.append(Block(" ".join(buffer), number, current))
                buffer.clear()

        for line in lines:
            if not line:
                flush(page.number, section, paragraph)
            elif is_heading(line):
                flush(page.number, section, paragraph)
                section = line[:255]
                blocks.append(Block(line, page.number, section, is_heading=True))
            else:
                paragraph.append(line)
        flush(page.number, section, paragraph)
    return blocks
