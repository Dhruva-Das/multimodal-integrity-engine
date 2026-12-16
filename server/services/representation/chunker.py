"""Report chunks: whole sentences packed to ~240 tokens with a 2-sentence overlap.

These are the brief's "200-400 token" chunks. They are embedded and indexed,
and give each match its chunk_similarity and surrounding context. Matching
itself uses the smaller windows.
"""

from __future__ import annotations

from collections.abc import Callable

from config.engine_config import SegmentConfig
from models.document_models import Chunk, Document


def build_chunks(doc: Document, cfg: SegmentConfig, count_tokens: Callable[[str], int]) -> None:
    sents = doc.sentences
    chunks: list[Chunk] = []
    tokens = [count_tokens(s.text) for s in sents]
    start = 0
    while start < len(sents):
        ids, total = [], 0
        i = start
        while i < len(sents) and (total + tokens[i] <= cfg.chunk_target_tokens or not ids):
            if total + tokens[i] > cfg.chunk_max_tokens and ids:
                break
            ids.append(i)
            total += tokens[i]
            i += 1
        # fold a tiny tail into this chunk instead of emitting a stub
        tail = sum(tokens[i:])
        if 0 < tail < cfg.chunk_min_tokens and total + tail <= cfg.chunk_max_tokens:
            ids.extend(range(i, len(sents)))
            total += tail
            i = len(sents)
        chunks.append(
            Chunk(len(chunks), doc.doc_id, ids, " ".join(sents[k].text for k in ids), total)
        )
        if i >= len(sents):
            break
        start = max(i - cfg.chunk_overlap_sentences, start + 1)
    doc.chunks = chunks


def chunk_of_sentence(doc: Document) -> dict[int, list[int]]:
    """sentence idx -> chunk indices that contain it."""
    out: dict[int, list[int]] = {}
    for c in doc.chunks:
        for i in c.sentence_ids:
            out.setdefault(i, []).append(c.idx)
    return out
