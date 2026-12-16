"""Build a few web-search queries for a document.

Exact-phrase queries from distinctive sentences catch verbatim copying best;
two short topical queries help with paraphrase.
"""

from __future__ import annotations

from collections import Counter

from models.document_models import Document

STOPWORDS = set(
    "a an the and or but if then of to in on for with by from as at is are was were be been being "
    "this that these those it its their there they we our you your he she his her them which who "
    "what when where how why not no can could would should will may might must also than more most "
    "such into over under about between after before during while each other some any all very".split()
)


def _content_words(text: str) -> list[str]:
    return [w for w in text.lower().split() if w.isalpha() and w not in STOPWORDS and len(w) > 2]


def build_queries(doc: Document, max_queries: int = 5) -> list[str]:
    sents = [s for s in doc.sentences if s.assessable and s.n_words >= 12]
    if not sents:
        return []
    # distinctive sentences: many content words, not too generic
    ranked = sorted(sents, key=lambda s: len(set(_content_words(s.match_text))), reverse=True)
    queries = []
    for s in ranked[: max(1, max_queries - 2)]:
        words = s.text.split()
        mid = max(0, len(words) // 2 - 6)
        queries.append('"' + " ".join(words[mid : mid + 12]).strip(" ,;:.\"'") + '"')

    counts = Counter()
    for s in sents:
        cw = _content_words(s.match_text)
        counts.update(" ".join(p) for p in zip(cw, cw[1:], strict=False))
    topical = [p for p, n in counts.most_common(6) if n > 1][:4]
    if topical:
        queries.append(" ".join(topical[:2]))
    if len(topical) > 2:
        queries.append(" ".join(topical[2:4]))
    return queries[:max_queries]
