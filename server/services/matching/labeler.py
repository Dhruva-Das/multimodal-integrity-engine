"""Turn the numbers for one sentence pair into a match label.

VERBATIM        3-gram containment >= .80, or Levenshtein ratio >= .90
                (sentence >= 8 words and cosine >= .5 for both lexical labels)
NEAR_VERBATIM   containment >= .50
PARAPHRASE      cosine >= .80, or cosine >= .72 with its window >= .80,
                while containment stays below .50 (sentence >= 12 words)
SUSPECT         best cosine >= .70  (listed for review, not counted)
None            topic-similar at most
"""

from __future__ import annotations

from config.engine_config import LexicalConfig, ModelThresholds
from models.enums import MatchLabel


def label_pair(
    cos: float,
    cos_window: float,
    containment: float,
    lev_ratio: float,
    th: ModelThresholds,
    lex: LexicalConfig,
    n_words: int = 99,
) -> MatchLabel | None:
    lexical_ok = n_words >= lex.min_words_verbatim and cos >= lex.lexical_min_cos
    if lexical_ok and (containment >= lex.verbatim_containment or lev_ratio >= lex.verbatim_lev):
        return MatchLabel.VERBATIM
    if lexical_ok and containment >= lex.near_containment:
        return MatchLabel.NEAR_VERBATIM
    paraphrase = cos >= th.sent_paraphrase or (
        cos >= th.sent_with_context and cos_window >= th.window_context
    )
    if paraphrase and n_words >= lex.min_words_paraphrase:
        return MatchLabel.PARAPHRASE
    if max(cos, cos_window) >= th.suspect:
        return MatchLabel.PARAPHRASE_SUSPECT
    return None
