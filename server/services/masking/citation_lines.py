"""Spot reference-list entries anywhere in a document, with or without a heading.

Inline citations like "(Smith, 2020)" are already removed from match text; this
catches whole lines such as "Kumar, R. (2021). Dark stores in India. J. Retail."
so a shared list of citations never counts as copying.
"""

from __future__ import annotations

import re

_YEAR = re.compile(r"\b(19|20)\d{2}[a-z]?\b")
_AUTHOR_START = re.compile(r"^[A-Z][A-Za-z'\-]+,\s+(?:[A-Z]\.\s*)+")  # Kumar, R.
_ETAL = re.compile(r"\bet al\.")
_NUMBERED = re.compile(r"^\[\d+\]")
_DOI = re.compile(r"\b10\.\d{4,9}/\S+", re.I)
_URL = re.compile(r"https?://\S+|www\.\S+", re.I)
_RETRIEVED = re.compile(r"\b(retrieved from|accessed on|available at)\b", re.I)
# Corporate or group author in APA style: "Congressional Research Service (2021). Title."
_ORG_AUTHOR_YEAR = re.compile(r"^([A-Z][^()]{1,100})\(\s*(19|20)\d{2}[a-z]?\s*\)\.\s+\S")
_NAME_CONNECTORS = {"of", "and", "for", "the", "on", "&", "de", "du"}


def _org_author_year(text: str) -> bool:
    m = _ORG_AUTHOR_YEAR.match(text)
    if not m:
        return False
    words = m.group(1).split()
    return all(w[0].isupper() or w.lower() in _NAME_CONNECTORS for w in words)


_VENUE = re.compile(r"\b(vol\.|no\.|pp\.|journal|proceedings|press|report no\.)", re.I)


def is_citation_line(text: str) -> bool:
    text = text.strip()
    if len(text.split()) > 60:
        return False
    has_year = bool(_YEAR.search(text))
    if _NUMBERED.match(text) or _DOI.search(text):
        return True
    if _URL.search(text) and (has_year or _RETRIEVED.search(text)) and len(text.split()) < 30:
        return True
    if not has_year:
        return False
    strong = _AUTHOR_START.match(text) or _org_author_year(text) or _RETRIEVED.search(text)
    supporting = _ETAL.search(text) or _VENUE.search(text) or re.search(r"\(\s*(19|20)\d{2}", text)
    return bool(strong and (supporting or len(text.split()) < 30))
