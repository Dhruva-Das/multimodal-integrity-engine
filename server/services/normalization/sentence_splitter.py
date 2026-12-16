"""Split assembled text into sentences with character offsets.

Typed text: pysbd per paragraph (so a sentence never crosses a paragraph,
list item or table cell). Over-long sentences are split at ; : , and tiny
fragments are merged into the next sentence.

Transcripts: Whisper usually punctuates, so the same splitter works; if a
clip comes back without punctuation we cut at long pauses instead.
"""

from __future__ import annotations

import re
from functools import lru_cache

import pysbd

from models.document_models import TextUnit

_PARA = re.compile(r"\n\n+")
_SOFT_BREAK = re.compile(r"[;:,]\s+")
_END_PUNCT = re.compile(r"[.!?…]['\")\]]*$")


@lru_cache(maxsize=1)
def _segmenter() -> pysbd.Segmenter:
    return pysbd.Segmenter(language="en", clean=False, char_span=True)


def _split_long(start: int, text: str, max_words: int) -> list[tuple[int, int]]:
    words = text.split()
    if len(words) <= max_words:
        return [(start, start + len(text))]
    spans, cur = [], 0
    for m in _SOFT_BREAK.finditer(text):
        piece_words = len(text[cur : m.end()].split())
        if piece_words >= max_words // 2:
            spans.append((start + cur, start + m.end()))
            cur = m.end()
    spans.append((start + cur, start + len(text)))
    # anything still too long gets cut every ~40 words
    out = []
    for s, e in spans:
        chunk = text[s - start : e - start]
        if len(chunk.split()) <= max_words:
            out.append((s, e))
            continue
        offs = [m.start() for m in re.finditer(r"\S+", chunk)]
        for k in range(0, len(offs), 40):
            seg_start = s + offs[k]
            seg_end = s + offs[k + 40] if k + 40 < len(offs) else e
            out.append((seg_start, seg_end))
    return out


def _trim(text: str, s: int, e: int) -> tuple[int, int]:
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    return s, e


def split_sentences(text: str, max_words: int = 60, min_words: int = 4) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    para_start = 0
    for m in list(_PARA.finditer(text)) + [None]:
        para_end = m.start() if m else len(text)
        para = text[para_start:para_end]
        if para.strip():
            pieces = []
            for seg in _segmenter().segment(para):
                s, e = _trim(text, para_start + seg.start, para_start + seg.end)
                if e > s:
                    pieces.extend(_split_long(s, text[s:e], max_words))
            # merge fragments shorter than min_words into the following sentence
            merged: list[tuple[int, int]] = []
            carry = None
            for s, e in pieces:
                if carry is not None:
                    s = carry
                    carry = None
                if len(text[s:e].split()) < min_words and (s, e) != pieces[-1]:
                    carry = s
                    continue
                merged.append((s, e))
            if carry is not None:
                if merged:
                    merged[-1] = (merged[-1][0], pieces[-1][1])
                else:
                    merged.append((carry, pieces[-1][1]))
            spans.extend(merged)
        para_start = m.end() if m else len(text)
    return spans


def transcript_needs_pause_split(units: list[TextUnit]) -> bool:
    text = " ".join(u.text for u in units)
    return len(units) > 25 and len(re.findall(r"[.!?]", text)) <= len(units) / 60


def pause_breaks(units: list[TextUnit], pause: float = 0.5, max_words: int = 20) -> None:
    """Mark sentence ends on unpunctuated transcripts by setting break_after."""
    count = 0
    for cur, nxt in zip(units, units[1:], strict=False):
        count += 1
        gap = (nxt.location.t_start or 0) - (cur.location.t_end or 0)
        if gap >= pause or count >= max_words:
            if not _END_PUNCT.search(cur.text):
                cur.text += "."
            cur.break_after = " "
            count = 0
