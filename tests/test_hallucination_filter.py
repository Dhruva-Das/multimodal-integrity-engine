from services.ingestion.hallucination_filter import collapse_loops, filter_transcript
from services.ingestion.transcriber import Segment, Transcript, Word


def _words(text: str, start: float = 0.0, step: float = 0.4) -> list[Word]:
    return [
        Word(t, start + i * step, start + (i + 1) * step, 0.9) for i, t in enumerate(text.split())
    ]


def _seg(text, start=0.0, **kw) -> Segment:
    words = _words(text, start)
    params = dict(avg_logprob=-0.3, no_speech_prob=0.05, compression_ratio=1.4)
    params.update(kw)
    return Segment(words[0].start, words[-1].end, text, words=words, **params)


def _transcript(*segments) -> Transcript:
    return Transcript(list(segments), "en", 0.99, 10.0, "small")


def test_collapse_loops_keeps_first_copy():
    words, removed = collapse_loops(_words("thank you thank you thank you thank you so much"))
    assert " ".join(w.text for w in words) == "thank you so much"
    assert removed[0]["reason"] == "loop_repeat"


def test_two_repeats_are_kept():
    words, removed = collapse_loops(_words("very very good margins"))
    assert len(words) == 4 and not removed


def test_low_confidence_and_repetitive_segments_dropped():
    t = _transcript(
        _seg("our margins improved in the third quarter", 0.0),
        _seg("la la la la la la la la", 4.0, compression_ratio=3.1),
        _seg("mumble", 8.0, avg_logprob=-1.5, no_speech_prob=0.8),
    )
    result = filter_transcript(t, speech_regions=[(0.0, 12.0)])
    reasons = {r["reason"] for r in result.removed}
    assert reasons == {"compression_ratio", "low_confidence"}
    assert result.words[0].text == "our"


def test_real_thank_you_inside_speech_is_kept():
    t = _transcript(_seg("we expect to break even by year two", 0.0), _seg("thank you", 3.5))
    result = filter_transcript(t, speech_regions=[(0.0, 5.0)])
    assert result.words[-1].text == "you"


def test_stock_phrase_outside_speech_is_dropped():
    t = _transcript(
        _seg("we expect to break even by year two", 0.0), _seg("thanks for watching", 20.0)
    )
    result = filter_transcript(t, speech_regions=[(0.0, 4.0), (19.9, 20.3)])
    assert all(w.text != "watching" for w in result.words)
