"""Optional second look at borderline paraphrases with a cross-encoder (--verify).

A bi-encoder compares two independently computed vectors; a cross-encoder reads
both sentences together, which is slower but much better at telling "same
claim, different words" from "same topic". It only runs on PARAPHRASE_SUSPECT
sentences, so the cost stays small, and it can only promote, never demote.
An STS cross-encoder is used on purpose: search rerankers score relevance,
not equivalence.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from config import settings
from models.enums import MatchLabel
from models.match_models import SentenceEvidence
from services.matching.corpus import EmbeddedDoc

logger = logging.getLogger(__name__)


@lru_cache(maxsize=2)
def _model(name: str):
    from sentence_transformers import CrossEncoder

    logger.info("loading cross-encoder %s", name)
    return CrossEncoder(name, device="cpu", cache_folder=str(settings.MODEL_CACHE_DIR / "hf"))


def verify_suspects(
    evidence: list[SentenceEvidence],
    queries: dict[str, EmbeddedDoc],
    sources: dict[str, EmbeddedDoc],
    model_name: str,
    promote_at: float,
) -> int:
    """Score suspects with the cross-encoder and promote clear paraphrases. Returns promotions."""
    suspects = [e for e in evidence if e.label is MatchLabel.PARAPHRASE_SUSPECT]
    if not suspects:
        return 0
    pairs = []
    for e in suspects:
        q = queries[e.query_doc].doc.sentences[e.query_sid].text
        s = " ".join(sources[e.source_doc].doc.sentences[i].text for i in e.source_sids)
        pairs.append((q, s))
    scores = _model(model_name).predict(pairs, batch_size=32, show_progress_bar=False)
    promoted = 0
    for e, score in zip(suspects, scores, strict=True):
        e.cross_score = round(float(score), 4)
        if e.cross_score >= promote_at:
            e.label = MatchLabel.PARAPHRASE
            promoted += 1
    return promoted
