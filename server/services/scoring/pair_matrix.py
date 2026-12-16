"""Asymmetric document-pair matrix: M[a][b] = % of a's assessable words matched in b.

Asymmetry is the point: a 40-word transcript read from a long PDF is ~90%
covered by the PDF, while the PDF is only a few percent covered by it.
Built from all evidence before best-source resolution, so every pair keeps its edge.
"""

from __future__ import annotations

from collections import defaultdict

from models.document_models import Document
from models.match_models import SentenceEvidence


def build_pair_matrix(
    docs: list[Document], evidence: list[SentenceEvidence]
) -> dict[str, dict[str, float]]:
    by_id = {d.doc_id: d for d in docs}
    sids: dict[tuple[str, str], set[int]] = defaultdict(set)
    for ev in evidence:
        if ev.label.counted and ev.source_doc in by_id:
            sids[(ev.query_doc, ev.source_doc)].add(ev.query_sid)

    matrix: dict[str, dict[str, float]] = {d.doc_id: {} for d in docs}
    for (a, b), ids in sids.items():
        doc = by_id[a]
        words = sum(doc.sentences[i].n_words for i in ids if doc.sentences[i].assessable)
        if doc.assessable_words:
            matrix[a][b] = round(100 * words / doc.assessable_words, 1)
    return matrix
