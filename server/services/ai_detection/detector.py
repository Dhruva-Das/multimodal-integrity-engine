"""AI-likelihood assessment with honest abstention.

The number is "how likely is it that this document is largely LLM-written",
not "what share of it is AI". It is advisory: the risk table never lets it
produce HIGH on its own, and short texts get no verdict at all, because
detector error rates climb steeply below a couple of hundred tokens.
"""

from __future__ import annotations

import logging

from config.engine_config import AIConfig
from models.document_models import Document
from models.enums import AIBand, Flag
from models.score_models import AIAssessment
from services.ai_detection.classifier import get_classifier
from services.ai_detection.combiner import load_calibration
from services.ai_detection.text_selection import assessable_prose
from services.ai_detection.zero_shot import get_zero_shot

logger = logging.getLogger(__name__)

CAVEATS = [
    "AI detectors misclassify some human writing, especially non-native English and formulaic business prose.",
    "Text from the newest models, or text run through paraphrasing tools, is often missed.",
    "Treat this as a prompt for review, never as evidence on its own.",
]


def band_for(probability: float, tokens: int, cfg: AIConfig) -> AIBand:
    if tokens < cfg.min_tokens_band:
        return AIBand.INSUFFICIENT_TEXT
    if probability >= cfg.band_elevated:
        return AIBand.ELEVATED
    if probability >= cfg.band_low:
        return AIBand.INCONCLUSIVE
    return AIBand.LOW


def assess_ai(doc: Document, cfg: AIConfig) -> AIAssessment:
    if not cfg.enabled:
        return AIAssessment(AIBand.DISABLED, None, note="AI detection disabled for this run")
    if Flag.NON_ENGLISH in doc.flags:
        return AIAssessment(
            AIBand.DISABLED,
            None,
            note="the AI detectors are English-only; this text is not English",
        )
    text = assessable_prose(doc)
    if not text:
        return AIAssessment(AIBand.INSUFFICIENT_TEXT, None, note="no assessable prose")

    clf = get_classifier(cfg.classifier, cfg.window_tokens, cfg.stride)
    try:
        tokens = clf.count_tokens(text)
        if tokens < cfg.min_tokens_score:
            return AIAssessment(
                AIBand.INSUFFICIENT_TEXT,
                None,
                tokens_scored=tokens,
                model=cfg.classifier,
                note=f"only {tokens} tokens of prose",
            )
        raw = clf.score(text)
        crit = zs_prob = None
        calibration = load_calibration() if cfg.zero_shot else None
        if calibration is not None:
            try:
                crit, _ = get_zero_shot(cfg.zero_shot_model).criterion(text)
            except Exception as exc:  # model not downloaded / offline: classifier alone
                logger.warning("zero-shot signal unavailable (%s); using the classifier only", exc)
        if crit is not None:
            zs_prob = calibration.zero_shot_prob(crit)
            combined = calibration.combined(raw, crit, tokens)
        else:
            combined = raw
    except Exception as exc:  # a broken model download shouldn't sink the batch
        logger.exception("AI detector failed on %s", doc.doc_id)
        return AIAssessment(AIBand.DISABLED, None, note=f"detector error: {exc}")

    pct = min(max(round(combined * 100 / 5) * 5, 5), 95)
    band = band_for(pct, tokens, cfg)
    note = None
    if band is AIBand.INSUFFICIENT_TEXT:
        note = f"{tokens} tokens is too short for a reliable verdict; score shown for reference"
    elif zs_prob is not None and abs(raw - zs_prob) > cfg.disagreement:
        # the combined score already weighs both signals, so this informs but doesn't overrule
        note = (
            f"the classifier ({raw:.2f}) and the zero-shot test ({zs_prob:.2f}) disagree, "
            "so read this score with extra care"
        )
    model = cfg.classifier + (f" + {cfg.zero_shot_model} (zero-shot)" if crit is not None else "")
    return AIAssessment(
        band,
        float(pct),
        tokens_scored=tokens,
        classifier_score=round(raw, 4),
        zero_shot_criterion=round(crit, 3) if crit is not None else None,
        zero_shot_prob=round(zs_prob, 4) if zs_prob is not None else None,
        model=model,
        caveats=CAVEATS,
        note=note,
    )
