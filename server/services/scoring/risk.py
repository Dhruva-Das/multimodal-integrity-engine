"""Integrity risk from a fixed rule table, evaluated top-down (first match wins).

    1 UNABLE_TO_ASSESS  extraction failed
    2 HIGH    overall >= 35%  |  passage >= 80 words and overall >= 15%
              |  overall >= 20% and AI ELEVATED
    3 MEDIUM  overall >= 10%  |  counted passage >= 40 words
              |  AI ELEVATED with >= 300 tokens
    4 LOW     otherwise

The AI signal alone can never produce HIGH. Flags never change the verdict.
"""

from __future__ import annotations

from config.engine_config import RiskConfig
from models.document_models import Document
from models.enums import AIBand, RiskLevel
from models.match_models import Match
from models.score_models import AIAssessment, Coverage, RiskDecision


def decide_risk(
    doc: Document,
    coverage: Coverage | None,
    matches: list[Match],
    ai: AIAssessment | None,
    cfg: RiskConfig,
) -> RiskDecision:
    if doc.failed or coverage is None:
        codes = ", ".join(str(i.code) for i in doc.issues if i.severity.value == "error")
        return RiskDecision(RiskLevel.UNABLE_TO_ASSESS, [f"could not be processed: {codes}"])

    overall = coverage.overall_pct
    longest = max((m.words for m in matches), default=0)
    ai_elevated = ai is not None and ai.band is AIBand.ELEVATED
    ai_tokens = ai.tokens_scored if ai else 0

    high = []
    if overall >= cfg.high_overall:
        high.append(f"overall match {overall}% >= {cfg.high_overall:g}%")
    if longest >= cfg.high_passage_words and overall >= cfg.high_passage_min_overall:
        high.append(
            f"{longest}-word matched passage and overall {overall}% >= "
            f"{cfg.high_passage_min_overall:g}%"
        )
    if overall >= cfg.high_overall_with_ai and ai_elevated:
        high.append(
            f"overall {overall}% >= {cfg.high_overall_with_ai:g}% with elevated AI likelihood"
        )
    if high:
        return RiskDecision(RiskLevel.HIGH, high)

    medium = []
    if overall >= cfg.medium_overall:
        medium.append(f"overall match {overall}% >= {cfg.medium_overall:g}%")
    if longest >= cfg.medium_passage_words:
        medium.append(f"{longest}-word matched passage >= {cfg.medium_passage_words}")
    if ai_elevated and ai_tokens >= cfg.medium_ai_min_tokens:
        medium.append(f"elevated AI likelihood over {ai_tokens} tokens")
    if medium:
        return RiskDecision(RiskLevel.MEDIUM, medium)

    return RiskDecision(
        RiskLevel.LOW, [f"overall match {overall}%, no passage >= {cfg.medium_passage_words} words"]
    )
