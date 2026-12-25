"""Summarize a completed human review sheet: `python -m eval.review eval/reports/<name>.csv`.

Reviewers fill the five score columns with 0 (wrong), 1 (partly), or 2 (right). Following PRD
§11.3, an answer with unsupported content (groundedness 0) also counts as incorrect.
"""

import csv
import sys
from pathlib import Path

from eval.metrics import mean
from eval.run import REVIEW_COLUMNS


def summarize(path: Path) -> str:
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    scored = [r for r in rows if all((r[c] or "").strip() for c in REVIEW_COLUMNS)]
    if not scored:
        return f"None of the {len(rows)} answers has been scored yet."
    scores = [{c: int(r[c]) for c in REVIEW_COLUMNS} for r in scored]
    for row, values in zip(scored, scores, strict=True):
        if any(v not in (0, 1, 2) for v in values.values()):
            raise ValueError(f"{row['id']}: scores must be 0, 1, or 2.")
        if values["groundedness"] == 0:
            values["correctness"] = 0
    lines = [f"{len(scored)} of {len(rows)} answers scored.", ""]
    for column in REVIEW_COLUMNS:
        average = mean(s[column] for s in scores)
        full = mean(s[column] == 2 for s in scores)
        lines.append(f"{column:<14}{average:.2f} of 2, fully right {full:.0%}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summarize(Path(sys.argv[1])))
