"""Simpler baselines on the full batch, to show what each part of the engine adds.

chunk_only   flag a pair if any 240-token chunk pair has cosine >= 0.80
lexical_only flag a pair if any sentence pair shares >= 50% of word 3-grams
"""

from __future__ import annotations

from itertools import combinations

import numpy as np

from config.engine_config import EngineConfig
from models.document_models import Document
from services.representation.chunker import build_chunks
from services.representation.encoder import get_encoder
from utils.text_metrics import containment, word_ngrams


def _chunk_texts(doc: Document, enc, cfg: EngineConfig, assessable_only: bool) -> list[str]:
    if not assessable_only:
        build_chunks(doc, cfg.segment, enc.count_tokens)
        return [c.text for c in doc.chunks]
    texts, current, tokens = [], [], 0
    for s in doc.sentences:
        if not s.assessable:
            continue
        n = enc.count_tokens(s.text)
        if current and tokens + n > cfg.segment.chunk_target_tokens:
            texts.append(" ".join(current))
            current, tokens = [], 0
        current.append(s.text)
        tokens += n
    if current:
        texts.append(" ".join(current))
    return texts


def chunk_only_pairs(
    docs: list[Document], cfg: EngineConfig, cutoff: float = 0.80, assessable_only: bool = False
) -> set[frozenset]:
    enc = get_encoder(cfg.embedder.name)
    vecs = {}
    for d in docs:
        texts = _chunk_texts(d, enc, cfg, assessable_only)
        vecs[d.doc_id] = enc.encode(texts) if texts else np.zeros((0, 384))
    flagged = set()
    for a, b in combinations(docs, 2):
        va, vb = vecs[a.doc_id], vecs[b.doc_id]
        if len(va) and len(vb) and float(np.max(va @ vb.T)) >= cutoff:
            flagged.add(frozenset((a.doc_id, b.doc_id)))
    return flagged


def lexical_only_pairs(
    docs: list[Document], cutoff: float = 0.5, min_words: int = 8, assessable_only: bool = False
) -> set[frozenset]:
    grams = {
        d.doc_id: [
            word_ngrams(s.match_text.split(), 3)
            for s in d.sentences
            if s.n_words >= min_words and (s.assessable or not assessable_only)
        ]
        for d in docs
    }
    flagged = set()
    for a, b in combinations(docs, 2):
        if any(containment(ga, gb) >= cutoff for ga in grams[a.doc_id] for gb in grams[b.doc_id]):
            flagged.add(frozenset((a.doc_id, b.doc_id)))
    return flagged
