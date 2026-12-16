"""Per-document JSON report.

The keys from the assignment's schema are kept exactly (document_id,
total_integrity_risk, scores, peer_matches, multimodal_matches, explanations);
everything else is added alongside. No timestamps in the body, so reports are
identical across re-runs.
"""

from __future__ import annotations

from models.document_models import Document
from models.enums import Modality, SourceKind
from models.match_models import Match, SentenceEvidence
from models.score_models import AIAssessment, Coverage, RiskDecision
from services.reporting.explanations import document_explanation, match_reason
from services.reporting.highlighter import highlight_pair
from services.reporting.location_format import detailed_location, location_fields


def _match_entry(m: Match, docs: dict[str, Document]) -> dict:
    q_hl, s_hl = highlight_pair(m.query.text, m.source.text)
    entry = {
        "matched_file": m.source_title if m.source_kind is SourceKind.EXTERNAL else m.source.doc_id,
        "similarity_score": round(m.similarity_score, 2),
        "query_passage": m.query.text,
        "matched_passage": m.source.text,
        "location": {
            **location_fields(m.query.location, "query"),
            **location_fields(m.source.location, "matched"),
        },
        "match_id": m.match_id,
        "match_type": str(m.label),
        "words": m.words,
        "reordered": m.reordered,
        "chunk_similarity": round(m.chunk_similarity, 2),
        "lexical": {
            "containment_3gram": round(m.containment, 2),
            "jaccard": round(m.jaccard, 2),
            "levenshtein_ratio": round(m.lev_ratio, 2),
        },
        "query_location": detailed_location(m.query.location),
        "matched_location": detailed_location(m.source.location),
        "reason": match_reason(m),
        "highlights": {"query": q_hl, "matched": s_hl},
        "direction": m.direction,
        "also_matches": m.also_matches,
    }
    if m.source_kind is SourceKind.EXTERNAL:
        entry["source_url"] = m.source_url
        entry["source_id"] = m.source.doc_id
    else:
        src = docs.get(m.source.doc_id)
        q = docs.get(m.query.doc_id)
        if src and q:
            entry["modality_pair"] = f"{q.modality}→{src.modality}"
    return entry


def _is_multimodal(m: Match, docs: dict[str, Document]) -> bool:
    q, s = docs.get(m.query.doc_id), docs.get(m.source.doc_id)
    return bool(q and s and Modality.AUDIO in (q.modality, s.modality) and q.modality != s.modality)


def build_json_report(
    doc: Document,
    docs: dict[str, Document],
    coverage: Coverage | None,
    matches: list[Match],
    suspects: list[SentenceEvidence],
    ai: AIAssessment | None,
    risk: RiskDecision,
    manifest: dict,
) -> dict:
    peer = [m for m in matches if m.source_kind is SourceKind.PEER]
    external = [m for m in matches if m.source_kind is SourceKind.EXTERNAL]
    cov = coverage or Coverage()
    report = {
        "document_id": doc.doc_id,
        "total_integrity_risk": str(risk.level),
        "scores": {
            "peer_similarity_percentage": cov.peer_pct,
            "external_similarity_percentage": cov.external_pct,
            "ai_generated_probability": ai.probability if ai else None,
        },
        "peer_matches": [_match_entry(m, docs) for m in peer if not _is_multimodal(m, docs)],
        "multimodal_matches": [_match_entry(m, docs) for m in peer if _is_multimodal(m, docs)],
        "external_matches": [_match_entry(m, docs) for m in external],
        "explanations": document_explanation(doc, coverage, matches, ai, risk),
        "status": str(doc.status),
        "file_type": str(doc.modality or doc.kind),
        "overall_match_percentage": cov.overall_pct,
        "excluded": {
            "excluded_percentage": cov.excluded_pct,
            **{k.lower(): v for k, v in cov.excluded_words.items()},
        },
        "word_counts": {
            "total": cov.total_words,
            "assessable": cov.assessable_words,
            "matched": cov.overall_words,
        },
        "breakdown_by_label": {k: cov.pct(v) for k, v in cov.by_label.items()},
        "suspect_matches": [
            {
                "query_sentence": docs[e.query_doc].sentences[e.query_sid].text,
                "source": e.source_doc,
                "cosine": e.cos,
                "window_cosine": e.cos_window,
            }
            for e in suspects[:20]
        ],
        "ai_assessment": None
        if ai is None
        else {
            "band": str(ai.band),
            "tokens_scored": ai.tokens_scored,
            "classifier_score": ai.classifier_score,
            "zero_shot_criterion": ai.zero_shot_criterion,
            "zero_shot_prob": ai.zero_shot_prob,
            "model": ai.model,
            "note": ai.note,
            "caveats": ai.caveats,
        },
        "risk_rationale": risk.rationale,
        "flags": sorted(str(f) for f in doc.flags),
        "issues": [i.as_dict() for i in doc.issues],
        "processing": _processing(doc),
        "manifest": manifest,
    }
    return report


def _processing(doc: Document) -> dict:
    ext = doc.meta.get("extraction", {})
    keep = (
        "n_pages",
        "page_source",
        "duration",
        "language",
        "speech_seconds",
        "asr_mean_logprob",
        "asr_low_confidence",
        "asr_filtered_frac",
        "fallback_pages",
        "pages_without_text",
        "ocr_pages",
    )
    out = {k: ext[k] for k in keep if k in ext}
    if ext.get("removed_furniture"):
        out["removed_header_footer_lines"] = len(ext["removed_furniture"])
    if ext.get("asr_filtered"):
        out["asr_filtered"] = ext["asr_filtered"][:10]
    out["extractor"] = doc.meta.get("extractor")
    return out
