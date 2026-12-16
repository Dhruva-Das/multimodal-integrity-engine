"""Clean up Whisper output after decoding.

Most hallucinations are prevented earlier (silence gate, VAD, no conditioning
on previous text). This is the backstop:

  1. drop segments Whisper itself was unsure about
  2. collapse loops ("thank you thank you thank you" -> "thank you")
  3. drop stock phrases ("thanks for watching") only where VAD heard no speech
  4. drop segments that barely overlap detected speech

Everything removed is returned with a reason so it can go in the report.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from services.ingestion.transcriber import Segment, Transcript, Word

HALLUCINATION_PHRASES = [
    "thank you for watching",
    "thanks for watching",
    "please subscribe",
    "like and subscribe",
    "subtitles by",
    "transcribed by",
    "see you next time",
    "you",
]
MAX_LOOP_NGRAM = 8
LOOP_REPEATS = 3
_NORM = re.compile(r"[^\w']+")


@dataclass
class FilterResult:
    words: list[Word] = field(default_factory=list)
    removed: list[dict] = field(default_factory=list)
    unreliable_words: int = 0
    total_words: int = 0

    @property
    def filtered_frac(self) -> float:
        return 1 - len(self.words) / self.total_words if self.total_words else 0.0


def _norm(text: str) -> str:
    return _NORM.sub(" ", text.lower()).strip()


def _overlap(start: float, end: float, regions: list[tuple[float, float]]) -> float:
    if end <= start:
        return 0.0
    covered = sum(max(0.0, min(end, e) - max(start, s)) for s, e in regions)
    return covered / (end - start)


def _segment_text(words: list[Word]) -> str:
    return " ".join(w.text for w in words)


def collapse_loops(words: list[Word]) -> tuple[list[Word], list[dict]]:
    """Keep the first copy of any phrase repeated LOOP_REPEATS+ times back to back."""
    removed: list[dict] = []
    out = list(words)
    for n in range(MAX_LOOP_NGRAM, 0, -1):
        i = 0
        while i + n * LOOP_REPEATS <= len(out):
            phrase = [_norm(w.text) for w in out[i : i + n]]
            if not all(phrase):
                i += 1
                continue
            reps = 1
            while (
                i + (reps + 1) * n <= len(out)
                and [_norm(w.text) for w in out[i + reps * n : i + (reps + 1) * n]] == phrase
            ):
                reps += 1
            if reps >= LOOP_REPEATS:
                dropped = out[i + n : i + reps * n]
                removed.append(
                    {
                        "reason": "loop_repeat",
                        "text": _segment_text(dropped),
                        "start": dropped[0].start,
                        "end": dropped[-1].end,
                    }
                )
                del out[i + n : i + reps * n]
            i += 1
    return out, removed


def _is_stock_phrase(text: str) -> bool:
    norm = _norm(text)
    return any(
        norm == p or (len(p.split()) > 1 and norm.startswith(p)) for p in HALLUCINATION_PHRASES
    )


def filter_transcript(
    transcript: Transcript, speech_regions: list[tuple[float, float]]
) -> FilterResult:
    result = FilterResult(total_words=sum(len(s.words) for s in transcript.segments))
    kept_segments: list[Segment] = []

    for seg in transcript.segments:
        text = _segment_text(seg.words) or seg.text
        if seg.no_speech_prob > 0.6 and seg.avg_logprob < -1.0:
            reason = "low_confidence"
        elif seg.compression_ratio > 2.4:
            reason = "compression_ratio"
        elif speech_regions and _overlap(seg.start, seg.end, speech_regions) < 0.3:
            reason = "outside_vad"
        else:
            reason = None
        if reason:
            result.removed.append(
                {"reason": reason, "text": text, "start": seg.start, "end": seg.end}
            )
            continue
        kept_segments.append(seg)

    # stock phrases: only drop them when they are the whole transcript or sit outside speech
    only_one = len(kept_segments) == 1
    survivors: list[Segment] = []
    for seg in kept_segments:
        text = _segment_text(seg.words) or seg.text
        if _is_stock_phrase(text):
            outside = speech_regions and _overlap(seg.start, seg.end, speech_regions) <= 0.5
            if only_one or outside:
                result.removed.append(
                    {
                        "reason": "blacklist_outside_vad",
                        "text": text,
                        "start": seg.start,
                        "end": seg.end,
                    }
                )
                continue
        survivors.append(seg)

    words = [w for seg in survivors for w in seg.words]
    words, loop_removed = collapse_loops(words)
    result.removed.extend(loop_removed)

    for w in words:
        duration = w.end - w.start
        if duration <= 0 or len(w.text) / max(duration, 1e-3) > 40:  # ~6 words/s
            result.unreliable_words += 1
    result.words = words
    return result
