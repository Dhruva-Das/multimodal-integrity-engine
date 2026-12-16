"""Lexical overlap measures used next to embedding cosine.

Written out by hand on purpose so every number in a report can be explained:
containment is asymmetric (how much of A appears in B), Jaccard is symmetric.
"""

from __future__ import annotations

import re

from rapidfuzz.distance import Levenshtein

_WORD = re.compile(r"[a-z0-9]+(?:['.][a-z0-9]+)*")


def words(text: str) -> list[str]:
    """Lowercased word tokens. Expects match text, but works on raw text too."""
    return _WORD.findall(text.lower())


def word_count(text: str) -> int:
    return len(text.split())


def word_ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def char_ngrams(text: str, n: int = 5) -> set[str]:
    s = " ".join(words(text))
    if len(s) < n:
        return {s} if s else set()
    return {s[i : i + n] for i in range(len(s) - n + 1)}


def containment(a: set, b: set) -> float:
    """|A ∩ B| / |A| — share of A's shingles that also occur in B."""
    if not a:
        return 0.0
    return len(a & b) / len(a)


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def lev_ratio(a: str, b: str) -> float:
    """Normalised Levenshtein similarity in [0, 1] on lowercased word strings."""
    x, y = " ".join(words(a)), " ".join(words(b))
    if not x and not y:
        return 0.0
    return Levenshtein.normalized_similarity(x, y)


def lexical_profile(a: str, b: str, n: int = 3) -> dict[str, float]:
    """Containment (A→B) of word n-grams, unigram Jaccard and Levenshtein ratio."""
    ta, tb = words(a), words(b)
    return {
        "containment": containment(word_ngrams(ta, n), word_ngrams(tb, n)),
        "jaccard": jaccard(set(ta), set(tb)),
        "lev_ratio": lev_ratio(a, b),
    }
