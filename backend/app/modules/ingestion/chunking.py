"""Token-aware, section-aware chunking (PRD FR-016 step 5).

Sentences are packed up to `size` tokens. A chunk doesn't cross into a new section unless it
is still tiny, and consecutive chunks of one section share up to `overlap` tokens.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

import tiktoken

from app.modules.ingestion.cleaning import Block

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\u201c])")
# Sections shorter than this are merged with the next one instead of standing alone.
TINY_SECTION_TOKENS = 25


@dataclass(frozen=True)
class Chunk:
    index: int
    content: str
    token_count: int
    page_number: int | None
    page_end: int | None
    section_title: str | None


@dataclass(frozen=True)
class _Unit:
    text: str
    tokens: int
    page: int | None
    section: str | None
    starts_block: bool


@lru_cache
def _encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    # disallowed_special=(): text such as "<|endoftext|>" in a document is ordinary text.
    return len(_encoding().encode(text, disallowed_special=()))


def _split_long(text: str, limit: int) -> list[str]:
    """Split on words when a single sentence exceeds the limit (and mid-word as a last resort)."""
    if count_tokens(text) <= limit:
        return [text]
    words = text.split(" ")
    middle = len(words) // 2 if len(words) > 1 else 0
    if middle:
        halves = [" ".join(words[:middle]), " ".join(words[middle:])]
    else:
        halves = [text[: len(text) // 2], text[len(text) // 2 :]]
    return [piece for half in halves for piece in _split_long(half, limit)]


def _units(blocks: list[Block], limit: int) -> list[_Unit]:
    units: list[_Unit] = []
    for block in blocks:
        first = True
        for sentence in _SENTENCE_END.split(block.text):
            for piece in _split_long(sentence, limit):
                if piece.strip():
                    # +1 covers the separator added when units are joined.
                    tokens = count_tokens(piece) + 1
                    units.append(_Unit(piece, tokens, block.page, block.section, first))
                    first = False
    return units


def _join(units: list[_Unit]) -> str:
    text = units[0].text
    for unit in units[1:]:
        text += ("\n\n" if unit.starts_block else " ") + unit.text
    return text


def _main_section(units: list[_Unit]) -> str | None:
    """The section most of the text belongs to, so citations name the right one."""
    totals: dict[str | None, int] = {}
    for unit in units:
        totals[unit.section] = totals.get(unit.section, 0) + unit.tokens
    return max(totals, key=lambda section: totals[section])


def _tail(units: list[_Unit], budget: int) -> list[_Unit]:
    tail: list[_Unit] = []
    for unit in reversed(units):
        if unit.tokens > budget:
            break
        budget -= unit.tokens
        tail.insert(0, unit)
    return tail


def chunk_blocks(blocks: list[Block], *, size: int, overlap: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    current: list[_Unit] = []
    carried = 0  # how many units at the start of `current` are overlap from the last chunk

    def emit() -> None:
        # Cite where the new text starts, not where the repeated overlap came from.
        own = current[carried:]
        content = _join(current)
        chunks.append(
            Chunk(
                index=len(chunks),
                content=content,
                token_count=count_tokens(content),
                page_number=own[0].page,
                page_end=own[-1].page,
                section_title=_main_section(own),
            )
        )

    # Leave room so that a maximal unit always fits next to nothing but itself.
    for unit in _units(blocks, size - 1):
        used = sum(u.tokens for u in current)
        if len(current) > carried:
            new_section = unit.section != current[-1].section
            if used + unit.tokens > size:
                emit()
                tail = [] if new_section else _tail(current, min(overlap, size - unit.tokens))
                current, carried = tail, len(tail)
            elif new_section and used >= TINY_SECTION_TOKENS:
                emit()
                current, carried = [], 0
        current.append(unit)
    if len(current) > carried:
        emit()
    return chunks
