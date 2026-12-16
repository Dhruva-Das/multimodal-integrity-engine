"""Find candidate counterparts for every query sentence in every source document.

Two independent channels, merged:
  * semantic: every window pair with cosine >= seed (exact FAISS range search)
  * lexical: sentences sharing a word 5-gram (or looser n-grams for speech)
Self-matches are excluded by document id, and by submitter id when known.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from config.engine_config import LexicalConfig
from services.matching.corpus import EmbeddedDoc, WindowIndex
from services.representation.shingle_index import ShingleIndex


@dataclass
class Candidate:
    counterparts: set[int] = field(default_factory=set)
    cos_window: float = 0.0


# (query doc id, query sentence idx, source doc id) -> Candidate
CandidateMap = dict[tuple[str, int, str], Candidate]


def _same_submitter(a: EmbeddedDoc, b: EmbeddedDoc) -> bool:
    sa, sb = a.doc.submitter_id, b.doc.submitter_id
    return sa is not None and sa == sb


def find_candidates(
    queries: list[EmbeddedDoc],
    sources: list[EmbeddedDoc],
    window_index: WindowIndex,
    shingles: ShingleIndex | None,
    seed: float,
    lex: LexicalConfig,
) -> CandidateMap:
    cands: CandidateMap = defaultdict(Candidate)
    src_by_id = {s.doc_id: s for s in sources}

    for q in queries:
        if not len(q.win_vecs):
            continue
        hits = window_index.index.range_search(q.win_vecs, seed)
        for w_idx, row_hits in enumerate(hits):
            q_window = q.doc.windows[w_idx]
            for row, cos in row_hits:
                pos, src_w = window_index.owner[row]
                src = sources[pos]
                if src.doc_id == q.doc_id or _same_submitter(q, src):
                    continue
                counterpart_ids = src.doc.windows[src_w].sentence_ids
                for sid in q_window.sentence_ids:
                    c = cands[(q.doc_id, sid, src.doc_id)]
                    c.counterparts.update(counterpart_ids)
                    c.cos_window = max(c.cos_window, cos)

        if shingles is None:
            continue
        for s in q.doc.sentences:
            if not s.assessable:
                continue
            for src_id, t in shingles.candidates(
                (q.doc_id, s.idx), lex.audio_char5_containment, lex.audio_word3_shared
            ):
                src = src_by_id.get(src_id)
                if src is None or _same_submitter(q, src):
                    continue
                cands[(q.doc_id, s.idx, src_id)].counterparts.add(t)
    return dict(cands)
