"""Mask sentences that come from an organiser-supplied template (--template)."""

from __future__ import annotations

from config.engine_config import MaskConfig
from models.document_models import Document, Sentence
from models.enums import MaskLabel
from utils.text_metrics import containment, lev_ratio, word_ngrams


def mask_with_template(
    docs: list[Document], template_sentences: list[Sentence], cfg: MaskConfig
) -> int:
    """Returns how many sentences were masked."""
    if not template_sentences:
        return 0
    tmpl = [(t.match_text, word_ngrams(t.match_text.split(), 3)) for t in template_sentences]
    masked = 0
    for doc in docs:
        for s in doc.sentences:
            if s.mask is not None:
                continue
            g = word_ngrams(s.match_text.split(), 3)
            for t_text, t_grams in tmpl:
                # containment tolerates light edits to the template wording
                if containment(g, t_grams) >= cfg.template_file_containment or (
                    lev_ratio(s.match_text, t_text) >= cfg.template_file_lev
                ):
                    s.mask = MaskLabel.TEMPLATE
                    masked += 1
                    break
    return masked
