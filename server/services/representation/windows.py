"""Matching windows: 1-3 consecutive unmasked sentences, 15-60 words.

Short windows keep a 40-word transcript comparable with a paragraph inside a
long PDF, and keep a masked header out of every vector. MiniLM was trained on
128-token inputs, so multi-sentence windows stay under that.
"""

from __future__ import annotations

from collections.abc import Callable

from config.engine_config import SegmentConfig
from models.document_models import Document, Window


def _unmasked_runs(doc: Document) -> list[list[int]]:
    runs, current = [], []
    for s in doc.sentences:
        if s.assessable:
            current.append(s.idx)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def build_windows(doc: Document, cfg: SegmentConfig, count_tokens: Callable[[str], int]) -> None:
    sents = doc.sentences
    runs = _unmasked_runs(doc)
    unmasked_words = sum(sents[i].n_words for run in runs for i in run)

    if 0 < unmasked_words < cfg.whole_doc_window_below_words:
        ids = [i for run in runs for i in run]
        doc.windows = [Window(0, doc.doc_id, ids, " ".join(sents[i].text for i in ids))]
        return

    windows: list[Window] = []
    for run in runs:
        for start in range(len(run)):
            for size in range(1, cfg.window_max_sentences + 1):
                ids = run[start : start + size]
                if len(ids) < size:
                    break
                text = " ".join(sents[i].text for i in ids)
                words = sum(sents[i].n_words for i in ids)
                if size > 1 and (
                    words > cfg.window_max_words or count_tokens(text) > cfg.window_max_tokens
                ):
                    break
                # short windows are kept only when they can't grow any further,
                # so a lone short sentence at the end of a run is still covered
                at_run_end = start + size == len(run)
                if words >= cfg.window_min_words or at_run_end:
                    windows.append(Window(len(windows), doc.doc_id, list(ids), text))
    doc.windows = windows
