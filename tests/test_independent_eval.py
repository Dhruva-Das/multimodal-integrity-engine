"""The scoring code of the independent evaluation, on cases worked out by hand."""

from types import SimpleNamespace

from evaluation.independent.plagdet import Span, combine, pair_totals, plagdet
from evaluation.independent.run import sentence_offsets, unwrap
from evaluation.independent.stats import bootstrap, wilson

CASE = Span("a", 0, 100, 200, 300)


def test_exact_detection_scores_one():
    assert plagdet([CASE], [CASE]) == {
        "precision": 1.0,
        "recall": 1.0,
        "granularity": 1.0,
        "plagdet": 1.0,
    }


def test_split_detection_is_penalised_by_granularity():
    halves = [Span("a", 0, 50, 200, 250), Span("a", 50, 100, 250, 300)]
    out = plagdet([CASE], halves)
    assert (out["precision"], out["recall"], out["granularity"]) == (1.0, 1.0, 2.0)
    assert out["plagdet"] == 0.631  # 1 / log2(3)


def test_half_found_and_wrong_pair():
    assert plagdet([CASE], [Span("a", 0, 50, 200, 250)])["recall"] == 0.5
    assert plagdet([CASE], [Span("b", 0, 100, 200, 300)])["plagdet"] == 0.0


def test_right_text_wrong_source_does_not_count():
    assert plagdet([CASE], [Span("a", 0, 100, 900, 1000)])["precision"] == 0.0


def test_no_detections():
    assert plagdet([CASE], [])["plagdet"] == 0.0


def test_wilson_matches_published_value():
    assert wilson(0, 10) == [0.0, 0.278]
    assert wilson(5, 10) == [0.237, 0.763]
    assert wilson(0, 0) is None


def test_bootstrap_is_seeded_and_brackets_the_mean():
    groups = [[x] for x in range(100)]
    mean = lambda s: sum(s) / len(s)  # noqa: E731
    lo, hi = bootstrap(groups, mean, 300, 1)
    assert lo < 49.5 < hi
    assert bootstrap(groups, mean, 300, 1) == [lo, hi]


def test_offsets_survive_changed_whitespace():
    raw = "First  one here.\n\nSecond\none, here."
    sents = [
        SimpleNamespace(idx=0, text="First one here."),
        SimpleNamespace(idx=1, text="Second one, here."),
    ]
    at = sentence_offsets(raw, sents)
    assert raw[slice(*at[0])] == "First  one here"
    assert raw[slice(*at[1])] == "Second\none, here"


def test_scoring_pair_by_pair_equals_scoring_everything_at_once():
    cases = [CASE, Span("b", 0, 40, 0, 40), Span("c", 5, 25, 5, 25)]
    found = [Span("a", 0, 50, 200, 250), Span("a", 40, 90, 240, 290), Span("b", 20, 60, 20, 60)]
    split = [
        pair_totals([c for c in cases if c.pair == p], [d for d in found if d.pair == p])
        for p in "abc"
    ]
    assert combine(split) == plagdet(cases, found)


def test_unwrap_joins_lines_but_keeps_paragraphs():
    assert unwrap("One\r\ntwo.\n\n \nThree\nfour.") == "One two.\n\nThree four."
