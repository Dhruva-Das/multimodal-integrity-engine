from config.engine_config import EvidenceConfig
from models.enums import MatchLabel, SourceKind
from models.match_models import SentenceEvidence
from services.matching.evidence import downgrade_isolated_paraphrases


def ev(q_sid: int, s_sid: int, cos: float = 0.80) -> SentenceEvidence:
    return SentenceEvidence(
        "q.docx",
        q_sid,
        "kb:article",
        [s_sid],
        SourceKind.EXTERNAL,
        MatchLabel.PARAPHRASE,
        cos,
        cos,
        0.05,
        0.2,
        0.3,
    )


def test_neighbours_mapping_to_one_source_region_back_each_other_up():
    out = downgrade_isolated_paraphrases([ev(10, 40), ev(11, 43), ev(12, 41)], EvidenceConfig())
    assert all(e.label is MatchLabel.PARAPHRASE for e in out)


def test_topical_hits_scattered_across_a_long_article_become_suspects():
    # adjacent in the query, but sentences 137, 187 and 20 of the source
    out = downgrade_isolated_paraphrases([ev(32, 137), ev(33, 187), ev(34, 20)], EvidenceConfig())
    assert all(e.label is MatchLabel.PARAPHRASE_SUSPECT for e in out)


def test_very_close_paraphrase_stands_on_its_own():
    out = downgrade_isolated_paraphrases([ev(5, 200, cos=0.93)], EvidenceConfig())
    assert out[0].label is MatchLabel.PARAPHRASE
