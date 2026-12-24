import pytest

from config.engine_config import AIConfig
from models.enums import AIBand, MaskLabel
from services.ai_detection.detector import assess_ai, band_for
from services.ai_detection.text_selection import assessable_prose
from tests.doc_factory import make_doc, original_text


def test_bands_and_abstention():
    cfg = AIConfig()
    assert band_for(90, 800, cfg) is AIBand.ELEVATED
    assert band_for(50, 800, cfg) is AIBand.INCONCLUSIVE
    assert band_for(10, 800, cfg) is AIBand.LOW
    assert band_for(90, 120, cfg) is AIBand.INSUFFICIENT_TEXT


def test_prose_selection_skips_masked_and_quoted():
    doc = make_doc("a.docx", original_text(1, 4))
    doc.sentences[0].mask = MaskLabel.TEMPLATE
    doc.sentences[1].quoted = True
    text = assessable_prose(doc)
    assert doc.sentences[0].text not in text and doc.sentences[1].text not in text
    assert doc.sentences[2].text in text


def test_disabled():
    doc = make_doc("a.docx", original_text(1, 4))
    assert assess_ai(doc, AIConfig(enabled=False)).band is AIBand.DISABLED


@pytest.mark.slow
def test_short_text_gets_no_verdict_and_long_text_gets_a_score():
    short = make_doc("s.docx", "Margins improved in the third quarter.")
    assert assess_ai(short, AIConfig()).probability is None

    long = make_doc("l.docx", original_text(3, 40))
    result = assess_ai(long, AIConfig())
    assert result.probability is not None and 5 <= result.probability <= 95
    assert result.tokens_scored > 200


def test_disagreeing_detectors_add_a_note_but_keep_the_verdict(monkeypatch):
    from types import SimpleNamespace

    from services.ai_detection import detector

    clf = SimpleNamespace(count_tokens=lambda t: 500, score=lambda t: 0.99)
    cal = SimpleNamespace(zero_shot_prob=lambda c: 0.3, combined=lambda r, c, t: 0.85)
    monkeypatch.setattr(detector, "get_classifier", lambda *a: clf)
    monkeypatch.setattr(detector, "load_calibration", lambda: cal)
    monkeypatch.setattr(
        detector, "get_zero_shot", lambda name: SimpleNamespace(criterion=lambda t: (0.1, 500))
    )
    result = assess_ai(make_doc("l.docx", original_text(3, 40)), AIConfig())
    assert result.band is AIBand.ELEVATED
    assert "disagree" in result.note
