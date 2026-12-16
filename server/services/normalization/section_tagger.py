"""Tag sentences that sit in a references section or inside quotation marks."""

from __future__ import annotations

import re

from models.document_models import Sentence

_REF_HEADING = re.compile(
    r"^\s*(?:\d+[.)]?\s*)?(references|bibliography|works cited|sources|citations|reference list)\s*:?\s*$",
    re.I,
)
_QUOTED = re.compile(r"[\"“]([^\"”]{%d,})[\"”]")


def tag_references(sentences: list[Sentence], text: str) -> None:
    """Everything after a 'References' style heading in the last 40% is a bibliography."""
    if not sentences:
        return
    cutoff = int(len(text) * 0.6)
    start_at = None
    for s in sentences:
        if s.char_start >= cutoff and _REF_HEADING.match(s.text):
            start_at = s.idx
            break
    if start_at is None:
        return
    for s in sentences[start_at:]:
        s.section = "references"


def tag_quotes(sentences: list[Sentence], min_chars: int = 40) -> None:
    pattern = re.compile(_QUOTED.pattern % min_chars)
    for s in sentences:
        m = pattern.search(s.text)
        if m and len(m.group(1)) >= 0.6 * len(s.text.strip('"“” ')):
            s.quoted = True
