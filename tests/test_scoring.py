from config.engine_config import RiskConfig
from models.enums import AIBand, MaskLabel, MatchLabel, RiskLevel, SourceKind
from models.match_models import Match, Passage, SentenceEvidence
from models.score_models import AIAssessment, Coverage
from services.scoring.coverage import compute_coverage
from services.scoring.pair_matrix import build_pair_matrix
from services.scoring.risk import decide_risk
from tests.doc_factory import make_doc, original_text


def _ev(q, sid, src, label=MatchLabel.VERBATIM, kind=SourceKind.PEER, cos=0.95):
    return SentenceEvidence(q, sid, src, [sid], kind, label, cos, cos, 0.9, 0.9, 0.9)


def _match(words):
    p = Passage("a", [0], "x", None)
    return Match(
        "m", p, p, SourceKind.PEER, MatchLabel.VERBATIM, words, 0.9, 0.9, 0.9, 0.9, 0.9, False
    )


def test_coverage_counts_each_sentence_once_and_skips_masks():
    doc = make_doc("a.docx", original_text(1, 10))
    doc.sentences[0].mask = MaskLabel.TEMPLATE
    evidence = [
        _ev("a.docx", 1, "b"),
        _ev("a.docx", 1, "c"),
        _ev("a.docx", 2, "b"),
        _ev("a.docx", 0, "b"),
    ]  # masked sentence: must not count
    cov = compute_coverage(doc, evidence, [_ev("a.docx", 2, "kb", kind=SourceKind.EXTERNAL)])
    s = doc.sentences
    assert cov.peer_words == s[1].n_words + s[2].n_words
    assert cov.external_words == s[2].n_words
    assert cov.overall_words == cov.peer_words
    assert cov.excluded_words == {"TEMPLATE": s[0].n_words}
    assert cov.assessable_words == doc.total_words - s[0].n_words


def test_suspects_are_not_counted():
    doc = make_doc("a.docx", original_text(1, 5))
    cov = compute_coverage(doc, [_ev("a.docx", 1, "b", MatchLabel.PARAPHRASE_SUSPECT)], [])
    assert cov.peer_words == 0


def test_pair_matrix_is_asymmetric():
    short = make_doc("clip.mp4", original_text(1, 2))
    long = make_doc("long.pdf", original_text(2, 30))
    ev = [
        _ev("clip.mp4", 0, "long.pdf"),
        _ev("clip.mp4", 1, "long.pdf"),
        _ev("long.pdf", 3, "clip.mp4"),
    ]
    m = build_pair_matrix([short, long], ev)
    assert m["clip.mp4"]["long.pdf"] == 100.0
    assert m["long.pdf"]["clip.mp4"] < 10


def _risk(overall, longest=0, ai=None):
    doc = make_doc("a.docx", original_text(1, 5))
    cov = Coverage(assessable_words=1000, overall_words=int(overall * 10))
    return decide_risk(doc, cov, [_match(longest)] if longest else [], ai, RiskConfig())


def test_risk_table_precedence():
    assert _risk(40).level is RiskLevel.HIGH
    assert _risk(16, longest=90).level is RiskLevel.HIGH
    assert _risk(12, longest=90).level is RiskLevel.MEDIUM  # long passage but overall < 15%
    assert _risk(5, longest=45).level is RiskLevel.MEDIUM
    assert _risk(5).level is RiskLevel.LOW


def test_ai_alone_never_gives_high():
    elevated = AIAssessment(AIBand.ELEVATED, 95.0, tokens_scored=900)
    assert _risk(0, ai=elevated).level is RiskLevel.MEDIUM
    assert _risk(25, ai=elevated).level is RiskLevel.HIGH
    short = AIAssessment(AIBand.ELEVATED, 95.0, tokens_scored=120)
    assert _risk(0, ai=short).level is RiskLevel.LOW
