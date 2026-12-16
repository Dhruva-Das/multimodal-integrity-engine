"""Turn the numbers for one sentence pair into a match label.

VERBATIM        3-gram containment >= .80, or Levenshtein ratio >= .90
NEAR_VERBATIM   containment >= .50
PARAPHRASE      cosine >= .80, or cosine >= .72 with its window >= .80,
                while containment stays below .50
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
) -> MatchLabel | None:
    if containment >= lex.verbatim_containment or lev_ratio >= lex.verbatim_lev:
        return MatchLabel.VERBATIM
    if containment >= lex.near_containment:
        return MatchLabel.NEAR_VERBATIM
    if cos >= th.sent_paraphrase or (
        cos >= th.sent_with_context and cos_window >= th.window_context
    ):
        return MatchLabel.PARAPHRASE
    if max(cos, cos_window) >= th.suspect:
        return MatchLabel.PARAPHRASE_SUSPECT
    return None
