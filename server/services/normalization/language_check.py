"""Cheap check for written text that is not English.

The embedding model, the AI classifier and the zero-shot scorer are all English
models. On Hindi or Spanish text they still return numbers, just meaningless
ones, so the pipeline flags such documents and the AI step abstains. Audio gets
the same flag from Whisper's language detection instead.

Two signals, no extra dependency:
  - script: most letters should be basic Latin (rules out Devanagari, CJK, ...);
  - function words: English prose is roughly a third "the/of/and/to/..."; Spanish,
    French or German prose in Latin script scores far lower.
"""

from __future__ import annotations

import re

_WORD = re.compile(r"[a-z']+")
# Words that are also common in Spanish, Italian, German, Dutch or French ("a", "in",
# "is", "on", "was", "also", "will") are left out so those languages score near zero.
_FUNCTION_WORDS = frozenset(
    "the of and to that for it as with be by are this at from or which have has not "
    "but they their its were been can more these than such into other there would we "
    "our should about when may most".split()
)

MIN_WORDS = 40
MIN_LATIN_SHARE = 0.6
MIN_FUNCTION_SHARE = 0.04  # English prose >= 0.18, bullet lists ~0.06, es/fr/de/it/nl <= 0.02


def latin_share(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(c.isascii() for c in letters) / len(letters)


def function_word_share(text: str) -> float:
    words = _WORD.findall(text.lower())
    if not words:
        return 0.0
    return sum(w in _FUNCTION_WORDS for w in words) / len(words)


def looks_non_english(text: str) -> bool:
    """True when there is enough text to judge and either signal says it isn't English."""
    if len(text.split()) < MIN_WORDS:
        return False
    if latin_share(text) < MIN_LATIN_SHARE:
        return True
    return function_word_share(text) < MIN_FUNCTION_SHARE
