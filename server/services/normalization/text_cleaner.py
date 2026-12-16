"""Clean extracted text without changing what it says.

This is the *display* text: what reviewers read in reports. It is cleaned
(mojibake, ligatures, invisible characters, bullet glyphs) but not lowercased
or rewritten. Matching uses a further normalised copy, see match_text.py.
"""

from __future__ import annotations

import re
import unicodedata

import ftfy

_INVISIBLE = re.compile(r"[­​-‍⁠﻿]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_SPACE_LIKE = re.compile(r"[  -   　\t]")
_BULLET = re.compile(r"^\s*(?:[•◦▪▫‣⁃●○■□►▶✓✔➢*·–-]|\(?\d{1,2}[.)]|[a-hA-H][.)])\s+")
_MULTI_SPACE = re.compile(r" {2,}")


def clean_text(text: str) -> str:
    text = ftfy.fix_text(text)
    text = unicodedata.normalize("NFKC", text)  # also splits ligatures like ﬁ -> fi
    text = _INVISIBLE.sub("", text)
    text = _CONTROL.sub("", text)
    text = _SPACE_LIKE.sub(" ", text)
    return _MULTI_SPACE.sub(" ", text).strip()


def strip_bullet(text: str) -> tuple[str, bool]:
    """Remove a leading bullet or enumerator. Returns (text, was_list_item)."""
    m = _BULLET.match(text)
    if not m:
        return text, False
    rest = text[m.end() :]
    return (rest, True) if rest else (text, False)


def should_dehyphenate(left: str, right: str) -> bool:
    """'manage-' + 'ment' -> join; 'COVID-' + '19' and 'e-' + 'Commerce' stay."""
    return (
        len(left) > 2
        and left.endswith("-")
        and left[-2].isalpha()
        and bool(right)
        and right[0].islower()
    )


def alpha_ratio(text: str) -> float:
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return 0.0
    return sum(c.isalpha() for c in chars) / len(chars)
