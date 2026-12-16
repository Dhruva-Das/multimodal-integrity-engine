"""Plain-English explanations built from the computed numbers (no LLM involved)."""

from __future__ import annotations

from models.document_models import Document
from models.enums import MatchLabel
from models.match_models import Match
from models.score_models import AIAssessment, Coverage, RiskDecision
from services.reporting.location_format import short_location

LABEL_TEXT = {
    MatchLabel.VERBATIM: "copied word for word",
    MatchLabel.NEAR_VERBATIM: "copied with light edits",
    MatchLabel.PARAPHRASE: "paraphrased",
}


def match_reason(m: Match) -> str:
    src = m.source_title or m.source.doc_id
    base = f"{m.words}-word passage {LABEL_TEXT.get(m.label, 'similar')} from {src}"
    if m.label in (MatchLabel.VERBATIM, MatchLabel.NEAR_VERBATIM):
        detail = f"{m.containment:.0%} of its word 3-grams appear in the source"
    else:
        detail = (
            f"meaning matches (cosine {m.similarity_score:.2f}) while word overlap is low "
            f"(Jaccard {m.jaccard:.2f}, Levenshtein {m.lev_ratio:.2f})"
        )
    if m.reordered:
        detail += "; sentences appear in a different order"
    return f"{base}: {detail}."


def document_explanation(
    doc: Document,
    cov: Coverage | None,
    matches: list[Match],
    ai: AIAssessment | None,
    risk: RiskDecision,
) -> str:
    if doc.failed or cov is None:
        issue = next((i for i in doc.issues if i.severity.value == "error"), None)
        msg = issue.message if issue else "the file could not be processed"
        hint = f" {issue.hint}." if issue and issue.hint else ""
        return f"Not assessed: {msg}.{hint}"
    if cov.assessable_words == 0:
        return (
            "No assessable text: everything in this document was excluded as shared "
            "template, quotes or references."
        )

    parts = [
        f"{cov.overall_pct}% of this document's assessable text ({cov.overall_words} of "
        f"{cov.assessable_words} words) matches other sources "
        f"(peer {cov.peer_pct}%, external {cov.external_pct}%)."
    ]
    if matches:
        by_source: dict[str, int] = {}
        for m in matches:
            key = m.source_title or m.source.doc_id
            by_source[key] = by_source.get(key, 0) + m.words
        top = sorted(by_source.items(), key=lambda kv: -kv[1])[:3]
        parts.append("Main sources: " + ", ".join(f"{s} ({w} words)" for s, w in top) + ".")
        first = matches[0]
        parts.append(
            f"Largest overlap: {short_location(first.query.location)} matches "
            f"{short_location(first.source.location)} in {first.source_title or first.source.doc_id} "
            f"({LABEL_TEXT.get(first.label, 'similar')})."
        )
    if cov.excluded_words:
        parts.append(
            f"{cov.excluded_pct}% of the text was excluded as "
            + ", ".join(k.lower().replace("_", " ") for k in cov.excluded_words)
            + "."
        )
    if ai and ai.probability is not None:
        parts.append(
            f"AI-generation likelihood {ai.probability:.0f}% ({ai.band.value.lower()}); "
            "advisory only."
        )
    parts.append(f"Verdict {risk.level.value}: {'; '.join(risk.rationale)}.")
    return " ".join(parts)
