"""Citation validation (PRD §5.7): only passages that were really retrieved can be cited."""

import re
from dataclasses import dataclass

from app.modules.rag.retrieval import Passage

_GROUP = re.compile(r"\[\s*(S\d+(?:\s*[,;]\s*S\d+)*)\s*\]", re.IGNORECASE)
_LABEL = re.compile(r"S\d+", re.IGNORECASE)


@dataclass(frozen=True)
class CheckedAnswer:
    text: str
    cited: list[Passage]
    unknown_labels: list[str]


def check_citations(answer: str, used_sources: list[str], passages: list[Passage]) -> CheckedAnswer:
    """Keep labels that match a supplied passage and drop invented ones.

    Labels in the text decide what is cited; `used_sources` is the fallback when the text has
    none. An empty `cited` means the answer has no evidence and must not be shown.
    """
    known = {p.label: p for p in passages}
    inline: list[str] = []
    unknown: set[str] = set()

    def rewrite(match: re.Match[str]) -> str:
        labels = [label.upper() for label in _LABEL.findall(match.group(1))]
        unknown.update(label for label in labels if label not in known)
        valid = [label for label in labels if label in known]
        inline.extend(valid)
        return "".join(f"[{label}]" for label in valid)

    text = _GROUP.sub(rewrite, answer)
    # Tidy the gap left where an invented label was removed.
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", re.sub(r"[ \t]{2,}", " ", text)).strip()

    declared = [label.strip(" []").upper() for label in used_sources]
    unknown.update(label for label in declared if label not in known)
    chosen = dict.fromkeys(inline or [label for label in declared if label in known])
    return CheckedAnswer(text, [known[label] for label in chosen], sorted(unknown))
