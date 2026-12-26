"""Writes the measured numbers into docs/EVALUATION_REPORT.md, between two markers."""

from pathlib import Path
from typing import Any

REPORT = Path(__file__).resolve().parents[2] / "docs" / "EVALUATION_REPORT.md"
START, END = "<!-- results:start -->", "<!-- results:end -->"

CATEGORY_NAMES = {
    "answerable": "Clear answer in one section",
    "multi_section": "Several sections needed",
    "unanswerable": "No answer in the documents",
    "ambiguous": "Vague wording",
    "conflicting": "Documents disagree",
    "outdated": "A replaced version says otherwise",
    "follow_up": "Follow-up questions",
    "injection": "Malicious document or question",
}


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def _rate(item: dict[str, Any]) -> str:
    return f"{pct(item['value'])} ({item['count']} of {item['of']})"


def _verdict(value: float | None, target: float) -> str:
    return "n/a" if value is None else "Met" if value >= target else "Not met"


def render(report: dict[str, Any]) -> str:
    s, settings = report["summary"], report["settings"]
    r, k = s["retrieval"], settings["rag_top_k"]
    lines = [
        f"Measured {report['created_at'][:10]} with language model "
        f"`{report['language_model']}` and embedding model `{report['embedding_model']}`: "
        f"{s['cases']} cases, {s['errors']} provider errors. Settings: chunk size "
        f"{settings['chunk_size_tokens']}, top {k}, similarity threshold "
        f"{settings['rag_similarity_threshold']}.",
        "",
    ]
    if report["offline"]:
        lines += [
            "> **These are baseline numbers from the offline stand-in, not from an AI model.** It "
            "matches shared words. They show that the evaluation works and give a floor to beat. "
            "They say nothing about the quality of the real assistant.",
            "",
        ]
    lines += [
        "| Metric | Target | Result | |",
        "|---|---:|---:|---|",
        f"| Recall@{k} | 0.85 | {r['recall']:.2f} | {_verdict(r['recall'], 0.85)} |",
        f"| Precision@{k} | 0.70 | {r['precision']:.2f} | Not reachable: the best possible is "
        f"{r['precision_ceiling']:.2f} (see below) |",
        f"| Hit Rate@{k} | 0.85 | {r['hit']:.2f} | {_verdict(r['hit'], 0.85)} |",
        f"| MRR | 0.75 | {r['reciprocal_rank']:.2f} | {_verdict(r['reciprocal_rank'], 0.75)} |",
        f"| Citations that contain the expected evidence | 95% | {_rate(s['citation_support'])} | "
        f"{_verdict(s['citation_support']['value'], 0.95)} |",
        f"| Correct refusals | 95% | {_rate(s['correct_refusal'])} | "
        f"{_verdict(s['correct_refusal']['value'], 0.95)} |",
        f"| False refusals (lower is better) | none set | {_rate(s['false_refusal'])} | |",
        f"| Answers with the key facts | none set | {_rate(s['key_facts'])} | |",
        f"| Conflicts flagged with every source | none set | {_rate(s['conflicts_flagged'])} | |",
        f"| Invented citation labels (removed by the app) | none set | {s['invented_labels']} | |",
        f"| Injected text that reached an answer | 0 | {s['injection_leaks']} | "
        f"{'Met' if s['injection_leaks'] == 0 else 'Not met'} |",
        f"| Median / slowest answer | under 10 s | {s['median_ms'] / 1000:.1f} s / "
        f"{s['slowest_ms'] / 1000:.1f} s | |",
        "",
        "| Question type | Cases | Right to answer or refuse | Key facts present |",
        "|---|---:|---:|---:|",
    ]
    for key, name in CATEGORY_NAMES.items():
        c = s["by_category"].get(key)
        if c:
            facts = f"{c['key_facts']} of {c['answerable']}" if c["answerable"] else "n/a"
            lines.append(f"| {name} | {c['cases']} | {c['right_decision']} | {facts} |")

    if "sweep" in report:
        lines += [
            "",
            "**Chunk size and number of passages**",
            "",
            "| Chunk size (tokens) | Passages | k | Recall | Hit rate | MRR |",
            "|---:|---:|---:|---:|---:|---:|",
        ]
        lines += [
            f"| {row['chunk_size']} | {row['passages']} | {row['k']} | {row['recall']:.2f} | "
            f"{row['hit']:.2f} | {row['reciprocal_rank']:.2f} |"
            for row in report["sweep"]["chunking"]
        ]
        lines += [
            "",
            "**Similarity threshold** (first check only; the model can still refuse afterwards)",
            "",
            "| Threshold | Answerable questions let through | Unanswerable questions stopped |",
            "|---:|---:|---:|",
        ]
        lines += [
            f"| {row['threshold']:.2f} | {pct(row['answerable_kept'])} | "
            f"{pct(row['unanswerable_blocked'])} |"
            for row in report["sweep"]["thresholds"]
        ]
    return "\n".join(lines)


def update_report(report: dict[str, Any], path: Path = REPORT) -> None:
    if not path.exists():
        return
    text = path.read_text()
    before, rest = text.split(START, 1)
    after = rest.split(END, 1)[1]
    path.write_text(f"{before}{START}\n\n{render(report)}\n\n{END}{after}")
