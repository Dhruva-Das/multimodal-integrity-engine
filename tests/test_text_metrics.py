from utils.file_utils import report_stem
from utils.text_metrics import containment, jaccard, lexical_profile, word_ngrams, words
from utils.time_utils import format_span


def test_containment_is_asymmetric():
    short = word_ngrams(words("operating margins fell by four percent"), 3)
    long = word_ngrams(
        words("in q3 operating margins fell by four percent because freight costs rose"), 3
    )
    assert containment(short, long) == 1.0
    assert containment(long, short) < 0.5


def test_jaccard_symmetric_and_bounded():
    a, b = {"a", "b", "c"}, {"b", "c", "d"}
    assert jaccard(a, b) == jaccard(b, a) == 0.5
    assert jaccard(set(), set()) == 0.0


def test_paraphrase_has_low_lexical_overlap():
    p = lexical_profile(
        "The core competitive advantage relies on vertical integration of suppliers.",
        "Their main edge comes from owning the supply chain end to end.",
    )
    assert p["containment"] == 0.0
    assert p["jaccard"] < 0.2


def test_verbatim_scores_one():
    s = "Dark stores cut delivery times to under fifteen minutes."
    p = lexical_profile(s, s)
    assert p["containment"] == p["jaccard"] == p["lev_ratio"] == 1.0


def test_report_stem_keeps_extension_and_flattens_dirs():
    assert report_stem("sub_01.pdf") == "sub_01.pdf"
    assert report_stem("sub_01.docx") != report_stem("sub_01.pdf")
    assert report_stem("team a/pitch.mp4") == "team_a__pitch.mp4"


def test_format_span_rounds_outwards():
    assert format_span(24.6, 35.2) == "00:00:24 - 00:00:36"
