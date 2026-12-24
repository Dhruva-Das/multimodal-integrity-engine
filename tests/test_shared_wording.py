"""Meaning-only matches between classmates need some shared wording to count."""

from types import SimpleNamespace

import pytest

from config.engine_config import EvidenceConfig
from models.enums import MatchLabel, SourceKind
from models.match_models import SentenceEvidence
from services.matching.evidence import downgrade_unsupported_paraphrases


def ev(sid, containment, src="b", kind=SourceKind.PEER, label=MatchLabel.PARAPHRASE):
    return SentenceEvidence("a", sid, src, [sid], kind, label, 0.9, 0.9, containment, 0.4, 0.5)


def labels(evidence, sentences=10):
    """The submission has `sentences` sentences of 20 words each."""
    doc = SimpleNamespace(
        sentences=[SimpleNamespace(n_words=20)] * sentences, assessable_words=20 * sentences
    )
    queries = {"a": SimpleNamespace(doc=doc)}
    return [e.label for e in downgrade_unsupported_paraphrases(evidence, queries, EvidenceConfig())]


def test_same_idea_in_different_words_becomes_a_suspect():
    assert labels([ev(0, 0.09), ev(1, 0.12)]) == [MatchLabel.PARAPHRASE_SUSPECT] * 2


def test_one_sentence_with_shared_wording_supports_the_pair():
    assert labels([ev(0, 0.05), ev(1, 0.30)]) == [MatchLabel.PARAPHRASE] * 2


def test_support_does_not_carry_over_to_another_classmate():
    assert labels([ev(0, 0.05, "b"), ev(0, 0.40, "c")]) == [
        MatchLabel.PARAPHRASE_SUSPECT,
        MatchLabel.PARAPHRASE,
    ]


def test_external_sources_keep_their_own_threshold():
    assert labels([ev(0, 0.05, kind=SourceKind.EXTERNAL)]) == [MatchLabel.PARAPHRASE]


@pytest.mark.parametrize("label", [MatchLabel.VERBATIM, MatchLabel.NEAR_VERBATIM])
def test_copied_wording_is_never_downgraded(label):
    assert labels([ev(0, 0.1, label=label)]) == [label]


def test_a_rewrite_of_most_of_the_submission_still_counts():
    rewrite = [ev(i, 0.05) for i in range(7)]
    assert labels(rewrite) == [MatchLabel.PARAPHRASE] * 7
    assert labels(rewrite[:6]) == [MatchLabel.PARAPHRASE_SUSPECT] * 6
