"""Similarity percentages as coverage of a document's assessable words.

    D          = words not masked (template, boilerplate, attributed quotes, references)
    peer %     = words of sentences credited to a peer source / D
    external % = words of sentences credited to an external source / D
    overall %  = words credited to either / D

Each sentence counts once even if several sources match it, and overlapping
windows or chunks can't double count because the unit is the sentence.
"""

from __future__ import annotations

from collections import Counter

from models.document_models import Document
from models.enums import SourceKind
from models.match_models import SentenceEvidence
from models.score_models import Coverage
from services.matching.attribution import best_source_per_sentence


def _best_by_sentence(
    doc_id: str, evidence: list[SentenceEvidence], kind: SourceKind | None = None
) -> dict[int, SentenceEvidence]:
    mine = [
        e for e in evidence if e.query_doc == doc_id and (kind is None or e.source_kind is kind)
    ]
    return {sid: ev for (_, sid), ev in best_source_per_sentence(mine).items()}


def compute_coverage(
    doc: Document, peer_evidence: list[SentenceEvidence], ext_evidence: list[SentenceEvidence]
) -> Coverage:
    cov = Coverage(total_words=doc.total_words, assessable_words=doc.assessable_words)
    excluded: Counter = Counter()
    for s in doc.sentences:
        if s.mask is not None:
            excluded[str(s.mask)] += s.n_words
    cov.excluded_words = dict(excluded)

    peer = _best_by_sentence(doc.doc_id, peer_evidence, SourceKind.PEER)
    ext = _best_by_sentence(doc.doc_id, ext_evidence)

    by_label: Counter = Counter()
    for sid in set(peer) | set(ext):
        s = doc.sentences[sid]
        if not s.assessable:
            continue
        cov.overall_words += s.n_words
        if sid in peer:
            cov.peer_words += s.n_words
        if sid in ext:
            cov.external_words += s.n_words
        best = max((e for e in (peer.get(sid), ext.get(sid)) if e), key=lambda e: e.strength)
        by_label[str(best.label)] += s.n_words
    cov.by_label = dict(by_label)
    return cov
